import re
from contextlib import contextmanager
from dataclasses import dataclass, field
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
    created: dict[int, str] = field(default_factory=dict)
    new_layers: list[str] = field(default_factory=list)


def earlier(value, created):
    """The step number in ``$3``, which means the object that step 3 of this batch made."""
    match = re.fullmatch(r"\$(\d+)", str(value))
    if not match:
        return None
    if int(match[1]) not in created:
        raise ValueError(f"{value} must name an earlier step that makes an object")
    return int(match[1])


@contextmanager
def step(number, op):
    """Say which operation of a batch was refused."""
    try:
        yield
    except Exception as exc:
        action = op.get("action", "no action") if isinstance(op, dict) else "not an operation"
        raise ValueError(f"Step {number} ({action}): {exc}. Nothing was changed.") from exc


class CADBackend(Protocol):
    """Synchronous adapter contract. The server serializes all jobs on one worker thread."""

    name: str

    def execute(self, path: Path | None, operations: list[dict]) -> Result: ...
