"""
VirtualSource — spawns virtual_remote.app as a child process and streams
its stdout as RemoteEvent objects into the bus.

Isolation: the UI lives in a separate process so a pygame crash, an SDL
init failure, or an assertion never takes down the bridge daemon.

Reconnect: if the subprocess dies we wait 1s and respawn.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import AsyncIterator

from core.events import RemoteEvent, EventKind
from core.source import Source

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class VirtualSource(Source):
    name = "virtual"

    def __init__(self, auto_restart: bool = True) -> None:
        super().__init__()
        self.auto_restart = auto_restart
        self._proc: asyncio.subprocess.Process | None = None

    async def _spawn(self) -> asyncio.subprocess.Process:
        env = os.environ.copy()
        # Keep pygame's banner off stdout (would corrupt the JSON stream)
        env["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
        # Force unbuffered so we see events immediately
        env["PYTHONUNBUFFERED"] = "1"
        self.log.info("spawning virtual_remote.app subprocess")
        return await asyncio.create_subprocess_exec(
            sys.executable, "-u", "-m", "virtual_remote.app",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(PROJECT_ROOT),
            env=env,
        )

    async def events(self) -> AsyncIterator[RemoteEvent]:
        while not self.is_stopped:
            try:
                self._proc = await self._spawn()
                assert self._proc.stdout is not None
                while not self.is_stopped:
                    raw = await self._proc.stdout.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        yield RemoteEvent.from_line(line)
                    except Exception as e:
                        self.log.warning("bad event line: %r  (%s)", line[:120], e)
                await self._cleanup_proc()
            except asyncio.CancelledError:
                await self._cleanup_proc()
                raise
            except Exception:
                self.log.exception("virtual_remote source errored")
                await self._cleanup_proc()
            if not self.auto_restart or self.is_stopped:
                break
            self.log.info("restarting virtual_remote in 1s...")
            yield RemoteEvent(kind=EventKind.SOURCE_DOWN, source="virtual")
            await asyncio.sleep(1.0)

    async def _cleanup_proc(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._proc = None  # claim ownership so a concurrent caller no-ops
        if proc.returncode is None:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                try:
                    await proc.wait()
                except Exception:
                    pass
        if proc.stderr:
            try:
                err = (await proc.stderr.read()).decode("utf-8", errors="replace")
                if err.strip():
                    self.log.warning("virtual_remote stderr:\n%s", err)
            except Exception:
                pass

    async def stop(self) -> None:
        await super().stop()
        await self._cleanup_proc()
