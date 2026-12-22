import json
import sys
from base64 import b64decode
from pathlib import Path

import ezdxf
import mcp
from openpyxl import load_workbook

from insaat_autocad_mcp.doctor import dashboard

READ = {
    "cad_status",
    "drawing_inspect",
    "drawing_render",
    "drawing_critique",
    "aec_takeoff",
    "pdf_redline_ingest",
    "catalog_search",
}
DESTRUCTIVE = {"entity_action", "aec_plan_builder", "cad_script_exec"}
TOOLS = READ | DESTRUCTIVE | {"drawing_manage", "layer_standard"}


async def test_stdio(tmp_path):
    params = mcp.StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "insaat_autocad_mcp"],
        cwd=tmp_path,
        env={"INSAAT_WORKSPACE": str(tmp_path), "INSAAT_LANG": "tr", "INSAAT_BACKEND": "ezdxf"},
    )
    async with mcp.Client(params, read_timeout_seconds=35) as client:
        tools = (await client.list_tools()).tools
        assert len(tools) == 12 and {t.name for t in tools} == TOOLS
        for t in tools:
            hints = t.annotations
            assert hints.title and hints.read_only_hint == (t.name in READ)
            assert hints.destructive_hint == (t.name in DESTRUCTIVE)
            assert isinstance(hints.idempotent_hint, bool)
        assert {p.name for p in (await client.list_prompts()).prompts} == {
            "takeoff_to_excel",
            "clean_drawing_layers",
            "draft_floor_plan",
            "audit_and_critique",
            "sketch_to_plan",
            "compare_revisions",
        }
        assert "birimleri" in (await client.get_prompt("takeoff_to_excel")).messages[0].content.text
        assert len((await client.list_resources()).resources) == 3
        resource = await client.read_resource("insaat://guide/villa")
        assert len(json.loads(resource.contents[0].text)["rooms"]) == 4

        async def call(name, **args):
            r = await client.call_tool(name, args)
            assert not r.is_error, r.content[0].text
            if args.get("include_render") or name == "drawing_render":
                assert r.content[1].mime_type == "image/png"
                assert b64decode(r.content[1].data).startswith(b"\x89PNG")
            return r.structured_content

        assert (await call("cad_status"))["language"] == "tr"
        await call("aec_plan_builder", path="villa.dxf", include_render=True)
        assert (await call("drawing_inspect"))["counts"]["ARC"] == 4
        path = tmp_path / "villa.dxf"
        original = path.read_bytes()
        edit = await call(
            "entity_action",
            action="create_line",
            params={"start": [0, 0], "end": [0, 0]},
            include_render=True,
        )
        assert Path(edit["backup"]).read_bytes() == original
        assert (await call("drawing_critique"))["counts"]["zero_length"] == 1
        await call("drawing_manage", action="undo")
        assert (await call("drawing_critique"))["ok"]
        await call("drawing_render", theme="dark", output="view.png")
        assert (tmp_path / "view.png").exists()
        assert (await call("aec_takeoff", output="out/jobs.xlsx"))["boundary_area"] == 83.6
        assert load_workbook(tmp_path / "out/jobs.xlsx").active["B1"].value == "Katman"
        measured = await call("aec_takeoff", output="out/plan.html")
        assert measured["room_total_m2"] == 83.6 and "points" not in measured["rooms"][0]
        assert "Salon" in (tmp_path / "out/plan.html").read_text(encoding="utf-8")
        await call("layer_standard", action="remap", preset="AIA", dry_run=False)
        assert "A-WALL" in ezdxf.readfile(path).layers
        recipe = await call(
            "catalog_search",
            action="invoke",
            query="revision_cloud",
            params={"bbox": [150, 150, 500, 700]},
        )
        assert (await call("cad_script_exec", operations=recipe["operations"]))["changed"] == 1
        await call("drawing_manage", action="export_pdf", output="view.pdf")
        pdf = await call("pdf_redline_ingest", path="view.pdf", include_render=True)
        assert pdf["paths_count"] > 0
        await call("drawing_manage", action="save_copy", output="rev2.dxf")
        delta = await call(
            "pdf_redline_ingest", path="villa.dxf", compare_to="rev2.dxf", action="drawing_diff"
        )
        assert delta["added"] == delta["removed"] == 0
        changed = await call(
            "aec_takeoff", path="rev2.dxf", compare_to="villa.dxf", output="out/diff.html"
        )
        assert changed["revision"]["changes"] == []
        assert (await call("drawing_manage", action="import", path="villa.dxf"))["copied"] is False
        for name, args in [
            ("cad_script_exec", {"lisp": "(startapp)"}),
            ("drawing_render", {"output": "../escape.png"}),
            ("aec_takeoff", {"output": "out/jobs.xlsx"}),
        ]:
            result = await client.call_tool(name, args)
            assert result.is_error


def test_dashboard(tmp_path):
    page, _ = dashboard(tmp_path, "tr")
    source = page.read_text(encoding="utf-8")
    assert (
        "data:image/png;base64," in source
        and "Türkçe" in source
        and "navigator.clipboard" in source
    )
    assert "@DATA@" not in source and "https://" not in source
    assert (tmp_path / "sample_takeoff.xlsx").stat().st_size > 1000
    assert (tmp_path / "sample_villa_plan.dxf").is_file()


async def test_turkish_client_setup(tmp_path):
    import shutil

    from insaat_autocad_mcp.doctor import configure_client

    project = tmp_path / "Örnek Proje"
    shutil.copytree(Path(__file__).resolve().parents[1] / "claude_workspace_template", project)
    configure_client(project, "tr", sys.executable)
    dashboard(project, "tr")
    book = load_workbook(project / "sample_takeoff.xlsx")
    assert book.active["A1"].value == "Kategori"
    assert book.active["B3"].value == "A-ODA" and book.active["F3"].value == 83.6
    cfg = json.loads((project / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"][
        "insaat-cad"
    ]
    async with mcp.Client(mcp.StdioServerParameters(**cfg, cwd=tmp_path)) as client:
        status = await client.call_tool("cad_status")
        assert status.structured_content["workspace"] == [str(project)]
        assert status.structured_content["language"] == "tr"
        r = await client.call_tool("drawing_inspect", {"path": "sample_villa_plan.dxf"})
        assert any(t["text"] == "Yatak odası" for t in r.structured_content["text"])


async def test_optional_windows_setup_receipt(tmp_path, monkeypatch):
    from insaat_autocad_mcp.config import Config
    from insaat_autocad_mcp.server import create_server

    project = Config((tmp_path.resolve(),))
    identifier = "6b" * 16
    receipt = tmp_path / f".insaat-{identifier}.ready"
    for setting in ("", "../not-allowed", "X" * 32):
        monkeypatch.setenv("INSAAT_SETUP_ID", setting)
        await create_server(project).list_tools()
        assert not list(tmp_path.iterdir())
    monkeypatch.setenv("INSAAT_SETUP_ID", identifier)
    server = create_server(project)
    assert not receipt.exists()
    assert len(await server.list_tools()) == 12
    assert receipt.read_text().strip() == "12"
    receipt.write_text("existing")
    await create_server(project).list_tools()
    assert receipt.read_text() == "existing"


async def test_first_tool_use_also_counts_as_connected(tmp_path, monkeypatch):
    from insaat_autocad_mcp.config import Config
    from insaat_autocad_mcp.server import create_server

    identifier = "7c" * 16
    monkeypatch.setenv("INSAAT_SETUP_ID", identifier)
    await create_server(Config((tmp_path.resolve(),))).call_tool("cad_status", {})
    assert (tmp_path / f".insaat-{identifier}.ready").read_text().strip() == "12"


def test_chatgpt_and_claude_get_the_same_rules(tmp_path):
    import shutil
    import tomllib

    from insaat_autocad_mcp import doctor

    source = Path(__file__).resolve().parents[1] / "claude_workspace_template"
    project = tmp_path / "Örnek Proje"
    shutil.copytree(source, project)

    def text(name):
        return (project / name).read_text(encoding="utf-8")

    assert text("AGENTS.md") == text("CLAUDE.md")
    skill = "skills/aec-autocad-copilot/SKILL.md"
    assert text(f".agents/{skill}") == text(f".claude/{skill}")
    body = Path(doctor.__file__).with_name("review.md").read_text(encoding="utf-8")
    agent = tomllib.loads(text(".codex/agents/drawing-reviewer.toml"))
    _, head, claude = text(".claude/agents/drawing-reviewer.md").split("---\n", 2)
    assert agent["developer_instructions"] == body and claude.strip() == body.strip()
    assert f"description: {agent['description']}" in head

    doctor.configure_chatgpt(project, "tr", r"C:\Program Files\python.exe")
    server = tomllib.loads(text(".codex/config.toml"))["mcp_servers"]["cadaif"]
    assert server["command"] == r"C:\Program Files\python.exe"
    assert server["args"] == ["-I", "-m", "insaat_autocad_mcp"]
    assert server["env"]["INSAAT_WORKSPACE"] == str(project)
    assert server["env"]["INSAAT_LANG"] == "tr"
