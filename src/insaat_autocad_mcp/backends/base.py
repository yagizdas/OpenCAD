from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ezdxf import DXFError


@dataclass(frozen=True)
class Result:
    backend: str
    path: str | None
    changed: int
    backup: str | None
    checkpoint: str | None
    status: str = "saved"


@contextmanager
def step(number, op):
    """Say which operation of a batch was refused."""
    try:
        yield
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, DXFError) as exc:
        action = op.get("action", "no action") if isinstance(op, dict) else "not an operation"
        raise ValueError(f"Step {number} ({action}): {exc}. Nothing was changed.") from exc


class CADBackend(Protocol):
    """Synchronous adapter contract. The server serializes all jobs on one worker thread."""

    name: str

    def execute(self, path: Path | None, operations: list[dict]) -> Result: ...
