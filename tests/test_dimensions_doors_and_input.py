import copy

import ezdxf
import pytest
from ezdxf import bbox
from mcp.server.mcpserver.exceptions import ToolError

from insaat_autocad_mcp.aec.critique import critique
from insaat_autocad_mcp.aec.plan_builder import build_plan, villa
from insaat_autocad_mcp.backends.entities import PARAMS, entity
from insaat_autocad_mcp.config import Config
from insaat_autocad_mcp.server import create_server

FLAT = {
    "walls": [
        {
            "id": "ext",
            "axis": [[0, 0], [12000, 0], [12000, 9000], [0, 9000]],
            "thickness": 250,
            "closed": True,
        },
        {"id": "c1", "axis": [[0, 5200], [8000, 5200]], "thickness": 100},
        {"id": "v2", "axis": [[4000, 5200], [4000, 9000]], "thickness": 100},
        {"id": "v3", "axis": [[8000, 5200], [8000, 9000]], "thickness": 100},
    ],
    "rooms": [
        {"name": "Bed 1", "at": [2000, 7000]},
        {"name": "Bed 2", "at": [6000, 7000]},
        {"name": "Living", "at": [9000, 3000]},
    ],
    "openings": [
        {"id": "D1", "wall": "c1", "kind": "door", "offset": 1000, "width": 900},
        {"id": "D0", "wall": "ext", "kind": "door", "offset": 9000, "width": 1000},
        {"id": "W2", "wall": "ext", "kind": "window", "offset": 26000, "width": 1500},
    ],
}


def shown(doc):
    dim = doc.modelspace().query("DIMENSION")[-1]
    text = next(e for e in dim.virtual_entities() if e.dxftype() == "MTEXT")
    return text.plain_text(), text.dxf.char_height


def dimension(doc, **changes):
    entity(
        doc,
        "create_dimension",
        {"start": [0, 0], "end": [6600, 0], "base": [0, -900], **changes},
    )
    return shown(doc)


@pytest.mark.parametrize(
    "code,length,text,height",
    [(4, 6600, "6600", 250), (5, 660, "660.0", 25), (6, 6.6, "6.60", 0.25)],
)
def test_dimension_states_the_real_length_at_a_readable_size(code, length, text, height):
    doc = ezdxf.new(units=code, setup=True)
    assert dimension(doc, end=[length, 0], base=[0, -length / 8]) == (text, pytest.approx(height))
    assert not {"dimension_scale", "dimension_unreadable"} & critique(doc)["counts"].keys()
    assert dimension(doc, end=[length, 0], scale=50)[1] == pytest.approx(height / 2)


def test_dimension_keeps_the_office_style_and_infers_vertical():
    doc = ezdxf.new(units=4, setup=True)
    office = doc.dimstyles.add("OFIS").dxf
    office.dimscale, office.dimtxt = 100, 2.5
    doc.header["$DIMSTYLE"] = "OFIS"
    dimension(doc)
    assert doc.modelspace().query("DIMENSION")[0].dxf.dimstyle == "OFIS"
    assert dimension(doc, end=[0, 4400], base=[-900, 0])[0] == "4400"
    with pytest.raises(ValueError, match="measures zero"):
        dimension(doc, end=[0, 4400], angle=0)
    with pytest.raises(ValueError, match="OFIS"):
        dimension(doc, style="NONE")
    doc.units = 0
    with pytest.raises(ValueError, match="drawing_units"):
        dimension(doc, scale=100)
    assert dimension(doc, drawing_units=4) == ("6600", 250)


def test_critique_finds_the_old_unusable_dimension():
    doc = ezdxf.new(units=4, setup=True)
    doc.modelspace().add_linear_dim(base=(0, -300), p1=(0, 0), p2=(6600, 0)).render()
    counts = critique(doc)["counts"]
    assert counts["dimension_scale"] == counts["dimension_unreadable"] == 1


@pytest.mark.parametrize("boundaries", [True, False])
def test_critique_names_a_room_without_a_door(boundaries):
    def missing(spec):
        doc = build_plan(spec)
        if not boundaries:
            for e in doc.modelspace().query("LWPOLYLINE"):
                doc.modelspace().delete_entity(e)
        return [i["room"] for i in critique(doc)["issues"] if i["code"] == "room_without_door"]

    # Bed 2 has a window, which is not a way in.
    assert missing(FLAT) == ["Bed 2"]
    fixed = copy.deepcopy(FLAT)
    fixed["openings"].append(
        {"id": "D2", "wall": "c1", "kind": "door", "offset": 5000, "width": 900}
    )
    assert missing(fixed) == []
    shaft = copy.deepcopy(FLAT)
    shaft["rooms"][1]["name"] = "Tesisat Şaftı"
    assert missing(shaft) == []


def test_an_open_passage_is_a_way_in_and_no_doors_means_unknown():
    plan = copy.deepcopy(FLAT)
    plan["openings"].append(
        {"id": "P", "wall": "c1", "kind": "door", "offset": 5000, "width": 1200}
    )
    doc = build_plan(plan)
    for e in doc.modelspace().query('ARC LINE[layer=="A-DOOR"]'):
        box = bbox.extents([e])
        if box.extmin.x > 4500 and box.extmin.y > 1000:
            doc.modelspace().delete_entity(e)
    assert "room_without_door" not in critique(doc)["counts"]
    assert "room_without_door" not in critique(build_plan({**FLAT, "openings": []}))["counts"]


def test_plan_refuses_what_it_cannot_draw():
    for key in ("columns", "stairs", "dimensions"):
        with pytest.raises(ValueError, match=f"{key}.*cad_script_exec"):
            build_plan({**FLAT, key: []})
    spec = villa()
    spec["rooms"][0]["widht"] = 3
    with pytest.raises(ValueError, match=r"rooms\[0\].*widht.*'width'"):
        build_plan(spec)
    spec = villa()
    spec["openings"][0]["side"] = "up"
    with pytest.raises(ValueError, match=r"openings\[0\].*north"):
        build_plan(spec)


def test_batch_names_the_refused_step_and_changes_nothing(engine):
    line = {"action": "create_line", "start": [0, 0], "end": [9, 9]}
    before = engine.path.read_bytes()
    for bad, message in [
        ({**line, "layr": "A-WALL"}, "Step 2 .create_line.*layr.*'layer'"),
        ({"action": "create_circle", "center": [0, 0]}, "Step 2 .create_circle.*missing radius"),
        ({"action": "trim"}, "Step 2 .trim.*Unknown entity action"),
        ({"start": [0, 0]}, "Step 2 .no action"),
        ("line", "Step 2 .not an operation"),
    ]:
        with pytest.raises(ValueError, match=message):
            engine.execute(None, [line, bad])
        assert engine.path.read_bytes() == before


def test_every_documented_entity_action_has_rules():
    from insaat_autocad_mcp.server import OPERATIONS

    text = OPERATIONS.split("entity_action")[1].split("Filters are")[0]
    for action, (required, _) in PARAMS.items():
        if action in ("create_lwpolyline", "modify", "set_attributes"):
            continue
        assert action in text
        assert all(field in text for field in required)


async def test_misspelled_tool_option_is_refused(tmp_path):
    server = create_server(Config((tmp_path.resolve(),), backend="ezdxf"))
    with pytest.raises(ToolError, match="spek.*'spec'"):
        await server.call_tool("aec_plan_builder", {"spek": {}, "path": "a.dxf"})
    assert not (tmp_path / "a.dxf").exists()
    assert set(server.fields) == {t.name for t in await server.list_tools()}
