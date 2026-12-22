import json
import os

import ezdxf
import pymupdf
import pytest

from insaat_autocad_mcp.aec import project as module
from insaat_autocad_mcp.aec.plan_builder import build_plan, villa
from insaat_autocad_mcp.aec.project import project


@pytest.fixture
def office(router, tmp_path):
    ws = router.ws
    (tmp_path / "Mimari").mkdir()
    (tmp_path / "Eski").mkdir()
    plan = {**villa("tr"), "sheet": "A-101", "revision": "R2"}
    build_plan(plan, "tr").saveas(tmp_path / "Mimari" / "zemin.dxf")
    build_plan({**plan, "revision": "R1"}, "tr").saveas(tmp_path / "Eski" / "zemin.dxf")
    os.utime(tmp_path / "Eski" / "zemin.dxf", (1e9, 1e9))
    site = ezdxf.new(units=4)
    site.modelspace().add_text("VAZİYET PLANI", height=200)
    site.add_xref_def("..\\Mimari\\zemin.dxf", "PLAN")
    site.add_xref_def("C:\\Kayip\\zemin2.dwg", "LOST")
    site.saveas(tmp_path / "Mimari" / "vaziyet.dxf")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((50, 50), "Kapi listesi")
        pdf.save(tmp_path / "liste.pdf")
    (tmp_path / "bozuk.dxf").write_text("not a drawing")
    (tmp_path / ".cad_backups").mkdir()
    build_plan(plan, "tr").saveas(tmp_path / ".cad_backups" / "old.dxf")
    calls = []

    def read(file):
        calls.append(file.name)
        return router.files.load(file)

    def run(**kwargs):
        return project(ws, read, "tr", **kwargs)

    run.calls, run.root = calls, tmp_path
    return run


def test_map_shows_sheets_copies_and_lost_references(office):
    result = office()
    assert result["files_read"] == 5 and result["pending"] == 0
    rows = {r["file"]: r for r in result["files"]}
    assert rows["Mimari/zemin.dxf"]["sheets"] == ["A-101 R2"]
    assert rows["Mimari/zemin.dxf"]["room_area_m2"] == 83.6 and rows["liste.pdf"]["pages"] == 1
    assert [u["file"] for u in result["unreadable"]] == ["bozuk.dxf"]
    (sheet,) = result["sheets_in_several_files"]
    assert [c["revision"] for c in sheet["copies"]] == ["R2", "R1"]
    assert [m["xref"] for m in result["missing_xrefs"]] == ["C:\\Kayip\\zemin2.dwg"]


def test_search_ignores_case_and_turkish_letters(office):
    def files(query):
        return {h["file"] for h in office(query=query)["results"]}

    both = {"Mimari/zemin.dxf", "Eski/zemin.dxf"}
    assert files("YATAK ODASI") == files("yatak odası") == both
    assert files("vaziyet planı") == {"Mimari/vaziyet.dxf"}
    assert files("kapı") == {"liste.pdf"} and files("a-101") == both
    assert files("yok böyle") == set()
    assert {h["file"] for h in office(query="mutfak", folder="Mimari")["results"]} == {
        "Mimari/zemin.dxf"
    }


def test_only_changed_files_are_read_again(office):
    office()
    office.calls.clear()
    office()
    assert not office.calls
    doc = ezdxf.new(units=4)
    doc.modelspace().add_text("Yeni not", height=100)
    doc.saveas(office.root / "Mimari" / "vaziyet.dxf")
    (office.root / "liste.pdf").unlink()
    result = office(query="yeni not")
    assert office.calls == ["vaziyet.dxf"] and result["found"] == 1
    assert "liste.pdf" not in {r["file"] for r in office()["files"]}
    # Looking at one folder must not forget the others.
    office(folder="Eski")
    office.calls.clear()
    assert office()["files_read"] == 4 and not office.calls


def test_long_projects_continue_and_never_answer_from_old_content(office, monkeypatch):
    office()
    doc = ezdxf.new(units=4)
    doc.saveas(office.root / "Mimari" / "zemin.dxf")
    clock = iter(range(0, 1000, 30))
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    result = office(query="mutfak")
    assert result["pending"] == 1 and "Call again" in result["next"]
    assert [h["file"] for h in result["results"]] == ["Eski/zemin.dxf"]
    monkeypatch.undo()
    assert office()["pending"] == 0


def test_index_stays_in_the_project_and_survives_damage(office):
    with pytest.raises(ValueError, match="inside the project"):
        office(folder="..")
    office()
    (index,) = (office.root / ".cad_index").iterdir()
    assert json.loads(index.read_text(encoding="utf-8"))["files"]
    index.write_text("{broken")
    assert office()["files_read"] == 5


def test_unreadable_files_are_tried_again_later(office, monkeypatch):
    office()
    office.calls.clear()
    office()
    assert not office.calls
    monkeypatch.setattr(module, "RETRY", 0)
    office()
    assert office.calls == ["bozuk.dxf"]
