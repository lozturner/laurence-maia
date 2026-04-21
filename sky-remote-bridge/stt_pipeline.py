"""
STT pipeline for the voice button.

Plug this into bridge_daemon.py once we know:
  (a) which characteristic carries audio,
  (b) which codec it uses (after 04_voice_capture.py reveals it).

This module exposes:
    VoiceSession - context manager that buffers audio frames between
                   VOICE_PRESS and VOICE_RELEASE button events, then
                   feeds them to Vosk for offline transcription.

Default model: vosk-model-small-en-us (~50 MB). Download it once with:
    python -m sky_remote_bridge.download_model
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Iterable

log = logging.getLogger("stt")

MODEL_DIR = Path(__file__).parent / "vosk_models" / "en-us-small"

try:
    import vosk
    vosk.SetLogLevel(-1)
except ImportError:
    vosk = None
    log.warning("vosk not installed")


class VoiceSession:
    def __init__(self, sample_rate: int = 16000, decoder=None) -> None:
        if vosk is None:
            raise RuntimeError("vosk not installed - pip install vosk")
        if not MODEL_DIR.exists():
            raise FileNotFoundError(
                f"Vosk model not found at {MODEL_DIR}. Run download_model.py."
            )
        self.sample_rate = sample_rate
        self.model = vosk.Model(str(MODEL_DIR))
        self.recognizer = vosk.KaldiRecognizer(self.model, sample_rate)
        self.decoder = decoder  # optional codec decoder, e.g. ima_adpcm_decode

    def feed(self, raw_bytes: bytes) -> None:
        if self.decoder:
            raw_bytes = self.decoder(raw_bytes)
        self.recognizer.AcceptWaveform(raw_bytes)

    def feed_frames(self, frames: Iterable[bytes]) -> None:
        for f in frames:
            self.feed(f)

    def finalize(self) -> str:
        result = json.loads(self.recognizer.FinalResult())
        text = (result.get("text") or "").strip()
        log.info("STT result: %r", text)
        return text


# --- intent matcher -----------------------------------------------------

INTENTS = [
    # (regex-ish keyword set, action)
    ({"play"}, "media:play_pause"),
    ({"pause"}, "media:play_pause"),
    ({"stop"}, "media:play_pause"),
    ({"next"}, "media:next"),
    ({"previous", "back"}, "media:previous"),
    ({"volume", "up"}, "media:volume_up"),
    ({"volume", "down"}, "media:volume_down"),
    ({"mute"}, "media:volume_mute"),
    ({"lock"}, "key:win+l"),
    ({"desktop"}, "key:win+d"),
    ({"screenshot"}, "key:win+shift+s"),
]


def text_to_action(text: str) -> str | None:
    words = set(text.lower().split())
    for required, action in INTENTS:
        if required.issubset(words):
            return action
    return None
