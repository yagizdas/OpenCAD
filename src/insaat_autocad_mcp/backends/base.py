from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Result:
    backend: str
    path: str | None
    changed: int
    backup: str | None
    checkpoint: str | None
    status: str = "saved"


class CADBackend(Protocol):
    """Synchronous adapter contract. The server serializes all jobs on one worker thread."""

    name: str

    def execute(self, path: Path | None, operations: list[dict]) -> Result: ...
