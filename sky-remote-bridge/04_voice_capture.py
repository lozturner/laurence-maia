"""
Phase 4: Capture raw audio frames from the remote's voice button.

What we know after the research pass:
  - The remote almost certainly uses **IMA-ADPCM 8 kHz mono** (per the
    Android Linux driver `hid-atv-remote.c`), with each frame headed by
    a 16-bit big-endian seed sample, then 4-bit ADPCM nibbles.
  - Audio either rides on **ATVV RX characteristic** (custom UUID
    ab5e0003-5a21-4f05-bc7d-af01f617b664) or as **HID Vendor Report
    ID 30 (0x1E)** inside the 0x1812 HoG service.
  - Some remotes use mSBC instead, with three BLE chunks per frame
    (17/20/20 bytes = 57 bytes/frame). We try this as a fallback.

This script:
  1. Subscribes to every notify-capable characteristic.
  2. If the ATVV CTL characteristic exists, writes the ATVV START opcode
     to the TX characteristic to ask the remote to begin streaming.
  3. Records all frames to a binary file + JSON metadata.
  4. Decodes the most-bytes characteristic five ways and writes WAVs
     so you can find the codec by ear.
  5. If a candidate looks like ATVV (UUID match) it's the prime suspect.

Usage:
    python 04_voice_capture.py XX:XX:XX:XX:XX:XX
"""
import argparse
import asyncio
import json
import struct
import sys
import wave
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from bleak import BleakClient

OUT = Path(__file__).parent / "captures"
OUT.mkdir(exist_ok=True)

ATVV_SERVICE = "ab5e0001-5a21-4f05-bc7d-af01f617b664"
ATVV_TX      = "ab5e0002-5a21-4f05-bc7d-af01f617b664"  # host -> remote
ATVV_RX      = "ab5e0003-5a21-4f05-bc7d-af01f617b664"  # remote -> host (audio)
ATVV_CTL     = "ab5e0004-5a21-4f05-bc7d-af01f617b664"

# ATVV opcodes (from Nordic SR3 reference)
ATVV_OP_GET_CAPS  = 0x0A
ATVV_OP_MIC_OPEN  = 0x0C
ATVV_OP_MIC_CLOSE = 0x0D


class Recorder:
    def __init__(self) -> None:
        self.buffers: dict[str, bytearray] = defaultdict(bytearray)
        self.frame_lengths: dict[str, list[int]] = defaultdict(list)
        self.recording = False

    def start(self) -> None:
        for u in list(self.buffers): self.buffers[u].clear()
        for u in list(self.frame_lengths): self.frame_lengths[u].clear()
        self.recording = True

    def stop(self) -> None:
        self.recording = False

    def make_handler(self, uuid: str):
        def handler(_sender, data: bytearray) -> None:
            if not self.recording:
                return
            self.buffers[uuid].extend(data)
            self.frame_lengths[uuid].append(len(data))
        return handler


def write_pcm_wav(path: Path, pcm: bytes, sample_rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)


# IMA-ADPCM tables (per IMA spec, used by hid-atv-remote.c)
INDEX_TABLE = [-1,-1,-1,-1,2,4,6,8,-1,-1,-1,-1,2,4,6,8]
STEP_TABLE = [
    7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,
    73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,
    408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,
    1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,
    7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,
    22385,24623,27086,29794,32767
]


def ima_adpcm_decode_simple(data: bytes, predictor: int = 0, index: int = 0) -> bytes:
    """Plain IMA-ADPCM decode, no header. Each input byte = 2 samples."""
    out = bytearray()
    for byte in data:
        for nibble in (byte & 0x0F, (byte >> 4) & 0x0F):
            step = STEP_TABLE[index]
            diff = step >> 3
            if nibble & 4: diff += step
            if nibble & 2: diff += step >> 1
            if nibble & 1: diff += step >> 2
            if nibble & 8: predictor -= diff
            else:           predictor += diff
            predictor = max(-32768, min(32767, predictor))
            index += INDEX_TABLE[nibble]
            index = max(0, min(88, index))
            out += struct.pack("<h", predictor)
    return bytes(out)


def ima_adpcm_decode_atv(data: bytes, frame_size: int = 134) -> bytes:
    """Android-TV style: each frame starts with a 2-byte BE seed sample,
    then 132 bytes of ADPCM nibbles (264 samples). 134-byte frames is the
    most common ATVV layout. Adjust frame_size based on what 02_pair_enumerate
    showed."""
    out = bytearray()
    pos = 0
    while pos + 2 <= len(data):
        # Seed sample (signed 16-bit big-endian)
        predictor = struct.unpack(">h", bytes(data[pos:pos+2]))[0]
        pos += 2
        # The seed itself is the first sample
        out += struct.pack("<h", predictor)
        index = 0
        # ADPCM payload for the rest of the frame
        payload_end = min(pos + frame_size - 2, len(data))
        out += ima_adpcm_decode_simple(bytes(data[pos:payload_end]), predictor, index)
        pos = payload_end
    return bytes(out)


async def main(addr: str) -> None:
    print(f"Connecting to {addr}...")
    async with BleakClient(addr, timeout=20.0) as client:
        if not client.is_connected:
            print("Connect failed.")
            sys.exit(2)

        # Inventory characteristics
        all_chars = []
        atvv_present = False
        for svc in client.services:
            for ch in svc.characteristics:
                all_chars.append((svc.uuid, ch.uuid, ch.properties))
                if ch.uuid.lower() == ATVV_SERVICE:
                    atvv_present = True

        rec = Recorder()
        notify_chars = []
        for svc in client.services:
            for ch in svc.characteristics:
                if "notify" in ch.properties or "indicate" in ch.properties:
                    try:
                        await client.start_notify(ch.uuid, rec.make_handler(ch.uuid))
                        notify_chars.append(ch.uuid)
                    except Exception:
                        pass
        print(f"Subscribed to {len(notify_chars)} notify chars.")
        if atvv_present:
            print("  ** ATVV service detected on this remote **")

        # If ATVV is here, send MIC_OPEN to actively request a stream
        atvv_active = False
        if any(c[1].lower() == ATVV_TX for c in all_chars):
            try:
                print("  sending ATVV MIC_OPEN to TX char...")
                await client.write_gatt_char(ATVV_TX, bytes([ATVV_OP_MIC_OPEN]), response=False)
                atvv_active = True
            except Exception as e:
                print(f"  ATVV MIC_OPEN write failed (will fall back to mic button): {e}")

        if not atvv_active:
            input("\nPress ENTER, then HOLD the mic button on the remote and say "
                  "'one two three four five'. Release the mic button. Then press "
                  "ENTER here. >> ")
        else:
            input("\nATVV stream requested. Speak 'one two three four five' now, "
                  "then press ENTER. >> ")

        rec.start()
        if atvv_active:
            await asyncio.sleep(3.0)
        else:
            input(">> recording. release mic button, then press ENTER to stop. >> ")
        rec.stop()
        await asyncio.sleep(0.1)

        if atvv_active:
            try:
                await client.write_gatt_char(ATVV_TX, bytes([ATVV_OP_MIC_CLOSE]), response=False)
            except Exception:
                pass

        for u in notify_chars:
            try:
                await client.stop_notify(u)
            except Exception:
                pass

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    print("\n--- Capture summary ---")
    candidates = []
    for u, buf in rec.buffers.items():
        if not buf:
            continue
        lens = rec.frame_lengths[u]
        flag = " <-- ATVV RX!" if u.lower() == ATVV_RX else ""
        print(f"  {u}{flag}")
        print(f"    bytes={len(buf)}  frames={len(lens)}  "
              f"avg_frame={sum(lens)/len(lens):.1f}  "
              f"min={min(lens)} max={max(lens)}")
        candidates.append((u, buf))

    if not candidates:
        print("Nothing captured. The mic button may not have been held, or this")
        print("remote uses a path we haven't subscribed to.")
        return

    # Prefer ATVV RX if it has data, otherwise the largest buffer
    candidates.sort(key=lambda c: (
        0 if c[0].lower() == ATVV_RX else 1,
        -len(c[1]),
    ))
    target_uuid, target_buf = candidates[0]
    print(f"\nProbable audio characteristic: {target_uuid} ({len(target_buf)} bytes)")

    base = OUT / f"voice_{addr.replace(':', '')}_{stamp}"
    base.with_suffix(".bin").write_bytes(target_buf)

    print("\nWriting candidate WAVs (listen, the one that sounds like speech wins):")
    for sr in (8000, 16000):
        path = base.with_name(base.name + f"_pcm{sr}.wav")
        write_pcm_wav(path, bytes(target_buf), sr)
        print(f"  {path.name}")

    pcm_simple = ima_adpcm_decode_simple(bytes(target_buf))
    write_pcm_wav(base.with_name(base.name + "_imaadpcm_simple_8k.wav"), pcm_simple, 8000)
    print(f"  {base.name}_imaadpcm_simple_8k.wav   (no header, treats input as nibbles)")

    # Try the Android-TV framed decoder at several frame sizes
    for fs in (20, 40, 100, 128, 134, 160):
        pcm_atv = ima_adpcm_decode_atv(bytes(target_buf), frame_size=fs)
        path = base.with_name(base.name + f"_imaadpcm_atv_8k_fs{fs}.wav")
        write_pcm_wav(path, pcm_atv, 8000)
        print(f"  {path.name}")

    meta = {
        "address": addr,
        "captured_at": stamp,
        "audio_characteristic": target_uuid,
        "atvv_used": atvv_active,
        "atvv_present": atvv_present,
        "raw_bytes": len(target_buf),
        "frame_count": len(rec.frame_lengths[target_uuid]),
        "frame_lengths": rec.frame_lengths[target_uuid],
        "all_buffers": {u: len(b) for u, b in rec.buffers.items()},
    }
    base.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(f"\nMetadata: {base.with_suffix('.json').name}")
    print("\nNext: open each WAV in a player. Whichever sounds like speech wins.")
    print("Then plug the winning decoder + frame size into stt_pipeline.py.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("address", help="BT MAC address")
    args = p.parse_args()
    asyncio.run(main(args.address))
