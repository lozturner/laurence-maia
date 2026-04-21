"""
RemoteEvent — the single contract every input source produces and the
bridge daemon consumes. If it fits here, the source can plug into the
bus. If it doesn't, the source is wrong.

Canonical button labels live here too; every source (virtual, BLE, ESP32)
must emit labels from the same set. The config.toml action map keys off
these exact strings.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class EventKind(str, Enum):
    BUTTON_DOWN  = "button_down"
    BUTTON_UP    = "button_up"
    BUTTON_TAP   = "button_tap"     # shortcut: down+up in one event
    VOICE_START  = "voice_start"
    VOICE_FRAME  = "voice_frame"    # raw audio payload in .payload
    VOICE_END    = "voice_end"
    SOURCE_UP    = "source_up"      # a source connected
    SOURCE_DOWN  = "source_down"    # a source disconnected


# Canonical button labels. Every source must emit one of these strings.
# Matches the config.toml keys exactly. Add new buttons here, then update
# config.toml, then update any source that needs to emit them.
BUTTONS: tuple[str, ...] = (
    "POWER", "TV_GUIDE", "HOME", "BACK",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "DPAD_CENTER",
    "VOL_UP", "VOL_DOWN", "MUTE",
    "CH_UP", "CH_DOWN",
    "PLAY_PAUSE", "REWIND", "FAST_FORWARD", "STOP", "RECORD",
    "RED", "GREEN", "YELLOW", "BLUE",
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
    "SEARCH", "OPTIONS", "INFO",
    "VOICE_PRESS",  # mic button down - source may start streaming audio
    "VOICE_RELEASE",  # mic button up
)


@dataclass
class RemoteEvent:
    kind: EventKind
    source: str                 # "virtual", "ble:XX:XX:XX:XX:XX:XX", "esp32:COM3"
    label: str = ""             # button label (for BUTTON_* events)
    payload: bytes = b""        # raw bytes (for VOICE_FRAME)
    ts: float = field(default_factory=time.monotonic)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_line(self) -> str:
        """Serialize as one JSON line for IPC (stdout pipe / serial)."""
        d = {
            "kind": self.kind.value,
            "source": self.source,
            "label": self.label,
            "ts": self.ts,
            "meta": self.meta,
        }
        if self.payload:
            import base64
            d["payload_b64"] = base64.b64encode(self.payload).decode("ascii")
        return json.dumps(d, separators=(",", ":"))

    @classmethod
    def from_line(cls, line: str) -> "RemoteEvent":
        d = json.loads(line)
        payload = b""
        if "payload_b64" in d:
            import base64
            payload = base64.b64decode(d["payload_b64"])
        return cls(
            kind=EventKind(d["kind"]),
            source=d.get("source", "unknown"),
            label=d.get("label", ""),
            payload=payload,
            ts=d.get("ts", time.monotonic()),
            meta=d.get("meta", {}),
        )
