"""Unique claim/result files. A timed-out job may have run and is never replayed."""

import os
import re
import time
from pathlib import Path
from uuid import uuid4

from .base import Result


def session(queue):
    heartbeat = queue / "active.txt"
    try:
        if time.time() - heartbeat.stat().st_mtime < 3:
            fields = heartbeat.read_text(encoding="utf-8-sig").splitlines()
            if len(fields) == 2 and re.fullmatch(r"s-?\d+", fields[1]):
                return Path(fields[0]), fields[1]
    except (OSError, UnicodeError):
        pass
    return None


def active(queue):
    worker = session(queue)
    return worker[0] if worker else None


def encode(path, operations):
    lines = [str(path), str(len(operations))]
    for op in operations:
        if op["action"] == "create_line":
            values = ["L", *op["start"], *op["end"]]
        else:
            values = ["C", *op["center"], op["radius"]]
        lines.extend(str(v) for v in values)
    return "\n".join(lines) + "\n"


class LispIPCBackend:
    name = "lisp_ipc"

    def __init__(self, ws, timeout=25):
        self.ws = ws
        self.queue = ws.config.queue
        self.timeout = timeout

    def execute(self, path, operations):
        worker = session(self.queue)
        if not worker or self.ws.path(worker[0]) != path:
            raise ValueError("Save the target drawing and run INSAAT in that document")
        backup = self.ws.backup(path)
        if not backup:
            raise ValueError("Missing saved DWG")
        job = self.queue / (worker[1] + "-" + uuid4().hex)
        temp = job.with_suffix(".tmp")
        ready = job.with_suffix(".ready")
        answer = job.with_suffix(".done")
        temp.write_text(encode(path, operations), encoding="utf-8")
        os.replace(temp, ready)
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if answer.exists():
                status = answer.read_text(encoding="utf-8-sig").strip()
                if status != "OK":
                    raise RuntimeError(f"Check AutoCAD LT before retry. {status}. Backup {backup}")
                return Result(
                    self.name,
                    str(path),
                    len(operations),
                    backup,
                    "CAD Undo",
                    "live, inspect before saving",
                )
            time.sleep(0.1)
        try:
            ready.rename(job.with_suffix(".cancelled"))
        except FileNotFoundError:
            raise RuntimeError(
                f"Job {job.name} may have run. Inspect CAD before retrying."
            ) from None
        raise TimeoutError("Worker did not claim job. Cancelled.")
