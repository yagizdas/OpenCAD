"""Millimetre plans. Room rectangles refer to axes, floor areas to finishes."""

import ezdxf
from ezdxf.enums import TextEntityAlignment as Align

from ..fields import check_fields
from .geometry.faces import face_containing, planar_faces
from .geometry.model import opening_from_dict, wall_from_dict
from .geometry.openings import Line, opening_prims
from .geometry.walls import room_segments, wall_geometry
from .standards import PRESETS, ensure_layer


def villa(lang="en"):
    names = (
        ["Salon", "Mutfak", "Yatak odası", "Çalışma"]
        if lang == "tr"
        else ["Living", "Kitchen", "Bedroom", "Study"]
    )
    return {
        "title": "Bahçe Evi" if lang == "tr" else "Garden Villa",
        "rooms": [
            {"name": name, "x": x, "y": y, "width": w, "height": h}
            for name, (x, y, w, h) in zip(
                names,
                [
                    (0, 0, 6600, 4400),
                    (6600, 0, 4800, 4400),
                    (0, 4400, 6600, 3600),
                    (6600, 4400, 4800, 3600),
                ],
            )
        ],
        "openings": [
            {"room": 0, "side": "south", "offset": 900, "width": 1000, "kind": "door"},
            {"room": 0, "side": "south", "offset": 3300, "width": 2100, "kind": "window"},
            {"room": 0, "side": "east", "offset": 2100, "width": 1000, "kind": "door"},
            {"room": 0, "side": "north", "offset": 4500, "width": 900, "kind": "door"},
            {"room": 1, "side": "north", "offset": 900, "width": 900, "kind": "door"},
            {"room": 1, "side": "east", "offset": 1300, "width": 1500, "kind": "window"},
            {"room": 2, "side": "north", "offset": 2000, "width": 2200, "kind": "window"},
            {"room": 3, "side": "north", "offset": 1200, "width": 1800, "kind": "window"},
        ],
    }


def _rectangles(rooms, thickness):
    axes = {}
    centers = []
    sides = {}
    bounds = []
    for i, r in enumerate(rooms):
        x, y = float(r.get("x", 0)), float(r.get("y", 0))
        w, h = float(r["width"]), float(r["height"])
        if min(w, h) <= thickness:
            raise ValueError("Room is narrower than its walls")
        if any(min(x + w, X) > max(x, a) and min(y + h, Y) > max(y, b) for a, b, X, Y in bounds):
            raise ValueError(f"Room {i} overlaps an earlier room")
        bounds.append((x, y, x + w, y + h))
        centers.append((r["name"], (x + w / 2, y + h / 2)))
        for side, horiz, fixed, start, length in [
            ("south", True, y, x, w),
            ("north", True, y + h, x, w),
            ("west", False, x, y, h),
            ("east", False, x + w, y, h),
        ]:
            key = (horiz, fixed)
            axes.setdefault(key, []).append((start, start + length))
            sides[i, side] = (key, start, length)
    walls = []
    hosts = {}
    for (horizontal, fixed), runs in axes.items():
        merged = []
        for a, b in sorted(runs):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(b, merged[-1][1])
            else:
                merged.append([a, b])
        for a, b in merged:
            wid = f"W{len(walls) + 1}"
            axis = [(a, fixed), (b, fixed)] if horizontal else [(fixed, a), (fixed, b)]
            walls.append({"id": wid, "axis": axis, "thickness": thickness})
            for side, (key, s, length) in sides.items():
                if key == (horizontal, fixed) and a <= s and s + length <= b:
                    hosts[side] = (wid, s - a, length)
    return walls, centers, hosts


def _check_spec(spec):
    """Name anything this tool cannot draw, instead of leaving it out quietly."""
    custom = isinstance(spec, dict) and "walls" in spec
    check_fields(
        spec,
        "plan",
        optional=(
            "rooms",
            "openings",
            "walls" if custom else "thickness",
            "title",
            "sheet",
            "revision",
            "preset",
            "grid",
        ),
        hint="Draw anything else afterwards with cad_script_exec.",
    )
    fields = ("name", "at") if custom else ("name", "width", "height")
    for i, room in enumerate(spec.get("rooms", [])):
        check_fields(room, f"rooms[{i}]", fields, () if custom else ("x", "y"))
    for i, op in enumerate(spec.get("openings", [])):
        if "room" in op:
            for key in ("side", "offset", "width", "kind"):
                if key not in op:
                    raise ValueError(f"openings[{i}]: missing {key}")


def build_plan(spec=None, lang="en"):
    spec = villa(lang) if spec is None else spec
    _check_spec(spec)
    rooms = spec.get("rooms", [])
    if "walls" in spec:
        raw = spec["walls"]
        centers = [(r["name"], r["at"]) for r in rooms]
        hosts = {}
    else:
        raw, centers, hosts = _rectangles(rooms, float(spec.get("thickness", 200)))
    if not raw or sum(len(w["axis"]) for w in raw) > 1000:
        raise ValueError("Provide a floor plan of up to 1000 wall points")
    walls = {w.id: w for w in map(wall_from_dict, raw)}
    if len(walls) != len(raw):
        raise ValueError("Duplicate wall id")
    openings = []
    for i, data in enumerate(spec.get("openings", [])):
        op = {"id": f"O{i + 1}", **data}
        if "room" in op:
            side = op.pop("side")
            room = op.pop("room")
            if (room, side) not in hosts:
                raise ValueError(
                    f"openings[{i}]: no {side!r} wall for room {room!r}. Rooms count from 0, "
                    "sides are north, south, east or west"
                )
            host, base, length = hosts[room, side]
            if op["offset"] < 0 or op["offset"] + op["width"] > length:
                raise ValueError("Opening falls outside the room")
            op.update(wall=host, offset=op["offset"] + base)
            op.setdefault("swing", "in" if side in ("south", "east") else "out")
        openings.append(opening_from_dict(op))
    geo = wall_geometry(list(walls.values()), openings, poche=False)
    if geo.omitted:
        raise ValueError(f"Opening conflicts with a junction {geo.omitted}")
    doc = ezdxf.new("R2018", units=ezdxf.units.MM, setup=True)
    m = doc.modelspace()
    names = PRESETS[spec.get("preset", "TR_INSAAT" if lang == "tr" else "AIA")]
    for role, color in {
        "wall": 7,
        "window": 4,
        "door": 30,
        "grid": 8,
        "room": 9,
        "text": 7,
        "title": 7,
    }.items():
        layer = ensure_layer(doc, names[role], color)
        layer.dxf.lineweight = 50 if role == "wall" else 18
        if role == "grid":
            layer.dxf.linetype = "CENTER"
        elif role == "room":
            # The measured loop must cross a door threshold, but should not draw a false wall.
            layer.off()
            layer.dxf.plot = 0

    def attrs(role):
        return {"layer": names[role]}

    def label(value, at, height, role="text"):
        m.add_text(value, height=height, dxfattribs=attrs(role)).set_placement(
            at, align=Align.MIDDLE_CENTER
        )

    for line in (*geo.faces, *geo.jambs):
        m.add_line(line.p1, line.p2, dxfattribs=attrs("wall"))
    for op in openings:
        for p in opening_prims(walls[op.wall], op):
            if isinstance(p, Line):
                m.add_line(p.p1, p.p2, dxfattribs=attrs(op.kind))
            else:
                m.add_arc(p.center, p.radius, p.start_deg, p.end_deg, dxfattribs=attrs(op.kind))
    faces = planar_faces(room_segments(geo))
    seen = set()
    for name, at in centers:
        face = face_containing(faces, at)
        if face is None or face.loop in seen or face.holes:
            raise ValueError(f"Check enclosing walls, holes and label placement for {name}")
        seen.add(face.loop)
        m.add_lwpolyline(face.loop, close=True, dxfattribs=attrs("room"))
        x, y = at
        width = max(p[0] for p in face.loop) - min(p[0] for p in face.loop)
        size = min(215, width / (max(len(name), 10) * 1.4))
        label(name, (x, y + size), size)
        label(f"{face.area / 1e6:.2f} m²", (x, y - size), size * 0.78)
    xs, ys = [sorted({point[i] for w in walls.values() for point in w.axis}) for i in [0, 1]]
    left, right, bottom, top = xs[0], xs[-1], ys[0], ys[-1]
    if spec.get("grid", True):
        for axis, values in enumerate((xs, ys)):
            for i, v in enumerate(values):
                a, b = (
                    ((v, bottom - 460), (v, top + 620))
                    if not axis
                    else ((right + 460, v), (left - 620, v))
                )
                m.add_line(a, b, dxfattribs={**attrs("grid"), "ltscale": 12})
                m.add_circle(b, 180, dxfattribs=attrs("grid"))
                label(
                    str(i + 1) if not axis else chr(65 + i) if i < 26 else str(i + 1),
                    b,
                    155,
                    "grid",
                )
    block = doc.blocks.new("INSAAT_TITLE")
    width = max(5000, right - left)
    block.add_lwpolyline(
        [(0, 0), (width, 0), (width, 680), (0, 680)], close=True, dxfattribs=attrs("title")
    )
    for x in [width - 2650, width - 1150]:
        block.add_line((x, 0), (x, 680), dxfattribs=attrs("title"))
    fields = {
        "PROJECT": str(spec.get("title", "Plan")),
        "SHEET": str(spec.get("sheet", "A-101")),
        "REV": str(spec.get("revision", "R0")),
    }
    for key, x, space in zip(fields, [220, width - 2430, width - 930], [width - 3040, 1100, 750]):
        block.add_attdef(
            key,
            (x, 245),
            height=min(220, space / max(len(fields[key]), 1)),
            dxfattribs=attrs("title"),
        )
    m.add_blockref(block.name, (left, bottom - 1600), dxfattribs=attrs("title")).add_auto_attribs(
        fields
    )
    return doc
