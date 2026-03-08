"""Abstract base for output sinks."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models.process_state import ProcessState
from ..models.wafer import Wafer


class OutputSink(ABC):
    """Abstract base for all output destinations."""

    @abstractmethod
    async def initialize(self) -> None: ...

    @abstractmethod
    async def emit(self, state: ProcessState) -> None: ...

    @abstractmethod
    async def on_wafer_start(self, wafer: Wafer, tool_id: str) -> None: ...

    @abstractmethod
    async def on_wafer_end(self, wafer: Wafer, tool_id: str) -> None: ...

    @abstractmethod
    async def finalize(self) -> None: ...
