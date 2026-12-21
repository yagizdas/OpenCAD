import json
import math
import os

import ezdxf
import pytest
from ezdxf.math import Matrix44

from insaat_autocad_mcp.aec.plan_builder import build_plan, villa
from insaat_autocad_mcp.aec.report import page
from insaat_autocad_mcp.aec.rooms import (
    _number,
    compare_rooms,
    detect_rooms,
    role,
    set_units,
)
from insaat_autocad_mcp.config import Config
from insaat_autocad_mcp.inbox import bring
from insaat_autocad_mcp.security import Workspace

AREAS = [15.64, 19.32, 21.76, 26.88]


def walls_only(spec=None, lang="tr"):
    """The plan an office sends: walls and symbols, nobody drew room outlines."""
    doc = build_plan(spec, lang)
    for e in list(doc.modelspace().query("LWPOLYLINE")):
        doc.modelspace().delete_entity(e)
    return doc


def areas(found):
    return sorted(round(r["area"], 2) for r in found["rooms"])


def test_drawn_outlines_and_walls_agree():
    drawn, walls = detect_rooms(build_plan(lang="tr"), "tr"), detect_rooms(walls_only(), "tr")
    assert areas(drawn) == areas(walls) == AREAS
    assert {r["source"] for r in drawn["rooms"]} == {"boundary"}
    assert {r["source"] for r in walls["rooms"]} == {"walls"}
    assert {r["name"] for r in walls["rooms"]} == {"Salon", "Mutfak", "Yatak odası", "Çalışma"}
    assert walls["to_check"] == 0 and not walls["warnings"]
    kinds = [o["kind"] for o in walls["openings"]]
    assert kinds.count("door") == 4 and kinds.count("window") == 4
    assert max(o["width"] for o in walls["openings"]) == pytest.approx(2.2)


def test_rotated_metre_drawing_at_survey_coordinates():
    doc = walls_only()
    move = (
        Matrix44.scale(0.001, 0.001, 0.001)
        @ Matrix44.z_rotate(math.radians(27))
        @ Matrix44.translate(486000, 4420000, 0)
    )
    for e in list(doc.modelspace()):
        if e.dxftype() == "INSERT":
            doc.modelspace().delete_entity(e)
        else:
            e.transform(move)
    doc.units = ezdxf.units.M
    found = detect_rooms(doc, "tr")
    assert areas(found) == pytest.approx(AREAS, abs=0.03)
    assert found["rooms"][0]["points"][0][0] == pytest.approx(486000, abs=50)


def test_missing_door_symbol_is_closed_but_flagged():
    doc = walls_only()
    m = doc.modelspace()
    for e in list(m.query("ARC")) + list(m.query('LINE[layer=="A-KAPI"]')):
        m.delete_entity(e)
    found = detect_rooms(doc, "tr")
    assert areas(found) == AREAS
    assert found["to_check"] == 4 and "tahminen" in found["rooms"][0]["checks"][0]


def test_wrong_written_area_and_two_plans_on_a_sheet():
    doc = walls_only()
    m = doc.modelspace()
    for e in list(m):
        if e.dxftype() in ("LINE", "ARC", "TEXT"):
            twin = e.copy()
            m.add_entity(twin)
            twin.translate(40000, 0, 0)
    label = next(e for e in m.query("TEXT") if e.dxf.text.startswith("26.88"))
    label.dxf.text = "31,50 m²"
    found = detect_rooms(doc, "tr")
    assert areas(found) == sorted(AREAS * 2)
    flagged = [r for r in found["rooms"] if r["checks"]]
    assert len(flagged) == 1 and "31.5" in flagged[0]["checks"][0]


def test_unknown_layers_are_named_and_can_be_chosen():
    doc = walls_only()
    doc.layers.get("A-DUVAR").rename("KATMAN7")
    found = detect_rooms(doc, "en")
    assert not found["rooms"] and "KATMAN7" in found["warnings"][0]
    assert areas(detect_rooms(doc, "en", ["katman7"])) == AREAS
    assert role("İÇ DUVAR") == "wall" and role("DUVAR-YAZI") is None
    assert role("KAPI") == "door" and role("Katman") is None
    assert [_number(x) for x in ("26,88", "26.88", "1.234,50", "1,234.50")] == [
        26.88,
        26.88,
        1234.5,
        1234.5,
    ]


def test_revision_report():
    spec = villa("tr")
    spec["rooms"][0]["width"] = spec["rooms"][2]["width"] = 7000
    for i in (1, 3):
        spec["rooms"][i]["x"] = 7000
    spec["rooms"][3]["name"] = "Ofis </script><b>"
    spec["openings"].pop()
    before, after = walls_only(), walls_only(spec)
    old, new = detect_rooms(before, "tr"), detect_rooms(after, "tr")
    diff = compare_rooms(old, new)
    kinds = {c["name"]: c for c in diff["changes"]}
    assert kinds["Salon"]["delta"] == pytest.approx(0.4 * 4.2, abs=0.01)
    assert kinds["Yatak odası"]["change"] == "changed" and diff["unchanged"] == 1
    assert diff["openings"]["window"] == {"old": 4, "new": 3}
    assert compare_rooms(old, old)["changes"] == []
    html = page(after, new, "yeni.dxf", "tr", (before, old, "eski.dxf", diff)).decode()
    data = json.loads(html.split("const D=", 1)[1].split(";\n", 1)[0])
    assert len(data["old"]["rooms"]) == 4 and data["diff"]["changes"]
    assert html.count("</script>") == 1 and "@DATA@" not in html
    for room in data["plan"]["rooms"]:
        assert all(0 <= x <= 1000 and 0 <= y <= 750 for loop in room["loops"] for x, y in loop)


def test_import_copies_chat_files_only_from_known_places(tmp_path):
    root, downloads, private = (tmp_path / n for n in ("project", "Downloads", "private"))
    for folder in (root, downloads / "chat", private):
        folder.mkdir(parents=True)
    ws = Workspace(Config((root.resolve(),)))
    places = [downloads.resolve()]
    old, new = downloads / "Kat Planı.dxf", downloads / "chat" / "kat planı.DXF"
    old.write_text("old")
    os.utime(old, (1, 1))
    new.write_text("new")
    first = bring(ws, "Kat Planı.dxf", places)
    target = root / "Drawings"
    assert first["copied"] and "2 files" in first["note"]
    assert [p.read_text() for p in target.iterdir()] == ["new"] and new.exists()
    assert bring(ws, "Kat Planı.dxf", places)["path"] == first["path"]
    assert bring(ws, str(old), places)["path"] != first["path"]
    (private / "secret.dxf").write_text("x")
    (downloads / "notes.txt").write_text("x")
    (downloads / "link.dxf").symlink_to(private / "secret.dxf")
    for bad in (str(private / "secret.dxf"), "secret.dxf", "link.dxf", "notes.txt", "none.dwg"):
        with pytest.raises(ValueError):
            bring(ws, bad, places)


def test_missing_unit_is_suggested_then_confirmed():
    doc = walls_only()
    for e in list(doc.modelspace()):
        e.transform(Matrix44.scale(0.1, 0.1, 0.1))
    doc.units = 0
    with pytest.raises(ValueError, match="centimetres.*drawing_units=5"):
        set_units(doc)
    set_units(doc, 5)
    assert areas(detect_rooms(doc)) == AREAS
