import json
import re
from collections import Counter

import pymupdf

from ..security import clean_text
from .critique import record
from .renderer import extents


def _plain(obj):
    if isinstance(obj, (str, float, int)) or obj is None:
        return obj
    return [_plain(item) for item in obj]


def extract_pdf(file, page=1, include_render=True):
    with pymupdf.open(file) as pdf:
        if not 1 <= page <= len(pdf):
            raise ValueError(f"Choose a page from 1 to {len(pdf)}")
        p = pdf[page - 1]
        paths = []
        lines = []
        # Annotation appearance streams include vector icons. Keep them out of drawing geometry.
        with pymupdf.open() as base:
            base.insert_pdf(
                pdf, from_page=page - 1, to_page=page - 1, links=False, annots=False, widgets=False
            )
            drawings = base[0].get_drawings()
            blocks = base[0].get_text("blocks")
        for drawing in drawings:
            items = _plain(drawing["items"])
            paths.append(
                {
                    "type": drawing["type"],
                    "items": items,
                    "color": drawing.get("color"),
                    "fill": drawing.get("fill"),
                    "width": drawing.get("width"),
                }
            )
            for item in items:
                if item[0] == "l":
                    lines.append(item[1:3])
                elif item[0] == "re":
                    x, y, X, Y = item[1]
                    corners = [[x, y], [X, y], [X, Y], [x, Y]]
                    lines.extend([[a, b] for a, b in zip(corners, corners[1:] + corners[:1])])
        texts = [{"bbox": list(b[:4]), "text": clean_text(b[4])} for b in blocks if b[6] == 0]
        annotations = [
            {"bbox": list(a.rect), "type": a.type[1], "text": clean_text(a.info.get("content", ""))}
            for a in p.annots()
        ]
        revisions = [
            r
            for r in texts
            if re.search(r"\brev(?:ision|izyon)?\b|\bR\d+\b", r["text"], re.IGNORECASE)
        ]
        png = None
        if include_render:
            scale = min(2.0, 2000 / max(p.rect.width, p.rect.height))
            png = p.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
        return {
            "page": page,
            "pages": len(pdf),
            "units": "PDF points",
            "paths": paths,
            "lines": lines,
            "texts": texts,
            "annotations": annotations,
            "revisions": revisions,
        }, png


def drawing_diff(before, after):
    """Match complete, normalized records with multiplicity, independent of handle numbering."""

    def signature(value):
        if isinstance(value, dict):
            return {k: signature(v) for k, v in value.items() if k != "handle"}
        if isinstance(value, (list, tuple)):
            return [signature(v) for v in value]
        if isinstance(value, float):
            return round(value, 5)
        return value

    def rows(source):
        if isinstance(source, dict):
            for key in ("paths", "texts", "annotations"):
                yield from source[key]
        else:
            for layout in source.layouts:
                for ent in layout:
                    r = record(ent)
                    r["layout"] = clean_text(layout.name)
                    if ent.dxftype() in (
                        "HATCH",
                        "SPLINE",
                        "ELLIPSE",
                        "DIMENSION",
                        "INSERT",
                        "VIEWPORT",
                    ):
                        r["bounds"] = extents([ent])
                    yield r

    def count(source):
        return Counter(
            json.dumps(signature(r), sort_keys=True, ensure_ascii=False) for r in rows(source)
        )

    old, new = count(before), count(after)
    result = {"unchanged": (old & new).total()}
    for key, delta in [("added", new - old), ("removed", old - new)]:
        result[key] = delta.total()
        result[key + "_examples"] = [json.loads(s) for s in list(delta)[:12]]
    return result
