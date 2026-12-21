"""One offline page that links every measured number to its place on the plan."""

import json
from base64 import b64encode
from pathlib import Path

from ..security import clean_text
from .renderer import extents, render


def _view(doc, rooms):
    """Render an exact 4:3 window, so drawing coordinates map straight to the picture."""
    points = [p for r in rooms for p in r["points"]]
    if points:
        xs, ys = zip(*points)
        x, y, X, Y = min(xs), min(ys), max(xs), max(ys)
        pad = max(X - x, Y - y) * 0.12
        x, y, X, Y = x - pad, y - pad, X + pad, Y + pad
    else:
        x, y, X, Y = extents(doc.modelspace())
    w, h = max(X - x, 1e-6), max(Y - y, 1e-6)
    grow = max(w / 4, h / 3)
    cx, cy = (x + X) / 2, (y + Y) / 2
    box = [cx - 2 * grow, cy - 1.5 * grow, cx + 2 * grow, cy + 1.5 * grow]
    png, _ = render(doc, bbox=box, dpi=240)

    def place(p):
        return [
            round((p[0] - box[0]) / (4 * grow) * 1000, 2),
            round((box[3] - p[1]) / (3 * grow) * 750, 2),
        ]

    return {
        "image": "data:image/png;base64," + b64encode(png).decode(),
        "rooms": [
            {
                **{k: r[k] for k in ("id", "name", "area", "perimeter", "checks", "source")},
                "loops": [[place(p) for p in loop] for loop in (r["points"], *r["holes"])],
            }
            for r in rooms
        ],
    }


def page(doc, found, title, lang="en", old=None):
    """``old`` is (doc, rooms, title, comparison) for a revision report."""
    data = {
        "lang": lang,
        "title": clean_text(title),
        "plan": _view(doc, found["rooms"]),
        "total": found["total_area"],
        "warnings": found["warnings"],
        "doors": sum(o["kind"] == "door" for o in found["openings"]),
        "windows": sum(o["kind"] == "window" for o in found["openings"]),
    }
    if old:
        before, before_rooms, before_title, diff = old
        data["old"] = _view(before, before_rooms["rooms"])
        data["oldTitle"] = clean_text(before_title)
        data["oldTotal"] = before_rooms["total_area"]
        data["diff"] = diff
        data["warnings"] = [*found["warnings"], *before_rooms["warnings"]]
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return template.replace("@DATA@", text).encode("utf-8")
