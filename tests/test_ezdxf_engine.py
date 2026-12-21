from pathlib import Path

import ezdxf
import pytest

from insaat_autocad_mcp.aec.standards import standardize
from insaat_autocad_mcp.backends import ezdxf_backend
from insaat_autocad_mcp.backends.entities import entity

LINE = {"action": "create_line", "start": [0, 0], "end": [1000, 0], "layer": "WALLS"}


def test_crud_persistence_and_history(engine):
    original = engine.path.read_bytes()
    result = engine.execute(None, [LINE])
    assert Path(result.backup).read_bytes() == original
    h = engine.doc.modelspace()[0].dxf.handle
    engine.execute(None, [{"action": "move", "handle": h, "delta": [1, 4]}])
    assert entity(engine.doc, "get", {"handle": h})["start"] == [1, 4, 0]
    engine.history("undo")
    assert entity(engine.doc, "get", {"handle": h})["start"] == [0, 0, 0]
    engine.history("redo")
    assert entity(engine.doc, "get", {"handle": h})["start"] == [1, 4, 0]
    checkpoint = engine.history("checkpoint_create")["checkpoint"]
    engine.execute(None, [{"action": "erase", "handle": h}])
    assert not list(engine.doc.modelspace())
    engine.history("checkpoint_restore", checkpoint)
    assert ezdxf.readfile(engine.path).modelspace()[0].dxf.start == (1, 4, 0)
    engine.execute(None, [{"action": "update", "handle": h, "changes": {"color": 4}}])
    assert entity(engine.doc, "list", {"where": {"color": 4}})["total"] == 1
    engine.save("other.dxf", copy=True)
    assert engine.path.name == "job.dxf"
    assert engine.load("other.dxf").modelspace()[0].dxf.color == 4


def test_atomic_batch_and_stale_file(engine):
    original = engine.path.read_bytes()
    with pytest.raises(ValueError):
        engine.execute(None, [LINE, {"action": "erase", "handle": "DEAD"}])
    assert engine.path.read_bytes() == original and not engine.doc.modelspace()
    engine.path.write_bytes(b"edited outside")
    with pytest.raises(ValueError, match="changed on disk"):
        engine.execute(None, [LINE])
    assert engine.path.read_bytes() == b"edited outside"


def test_layer_mapping_preview_apply_and_lock(engine):
    engine.execute(None, [LINE])
    before = engine.path.read_bytes()
    plan = standardize(engine.doc, "TR_INSAAT")
    assert plan["mapping"]["WALLS"] == "A-DUVAR" and plan["affected"] == 1
    assert "WALLS" in engine.doc.layers and engine.path.read_bytes() == before
    engine.change(lambda doc: standardize(doc, "TR_INSAAT", dry_run=False))
    assert engine.read("job.dxf").modelspace()[0].dxf.layer == "A-DUVAR"
    engine.change(lambda doc: standardize(doc, "AIA", dry_run=False))
    engine.change(lambda doc: standardize(doc, action="lock", layer="A-WALL", dry_run=False))
    with pytest.raises(ValueError, match="Unlock"):
        engine.execute(None, [dict(LINE, layer="A-WALL")])
    engine.change(lambda doc: standardize(doc, action="unlock", layer="A-WALL", dry_run=False))
    engine.execute(None, [dict(LINE, layer="OTHER")])
    engine.change(lambda doc: standardize(doc, mapping={"OTHER": "A-WALL"}, dry_run=False))
    assert all(e.dxf.layer == "A-WALL" for e in engine.doc.modelspace())


def test_2d_transforms(engine):
    engine.execute(None, [LINE, dict(LINE, end=[0, 1000])])
    a, b = [e.dxf.handle for e in engine.doc.modelspace()]
    engine.execute(None, [{"action": "fillet", "handle": a, "other": b, "radius": 100}])
    arc = engine.doc.modelspace().query("ARC")[0]
    assert arc.dxf.center.isclose((100, 100))
    assert engine.doc.modelspace()[0].dxf.start.isclose((100, 0))
    engine.execute(
        None,
        [
            {"action": "copy", "handle": b, "delta": [1, 1]},
            {"action": "offset", "handle": a, "distance": 50},
            {"action": "scale", "handle": a, "factor": 2},
            {"action": "rotate", "handle": a, "angle": 90},
            {"action": "mirror", "handle": a, "axis": "x"},
        ],
    )
    assert len(engine.doc.modelspace()) == 5
    assert engine.doc.modelspace()[0].dxf.end.isclose((0, -2000), abs_tol=1e-8)
    preview = engine.change(
        lambda d: entity(
            d, "modify_where", {"where": {"type": "LINE"}, "changes": {"color": 1}}, True
        ),
        dry_run=True,
    )
    assert preview["result"]["matched"] == 4
    assert all(e.dxf.color != 1 for e in engine.doc.modelspace())


def test_real_dwg_required(engine, monkeypatch):
    monkeypatch.setattr(ezdxf_backend, "oda_executable", lambda: None)
    with pytest.raises(RuntimeError, match="ODA"):
        engine.save("job.dwg", copy=True)
    assert not engine.path.with_suffix(".dwg").exists()


def test_oda_isolated_exchange(engine, monkeypatch):
    calls = []

    def converter(args, **kw):
        calls.append(args[4])
        assert kw["check"] and args[-1] in ("job.dxf", "job.dwg")
        assert Path(args[1]) != engine.path.parent
        target = Path(args[2])
        if args[4] == "DWG":
            (target / "job.dwg").write_bytes(b"AC1032test")
        else:
            ezdxf.new().saveas(target / "job.dxf")

    monkeypatch.setattr(ezdxf_backend, "oda_executable", lambda: "converter")
    monkeypatch.setattr(ezdxf_backend.subprocess, "run", converter)
    engine.save("converted.dwg", copy=True)
    assert engine.load("converted.dwg").dxfversion
    assert calls == ["DWG", "DXF"]


def test_unsaved_edits_are_protected(router):
    engine = router.files
    engine.activate(new=True)
    engine.execute(None, [LINE])
    with pytest.raises(ValueError, match="Save"):
        engine.activate("new.dxf", new=True)
    engine.save("saved.dxf")
    engine.activate("new.dxf", new=True)
    assert len(engine.load("saved.dxf").modelspace()) == 1


def test_hundred_operation_batch_has_one_restore_point(engine):
    result = engine.execute(None, [dict(LINE, start=[0, i], end=[1000, i]) for i in range(100)])
    assert result.changed == len(engine.doc.modelspace()) == 100
    assert len(list((engine.path.parent / ".cad_backups").glob("*.dxf"))) == 1
    assert len(engine.undo) == 1
    engine.history("checkpoint_restore", result.checkpoint)
    assert len(engine.load("job.dxf").modelspace()) == 0
