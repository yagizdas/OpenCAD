import io
import os
import shutil
import subprocess
import tempfile
import zlib
from collections import OrderedDict, deque
from pathlib import Path
from uuid import uuid4

import ezdxf

from ..security import Workspace
from .base import Result
from .entities import entity


def oda_executable():
    options = [
        os.getenv("ODA_FILE_CONVERTER"),
        shutil.which("ODAFileConverter"),
        "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
        "/usr/bin/ODAFileConverter",
    ]
    if os.name == "nt":
        options.extend(
            sorted(
                Path(os.environ["ProgramFiles"]).glob(
                    "ODA*/ODAFileConverter*/ODAFileConverter.exe"
                ),
                reverse=True,
            )
        )
    return next((str(Path(p).resolve()) for p in options if p and Path(p).is_file()), None)


def convert(data, source):
    exe = oda_executable()
    if not exe:
        raise RuntimeError("Install ODA File Converter for DWG exchange or use a DXF copy")
    target = "dwg" if source == "dxf" else "dxf"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        out = root / "result"
        out.mkdir()
        original = root / f"job.{source}"
        original.write_bytes(data)
        subprocess.run(
            [exe, str(root), str(out), "ACAD2018", target.upper(), "0", "1", original.name],
            check=True,
            timeout=90,
            cwd=root,
            capture_output=True,
        )
        result = next((p for p in out.iterdir() if p.suffix.lower() == "." + target), None)
        if not result or not result.stat().st_size:
            raise RuntimeError("ODA returned no converted drawing")
        if target == "dxf":
            return ezdxf.readfile(result)
        content = result.read_bytes()
        if not content.startswith(b"AC10"):
            raise RuntimeError("ODA returned an invalid DWG")
        return content


def dxf_bytes(doc):
    text = io.StringIO()
    doc.write(text)
    return text.getvalue().encode(doc.output_encoding, errors="dxfreplace")


def _stamp(path):
    if path and path.exists():
        s = path.stat()
        return s.st_ino, s.st_size, s.st_mtime_ns
    return None


class EzdxfBackend:
    name = "ezdxf"

    def __init__(self, workspace: Workspace):
        self.ws = workspace
        self.doc = None
        self.path = None
        self.stamp = None
        self.checkpoints = OrderedDict()
        self.undo = deque(maxlen=20)
        self.redo = deque(maxlen=20)

    def info(self):
        return {
            "path": str(self.path) if self.path else None,
            "active": self.doc is not None,
            "entities": len(self.doc.modelspace()) if self.doc is not None else 0,
            "undo": len(self.undo),
            "redo": len(self.redo),
            "checkpoints": list(self.checkpoints),
        }

    def load(self, path):
        file = self.ws.path(path)
        if file.suffix.lower() == ".dwg":
            return convert(file.read_bytes(), "dwg")
        return ezdxf.readfile(file)

    def read(self, path=None):
        if path:
            return self.load(path)
        if self.doc is None:
            raise ValueError("Open or create a drawing first")
        return self.doc

    def activate(self, path=None, *, new=False, units=4):
        if self.doc is not None and self.path is None and (self.undo or self.redo):
            raise ValueError("Save the current in-memory drawing before switching files")
        target = self.ws.path(path, write=new) if path else None
        if new and target and target.exists():
            raise FileExistsError("Use open for an existing drawing")
        version = _stamp(target)
        doc = ezdxf.new("R2018", units=units, setup=True) if new else self.load(target)
        if new and target:
            self._write(doc, target)
            version = _stamp(target)
        self.path, self.doc, self.stamp = target, doc, version
        self.undo.clear()
        self.redo.clear()
        self.checkpoints.clear()
        return self.info()

    def select(self, path):
        if path and self.path != self.ws.path(path):
            self.activate(path)
        return self.read()

    def _write(self, doc, target):
        version = _stamp(target)
        if self.path == target and version != self.stamp:
            raise ValueError("File changed on disk. Reopen before editing.")
        if self.path != target and version is not None:
            raise FileExistsError("Output already exists. Reopen before editing.")
        if any(target.with_suffix(s).exists() for s in (".dwl", ".dwl2")):
            raise ValueError("Close the live drawing before editing its file")
        data = dxf_bytes(doc)
        if target.suffix.lower() == ".dwg":
            data = convert(data, "dxf")
        if _stamp(target) != version:
            raise ValueError("File changed while preparing this save. Reopen before editing.")
        backup = self.ws.publish(target, data, drawing=True)
        if target == self.path:
            self.stamp = _stamp(target)
        return backup

    def snapshot(self):
        stream = io.StringIO()
        self.read().write(stream)
        return zlib.compress(stream.getvalue().encode("utf-8", "surrogatepass"), 1)

    @staticmethod
    def restore(data):
        return ezdxf.read(io.StringIO(zlib.decompress(data).decode("utf-8", "surrogatepass")))

    def remember(self, data):
        key = uuid4().hex[:12]
        self.checkpoints[key] = data
        if len(self.checkpoints) > 32:
            self.checkpoints.popitem(last=False)
        return key

    def change(self, fn, *, dry_run=False):
        before = self.snapshot()
        # Edit a private working copy. A failed operation never becomes the active drawing.
        working = self.restore(before)
        result = fn(working)
        if dry_run:
            return {"result": result, "dry_run": True}
        backup = self._write(working, self.path) if self.path else None
        self.doc = working
        self.undo.append(before)
        self.redo.clear()
        return {
            "result": result,
            "path": str(self.path) if self.path else None,
            "backup": backup,
            "checkpoint": self.remember(before),
        }

    def plan(self, doc, path=None):
        target = self.ws.path(path, write=True) if path else None
        if target and target.exists():
            self.select(target)
        elif target or self.doc is None or self.path is not None:
            self.activate(new=True)
        before = self.snapshot()
        backup = self._write(doc, target) if target else None
        self.path, self.stamp, self.doc = target, _stamp(target), doc
        self.undo.append(before)
        self.redo.clear()
        return {
            "path": str(target) if target else None,
            "backup": backup,
            "checkpoint": self.remember(before),
            "entities": len(doc.modelspace()),
        }

    def save(self, output=None, copy=False):
        doc = self.read()
        target = self.ws.path(output, write=True) if output else self.path
        if not target or (copy and target == self.path):
            raise ValueError("Give a new output file")
        if target != self.path and target.exists():
            raise FileExistsError("Choose a new output filename")
        before = self.snapshot()
        backup = self._write(doc, target)
        if not copy:
            self.path, self.stamp = target, _stamp(target)
        return {"path": str(target), "backup": backup, "checkpoint": self.remember(before)}

    def history(self, action, key=None):
        before = self.snapshot()
        if action == "checkpoint_create":
            return {"checkpoint": self.remember(before)}
        src, dest = (self.redo, self.undo) if action == "redo" else (self.undo, self.redo)
        if action == "checkpoint_restore":
            if key not in self.checkpoints:
                raise ValueError("Unknown checkpoint for this drawing")
            data = self.checkpoints[key]
        elif not src:
            raise ValueError(f"Nothing to {action}")
        else:
            data = src[-1]
        working = self.restore(data)
        backup = self._write(working, self.path) if self.path else None
        self.doc = working
        if action == "checkpoint_restore":
            self.undo.append(before)
            self.redo.clear()
        else:
            src.pop()
            dest.append(before)
        return dict(backup=backup, checkpoint=self.remember(before), **self.info())

    def execute(self, path, operations):
        self.select(path)
        if not 1 <= len(operations) <= 500:
            raise ValueError("Supply 1 to 500 operations")

        def batch(d):
            for op in operations:
                entity(d, op["action"], op)
            return len(operations)

        result = self.change(batch)
        return Result(
            self.name,
            result["path"],
            result["result"],
            result["backup"],
            result["checkpoint"],
            "saved" if self.path else "in memory",
        )
