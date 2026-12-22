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
from ezdxf import recover

from ..security import Workspace
from . import accore_backend
from .base import Result, earlier, step
from .desktop import program_folders, run
from .entities import entity, makes


def oda_executable():
    options = [
        os.getenv("ODA_FILE_CONVERTER"),
        shutil.which("ODAFileConverter"),
        "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
        "/usr/bin/ODAFileConverter",
    ]
    if os.name == "nt":
        for folder in program_folders():
            options.extend(
                sorted(folder.glob("ODA*/ODAFileConverter*/ODAFileConverter.exe"), reverse=True)
            )
            options.append(folder / "ODA/ODAFileConverter/ODAFileConverter.exe")
    return next((str(Path(p).resolve()) for p in options if p and Path(p).is_file()), None)


DWG_HELP = (
    "Ask the user to save the drawing as DXF in AutoCAD (SAVEAS) into the project folder, "
    "or to install ODA File Converter. Do not start AutoCAD or another converter yourself."
)


def read_dxf(file):
    """Repair small structural faults, which are common in exported drawings."""
    try:
        return ezdxf.readfile(file)
    except (ezdxf.DXFStructureError, UnicodeDecodeError):
        doc, _ = recover.readfile(file)
        return doc


def _oda(exe, data, source):
    target = "dwg" if source == "dxf" else "dxf"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        out = root / "result"
        out.mkdir()
        original = root / f"job.{source}"
        original.write_bytes(data)
        run([exe, root, out, "ACAD2018", target.upper(), "0", "1", original.name], root, 180)
        result = next((p for p in out.iterdir() if p.suffix.lower() == "." + target), None)
        if not result or not result.stat().st_size:
            raise RuntimeError("ODA returned no converted drawing")
        if target == "dxf":
            return read_dxf(result)
        content = result.read_bytes()
        if not content.startswith(b"AC10"):
            raise RuntimeError("ODA returned an invalid DWG")
        return content


def convert(data, source):
    """Try each converter this computer has."""
    exe = oda_executable()
    if source == "dxf":
        if not exe:
            raise RuntimeError("Saving DWG needs ODA File Converter. Save a DXF copy instead.")
        return _oda(exe, data, source)
    if not data.startswith(b"AC10"):
        raise ValueError(f"This file is not a readable DWG. {DWG_HELP}")
    console = accore_backend.executable()
    if not exe and not console:
        raise RuntimeError(f"This DWG can't be read here without ODA File Converter. {DWG_HELP}")
    failure = None
    for attempt in (
        exe and (lambda: _oda(exe, data, source)),
        console and (lambda: accore_backend.dwg_to_dxf(data, console)),
    ):
        if attempt:
            try:
                return attempt()
            except (OSError, RuntimeError, ezdxf.DXFError, subprocess.SubprocessError) as exc:
                failure = exc
    raise RuntimeError(f"This DWG could not be converted. {DWG_HELP}") from failure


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
        self.twin = None
        self.converted = None

    def info(self):
        return {
            "path": str(self.path) if self.path else None,
            "active": self.doc is not None,
            "entities": len(self.doc.modelspace()) if self.doc is not None else 0,
            "undo": len(self.undo),
            "redo": len(self.redo),
            "checkpoints": list(self.checkpoints),
            **(
                {
                    "original": str(self.twin[0]),
                    "note": "The DWG is unchanged. Edits go to this DXF copy, because saving DWG "
                    "needs ODA File Converter. Give the user the DXF path.",
                }
                if self.twin and self.twin[2] == self.path
                else {}
            ),
        }

    def _is_twin(self, file):
        """True when ``file`` is the DWG whose DXF working copy is already open."""
        return bool(
            self.twin
            and self.doc is not None
            and self.path == self.twin[2]
            and self.twin[:2] == (file, _stamp(file))
        )

    def load(self, path):
        file = self.ws.path(path)
        try:
            if file.suffix.lower() == ".dwg":
                # Conversion takes seconds. Keep the last one for the inspect, render, measure cycle.
                version = _stamp(file)
                if not self.converted or self.converted[:2] != (file, version):
                    doc = convert(file.read_bytes(), "dwg")
                    self.converted = (file, version, self.pack(doc))
                return self.restore(self.converted[2])
            return read_dxf(file)
        except PermissionError as exc:
            raise RuntimeError(
                f"{file.name} is locked. Ask the user to save and close it in AutoCAD."
            ) from exc

    def read(self, path=None):
        if path and not self._is_twin(self.ws.path(path)):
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
        if target and not new and self._is_twin(target):
            return self.info()
        version = _stamp(target)
        doc = ezdxf.new("R2018", units=units, setup=True) if new else self.load(target)
        if new and target:
            self._write(doc, target)
            version = _stamp(target)
        twin = None
        if target and not new and target.suffix.lower() == ".dwg" and not oda_executable():
            # Without ODA every edit of a DWG would fail. Continue in a DXF beside it.
            copy = next(
                p
                for n in range(1, 1000)
                if not (
                    p := target.with_name(f"{target.stem}-cadaif{'' if n == 1 else f'-{n}'}.dxf")
                ).exists()
            )
            self._write(doc, copy)
            twin = (target, version, copy)
            target, version = copy, _stamp(copy)
        self.twin = twin
        self.path, self.doc, self.stamp = target, doc, version
        self.undo.clear()
        self.redo.clear()
        self.checkpoints.clear()
        return self.info()

    def select(self, path):
        if path and self.path != self.ws.path(path) and not self._is_twin(self.ws.path(path)):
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
        return self.pack(self.read())

    @staticmethod
    def pack(doc):
        stream = io.StringIO()
        doc.write(stream)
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

        created = {}

        def batch(d):
            for number, op in enumerate(operations, 1):
                with step(number, op):
                    refs = {
                        k: created[earlier(op[k], created)]
                        for k in ("handle", "other")
                        if earlier(op.get(k), created)
                    }
                    done = entity(d, op["action"], {**op, **refs})
                    if makes(op["action"]):
                        created[number] = done["handle"]
            return len(operations)

        result = self.change(batch)
        return Result(
            self.name,
            result["path"],
            result["result"],
            result["backup"],
            result["checkpoint"],
            "saved" if self.path else "in memory",
            created,
        )
