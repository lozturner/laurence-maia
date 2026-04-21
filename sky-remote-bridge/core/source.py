"""
Source ABC — one interface every input source implements.

A Source is an async iterator of RemoteEvent objects. The bridge daemon
reads from it and dispatches. Sources can come and go; the daemon must
survive disconnections and restarts.

A source MUST:
  - Emit SOURCE_UP when it first produces events
  - Emit SOURCE_DOWN when it disappears (or raise StopAsyncIteration)
  - Use canonical labels from core.events.BUTTONS for BUTTON_* events
  - Use monotonic timestamps (time.monotonic())
  - Be cancellable (respond to asyncio.CancelledError cleanly)

A source SHOULD:
  - Self-reconnect if the underlying transport dies
  - Buffer no more than a handful of events (backpressure is OK)
  - Log its state via the 'source.<name>' logger

A source MUST NOT:
  - Dispatch actions itself (that's the bridge's job)
  - Touch the Windows keyboard/mouse (that's the dispatcher's job)
  - Assume other sources exist or don't exist
"""
from __future__ import annotations

import abc
import asyncio
import logging
from typing import AsyncIterator

from .events import RemoteEvent


class Source(abc.ABC):
    """Base class for an input source."""

    name: str = "abstract"

    def __init__(self) -> None:
        self.log = logging.getLogger(f"source.{self.name}")
        self._stopped = asyncio.Event()

    @abc.abstractmethod
    async def events(self) -> AsyncIterator[RemoteEvent]:
        """Yield RemoteEvent objects forever (or until cancelled)."""
        # The `yield` is here to make the linter understand this is a generator
        if False:  # pragma: no cover
            yield  # type: ignore

    async def stop(self) -> None:
        self._stopped.set()

    @property
    def is_stopped(self) -> bool:
        return self._stopped.is_set()
