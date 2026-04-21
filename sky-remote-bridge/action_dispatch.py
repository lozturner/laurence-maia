"""
Action dispatcher - turns a string action spec from config.toml into
a real Windows operation. Designed so config.toml stays human-readable.

Action spec syntax:
    "key:ctrl+alt+del"           -> SendInput keystroke
    "type:hello world"           -> type literal text
    "shell:notepad.exe"          -> spawn process
    "media:play_pause"           -> media key (uses pynput consumer keys)
    "ahk:scriptname.ahk"         -> launch an AHK v2 script (one-shot)
    "py:module.function"         -> import and call a python function
"""
from __future__ import annotations

import logging
import shlex
import subprocess
from pathlib import Path

import psutil  # for current_app
import win32gui  # type: ignore  # pywin32
import win32process  # type: ignore

from pynput.keyboard import Controller, Key, KeyCode

log = logging.getLogger("dispatch")
kb = Controller()

# Map of friendly names -> pynput Key
SPECIAL_KEYS = {
    "ctrl": Key.ctrl,
    "shift": Key.shift,
    "alt": Key.alt,
    "win": Key.cmd,
    "esc": Key.esc,
    "tab": Key.tab,
    "enter": Key.enter,
    "space": Key.space,
    "backspace": Key.backspace,
    "delete": Key.delete,
    "up": Key.up, "down": Key.down, "left": Key.left, "right": Key.right,
    "home": Key.home, "end": Key.end,
    "pageup": Key.page_up, "pagedown": Key.page_down,
    "f1": Key.f1, "f2": Key.f2, "f3": Key.f3, "f4": Key.f4,
    "f5": Key.f5, "f6": Key.f6, "f7": Key.f7, "f8": Key.f8,
    "f9": Key.f9, "f10": Key.f10, "f11": Key.f11, "f12": Key.f12,
    "media_play_pause": Key.media_play_pause,
    "media_next": Key.media_next,
    "media_previous": Key.media_previous,
    "media_volume_up": Key.media_volume_up,
    "media_volume_down": Key.media_volume_down,
    "media_volume_mute": Key.media_volume_mute,
}


def current_app() -> str:
    """Return the lowercased exe name of the foreground window, e.g. 'spotify'."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc = psutil.Process(pid)
        return proc.name().lower().replace(".exe", "")
    except Exception as e:
        log.debug("current_app failed: %s", e)
        return ""


def _send_chord(spec: str) -> None:
    """e.g. 'ctrl+alt+del' or 'shift+f5' or 'a'."""
    parts = spec.split("+")
    keys = []
    for p in parts:
        p = p.lower().strip()
        if p in SPECIAL_KEYS:
            keys.append(SPECIAL_KEYS[p])
        elif len(p) == 1:
            keys.append(KeyCode.from_char(p))
        else:
            log.warning("unknown key piece: %s", p)
            return
    for k in keys:
        kb.press(k)
    for k in reversed(keys):
        kb.release(k)


def run_action(action: str) -> None:
    if ":" not in action:
        log.warning("malformed action: %s", action)
        return
    kind, _, arg = action.partition(":")
    kind = kind.lower()
    if kind == "key":
        _send_chord(arg)
    elif kind == "type":
        kb.type(arg)
    elif kind == "shell":
        try:
            subprocess.Popen(shlex.split(arg, posix=False), shell=False)
        except Exception as e:
            log.error("shell launch failed: %s", e)
    elif kind == "media":
        key = SPECIAL_KEYS.get(f"media_{arg}")
        if key:
            kb.press(key); kb.release(key)
        else:
            log.warning("unknown media key: %s", arg)
    elif kind == "ahk":
        ahk = Path("C:/Program Files/AutoHotkey/v2/AutoHotkey.exe")
        script = Path(__file__).parent / "ahk_actions" / arg
        if not script.exists():
            log.error("ahk script not found: %s", script)
            return
        subprocess.Popen([str(ahk), str(script)])
    elif kind == "py":
        try:
            mod_name, _, fn_name = arg.rpartition(".")
            import importlib
            mod = importlib.import_module(mod_name)
            getattr(mod, fn_name)()
        except Exception as e:
            log.error("py action failed: %s", e)
    else:
        log.warning("unknown action kind: %s", kind)
