# Sky remote → PC bridge

**One bus, three interchangeable input sources.** The bridge daemon has no idea which source an event came from — it sees only `RemoteEvent` objects on a bus and dispatches to Windows actions. That means the same config.toml and the same action dispatcher work whether the input is:

1. **The real Sky Bluetooth voice remote** (EC201/EC202/Glass/Stream) via BLE
2. **A virtual remote** — a pygame window with clean-room-drawn buttons (no Sky assets), running as a sandboxed subprocess
3. **A DIY ESP32 remote** you build yourself — tactile switches plus optional I2S mic, talking a simple USB-serial line protocol

All three plug into the same `MultiSource` merge and disappear into the same event stream. Run any combination — the daemon doesn't care.

## Quickstart

**Virtual remote only** (works today, no hardware):
```
python bridge_daemon.py
```

**Virtual + ESP32**:
```
python bridge_daemon.py --esp32 auto
```

**Virtual + ESP32 + BLE**:
```
python bridge_daemon.py --esp32 auto --ble XX:XX:XX:XX:XX:XX
```

**Headless (no virtual window)**:
```
python bridge_daemon.py --no-virtual --ble XX:XX:XX:XX:XX:XX
```

**List what's running**:
```
python bridge_daemon.py --list-sources --esp32 auto
```

## Layout

```
sky-remote-bridge/
├── README.md
├── STATUS.md                     # current state + blockers
├── HARDWARE.md                   # BT dongle recommendation (Sky side)
├── esp32/
│   ├── HARDWARE.md               # DIY remote BOM + pin map
│   └── firmware/
│       └── sky_remote_esp32/
│           └── sky_remote_esp32.ino   # Arduino IDE sketch
│
├── architecture.mmd              # three-source bus diagram
├── sky-remote-flow.mmd           # BLE pairing/voice state diagram
│
├── core/
│   ├── events.py                 # RemoteEvent + EventKind + canonical BUTTONS
│   └── source.py                 # Source ABC every input implements
│
├── sources/
│   ├── virtual_source.py         # spawns virtual_remote as subprocess
│   ├── ble_source.py             # wraps bleak BLE client
│   ├── esp32_source.py           # pyserial reader
│   └── multi_source.py           # merges N sources into one stream
│
├── virtual_remote/
│   └── app.py                    # pygame window, clean-room drawn, emits JSON on stdout
│
├── bridge_daemon.py              # the runtime; consumes MultiSource, dispatches actions
├── action_dispatch.py            # key/shell/media/ahk/py action runner
├── config.toml                   # global + per-app keymap
│
├── stt_pipeline.py               # Vosk STT + intent matcher
├── download_model.py             # fetch Vosk small-EN model
│
├── 01_scan.py                    # phase 1: BLE advertisement scanner
├── 02_pair_enumerate.py          # phase 2: GATT service/char dump
├── 03_capture_buttons.py         # phase 3: button → bytes mapper
├── 04_voice_capture.py           # phase 4: voice audio capture + multi-codec decoder
│
├── tests/
│   └── smoke_test.py             # e2e test: virtual subprocess + fake source → bus
│
├── ahk_actions/                  # AutoHotkey v2 scripts
├── captures/                     # JSON + audio from phases 2/3/4
└── vosk_models/                  # offline STT models (gitignored)
```

## Concepts

### One event bus, one contract

`core/events.py` defines `RemoteEvent`:

```python
RemoteEvent(kind, source, label, payload, ts, meta)
```

Every source emits these; the daemon consumes them. The contract is tight enough that new sources (WebSocket from a phone app, IR receiver, Stream Deck, MIDI keyboard, whatever) are ~100 lines each.

### Sources are isolated subprocesses or asyncio tasks

- **VirtualSource** = pygame window in its own process. Crash it and the bridge keeps running — it respawns in 1 second.
- **BleSource** = bleak reconnect loop. BT drops? Scan again. No restart needed.
- **Esp32Source** = pyserial poll. Unplug the ESP32 and it sits quietly waiting for the VID to reappear.
- **MultiSource** wraps them all in an asyncio.Queue so no source can starve another.

### Clean room

The virtual remote is drawn entirely with pygame primitives (rects, circles, text) using our own colour palette. **Zero Sky assets, logos, or derivative art.** The only thing it borrows from Sky is the button *set* (functional spec, not copyrightable).

### Unilateral dispatch

The bridge doesn't branch on source. A `BUTTON_TAP label="VOL_UP"` from any source goes through the exact same path:

```
BUTTON_TAP → current_app() → per_app[app][label] or global[label] → run_action()
```

Edit `config.toml` once, it applies to all three sources.

### Voice

Any source that emits `VOICE_START → VOICE_FRAME* → VOICE_END` gets fed through the Vosk STT pipeline and then the intent matcher. The virtual remote emits silent frames while the mic button is held — enough to exercise the whole pipeline without speaking. The ESP32 with an INMP441 mic emits real 16 kHz PCM. The Sky BLE remote emits whatever codec it uses (phase 4 finds it).

## Tools stack

**Already installed on this machine:**
- Python 3.11 + bleak, pywinusb, hidapi, vosk, pygame, pyserial, pynput, keyboard, psutil, pywin32
- HidHide (Nefarius, signed kernel HID filter)
- ViGEm Bus Driver (virtual gamepad, inherited from earlier project)
- Wireshark (BT dissectors)
- AutoHotkey v1 + v2

**For the BLE path only, still needed:**
- A BT dongle. See `HARDWARE.md`. Recommendation: Nordic nRF52840 USB Dongle.
- The physical Sky remote in BT pairing mode (hold 1+3 until LED flashes).

## What works today

Without any external hardware:
```
python bridge_daemon.py
```
Opens a pygame window, click any button, watch the action fire in whatever app has focus. Works end-to-end. The smoke test in `tests/smoke_test.py` proves the bus integrity — run it with `python tests/smoke_test.py`.
