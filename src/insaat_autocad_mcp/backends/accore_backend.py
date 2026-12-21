import os
import subprocess
import tempfile
from pathlib import Path

from .base import Result


def executable():
    configured = os.getenv("ACCORECONSOLE_PATH")
    if configured and Path(configured).is_file():
        return Path(configured).resolve()
    if os.name == "nt":
        candidates = Path(os.environ["ProgramFiles"]).glob("Autodesk/AutoCAD */accoreconsole.exe")
        return next(iter(sorted(candidates, reverse=True)), None)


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
            subprocess.run(
                [str(self.exe), "/i", str(work), "/s", str(scr)],
                cwd=root,
                capture_output=True,
                timeout=120,
                check=True,
            )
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
