import os
import tempfile
from pathlib import Path

import ezdxf

from .base import Result
from .desktop import program_folders, run


def executable():
    configured = os.getenv("ACCORECONSOLE_PATH")
    if configured and Path(configured).is_file():
        return Path(configured).resolve()
    if os.name == "nt":
        for folder in program_folders():
            candidates = sorted(folder.glob("Autodesk/AutoCAD */accoreconsole.exe"), reverse=True)
            if candidates:
                return candidates[0]
    return None


DXF_SCRIPT = """(command "_.DXFOUT" (strcat (getvar "DWGPREFIX") "converted.dxf") "16")
_.QUIT
_Y
"""


def dwg_to_dxf(data, exe):
    """Convert a private copy with the installed AutoCAD. The original is never opened."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        work, scr, out = root / "job.dwg", root / "job.scr", root / "converted.dxf"
        work.write_bytes(data)
        scr.write_text(DXF_SCRIPT, encoding="ascii")
        run([exe, "/i", work, "/s", scr], root, 180)
        # The exit code varies between releases. A complete, readable DXF is the evidence.
        if not out.is_file() or not out.read_bytes()[-64:].strip().endswith(b"EOF"):
            raise RuntimeError("AutoCAD returned no converted drawing")
        return ezdxf.readfile(out)


def script(operations):
    """Emit only generated numeric expressions into the private staging directory."""

    def point(pair):
        return f"(list {float(pair[0])} {float(pair[1])} 0.0)"

    lines = ['(setq ins-layout (getvar "CTAB"))', '(setvar "TILEMODE" 1)', "(setq ins-count 0)"]
    for op in operations:
        if op["action"] == "create_line":
            form = f"""(list '(0 . "LINE") (cons 10 {point(op["start"])}) (cons 11 {point(op["end"])}))"""
        else:
            form = f"""(list '(0 . "CIRCLE") (cons 10 {point(op["center"])}) (cons 40 {float(op["radius"])}))"""
        lines.append(f"(if (entmake {form}) (setq ins-count (1+ ins-count)))")
    lines.extend(
        [
            '(setvar "CTAB" ins-layout)',
            "_.QSAVE",
            f'(if (and (= ins-count {len(operations)}) (= (getvar "DBMOD") 0)) (close (open (strcat (getvar "DWGPREFIX") "complete.ok") "w")))',
            "_.QUIT",
            "",
        ]
    )
    return "\n".join(lines)


class AccoreBackend:
    name = "accore"

    def __init__(self, ws, exe):
        self.ws = ws
        self.exe = exe

    def execute(self, path, operations):
        if not path or path.suffix.lower() != ".dwg":
            raise ValueError("Core Console requires a DWG")
        if any(path.with_suffix(s).exists() for s in (".dwl", ".dwl2")):
            raise ValueError("Close the live drawing before using Core Console")
        original = path.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            work = root / "job.dwg"
            scr = root / "job.scr"
            work.write_bytes(original)
            scr.write_text(script(operations), encoding="ascii")
            done = run([self.exe, "/i", work, "/s", scr], root, 120)
            if done.returncode:
                raise RuntimeError("Core Console reported an error. The original is unchanged.")
            data = work.read_bytes()
            if (
                not (root / "complete.ok").exists()
                or data == original
                or not data.startswith(b"AC10")
            ):
                raise RuntimeError("Core Console did not confirm a saved result")
            if path.read_bytes() != original:
                raise RuntimeError("Original changed during batch. Reopen.")
            backup = self.ws.publish(path, data, drawing=True)
        return Result(self.name, str(path), len(operations), backup, backup)
