"""One index of every drawing in the project folder, built a little at a time and kept on disk."""

import json
import os
import re
import tempfile
import time
import unicodedata
from collections import defaultdict
from contextlib import suppress
from pathlib import Path

from ezdxf import DXFError

from .. import __version__
from ..security import clean_text
from .critique import record
from .rooms import detect_rooms

FOLDER = ".cad_index"
TYPES = (".dxf", ".dwg", ".pdf")
MAX_FILES = 3000
MAX_TEXTS = 400
RETRY = 300  # Seconds. A locked file or a missing converter may be fixed by then.
SHEET = ("SHEET", "SHEET_NO", "PAFTA", "PAFTA_NO", "PAFTANO", "DWG_NO", "CIZIM_NO")
REVISION = ("REV", "REVISION", "REVIZYON", "REV_NO")


def fold(text):
    """Compare Turkish and English text without case or accents, so KAT PLANI finds Kat Planı."""
    text = unicodedata.normalize("NFKD", str(text).replace("ı", "i").replace("İ", "i"))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def _files(ws, folder):
    root = ws.config.root
    start = (root / folder).resolve() if folder else root
    if not start.is_relative_to(root) or not start.is_dir():
        raise ValueError("Choose a folder inside the project")
    found = []
    for base, folders, names in os.walk(start):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        for name in sorted(names):
            if name.lower().endswith(TYPES) and not name.startswith((".", "~")):
                try:
                    found.append(ws.path(Path(base) / name, TYPES))
                except (ValueError, OSError):
                    continue  # A link out of the project, or a name Windows cannot use.
    return found


def _first(attributes, names):
    tags = {fold(k).replace(" ", "_").replace("-", "_"): v for k, v in attributes.items()}
    return next((tags[fold(n)] for n in names if tags.get(fold(n))), None)


def _drawing(doc, lang):
    sheets, texts, blocks = [], {}, set()
    for layout in doc.layouts:
        for e in layout.query("INSERT TEXT MTEXT"):
            if e.dxftype() != "INSERT":
                if len(texts) < MAX_TEXTS:
                    texts[clean_text(e.plain_text())] = None
                continue
            row = record(e)
            if not row["name"].startswith("*"):
                blocks.add(row["name"])
            number = _first(row["attributes"], SHEET)
            if number:
                sheets.append(
                    {
                        "sheet": number,
                        "revision": _first(row["attributes"], REVISION),
                        "layout": clean_text(layout.name),
                    }
                )
            for value in row["attributes"].values():
                if value and len(texts) < MAX_TEXTS:
                    texts[value] = None
    result = {
        "layouts": [clean_text(n) for n in doc.layout_names() if n != "Model"],
        "sheets": sheets,
        "xrefs": sorted(
            {clean_text(b.block.dxf.get("xref_path", "")) for b in doc.blocks if b.block.is_xref}
            - {""}
        ),
        "blocks": sorted(blocks)[:200],
        "texts": [t for t in texts if t],
        "rooms": [],
    }
    try:
        rooms = detect_rooms(doc, lang)["rooms"]
    except ValueError as exc:
        result["rooms_note"] = clean_text(str(exc))
    else:
        result["rooms"] = [
            {"name": r["name"], "area": r["area"], "check": bool(r["checks"])}
            for r in rooms
            if r["named"]
        ][:300]
    return result


def _pdf(file):
    import pymupdf

    with pymupdf.open(file) as pdf:
        texts = {}
        for page in pdf.pages(0, min(len(pdf), 60)):
            for line in page.get_text().splitlines():
                if line.strip() and len(texts) < MAX_TEXTS:
                    texts[clean_text(line)] = None
        return {"pages": len(pdf), "texts": list(texts)}


def _load(path):
    if path.is_symlink() or path.parent.is_symlink():
        raise PermissionError("The project index must not be a link")
    with suppress(OSError, ValueError, KeyError, TypeError):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["version"] == __version__:
            return data["files"]
    return {}


def _store(path, files):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8", suffix=".tmp"
    ) as tmp:
        json.dump({"version": __version__, "files": files}, tmp, ensure_ascii=False)
    os.replace(tmp.name, path)


def update(ws, read, lang="en", folder=None, budget=20.0):
    """Read new and changed files until ``budget`` seconds pass. Unchanged files are not reopened."""
    root = ws.config.root
    present = _files(ws, folder)
    if len(present) > MAX_FILES:
        raise ValueError(f"{len(present)} drawings found. Choose one project folder")
    path = root / FOLDER / f"index-{lang}.json"
    known = _load(path)
    names = {f.relative_to(root).as_posix(): f for f in present}
    prefix = f"{(root / folder).resolve().relative_to(root).as_posix()}/" if folder else ""
    prefix = "" if prefix == "./" else prefix
    gone = [n for n in known if n.startswith(prefix) and n not in names]
    for name in gone:
        del known[name]
    started = time.monotonic()
    changed, pending = bool(gone), 0
    for name, file in names.items():
        try:
            stat = file.stat()
        except OSError:
            continue
        stamp = [stat.st_size, stat.st_mtime_ns]
        old = known.get(name)
        retry = old and "failed" in old and time.time() - old["failed"] >= RETRY
        if old and old["stamp"] == stamp and not retry:
            continue
        if time.monotonic() - started > budget:
            pending += 1
            known.pop(name, None)  # Never answer from an older version of a file.
            continue
        try:
            row = _pdf(file) if file.suffix.lower() == ".pdf" else _drawing(read(file), lang)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, DXFError) as exc:
            row = {"error": clean_text(str(exc))[:300], "failed": time.time()}
        known[name] = {**row, "stamp": stamp}
        changed = True
    if changed:
        _store(path, known)
    return {n: known[n] for n in names if n in known}, pending


def _problems(files, root):
    sheets = defaultdict(list)
    missing = []
    for name, row in files.items():
        for s in {(s["sheet"], s["revision"]) for s in row.get("sheets", ())}:
            sheets[fold(s[0])].append((name, *s))
        for ref in row.get("xrefs", ()):
            plain = ref.replace("\\", "/")
            beside = (root / name).parent
            options = [beside / plain, beside / plain.rsplit("/", 1)[-1]]
            if not any(o.exists() for o in options):
                missing.append({"file": name, "xref": ref})
    repeated = [
        {
            "sheet": rows[0][1],
            "copies": [
                {
                    "file": n,
                    "revision": rev,
                    "modified": time.strftime(
                        "%Y-%m-%d %H:%M", time.localtime(files[n]["stamp"][1] / 1e9)
                    ),
                }
                for n, _, rev in sorted(rows, key=lambda r: -files[r[0]]["stamp"][1])
            ],
        }
        for rows in sheets.values()
        if len({r[0] for r in rows}) > 1
    ]
    return repeated, missing


def _search(files, query):
    words = fold(query).split()
    if not words:
        raise ValueError("Give a word to search for")
    hits = []
    for name, row in files.items():
        places = [("file", name)]
        places += [
            ("sheet", f"{s['sheet']} {s['revision'] or ''} {s['layout']}".strip())
            for s in row.get("sheets", ())
        ]
        places += [("room", f"{r['name']} {r['area']:g} m²") for r in row.get("rooms", ())]
        places += [("layout", v) for v in row.get("layouts", ())]
        places += [("block", v) for v in row.get("blocks", ())]
        places += [("xref", v) for v in row.get("xrefs", ())]
        places += [("text", v) for v in row.get("texts", ())]
        found = [
            {"in": kind, "value": value[:160]}
            for kind, value in places
            if all(re.search(rf"(?<![^\W_]){re.escape(w)}", fold(value)) for w in words)
        ]
        if found:
            hits.append({"file": name, "matches": found[:8], "match_count": len(found)})
    hits.sort(key=lambda h: (h["matches"][0]["in"] == "text", -h["match_count"]))
    return hits


def project(ws, read, lang="en", folder=None, query=None, limit=60, budget=20.0):
    files, pending = update(ws, read, lang, folder, budget)
    repeated, missing = _problems(files, ws.config.root)
    result = {
        "files_read": len(files),
        "pending": pending,
        "unreadable": [{"file": n, "why": r["error"]} for n, r in files.items() if "error" in r][
            :20
        ],
    }
    if pending:
        result["next"] = "Call again with the same arguments to read the remaining files"
    if query is not None:
        hits = _search(files, query)
        return {**result, "query": query, "found": len(hits), "results": hits[:limit]}
    rows = []
    for name, row in list(files.items())[:limit]:
        if "error" in row:
            continue
        item = {"file": name}
        if "pages" in row:
            item["pages"] = row["pages"]
        else:
            item["sheets"] = [f"{s['sheet']} {s['revision'] or ''}".strip() for s in row["sheets"]]
            item["layouts"] = len(row["layouts"])
            item["rooms"] = len(row["rooms"])
            item["room_area_m2"] = round(sum(r["area"] for r in row["rooms"]), 2)
            if row["xrefs"]:
                item["xrefs"] = row["xrefs"][:10]
        rows.append(item)
    return {
        **result,
        "files": rows,
        "files_not_listed": max(0, len(files) - limit),
        "sheets_in_several_files": repeated[:30],
        "missing_xrefs": missing[:30],
        "note": "Newest means last modified on this computer. Confirm which copy is current.",
    }
