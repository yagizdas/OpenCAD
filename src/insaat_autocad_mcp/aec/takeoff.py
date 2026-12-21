import csv
import io
import json
import math
from collections import defaultdict

from ezdxf import path, units
from ezdxf.math import Vec2, area, is_point_in_polygon_2d
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..security import clean_text
from .geometry.measure import polygon_area_perimeter

POLYS = ("LWPOLYLINE", "POLYLINE")


def vertices(e):
    if e.dxftype() == "LWPOLYLINE":
        return list(e.get_points("xyb")), e.closed
    return [(v.dxf.location.x, v.dxf.location.y, v.dxf.bulge) for v in e.vertices], e.is_closed


def _net(rings, style=0):
    # DXF hatch loops need not have consistent winding. Determine island parity by containment.
    total = 0
    for ring, size in rings:
        if len(ring) < 3:
            continue
        depth = sum(
            1
            for other, larger in rings
            if larger > size and all(is_point_in_polygon_2d(p, other) == 1 for p in ring)
        )
        if style == 2 and depth or style == 1 and depth > 1:
            continue
        total += (-1) ** depth * size
    return total


def takeoff(doc, system="metric"):
    if not doc.units or system not in ("metric", "imperial"):
        raise ValueError("Confirm drawing units and choose metric or imperial first")
    factor = units.conversion_factor(doc.units, units.M if system == "metric" else units.FT)
    rows = {}
    rings = defaultdict(list)
    warnings = set()
    for e in doc.modelspace():
        kind = e.dxftype()
        layer = clean_text(e.dxf.layer)
        item = kind
        category = "linear"
        length = size = 0
        attrs = ""
        if kind == "LINE":
            length = e.dxf.start.distance(e.dxf.end)
        elif kind == "ARC":
            length = e.dxf.radius * math.radians((e.dxf.end_angle - e.dxf.start_angle) % 360 or 360)
        elif kind == "CIRCLE":
            length = math.tau * e.dxf.radius
        elif kind in POLYS:
            if kind == "POLYLINE" and not e.is_2d_polyline:
                warnings.add("3D polylines and meshes excluded")
                continue
            points, closed = vertices(e)
            gross, length = polygon_area_perimeter(points, closed)
            if closed:
                item = "Boundary"
                category = "boundary"
                if any(b for _, _, b in points):
                    poly = [Vec2(p) for p in path.make_path(e).flattening(0.0001 / factor)]
                else:
                    poly = [Vec2(x, y) for x, y, _ in points]
                rings[layer].append((poly, gross))
        elif kind == "HATCH":
            category = "hatch"
            loops = []
            for loop in path.from_hatch(e):
                ring = [Vec2(p) for p in loop.flattening(0.0001 / factor)]
                loops.append((ring, area(ring)))
            size = _net(loops, e.dxf.hatch_style)
            warnings.add("Hatch areas are separate from boundaries. Curves are approximated.")
        elif kind == "INSERT":
            category = "block"
            item = clean_text(e.dxf.name)
            attrs = json.dumps(
                {clean_text(a.dxf.tag): clean_text(a.dxf.text) for a in e.attribs},
                ensure_ascii=False,
                sort_keys=True,
            )
        else:
            if kind not in ("TEXT", "MTEXT", "DIMENSION", "POINT"):
                warnings.add(f"Excluded {kind}")
            continue
        key = (category, layer, item, attrs)
        row = rows.setdefault(
            key,
            {
                "category": category,
                "layer": layer,
                "item": item,
                "count": 0,
                "length": 0.0,
                "area": 0.0,
                "attributes": attrs,
            },
        )
        row["count"] += e.mcount if kind == "INSERT" else 1
        row["length"] += length * factor
        row["area"] += size * factor**2
    for layer, loops in rings.items():
        rows["boundary", layer, "Boundary", ""]["area"] = _net(loops) * factor**2
    values = [rows[k] for k in sorted(rows)]
    for row in values:
        for col in ("length", "area"):
            row[col] = round(row[col], 6)
    return {
        "unit": "m" if system == "metric" else "ft",
        "rows": values,
        "boundary_area": round(sum(r["area"] for r in values if r["category"] == "boundary"), 6),
        "hatch_area": round(sum(r["area"] for r in values if r["category"] == "hatch"), 6),
        "warnings": sorted(warnings),
        "scope": "Model space. Nested boundaries on one layer subtract islands. Length includes outlines and annotation lines.",
    }


def _room_sheet(wb, rooms, tr):
    sheet = wb.create_sheet("Odalar" if tr else "Rooms")
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False
    sheet.append(
        ["No", "Oda", "Alan (m²)", "Çevre (m)", "Kontrol"]
        if tr
        else ["No", "Room", "Area (m²)", "Perimeter (m)", "Check"]
    )
    for room in rooms:
        name = room["name"]
        if name.lstrip().startswith(("=", "+", "-", "@")):
            name = "'" + name
        sheet.append([room["id"], name, room["area"], room["perimeter"], ". ".join(room["checks"])])
    n = sheet.max_row
    sheet.append(["", "Toplam" if tr else "Total", f"=SUM(C2:C{n})", f"=SUM(D2:D{n})", ""])
    for row in sheet.iter_rows():
        edge = row[0].row in (1, n + 1)
        for cell in row:
            cell.font = Font(
                name="Calibri", size=11, bold=edge, color="FFFFFF" if cell.row == 1 else "113348"
            )
            cell.alignment = Alignment(vertical="center", wrap_text=cell.column == 5)
            if cell.row == 1:
                cell.fill = PatternFill("solid", fgColor="133C59")
            elif row[4].value:
                cell.fill = PatternFill("solid", fgColor="FDF1E0")
            if cell.column in (3, 4):
                cell.number_format = "#,##0.00"
    for column, width in zip("ABCDE", (7, 30, 14, 15, 55)):
        sheet.column_dimensions[column].width = width


def export(report, suffix=".xlsx", lang="en"):
    tr = lang == "tr"
    u = report["unit"]
    header = (
        ["Kategori", "Katman", "Kalem", "Adet", f"Uzunluk ({u})", f"Alan ({u}²)", "Öznitelikler"]
        if tr
        else ["Category", "Layer", "Item", "Count", f"Length ({u})", f"Area ({u}²)", "Attributes"]
    )
    names = {"boundary": "Sınır", "linear": "Çizgi", "block": "Blok", "hatch": "Tarama"}
    table = [header]
    for row in report["rows"]:
        cat = row["category"]
        table.append(
            [
                names[cat] if tr else cat,
                row["layer"],
                row["item"],
                row["count"],
                row["length"],
                row["area"],
                row["attributes"],
            ]
        )
    for row in table:
        for i, v in enumerate(row):
            if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                row[i] = "'" + v
    if suffix == ".csv":
        csvfile = io.StringIO(newline="")
        csv.writer(csvfile).writerows(table)
        return csvfile.getvalue().encode("utf-8-sig")
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Metraj" if tr else "Takeoff"
    sheet.freeze_panes = "D2"
    sheet.sheet_view.showGridLines = False
    for row in table:
        sheet.append(row)
    if len(table) == 1:
        sheet.append(["", "", "", 0, 0, 0, ""])
    n = sheet.max_row
    sheet.auto_filter.ref = f"A1:G{n}"
    for category in ("boundary", "hatch", "linear", "block"):
        name = names[category] if tr else category
        sheet.append(
            [("Toplam" if tr else "Subtotal"), "", name]
            + [f"=SUMIF($A$2:$A${n},C{sheet.max_row + 1},{c}2:{c}{n})" for c in "DEF"]
        )
    for row in sheet.iter_rows():
        idx = row[0].row
        head = idx == 1
        footer = idx > n
        sheet.row_dimensions[idx].height = 27 if head else 21
        for cell in row:
            cell.font = Font(
                name="Calibri", size=11, bold=head or footer, color="FFFFFF" if head else "113348"
            )
            bg = (
                "133C59" if head else "BDE6DD" if footer else "EAF3F7" if idx % 2 == 0 else "FFFFFF"
            )
            cell.fill = PatternFill("solid", fgColor=bg)
            cell.alignment = Alignment(
                vertical="center",
                indent=1,
                horizontal="right" if cell.column in (4, 5, 6) else "left",
            )
            if cell.column in (5, 6):
                cell.number_format = "#,##0.000"
    for i, vals in enumerate(zip(*table), 1):
        sheet.column_dimensions[get_column_letter(i)].width = min(
            65, max(14, max(len(str(v)) for v in vals) + 6)
        )
    sheet.print_title_rows = "1:1"
    if report.get("rooms"):
        _room_sheet(wb, report["rooms"], tr)
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()
