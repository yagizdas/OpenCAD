import math
import re
from collections import Counter

from ezdxf import bbox, units

from ..security import clean_text
from .geometry.measure import is_self_intersecting
from .renderer import extents
from .rooms import detect_rooms
from .standards import ALIASES
from .takeoff import POLYS, polygon_area_perimeter, vertices


def dimension_unit_ok(mm, factor):
    """Labels in mm, cm, m, inch or foot are normal, and so are enlarged details up to 1:20."""
    return bool(factor) and 0.04 <= mm / abs(factor) <= 25000


def record(e):
    kind = e.dxftype()
    d = e.dxf
    row = {"handle": d.handle, "type": kind, "layer": clean_text(d.layer), "color": d.color}
    for key in (
        "start",
        "end",
        "insert",
        "center",
        "radius",
        "start_angle",
        "end_angle",
        "rotation",
        "height",
        "xscale",
        "yscale",
    ):
        if d.hasattr(key):
            v = d.get(key)
            row[key] = list(v) if key in ("start", "end", "center", "insert") else v
    if kind in POLYS:
        points, closed = vertices(e)
        size, length = polygon_area_perimeter(points, closed)
        row.update(points=points, closed=closed, area=size if closed else None, length=length)
    elif kind in ("TEXT", "ATTRIB", "MTEXT"):
        row["text"] = clean_text(e.plain_text())
    elif kind == "INSERT":
        row.update(
            name=clean_text(d.name),
            attributes={clean_text(a.dxf.tag): clean_text(a.dxf.text) for a in e.attribs},
        )
    elif kind == "DIMENSION":
        try:
            measured = e.get_measurement()
            row["measured"] = (
                float(measured) if isinstance(measured, (int, float)) else list(measured)
            )
        except (TypeError, ValueError, ZeroDivisionError):
            row["measured"] = None
        row["text"] = clean_text(d.text or "<>")
    return row


def inspect_drawing(doc, limit=60):
    m = doc.modelspace()
    data = {name: [] for name in ("blocks", "text", "dimensions", "boundaries", "title_blocks")}
    for e in m:
        key = {
            "TEXT": "text",
            "MTEXT": "text",
            "DIMENSION": "dimensions",
            "INSERT": "blocks",
            "LWPOLYLINE": "boundaries",
            "POLYLINE": "boundaries",
        }.get(e.dxftype())
        if key and (len(data[key]) < limit or key == "blocks"):
            row = record(e)
            if len(data[key]) < limit:
                if "points" in row:
                    row["vertices"] = len(row.pop("points"))
                data[key].append(row)
    for layout in doc.layouts:
        for insert in layout.query("INSERT"):
            if len(data["title_blocks"]) >= limit:
                break
            row = record(insert)
            if re.search("title|antet", row["name"], re.IGNORECASE) or "SHEET" in row["attributes"]:
                row["layout"] = clean_text(layout.name)
                data["title_blocks"].append(row)
    return dict(
        units=units.unit_name(doc.units),
        entity_count=len(m),
        extents=extents(m),
        layers=[
            {"name": clean_text(k.dxf.name), "locked": k.is_locked(), "visible": not k.is_off()}
            for k in doc.layers
        ],
        layouts=[clean_text(x) for x in doc.layout_names()],
        counts=dict(Counter(e.dxftype() for e in m)),
        limit_per_group=limit,
        **data,
    )


# Spaces that are closed on purpose.
NO_DOOR = re.compile(
    r"[sş]aft|duct|void|baca|bo[sş]lu|galeri|ayd[ıi]nl[ıi]k|[ıi][sş][ıi]kl[ıi]k", re.IGNORECASE
)


def critique(doc, expected_units=None):
    issues = []
    seen = {}
    labels = []

    def issue(code, handle=None, **extra):
        issues.append(dict(code=code, handle=handle, **extra))

    if not doc.units or (expected_units is not None and doc.units != expected_units):
        issue("unit_mismatch", actual=doc.units, expected=expected_units)
    for e in doc.modelspace():
        kind = e.dxftype()
        h = e.dxf.handle
        layer = e.dxf.layer.casefold()
        if layer == "0":
            issue("layer_0", h)
        segments = []
        if kind == "LINE":
            segments = [(tuple(e.dxf.start), tuple(e.dxf.end), 0)]
        elif kind in POLYS:
            pts, closed = vertices(e)
            if closed and not any(p[2] for p in pts) and is_self_intersecting(pts):
                issue("self_intersection", h)
            if not closed and (
                ALIASES.get(layer) == "room" or re.search("room|oda|area|mahal", layer)
            ):
                issue("unclosed_room", h)
            for a, b in zip(pts, pts[1:] + (pts[:1] if closed else [])):
                segments.append(((*a[:2], 0), (*b[:2], 0), a[2]))
        elif kind in ("TEXT", "MTEXT", "INSERT"):
            for label in e.attribs if kind == "INSERT" else [e]:
                box = bbox.extents([label])
                if box.has_data:
                    labels.append(
                        (box.extmin.x, box.extmax.x, box.extmin.y, box.extmax.y, label.dxf.handle)
                    )
        elif kind == "DIMENSION":
            info = record(e)
            value = info["measured"]
            override = info["text"]
            if doc.units and isinstance(value, float) and e.dimtype in (0, 1, 3, 4):
                style = e.override()
                mm = units.conversion_factor(doc.units, units.MM)
                factor = style.get("dimlfac", 1) or 1
                if "<>" in override and not dimension_unit_ok(mm, factor):
                    issue("dimension_scale", h, measured=value, displayed=value * abs(factor))
                # A scale of 0 leaves the text size to the sheet.
                text = style.get("dimtxt", 0) * style.get("dimscale", 1)
                if text > 0 and value > 1000 * text:
                    issue("dimension_unreadable", h, measured=value, text_height=text)
            if value is None or not isinstance(value, float):
                issue("dimension_unverified", h)
            elif override != "<>" and "<>" not in override:
                match = re.fullmatch(r"[ØøR⌀]?\s*([-+]?\d+(?:[.,]\d+)?)\s*(?:mm|°)?", override)
                if not match:
                    issue("dimension_unverified", h)
                else:
                    style = e.override()
                    scale = abs(style.get("dimlfac", 1)) if e.dimtype in (0, 1, 3, 4) else 1
                    shown = float(match[1].replace(",", "."))
                    if not math.isclose(shown, value * scale, abs_tol=1e-4):
                        issue("dimension_mismatch", h, measured=value * scale, displayed=shown)
            elif e.dxf.hasattr("actual_measurement") and not math.isclose(
                e.dxf.actual_measurement, value, abs_tol=1e-4
            ):
                issue("stale_dimension", h, measured=value)
        for a, b, bulge in segments:
            a, b = (tuple(round(float(v), 6) for v in p) for p in (a, b))
            if a == b:
                issue("zero_length", h)
            key = layer, min(a, b), max(a, b), round(float(bulge if a <= b else -bulge), 7)
            if key in seen:
                issue("duplicate_segment", h, other=seen[key])
            seen[key] = h
    try:
        rooms = detect_rooms(doc)["rooms"]
    except ValueError:
        rooms = []  # No unit, which is reported above, or too many wall lines.
    for room in rooms:
        if room["access"] is False and room["named"] and not NO_DOOR.search(room["name"]):
            issue("room_without_door", room=room["name"], area_m2=room["area"])
    active = []
    for x, X, y, Y, h in sorted(labels):
        active = [r for r in active if r[0] > x]
        for _, bottom, top, other in active:
            if min(top, Y) > max(y, bottom):
                issue("text_collision", h, other=other)
                break
        active.append((X, y, Y, h))
    return {
        "ok": not issues,
        "issue_count": len(issues),
        "issues": issues[:200],
        "counts": dict(Counter(i["code"] for i in issues)),
        "scope": "Model space, same-layer segments, approximate text bounds, numeric dimension overrides, named rooms with no door or passage found. Verify scale against a known length.",
    }
