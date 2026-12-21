"""Bring a file the user mentioned or attached in chat into the project folder."""

import hashlib
import os
import re
from contextlib import suppress
from pathlib import Path, PureWindowsPath

SUFFIXES = (".dxf", ".dwg", ".pdf")
MAX_BYTES = 200 * 1024 * 1024
MAX_ENTRIES = 40000


def _shell_folders():
    if os.name != "nt":
        return []
    import winreg

    found = []
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as folder:
        for name in ("{374DE290-123F-4565-9164-39C4925E467B}", "Desktop", "Personal"):
            with suppress(OSError):
                found.append(os.path.expandvars(winreg.QueryValueEx(folder, name)[0]))
    return found


def folders():
    """Places people save drawings, and where ChatGPT and Codex keep chat attachments."""
    home = Path.home()
    codex = Path(os.getenv("CODEX_HOME") or home / ".codex")
    options = [
        codex / "attachments",
        *map(Path, _shell_folders()),
        *(home / n for n in ("Downloads", "Desktop", "Documents")),
    ]
    result = []
    for option in options:
        with suppress(OSError):
            real = option.resolve()
            # A network folder can stall the whole session.
            if real.is_dir() and not str(real).startswith("\\\\") and real not in result:
                result.append(real)
    return result


def _find(name, roots):
    wanted = name.casefold()
    matches = {}
    for root in roots:
        seen = 0
        for folder, subfolders, files in os.walk(root, followlinks=False):
            depth = len(Path(folder).relative_to(root).parts)
            subfolders[:] = [] if depth >= 3 else [d for d in subfolders if not d.startswith(".")]
            seen += len(files) + len(subfolders)
            for file in files:
                if file.casefold() == wanted:
                    path = Path(folder, file)
                    with suppress(OSError):
                        if path.is_file() and not path.is_symlink():
                            matches[path.resolve()] = path.stat().st_mtime
            if seen > MAX_ENTRIES:
                break
    return sorted(matches, key=matches.get, reverse=True)


def bring(ws, raw, roots=None):
    """Copy, never move. The original stays where the user saved it."""
    roots = folders() if roots is None else roots
    text = str(raw).strip().strip('"')
    name = PureWindowsPath(text).name if os.name == "nt" or "\\" in text else Path(text).name
    if Path(name).suffix.lower() not in SUFFIXES or any(ord(c) < 32 for c in name):
        raise ValueError("Give the name of a DXF, DWG or PDF file")
    with suppress(ValueError, PermissionError):
        inside = ws.path(text, SUFFIXES)
        if inside.is_file():
            return {"path": str(inside), "copied": False}
    exact = Path(text)
    matches = []
    if exact.is_absolute() and not exact.is_symlink() and exact.is_file():
        real = exact.resolve()
        if any(real.is_relative_to(r) for r in roots):
            matches = [real]
    matches = matches or _find(name, roots)
    matches = [
        m for m in matches if not any(m.is_relative_to(r) for r in ws.config.roots)
    ] or matches
    if not matches:
        raise ValueError(
            f"{name} was not found in Downloads, Desktop, Documents or ChatGPT attachments. "
            f"Ask the user to save it in the project folder {ws.config.root}"
        )
    source = matches[0]
    if source.stat().st_size > MAX_BYTES:
        raise ValueError("The file is larger than 200 MB. Copy it to the project folder by hand.")
    data = source.read_bytes()
    digest = hashlib.sha256(data).digest()
    stem = re.sub(r'[<>:"/\\|?*]', "_", Path(name).stem).strip(" .")[:100] or "drawing"
    suffix = Path(name).suffix.lower()
    for number in range(1, 200):
        label = stem if number == 1 else f"{stem}-{number}"
        target = ws.path(f"Drawings/{label}{suffix}", SUFFIXES, write=True)
        if target.exists():
            if hashlib.sha256(target.read_bytes()).digest() == digest:
                break
            continue
        ws.publish(target, data, drawing=suffix != ".pdf")
        break
    else:
        raise ValueError("Too many copies of this file. Tidy the Drawings folder.")
    result = {"path": str(target), "copied": True, "source": str(source)}
    if len(matches) > 1:
        result["note"] = (
            f"{len(matches)} files have this name. Used the newest one. Confirm it is the right file."
        )
    return result
