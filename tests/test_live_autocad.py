import io
from pathlib import Path

import ezdxf
import pymupdf
import pytest
from fake_autocad import Application

from insaat_autocad_mcp.aec.plan_builder import build_plan
from insaat_autocad_mcp.aec.sheets import create_sheet, page_size, pdf
from insaat_autocad_mcp.backends.com_backend import ComBackend
from insaat_autocad_mcp.backends.entities import PARAMS, entity

LINE = {"action": "create_line", "start": [0, 0], "end": [1000, 0]}


@pytest.fixture
def live(router, tmp_path, monkeypatch):
    path = tmp_path / "office.dwg"
    path.write_bytes(b"AC1032 saved")
    engine = ComBackend(router.ws, Application(path))
    monkeypatch.setattr(engine, "_array", tuple)
    monkeypatch.setattr(engine, "_objects", tuple)
    engine.file, engine.doc = path, engine.app.ActiveDocument
    engine.items = engine.doc.ModelSpace.items
    return engine


def test_live_batch_draws_everything_in_one_undo(live):
    result = live.execute(
        live.file,
        [
            {**LINE, "layer": "A-NEW", "color": 3},
            {"action": "create_rectangle", "start": [0, 0], "end": [400, 300]},
            {"action": "create_polyline", "points": [[0, 0, 0.5], [9, 9, 0]], "bulges": True},
            {"action": "create_mtext", "insert": [0, 0], "text": "Salon", "height": 200},
            {
                "action": "create_hatch",
                "loops": [
                    [[0, 0], [9, 0], [9, 9], [0, 9]],
                    [[2, 2], [4, 2], [4, 4]],
                    [[20, 0], [29, 0], [29, 9]],
                ],
            },
            {
                "action": "create_blockref",
                "name": "TITLE",
                "insert": [0, 0],
                "attributes": {"rev": "R1"},
            },
            {"action": "copy", "handle": "$1", "delta": [0, 500]},
            {"action": "update", "handle": "$7", "changes": {"layer": "A-WALL", "end": [5, 5]}},
            {"action": "mirror", "handle": "$2", "axis": "y"},
            {"action": "rotate", "handle": "$2", "angle": 90},
        ],
    )
    assert live.doc.undo == ["start", "end"] and result.new_layers == ["A-NEW"]
    line, _, mtext, hatch, block, copy, mirrored = live.items
    assert (line.Layer, line.Color, copy.Layer, copy.EndPoint) == ("A-NEW", 3, "A-WALL", (5, 5, 0))
    assert mtext.Height == 200 and block.GetAttributes()[1].TextString == "R1"
    # The outlines that define a hatch are removed again, and only the nested loop is a hole.
    loops = [name for name, *_ in hatch.calls]
    assert loops == ["AppendOuterLoop", "AppendInnerLoop", "AppendOuterLoop", "Evaluate"]
    assert [c[0] for c in mirrored.calls] == ["Mirror", "Rotate"]
    assert result.created[1] == line.Handle and result.created[2] == mirrored.Handle


def test_live_steps_continue_without_saving_but_protect_other_work(live):
    first = live.execute(live.file, [LINE])
    assert not live.doc.Saved
    assert live.execute(live.file, [LINE]).backup == first.backup
    assert Path(first.backup).read_bytes() == b"AC1032 saved"
    live.file.write_bytes(b"AC1032 saved again")
    with pytest.raises(ValueError, match="Save the drawing first"):
        live.execute(live.file, [LINE])
    live.doc.Saved = True
    assert live.execute(live.file, [LINE]).backup != first.backup
    live.doc.ReadOnly = True
    with pytest.raises(ValueError, match="colleague"):
        live.execute(live.file, [LINE])


def test_a_failed_live_batch_cleans_up_or_says_what_to_do(live):
    bad = {"action": "create_circle", "center": [0, 0], "radius": 13}
    with pytest.raises(RuntimeError, match=r"Step 2 failed.*added was removed"):
        live.execute(live.file, [{**LINE, "layer": "A-NEW"}, bad])
    assert not live.items and "a-new" not in live.doc.Layers.rows
    handle = live.execute(live.file, [LINE]).created[1]
    with pytest.raises(RuntimeError, match="press Undo once"):
        live.execute(live.file, [{"action": "move", "handle": handle, "delta": [1, 1]}, bad])


@pytest.mark.parametrize(
    "op,message",
    [
        ({"action": "erase", "handle": "$2"}, "earlier step"),
        ({"action": "erase", "handle": "FFFF"}, "No object FFFF"),
        ({"action": "update", "handle": "$1", "changes": {"linetype": "NONE"}}, "linetype"),
        ({"action": "create_blockref", "name": "NONE", "insert": [0, 0]}, "Unknown block"),
        ({"action": "create_polyline", "points": [[0, 0]]}, "two vertices"),
        ({"action": "offset", "handle": "$1", "distance": 5}, "DXF working copy"),
        ({**LINE, "layer": "LOCKED"}, "Unlock"),
    ],
)
def test_live_refuses_before_touching_the_drawing(live, op, message):
    live.doc.Layers.Add("LOCKED").Lock = True
    with pytest.raises(ValueError, match=f"Step 2 .*{message}"):
        live.execute(live.file, [LINE, op])
    assert not live.items and not live.doc.undo


def test_live_change_must_suit_the_object(live):
    handle = live.execute(live.file, [LINE]).created[1]
    with pytest.raises(ValueError, match="no radius"):
        live.execute(live.file, [{"action": "update", "handle": handle, "changes": {"radius": 5}}])


def test_live_dimension_uses_a_readable_office_style(live):
    dim = {"action": "create_dimension", "start": [0, 0], "end": [0, 4400], "base": [-900, 0]}
    live.execute(live.file, [dim, {**dim, "style": "OFIS"}])
    own, office = live.items
    assert own.values["angle"] == pytest.approx(1.5708, abs=1e-4)
    assert own.ScaleFactor * own.TextHeight == 250 and own.LinearScaleFactor == 1
    assert office.StyleName == "OFIS" and office.ScaleFactor is None
    live.doc.variables["DIMSCALE"] = 100.0
    live.execute(live.file, [dim])
    assert live.items[-1].ScaleFactor is None


def test_live_sheet_and_plot(live, tmp_path):
    spec = {
        "name": "A-101",
        "paper": "A3",
        "title_block": "TITLE",
        "attributes": {"SHEET": "A-101"},
    }
    report = live.create_sheet(live.file, spec)
    assert report["scale"] == "1:50" and live.doc.ActiveLayout.Name == "Model"
    view, title = live.doc.PaperSpace.items
    assert (view.CustomScale, view.DisplayLocked) == (1 / 50, True)
    assert view.Target == (6000, 4500, 0) and title.GetAttributes()[0].TextString == "A-101"
    assert live.doc.Layouts.Item("A-101").custom == (1.0, 1.0)
    assert live.doc.variables["LAYOUTCREATEVIEWPORT"] == 1
    data, meta = live.plot(live.file, "a-101")
    assert meta["size_mm"] == pytest.approx([420, 297], abs=1) and "warning" not in meta
    assert page_size(data) == meta["size_mm"] and live.doc.variables["BACKGROUNDPLOT"] == 2
    live.doc.Plot.page = (297, 210)
    assert "scale may be wrong" in live.plot(live.file, "A-101")[1]["warning"]
    with pytest.raises(ValueError, match="already exists"):
        live.create_sheet(live.file, spec)
    with pytest.raises(ValueError, match="no A1 paper"):
        live.create_sheet(live.file, {"name": "A-102", "paper": "A1"})
    assert "a-102" not in live.doc.Layouts.rows
    with pytest.raises(ValueError, match="Old sheet, A-101"):
        live.plot(live.file, "Model")


def test_live_handles_are_verified(live):
    handle = live.execute(live.file, [{**LINE, "layer": "A-WALL"}]).created[1]
    live.verify(live.file, [{"handle": handle, "layer": "a-wall"}])
    for wrong in ({"handle": handle, "layer": "A-DOOR"}, {"handle": "FFFF", "layer": "A-WALL"}):
        with pytest.raises(RuntimeError, match="numbered"):
            live.verify(live.file, [wrong])


def test_every_file_action_is_live_or_explained(live):
    for action in set(PARAMS) - {"list", "get", "modify_where"}:
        op = {"action": action, "handle": "$1", "other": "$1", "distance": 1, "radius": 1}
        op = {k: v for k, v in op.items() if k == "action" or k in sum(PARAMS[action], ())}
        try:
            live.execute(live.file, [LINE, op])
        except ValueError as exc:
            assert "missing" in str(exc) or "DXF working copy" in str(exc)


def test_file_batch_can_use_objects_it_made(engine):
    result = engine.execute(
        None,
        [
            LINE,
            {"action": "copy", "handle": "$1", "delta": [0, 200]},
            {"action": "update", "handle": "$2", "changes": {"color": 5}},
        ],
    )
    assert set(result.created) == {1, 2}
    assert entity(engine.doc, "get", {"handle": result.created[2]})["color"] == 5
    with pytest.raises(ValueError, match="Step 1 .*earlier step"):
        engine.execute(None, [{"action": "erase", "handle": "$1"}])


def test_list_one_area(engine):
    engine.execute(None, [LINE, {**LINE, "start": [0, 9000], "end": [1000, 9000]}])
    found = entity(engine.doc, "list", {"where": {"type": "LINE", "bbox": [-1, -1, 50, 50]}})
    assert found["total"] == 1 and found["entities"][0]["start"][1] == 0
    with pytest.raises(ValueError, match="xmin"):
        entity(engine.doc, "list", {"where": {"bbox": [5, 5, 0, 0]}})


def wall_length(data):
    """The longest horizontal wall piece, in millimetres on paper."""
    with pymupdf.open(stream=data) as file:
        page = file[0]
        assert page.rect.width * 25.4 / 72 == pytest.approx(420, abs=0.4)
        return {
            round((i[2].x - i[1].x) * 25.4 / 72, 1)
            for d in page.get_drawings()
            for i in d["items"]
            if i[0] == "l" and abs(i[1].y - i[2].y) < 0.01
        }


@pytest.mark.parametrize("code", [4, 6])
def test_pdf_is_true_to_scale(code):
    doc = ezdxf.new(units=code)
    k = 1 if code == 4 else 0.001
    m = doc.modelspace()
    m.add_line((0, 0), (10000 * k, 0))
    m.add_line((0, 0), (0, 8000 * k))
    spec = {"paper": "A3", "scale": 50}
    assert 200.0 == pytest.approx(max(wall_length(pdf(doc, spec=spec)[0])), abs=0.2)
    create_sheet(doc, {**spec, "name": "A-101"})
    text = io.StringIO()
    doc.write(text)
    again = ezdxf.read(io.StringIO(text.getvalue()))
    data, meta = pdf(again, layout="a-101")
    assert 200.0 == pytest.approx(max(wall_length(data)), abs=0.2) and meta["sheet"] == "A-101"


def test_sheet_says_what_fits():
    doc = build_plan()
    with pytest.raises(ValueError, match=r"At 1:20 .*1:50 fits"):
        create_sheet(doc, {"name": "S", "scale": 20})
    assert create_sheet(doc, {"name": "S", "scale": 20, "center": [3000, 2000]})["scale"] == "1:20"
    for bad, message in [
        ({"name": "S"}, "already exists"),
        ({"name": "a/b"}, "special"),
        ({"name": "T", "paper": "A9"}, "A4"),
        ({"name": "T", "title_block": "NONE"}, "title block"),
        (
            {"name": "T", "title_block": "INSAAT_TITLE", "attributes": {"SHET": 1}},
            "no attribute SHET",
        ),
        ({"name": "T", "scael": 5}, "'scale'"),
    ]:
        with pytest.raises(ValueError, match=message):
            create_sheet(doc, bad)
    doc.units = 0
    with pytest.raises(ValueError, match="unit"):
        create_sheet(doc, {"name": "T"})


async def test_reviewer_agent_can_only_read(router):
    import json

    from insaat_autocad_mcp.server import create_server

    root = Path(__file__).resolve().parents[1] / "claude_workspace_template"
    server = next(iter(json.loads((root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]))
    head = (root / ".claude/agents/drawing-reviewer.md").read_text(encoding="utf-8").split("---")[1]
    line = next(x for x in head.splitlines() if x.startswith("tools: "))
    allowed = set(line.removeprefix("tools: ").split(", ")) - {"Read"}
    tools = await create_server(router.ws.config).list_tools()
    safe = {f"mcp__{server}__{t.name}" for t in tools if t.annotations.read_only_hint}
    assert allowed and allowed <= safe
