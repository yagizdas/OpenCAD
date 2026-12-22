"""Find rooms from drawn boundaries, or from walls when nobody drew boundaries."""

import math
import re
from collections import Counter, defaultdict
from itertools import pairwise

from ezdxf import bbox as boxes
from ezdxf import path as paths
from ezdxf import units

from ..security import clean_text
from .geometry.faces import face_containing, planar_faces
from .geometry.measure import polygon_area_perimeter
from .standards import ALIASES

PATTERNS = {
    "wall": r"wall|duvar|perde|\bmur",
    "door": r"door|kap[iı](?!t)",
    "window": r"window|glaz|pencere|do[gğ]rama",
    "room": r"room|\boda|[-_ ]oda|mahal|\barea|[-_]area",
    "column": r"column|kolon|s-col",
}
# Annotation layers often contain the word for the thing they describe.
NOT_GEOMETRY = r"text|yaz[iı]|dim|[oö]l[cç][uü]|anno|hatch|tarama"
AREA_TEXT = re.compile(r"(\d+(?:[.,]\d+)*)\s*m(?:²|2|\^2)", re.IGNORECASE)
MAX_SEGMENTS = 8000


def role(layer):
    name = layer.replace("İ", "i").lower()
    if ALIASES.get(name):
        return ALIASES[name]
    for key in ("door", "window", "room", "wall", "column"):
        if re.search(PATTERNS[key], name) and (key == "room" or not re.search(NOT_GEOMETRY, name)):
            return key
    return None


def _number(text):
    """Read 26,88 and 26.88 as decimals, and 1.234,50 or 1,234.50 with thousands."""
    text = text.strip()
    if "," in text and "." in text:
        decimal = max(text.rfind(","), text.rfind("."))
        text = re.sub("[.,]", "", text[:decimal]) + "." + text[decimal + 1 :]
    return float(text.replace(",", ".")) if text.count(",") + text.count(".") < 2 else None


class _Plan:
    """Model space in millimetres near the origin. Survey coordinates lose precision otherwise."""

    def __init__(self, doc, wall_layers=None):
        if not doc.units:
            raise ValueError("Confirm drawing units first")
        self.k = units.conversion_factor(doc.units, units.MM)
        chosen = {n.casefold() for n in wall_layers or ()}
        self.unknown = Counter()
        self.walls, self.evidence, self.labels, self.boundaries = [], [], [], []
        self.origin = None
        hidden = {
            layer.dxf.name.casefold() for layer in doc.layers if layer.is_frozen() or layer.is_off()
        }
        for e in doc.modelspace():
            kind = e.dxftype()
            layer = e.dxf.layer
            what = "wall" if layer.casefold() in chosen else role(layer)
            if chosen and what == "wall" and layer.casefold() not in chosen:
                what = None
            if kind in ("TEXT", "MTEXT"):
                self._label(e, e.plain_text())
            elif kind == "INSERT":
                for a in e.attribs:
                    self._label(a, a.plain_text())
                if what in ("door", "window") or role(e.dxf.name) in ("door", "window"):
                    self._opening(e, what if what in ("door", "window") else role(e.dxf.name))
            elif kind == "ARC":
                sweep = (e.dxf.end_angle - e.dxf.start_angle) % 360
                if what in ("door", "window"):
                    self._opening(e, what)
                elif 60 <= sweep <= 120 and 500 <= e.dxf.radius * self.k <= 1600:
                    self._opening(e, "door")
                elif what == "wall" and layer.casefold() not in hidden:
                    self._lines(e)
            elif kind in ("LINE", "LWPOLYLINE", "POLYLINE"):
                if kind == "POLYLINE" and not e.is_2d_polyline:
                    continue
                closed = kind != "LINE" and (e.closed if kind == "LWPOLYLINE" else e.is_closed)
                if what == "room" and closed:
                    self.boundaries.append((self._points(e), clean_text(layer)))
                elif what in ("door", "window"):
                    self._opening(e, what)
                elif what in ("wall", "column") and layer.casefold() not in hidden:
                    self._lines(e)
                elif what is None:
                    self.unknown[clean_text(layer)] += 1

    def point(self, p):
        x, y = p[0] * self.k, p[1] * self.k
        if self.origin is None:
            self.origin = (x, y)
        return x - self.origin[0], y - self.origin[1]

    def back(self, p):
        return [round((p[i] + self.origin[i]) / self.k, 6) for i in (0, 1)]

    def _points(self, e):
        return [self.point(p) for p in paths.make_path(e).flattening(1 / self.k)]

    def _lines(self, e):
        points = self._points(e)
        self.walls.extend((a, b) for a, b in pairwise(points) if math.dist(a, b) > 1)

    def _opening(self, e, kind):
        box = boxes.extents([e], fast=True)
        if box.has_data:
            self.evidence.append((kind, *self.point(box.extmin), *self.point(box.extmax)))

    def _label(self, e, raw):
        text = clean_text(raw)
        if not text:
            return
        box = boxes.extents([e], fast=True)
        at = box.center if box.has_data else e.dxf.insert
        size = float(e.dxf.get("char_height" if e.dxftype() == "MTEXT" else "height", 0) or 0)
        self.labels.append((text, self.point(at), size, role(e.dxf.layer)))


def _measure(ring):
    return polygon_area_perimeter([(x, y, 0) for x, y in ring], True)


def _gaps(segments):
    """Breaks between wall faces that share one line."""
    rows = defaultdict(list)
    for a, b in segments:
        angle = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
        slot = round(math.degrees(angle) * 2) % 360
        t = math.radians(slot / 2)
        ux, uy = math.cos(t), math.sin(t)
        offset = -a[0] * uy + a[1] * ux
        ends = sorted((p[0] * ux + p[1] * uy, p) for p in (a, b))
        rows[slot].append((offset, *ends))
    for items in rows.values():
        items.sort(key=lambda r: r[0])
        group = []
        for item in [*items, None]:
            if group and (item is None or item[0] - group[-1][0] > 8):
                group.sort(key=lambda r: r[1][0])
                reach = group[0][2]
                for _, start, end in group[1:]:
                    if start[0] - reach[0] > 10:
                        yield reach[1], start[1]
                    reach = max(reach, end)
                group = []
            if item is not None:
                group.append(item)


def _openings(gaps, evidence):
    """Bridge a break only where a door or window symbol explains it."""
    bridges, found = [], []
    for a, b in gaps:
        width = math.dist(a, b)
        if not 400 <= width <= 6000:
            continue
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        best = None
        for kind, x, y, X, Y in evidence:
            size = max(X - x, Y - y)
            away = math.hypot(max(x - mx, 0, mx - X), max(y - my, 0, my - Y))
            if away <= 450 and 0.45 * width <= size <= 1.7 * width and (not best or away < best[0]):
                best = (away, kind)
        if best:
            bridges.append((a, b))
            # Both faces of a wall break at one opening.
            twin = next(
                (
                    f
                    for f in found
                    if f["kind"] == best[1]
                    and math.dist(f["at"], (mx, my)) <= 600
                    and abs(f["width"] - width) < 100
                ),
                None,
            )
            if not twin:
                found.append({"kind": best[1], "width": width, "at": (mx, my)})
    return bridges, found


def _meets(loop, gap):
    """True when ``gap`` lies along an edge of the room outline."""
    (ax, ay), (bx, by) = gap
    mx, my = (ax + bx) / 2, (ay + by) / 2
    width = math.dist(*gap)
    for (x, y), (X, Y) in pairwise((*loop, loop[0])):
        length = math.hypot(X - x, Y - y)
        if length < 1:
            continue
        ux, uy = (X - x) / length, (Y - y) / length
        if (
            abs((bx - ax) * uy - (by - ay) * ux) <= 0.05 * width
            and abs((mx - x) * uy - (my - y) * ux) <= 160
            and 0 <= (mx - x) * ux + (my - y) * uy <= length
        ):
            return True
    return False


def _access(loops, gaps, bridges, openings, evidence):
    """For each room True, False, or None when the drawing does not show enough to tell."""
    if not any(o["kind"] == "door" for o in openings):
        return [None] * len(loops)
    windows = [o["at"] for o in openings if o["kind"] == "window"]
    closed = set(bridges)
    ways, seen = [], []
    for gap in gaps:
        if not 600 <= math.dist(*gap) <= 6000:
            continue
        middle = [(gap[0][i] + gap[1][i]) / 2 for i in (0, 1)]
        if gap in closed:
            seen.append(middle)
            if any(math.dist(middle, w) <= 600 for w in windows):
                continue
        ways.append(gap)
    # A door symbol that matches no break in a wall leaves its neighbours undecided.
    loose = [
        box
        for kind, *box in evidence
        if kind == "door"
        and not any(
            box[0] - 450 <= x <= box[2] + 450 and box[1] - 450 <= y <= box[3] + 450 for x, y in seen
        )
    ]
    result = []
    for loop in loops:
        if any(_meets(loop, gap) for gap in ways):
            result.append(True)
            continue
        xs, ys = zip(*loop)
        near = any(
            x <= max(xs) + 300 and X >= min(xs) - 300 and y <= max(ys) + 300 and Y >= min(ys) - 300
            for x, y, X, Y in loose
        )
        result.append(None if near else False)
    return result


def _clusters(segments, cell=2500):
    """Separate plans on one sheet, so that each is solved on its own."""
    parent = {}

    def root(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    homes = []
    for a, b in segments:
        steps = max(1, math.ceil(math.dist(a, b) / cell))
        cells = {
            (
                math.floor((a[0] + (b[0] - a[0]) * i / steps) / cell),
                math.floor((a[1] + (b[1] - a[1]) * i / steps) / cell),
            )
            for i in range(steps + 1)
        }
        for c in cells:
            parent.setdefault(c, c)
        first = next(iter(cells))
        for c in cells:
            parent[root(c)] = root(first)
        homes.append(first)
    for x, y in list(parent):
        for near in ((x + 1, y), (x, y + 1), (x + 1, y + 1), (x + 1, y - 1)):
            if near in parent:
                parent[root(near)] = root((x, y))
    groups = defaultdict(list)
    for home, segment in zip(homes, segments):
        groups[root(home)].append(segment)
    return groups.values()


def _faces(segments):
    result = []
    for group in _clusters(segments):
        if len(group) > MAX_SEGMENTS:
            raise ValueError("Too many wall lines in one plan. Choose fewer wall_layers.")
        for face in planar_faces(group, tol=5):
            edge = sum(_measure(r)[1] for r in (face.loop, *face.holes))
            # Wall bodies and shafts are thin or tiny. Rooms are neither.
            if face.area >= 1e6 and 2 * face.area / edge >= 330:
                result.append(face)
    return result


def _names(labels):
    """Split room names from written areas and dimensions."""
    names, stated = [], []
    for text, at, size, what in labels:
        area = AREA_TEXT.search(text)
        if area and _number(area[1]) is not None:
            stated.append((_number(area[1]), at))
            text = AREA_TEXT.sub("", text).strip(" -:=/")
        if len(re.findall(r"[^\W\d_]", text)) >= 2 and len(text) <= 40:
            names.append((what in ("room", "text"), size, text, at))
    return names, stated


def set_units(doc, code=None):
    """Use the user's confirmed unit for a drawing that does not state one."""
    if code is not None:
        if code not in (1, 2, 4, 5, 6):
            raise ValueError("drawing_units is 1 inch, 2 foot, 4 mm, 5 cm or 6 m")
        doc.units = code
    if doc.units:
        return
    radii = sorted(
        e.dxf.radius
        for e in doc.modelspace().query("ARC")
        if 60 <= (e.dxf.end_angle - e.dxf.start_angle) % 360 <= 120
    )
    size = radii[len(radii) // 2] if radii else 0
    guess = next(
        (
            f" Door swings suggest {name} (drawing_units={unit})."
            for unit, name, low, high in (
                (6, "metres", 0.55, 1.3),
                (5, "centimetres", 55, 130),
                (4, "millimetres", 550, 1300),
            )
            if low <= size <= high
        ),
        "",
    )
    raise ValueError(
        f"This drawing does not state its unit.{guess} Ask the user to confirm it, "
        "then pass drawing_units: 4 mm, 5 cm, 6 m."
    )


def detect_rooms(doc, lang="en", wall_layers=None):
    """Return measured rooms in m², each with the reason a person should check it."""
    tr = lang == "tr"
    plan = _Plan(doc, wall_layers)
    names, stated = _names(plan.labels)
    warnings = []
    gaps = list(_gaps(plan.walls)) if len(plan.walls) <= 40000 else []
    bridges, openings = _openings(gaps, plan.evidence)
    found = []  # loop, holes, area, layer, source, guessed
    if plan.boundaries and not wall_layers:
        for points, layer in plan.boundaries:
            area, _ = _measure(points)
            if area > 0:
                found.append([tuple(points), (), area, layer, "boundary", False])
    elif plan.walls:
        faces = _faces([*plan.walls, *bridges])
        found = [[f.loop, f.holes, f.area, "", "walls", False] for f in faces]
        # A named space that is still open may only miss a door symbol. Try closing it, and say so.
        lost = [n for n in names if n[0] and not face_containing(faces, n[3])]
        if lost:
            small = [g for g in gaps if 10 < math.dist(*g) <= 1500]
            for face in _faces([*plan.walls, *bridges, *small]):
                if any(face_containing([face], n[3]) for n in lost) and not any(
                    face_containing([face], f.centroid) for f in faces
                ):
                    found.append([face.loop, face.holes, face.area, "", "walls", True])
    else:
        candidates = ", ".join(f"{n} ({c})" for n, c in plan.unknown.most_common(8))
        warnings.append(
            "No room boundaries or wall layers recognized. Pass wall_layers."
            + (f" Layers with lines: {candidates}" if candidates else "")
        )

    class _Loop:
        def __init__(self, row):
            self.loop, self.holes, self.area = row[:3]

    loops = [_Loop(row) for row in found]
    access = _access([row[0] for row in found], gaps, bridges, openings, plan.evidence)
    owned, written = defaultdict(list), defaultdict(list)
    outside = []
    for item in names:
        home = face_containing(loops, item[3])
        if home:
            owned[id(home)].append(item)
        elif item[0]:
            outside.append(item[2])
    for value, at in stated:
        home = face_containing(loops, at)
        if home:
            written[id(home)].append(value)
    rooms = []
    order = sorted(
        range(len(found)),
        key=lambda i: (
            -round(max(p[1] for p in found[i][0]) / 1500),
            min(p[0] for p in found[i][0]),
        ),
    )
    for number, i in enumerate(order, 1):
        loop, holes, area, layer, source, guessed = found[i]
        mine = sorted(owned[id(loops[i])], key=lambda n: (n[0], n[1]), reverse=True)
        edge = sum(_measure(r)[1] for r in (loop, *holes))
        xs, ys = zip(*loop)
        measured = round(area / 1e6, 3)
        checks = []
        if guessed:
            checks.append(
                "Sınırda açıklık vardı, tahminen kapatıldı"
                if tr
                else "The outline was open and was closed by estimate"
            )
        if len({n[2].casefold() for n in mine if n[0]}) > 2 and source == "walls":
            checks.append(
                "İçinde birden fazla isim var, odalar birleşmiş olabilir"
                if tr
                else "Several names inside, so rooms may have merged"
            )
        if not mine:
            checks.append("İsim bulunamadı" if tr else "No name found")
        values = written[id(loops[i])]
        if values and not any(abs(v - measured) <= max(0.02 * measured, 0.02) for v in values):
            checks.append(
                f"Çizimde {values[0]:g} m² yazıyor" if tr else f"The drawing says {values[0]:g} m²"
            )
        rooms.append(
            {
                "id": number,
                "name": mine[0][2] if mine else f"{'Oda' if tr else 'Room'} {number}",
                "named": bool(mine),
                "area": measured,
                "perimeter": round(edge / 1000, 3),
                "width": round((max(xs) - min(xs)) / 1000, 3),
                "height": round((max(ys) - min(ys)) / 1000, 3),
                "source": source,
                "layer": layer,
                "checks": checks,
                "access": access[i],
                "points": [plan.back(p) for p in loop],
                "holes": [[plan.back(p) for p in h] for h in holes],
            }
        )
    if outside and found:
        listed = ", ".join(dict.fromkeys(outside[:8]))
        warnings.append(
            f"Kapalı bir odanın içinde olmayan yazılar: {listed}"
            if tr
            else f"Labels outside every closed room: {listed}"
        )
    return {
        "rooms": rooms,
        "total_area": round(sum(r["area"] for r in rooms), 3),
        "openings": [
            {"kind": o["kind"], "width": round(o["width"] / 1000, 3), "at": plan.back(o["at"])}
            for o in openings
        ],
        "to_check": sum(bool(r["checks"]) for r in rooms),
        "warnings": warnings,
    }


def compare_rooms(old, new):
    """Pair rooms by name first, then by position, and report what changed."""
    before, after = list(old["rooms"]), list(new["rooms"])
    pairs = []

    def middle(r):
        return [sum(p[i] for p in r["points"]) / len(r["points"]) for i in (0, 1)]

    def extent(rows):
        flat = [p for r in rows for p in r["points"]]
        return max((math.dist(flat[0], p) for p in flat), default=0)

    limit = extent(old["rooms"]) * 0.08
    for named in (True, False):
        options = sorted(
            (math.dist(middle(a), middle(b)), i, j)
            for i, a in enumerate(before)
            for j, b in enumerate(after)
            if (a["named"] and b["named"] and a["name"].casefold() == b["name"].casefold())
            or not named
        )
        used_a, used_b = set(), set()
        for distance, i, j in options:
            if i in used_a or j in used_b or (not named and distance > limit):
                continue
            used_a.add(i)
            used_b.add(j)
            pairs.append((before[i], after[j]))
        before = [r for i, r in enumerate(before) if i not in used_a]
        after = [r for j, r in enumerate(after) if j not in used_b]
    changes = []
    for a, b in pairs:
        delta = round(b["area"] - a["area"], 3)
        renamed = a["name"] != b["name"] and (a["named"] or b["named"])
        if abs(delta) >= 0.01 or renamed:
            changes.append(
                {
                    "change": "changed" if abs(delta) >= 0.01 else "renamed",
                    "old_id": a["id"],
                    "new_id": b["id"],
                    "name": b["name"],
                    "old_name": a["name"],
                    "old_area": a["area"],
                    "new_area": b["area"],
                    "delta": delta,
                }
            )
    for kind, rows in (("removed", before), ("added", after)):
        for r in rows:
            gone = kind == "removed"
            changes.append(
                {
                    "change": kind,
                    "old_id": r["id"] if gone else None,
                    "new_id": None if gone else r["id"],
                    "name": r["name"],
                    "old_name": r["name"],
                    "old_area": r["area"] if gone else 0,
                    "new_area": 0 if gone else r["area"],
                    "delta": -r["area"] if gone else r["area"],
                }
            )
    changes.sort(key=lambda c: -abs(c["delta"]))

    def count(side, kind):
        return sum(o["kind"] == kind for o in side["openings"])

    return {
        "changes": changes,
        "unchanged": len(pairs) - sum(c["change"] in ("changed", "renamed") for c in changes),
        "total_delta": round(new["total_area"] - old["total_area"], 3),
        "openings": {k: {"old": count(old, k), "new": count(new, k)} for k in ("door", "window")},
    }
