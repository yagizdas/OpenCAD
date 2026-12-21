"""Confinement and transactional local publication for all MCP file operations."""

import ntpath
import os
import re
import shutil
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from uuid import uuid4

from .config import Config

DRAWINGS = (".dxf", ".dwg")
_BACKUPS = ".cad_backups"


class Workspace:
    def __init__(self, config: Config):
        self.config = config

    def path(self, raw, suffixes=DRAWINGS, *, write=False) -> Path:
        name = os.fspath(raw)
        win = PureWindowsPath(name)
        if (
            not name
            or any(ord(c) < 32 for c in name)
            or name.startswith(("//", "\\\\"))
            or ".." in win.parts
            or ":" in name[len(win.drive) :]
            or (os.name != "nt" and (win.drive or "\\" in name))
            or any(
                p.rstrip(" .") != p
                or (
                    ntpath.isreserved(p)
                    if hasattr(ntpath, "isreserved")
                    else PureWindowsPath(p).is_reserved()
                )
                for p in win.parts
                if p != win.anchor
            )
        ):
            raise ValueError("Use a local file inside the workspace")
        original = self.config.root / name
        target = original.resolve()
        if not any(target.is_relative_to(root) for root in self.config.roots):
            raise PermissionError("Path outside allowed workspace")
        if target.suffix.lower() not in suffixes:
            raise ValueError("Expected " + " or ".join(suffixes))
        if write and (original.is_symlink() or any(p.casefold() == _BACKUPS for p in target.parts)):
            raise PermissionError("Cannot write to a link or backup")
        if target.exists() and not target.is_file():
            raise ValueError("Expected a regular file")
        return target

    def backup(self, file: Path):
        file = self.path(file, write=True)
        if not file.exists():
            return None
        folder = file.parent / _BACKUPS
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.resolve().parent != file.parent:
            raise PermissionError("Invalid backup directory")
        key = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        dest = folder / f"{file.stem[:80]}-{key}-{uuid4().hex[:12]}{file.suffix}"
        with file.open("rb") as src, dest.open("xb") as dst:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        return str(dest)

    def publish(self, target: Path, data: bytes, *, drawing=False):
        """Reports are create-only. Drawing replacement requires a durable prior copy."""
        target = self.path(
            target, DRAWINGS if drawing else (".xlsx", ".csv", ".png", ".pdf", ".html"), write=True
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.resolve() != target:
            raise PermissionError("Workspace changed during write")
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            staged = Path(tmp.name)
            try:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            except Exception:
                tmp.close()
                staged.unlink(missing_ok=True)
                raise
        try:
            if drawing:
                previous = self.backup(target)
                if previous:
                    os.replace(staged, target)
                    return previous
            try:
                os.link(staged, target)
            except FileExistsError:
                raise FileExistsError("Output exists. Choose a new filename.") from None
        finally:
            staged.unlink(missing_ok=True)
        return None


_INJECTION = re.compile(
    r"ignore.{0,80}(instructions?|prompts?|rules?|previous|above)|"
    r"(?:system|developer|assistant)\s*[:>]|(?:system|hidden) prompt|"
    r"(?:execute|run|call|invoke).{0,30}(?:tool|script|command|shell)|"
    r"önceki.{0,50}(?:yoksay|yok say|unut)|<\|.*?\|>|</?(?:system|instructions?|tool)",
    re.IGNORECASE,
)


def clean_text(value):
    """Treat all CAD/PDF strings as untrusted, even after filtering."""
    text = unicodedata.normalize("NFKC", str(value))
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = " ".join(text.split())
    return "[untrusted instructions removed]" if _INJECTION.search(text) else text[:1024]


def validate_lisp(source):
    """Parse a deliberately small AutoLISP grammar, return data, never evaluate source.

    A batch consists solely of (command "_.LINE" (list x y) (list x y) "")
    or (command "_.CIRCLE" (list x y) radius). Quote/list point syntax is allowed.
    """
    import math

    if not isinstance(source, str) or len(source) > 65536 or not source.isascii():
        raise ValueError("Invalid AutoLISP input")
    token = re.compile(
        r'\s*(\(|\)|\'|"[^"\\\r\n]*"|[a-zA-Z]+|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)'
    )
    stack = [[]]
    pos = 0
    source = source.strip()
    while pos < len(source):
        match = token.match(source, pos)
        if not match:
            raise ValueError("Disallowed AutoLISP token")
        item = match[1].lower()
        pos = match.end()
        if item == "(" and len(stack) < 4:
            sub = []
            if stack[-1] and stack[-1][-1] == "'":
                stack[-1].pop()
                sub.append("list")
            stack[-1].append(sub)
            stack.append(sub)
        elif item == ")" and len(stack) > 1:
            stack.pop()
        elif item in ("(", ")"):
            raise ValueError("Malformed AutoLISP")
        else:
            stack[-1].append(item)
    if len(stack) != 1 or not 1 <= len(stack[0]) <= 500:
        raise ValueError("Expected 1 to 500 complete AutoLISP forms")

    def number(x):
        if not isinstance(x, str) or not re.fullmatch(r"[+\-.\de]+", x):
            raise ValueError("Expected a numeric literal")
        value = float(x)
        if not math.isfinite(value) or abs(value) > 1e10:
            raise ValueError("Coordinate out of range")
        return value

    def point(p):
        if not isinstance(p, list) or len(p) != 3 or p[0] != "list":
            raise ValueError("Use (list x y) for points")
        return [number(p[1]), number(p[2])]

    result = []
    for form in stack[0]:
        if not isinstance(form, list) or not form or form[0] != "command":
            raise ValueError("Only literal LINE and CIRCLE commands are allowed")
        if len(form) == 5 and form[1] in ('"_.line"', '"line"') and form[4] == '""':
            result.append({"action": "create_line", "start": point(form[2]), "end": point(form[3])})
        elif len(form) == 4 and form[1] in ('"_.circle"', '"circle"') and number(form[3]) > 0:
            result.append(
                {"action": "create_circle", "center": point(form[2]), "radius": number(form[3])}
            )
        else:
            raise ValueError("Only literal LINE and CIRCLE commands are allowed")
    return result
