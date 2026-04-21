"""
MultiSource — merges N sources into one RemoteEvent stream.

Uses an internal asyncio.Queue fed by one task per source. No source can
starve another; each is drained independently.
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

from core.events import RemoteEvent
from core.source import Source

log = logging.getLogger("source.multi")


class MultiSource(Source):
    name = "multi"

    def __init__(self, sources: list[Source]) -> None:
        super().__init__()
        self.sources = sources
        self._queue: asyncio.Queue[RemoteEvent] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []

    async def _pump(self, src: Source) -> None:
        try:
            async for ev in src.events():
                await self._queue.put(ev)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("source %s crashed", src.name)

    async def events(self) -> AsyncIterator[RemoteEvent]:
        for src in self.sources:
            self._tasks.append(asyncio.create_task(self._pump(src)))
        log.info("started %d sources: %s", len(self.sources),
                 ", ".join(s.name for s in self.sources))
        try:
            while not self.is_stopped:
                ev = await self._queue.get()
                yield ev
        finally:
            for t in self._tasks:
                t.cancel()
            for s in self.sources:
                await s.stop()

    async def stop(self) -> None:
        await super().stop()
        for s in self.sources:
            await s.stop()
