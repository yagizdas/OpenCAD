import math

from ezdxf import bbox, units
from ezdxf.math import Matrix44, Vec2, intersection_line_line_2d, offset_vertices_2d

from ..aec.critique import dimension_unit_ok, record
from ..aec.sheets import insert_block
from ..aec.standards import ensure_layer
from ..fields import check_fields

# Required fields, then optional ones. Everything else is refused.
_STYLE = ("layer", "color")
PARAMS = {
    "create_line": (("start", "end"), _STYLE),
    "create_circle": (("center", "radius"), _STYLE),
    "create_arc": (("center", "radius", "start_angle", "end_angle"), _STYLE),
    "create_polyline": (("points",), ("closed", "bulges", *_STYLE)),
    "create_lwpolyline": (("points",), ("closed", "bulges", *_STYLE)),
    "create_rectangle": (("start", "end"), _STYLE),
    "create_text": (("insert", "text"), ("height", *_STYLE)),
    "create_mtext": (("insert", "text"), ("height", *_STYLE)),
    "create_blockref": (("name", "insert"), ("attributes", *_STYLE)),
    "create_hatch": (("loops",), _STYLE),
    "create_dimension": (
        ("start", "end", "base"),
        ("angle", "style", "scale", "drawing_units", *_STYLE),
    ),
    "list": ((), ("where", "limit", "offset")),
    "modify_where": (("where", "changes"), ()),
    "get": (("handle",), ()),
    "erase": (("handle",), ()),
    "update": (("handle", "changes"), ()),
    "modify": (("handle", "changes"), ()),
    "set_attributes": (("handle", "attributes"), ()),
    "copy": (("handle", "delta"), ()),
    "move": (("handle", "delta"), ()),
    "rotate": (("handle", "angle"), ("base",)),
    "scale": (("handle", "factor"), ("base",)),
    "mirror": (("handle",), ("base", "axis")),
    "offset": (("handle", "distance"), ()),
    "fillet": (("handle", "other", "radius"), ()),
}


def makes(action):
    """True when the action leaves a new object, whose handle later steps can use."""
    return action.startswith("create_") or action in ("copy", "offset", "fillet")


def dimension_readable(mm, height, factor):
    """Text of 50 mm to 1 m in the model prints well at the usual building scales."""
    return 50 <= height * mm <= 1000 and dimension_unit_ok(mm, factor)


def dimension_angle(p):
    a, b = Vec2(p["start"]), Vec2(p["end"])
    angle = float(p.get("angle", 90 if math.isclose(a.x, b.x, abs_tol=1e-9) else 0))
    if abs((b - a).dot(Vec2.from_deg_angle(angle))) < 1e-9:
        raise ValueError("This dimension measures zero. Check start, end and angle")
    return angle


def check_params(action, p):
    if action not in PARAMS:
        raise ValueError(f"Unknown entity action {action!r}. Use {', '.join(PARAMS)}")
    required, optional = PARAMS[action]
    check_fields({k: v for k, v in p.items() if k != "action"}, action, required, optional)


def _positive(value):
    v = float(value)
    if not math.isfinite(v) or v <= 0:
        raise ValueError("Expected a positive distance")
    return v


def _writable(doc, name):
    if ensure_layer(doc, name).is_locked():
        raise ValueError(f"Unlock layer {name} first")


def _dimension_style(doc, p):
    """The office's current style when it suits the drawing, or a readable one made to scale."""
    if "style" in p:
        if p["style"] not in doc.dimstyles:
            known = ", ".join(s.dxf.name for s in doc.dimstyles)
            raise ValueError(f"Unknown dimension style {p['style']!r}. Use {known}")
        return p["style"]
    code = p.get("drawing_units", doc.units)
    if not code:
        raise ValueError("The drawing does not state its unit. Confirm it, then pass drawing_units")
    mm = units.conversion_factor(code, units.MM)
    current = doc.header.get("$DIMSTYLE", "Standard")
    if "scale" not in p and current in doc.dimstyles and not current.upper().startswith("EZ"):
        d = doc.dimstyles.get(current).dxf
        if dimension_readable(mm, d.dimtxt * d.dimscale, d.dimlfac):
            return current
    scale = _positive(p.get("scale", 100))
    name = f"CADAIF-{scale:g}-{units.unit_name(code)}"
    if name not in doc.dimstyles:
        style = doc.dimstyles.add(name)
        style.set_arrows(blk="ARCHTICK")
        for key, value in {
            "dimscale": scale / mm,  # Sizes below are millimetres on paper.
            "dimtxt": 2.5,
            "dimasz": 1.5,
            "dimexo": 2,
            "dimexe": 1.5,
            "dimgap": 1,
            "dimlfac": 1,
            "dimtad": 1,
            "dimtih": 0,
            "dimtoh": 0,
            "dimzin": 0,
            "dimdsep": ord("."),  # Room areas use a point too.
            "dimdec": {4: 0, 5: 1}.get(code, 2),
        }.items():
            style.dxf.set(key, value)
    return name


def _create(m, action, p):
    name = p.get("layer", "A-DRAFT")
    _writable(m.doc, name)
    a = {"layer": name, "color": p.get("color", 256)}
    match action:
        case "create_line":
            return m.add_line(p["start"], p["end"], dxfattribs=a)
        case "create_circle":
            return m.add_circle(p["center"], _positive(p["radius"]), dxfattribs=a)
        case "create_arc":
            return m.add_arc(
                p["center"], _positive(p["radius"]), p["start_angle"], p["end_angle"], dxfattribs=a
            )
        case "create_polyline" | "create_lwpolyline":
            if len(p["points"]) < 2:
                raise ValueError("Give at least two vertices")
            return m.add_lwpolyline(
                p["points"],
                format="xyb" if p.get("bulges") else "xy",
                close=p.get("closed", False),
                dxfattribs=a,
            )
        case "create_rectangle":
            x, y = p["start"]
            X, Y = p["end"]
            return m.add_lwpolyline([(x, y), (X, y), (X, Y), (x, Y)], close=True, dxfattribs=a)
        case "create_text":
            return m.add_text(
                p["text"], height=_positive(p.get("height", 100)), dxfattribs=a
            ).set_placement(p["insert"])
        case "create_mtext":
            return m.add_mtext(
                p["text"],
                dxfattribs=dict(a, char_height=_positive(p.get("height", 100)), insert=p["insert"]),
            )
        case "create_blockref":
            if p["name"] not in m.doc.blocks:
                raise ValueError("Unknown block")
            return insert_block(m, p["name"], p["insert"], p.get("attributes", {}), **a)
        case "create_hatch":
            hatch = m.add_hatch(dxfattribs=a)
            for loop in p["loops"]:
                hatch.paths.add_polyline_path(loop, is_closed=True)
            return hatch
        case "create_dimension":
            dim = m.add_linear_dim(
                base=p["base"],
                p1=p["start"],
                p2=p["end"],
                angle=dimension_angle(p),
                dimstyle=_dimension_style(m.doc, p),
                dxfattribs=a,
            )
            dim.render()
            return dim.dimension
        case _:
            raise ValueError("Unknown create operation")


def _fillet(m, a, b, radius):
    if a.dxftype() != "LINE" or b.dxftype() != "LINE":
        raise ValueError("Fillet requires two lines")
    ends = [(Vec2(e.dxf.start), Vec2(e.dxf.end)) for e in (a, b)]
    corner = intersection_line_line_2d(*ends)
    if corner is None:
        raise ValueError("Parallel lines cannot be filleted")
    far = [max(pair, key=corner.distance) for pair in ends]
    u, v = [(p - corner).normalize() for p in far]
    half = u.angle_between(v) / 2
    distance = radius / math.tan(half)
    if any(corner.distance(p) <= distance for p in far):
        raise ValueError("Radius does not fit")
    center = corner + (u + v).normalize(radius / math.sin(half))
    tangents = [corner + axis * distance for axis in (u, v)]
    for e, p, pair, t in zip((a, b), far, ends, tangents):
        e.dxf.set("end" if p == pair[0] else "start", t)
    start, end = [(p - center).angle_deg for p in tangents]
    if (end - start) % 360 > 180:
        start, end = end, start
    return m.add_arc(center, radius, start, end, dxfattribs={"layer": a.dxf.layer})


def _select(m, where):
    if set(where) - {"type", "layer", "color", "handle", "bbox"}:
        raise ValueError("Filter on type, layer, handle, color or bbox")
    where = dict(where)
    area = where.pop("bbox", None)
    if area is not None:
        x, y, X, Y = map(float, area)
        if not (x < X and y < Y):
            raise ValueError("bbox is [xmin, ymin, xmax, ymax]")

    def inside(e):
        if area is None:
            return True
        box = bbox.extents([e], fast=True)
        return box.has_data and (
            box.extmin.x <= X and box.extmax.x >= x and box.extmin.y <= Y and box.extmax.y >= y
        )

    return [
        e
        for e in m
        if all(
            (e.dxftype() if k == "type" else e.dxf.get_default(k)) == v for k, v in where.items()
        )
        and inside(e)
    ]


def _modify(doc, e, changes):
    _writable(doc, e.dxf.layer)
    if not changes or set(changes) - {
        "color",
        "layer",
        "text",
        "height",
        "linetype",
        "rotation",
        "radius",
        "start",
        "end",
        "insert",
        "center",
    }:
        raise ValueError("Use supported appearance or geometry properties")
    if "layer" in changes:
        _writable(doc, changes["layer"])
    for k, v in changes.items():
        if k in ("height", "radius"):
            _positive(v)
        if k == "text" and e.dxftype() == "MTEXT":
            e.text = v
        else:
            e.dxf.set(k, v)


def entity(doc, action, p, dry_run=False):
    check_params(action, p)
    m = doc.modelspace()

    def find(handle):
        e = doc.entitydb.get(str(handle).upper())
        if (
            e is None
            or not e.is_alive
            or not hasattr(e, "get_layout")
            or e.get_layout() not in list(doc.layouts)
        ):
            raise ValueError("Unknown entity in drawing layouts")
        return e

    if action in ("list", "modify_where"):
        subset = _select(m, p.get("where", {}))
        if action == "list":
            start = max(0, p.get("offset", 0))
            return {
                "total": len(subset),
                "entities": [
                    record(e) for e in subset[start : start + min(200, max(1, p.get("limit", 50)))]
                ],
            }
        if not p.get("where"):
            raise ValueError("Specify a non-empty where filter")
        if not dry_run:
            for e in subset:
                _modify(doc, e, p["changes"])
        return {
            "matched": len(subset),
            "handles": [e.dxf.handle for e in subset[:100]],
            "dry_run": dry_run,
        }
    if action.startswith("create_"):
        return record(_create(m, action, p))
    e = find(p["handle"])
    if action == "get":
        return record(e)
    _writable(doc, e.dxf.layer)
    m = e.get_layout()
    if action == "erase":
        m.delete_entity(e)
        return {"erased": p["handle"]}
    if action in ("modify", "update"):
        _modify(doc, e, p["changes"])
    elif action == "set_attributes":
        if e.dxftype() != "INSERT" or not p["attributes"]:
            raise ValueError("Specify block attributes")
        for tag, value in p["attributes"].items():
            a = e.get_attrib(tag)
            if a is None:
                raise ValueError(f"Unknown attribute {tag}")
            _writable(doc, a.dxf.layer)
            a.dxf.text = str(value)
    elif action in ("copy", "move"):
        if action == "copy":
            e = m_copy(m, e)
        e.translate(*list(p.get("delta", [0, 0]))[:2], 0)
    elif action in ("scale", "rotate", "mirror"):
        x, y = p.get("base", [0, 0])
        if action == "scale":
            factor = _positive(p["factor"])
            matrix = Matrix44.scale(factor, factor, factor)
        elif action == "rotate":
            matrix = Matrix44.z_rotate(math.radians(p["angle"]))
        else:
            if p.get("axis", "x") not in ("x", "y"):
                raise ValueError("Use axis x or y")
            matrix = (
                Matrix44.scale(1, -1, 1) if p.get("axis", "x") == "x" else Matrix44.scale(-1, 1, 1)
            )
        e.transform(
            Matrix44.chain(Matrix44.translate(-x, -y, 0), matrix, Matrix44.translate(x, y, 0))
        )
    elif action == "offset":
        distance = float(p["distance"])
        if e.dxftype() == "LINE":
            delta = (Vec2(e.dxf.end) - Vec2(e.dxf.start)).orthogonal().normalize(distance)
            e = m_copy(m, e)
            e.translate(delta.x, delta.y, 0)
        elif e.dxftype() == "LWPOLYLINE" and not e.has_arc:
            pts = list(offset_vertices_2d(e.get_points("xy"), distance, e.closed))
            e = m_copy(m, e)
            e.set_points(pts)
        elif e.dxftype() in ("ARC", "CIRCLE"):
            e = m_copy(m, e)
            e.dxf.radius = _positive(e.dxf.radius + distance)
        else:
            raise ValueError("Offset a line, straight polyline, circle or arc")
    elif action == "fillet":
        other = find(p["other"])
        _writable(doc, other.dxf.layer)
        if other.get_layout() != m:
            raise ValueError("Choose lines on one layout")
        e = _fillet(m, e, other, _positive(p["radius"]))
    else:
        raise ValueError("Unknown entity action")
    return record(e)


def m_copy(layout, e):
    copied = e.copy()
    layout.add_entity(copied)
    return copied
