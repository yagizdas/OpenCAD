import io
import math

import ezdxf
import pytest
from openpyxl import load_workbook
from PIL import Image, ImageChops

from insaat_autocad_mcp.aec.catalog import catalog
from insaat_autocad_mcp.aec.critique import critique, inspect_drawing
from insaat_autocad_mcp.aec.plan_builder import build_plan, villa
from insaat_autocad_mcp.aec.renderer import render
from insaat_autocad_mcp.aec.takeoff import export, takeoff


@pytest.mark.parametrize(
    "lang,layer,heading", [("en", "A-AREA", "Area (m²)"), ("tr", "A-ODA", "Alan (m²)")]
)
def test_plan_excel_png_and_undo(engine, lang, layer, heading):
    result = engine.plan(build_plan(lang=lang), "job.dxf")
    assert result["checkpoint"] and result["backup"]
    doc = engine.load("job.dxf")
    assert critique(doc)["ok"]
    info = inspect_drawing(doc)
    assert {e["layer"] for e in info["boundaries"]} == {layer}
    assert info["counts"]["ARC"] == 4 and len(info["boundaries"]) == 4
    assert info["title_blocks"][0]["attributes"]["SHEET"] == "A-101"
    png, meta = render(doc, theme="dark" if lang == "tr" else "light")
    image = Image.open(io.BytesIO(png)).convert("RGB")
    assert image.width >= 1500 and meta["entity_count"] == len(doc.modelspace())
    assert ImageChops.difference(
        image, Image.new("RGB", image.size, image.getpixel((0, 0)))
    ).getbbox()
    cropped, _ = render(doc, bbox=[0, 0, 6000, 4000])
    assert png != cropped and cropped.startswith(b"\x89PNG")
    t = takeoff(doc)
    assert t["boundary_area"] == pytest.approx(6.4 * 4.2 + 4.6 * 4.2 + 6.4 * 3.4 + 4.6 * 3.4)
    assert t["rows"][0]["count"] == 1 and "PROJECT" in t["rows"][0]["attributes"]
    sheet = load_workbook(io.BytesIO(export(t, lang=lang))).active
    assert sheet["F1"].value == heading and sheet["F1"].font.bold
    assert sheet["F3"].value == 83.6 and sheet["D3"].value == 4
    n = sheet.max_row - 4
    assert sheet[f"F{n + 1}"].value == f"=SUMIF($A$2:$A${n},C{n + 1},F2:F{n})"
    assert sheet.freeze_panes == "D2"
    assert heading in export(t, ".csv", lang).decode("utf-8-sig")
    engine.history("undo")
    assert len(engine.doc.modelspace()) == 0


def test_islands_imperial_bulges():
    doc = ezdxf.new(units=ezdxf.units.FT)
    m = doc.modelspace()
    hatch = m.add_hatch()
    for a, b in [(0, 10), (2, 6), (3, 4)]:
        points = [(a, a), (b, a), (b, b), (a, b)]
        m.add_lwpolyline(points, close=True)
        hatch.paths.add_polyline_path(points, is_closed=True)
    out = takeoff(doc, "imperial")
    assert out["boundary_area"] == out["hatch_area"] == 85
    assert takeoff(doc)["boundary_area"] == pytest.approx(85 * 0.3048**2)
    m.add_lwpolyline([(20, 0, 1), (22, 0, 1)], format="xyb", close=True)
    assert takeoff(doc, "imperial")["boundary_area"] == pytest.approx(85 + math.pi)


def test_checks_and_dimension_truth():
    doc = ezdxf.new(setup=True, units=0)
    m = doc.modelspace()
    m.add_line((1, 2), (1, 2))
    m.add_line((1, 2), (3, 4))
    m.add_line((3, 4), (1, 2))
    m.add_lwpolyline([(0, 0), (1, 0), (1, 1)], dxfattribs={"layer": "A-ROOM"})
    for text in ("label", "second"):
        m.add_text(text, height=1).set_placement((0, 0))
    dim = m.add_linear_dim(base=(0, 5), p1=(0, 0), p2=(20, 0), text="100")
    dim.render()
    assert {
        "text_collision",
        "dimension_mismatch",
        "duplicate_segment",
        "layer_0",
        "zero_length",
        "unclosed_room",
        "unit_mismatch",
    } <= critique(doc, 4)["counts"].keys()
    with pytest.raises(ValueError, match="units"):
        takeoff(doc)


def test_custom_shape_and_invalid_openings():
    plan = {
        "walls": [
            {
                "id": "outer",
                "axis": [[0, 0], [4000, 0], [4000, 3000], [0, 3000]],
                "closed": True,
                "thickness": 200,
            }
        ],
        "rooms": [{"name": "Room", "at": [2000, 1500]}],
    }
    assert takeoff(build_plan(plan))["boundary_area"] == 10.64
    spec = villa()
    spec["openings"][0]["width"] = 10000
    with pytest.raises(ValueError, match="outside"):
        build_plan(spec)


def test_catalog_is_read_only_until_applied(engine):
    engine.plan(build_plan(), "job.dxf")
    plan = catalog(
        engine.doc, "invoke", "batch_titleblock_update", {"attributes": {"REV": "R2"}}, "en"
    )
    assert (
        catalog(engine.doc, "invoke", "sheet_index", {}, "en")["rows"][0]["attributes"]["REV"]
        == "R0"
    )
    engine.execute(None, plan["operations"])
    assert (
        catalog(engine.doc, "invoke", "sheet_index", {}, "en")["rows"][0]["attributes"]["REV"]
        == "R2"
    )
    for query, options in [
        ("revision_cloud", {"bbox": [0, 0, 500, 700]}),
        ("mep_route", {"points": [[0, 0], [10, 10]]}),
        ("pid_valve", {"width": 50, "center": [200, 30]}),
    ]:
        draft = catalog(None, "invoke", query, options, "en")
        engine.execute(None, draft["operations"])
    assert engine.doc.modelspace().query('LWPOLYLINE[layer=="A-ANNO-REVS"]')[0].has_arc
