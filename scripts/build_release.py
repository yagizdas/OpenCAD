"""Offline release builder. Only explicitly selected package files enter the bundle."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from mcp import Client, StdioServerParameters
from PIL import Image, ImageDraw
from windows_release import build_windows, check_entry_sizes

from insaat_autocad_mcp.doctor import dashboard

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
CLI = ROOT / "node_modules" / ".bin" / ("mcpb.cmd" if os.name == "nt" else "mcpb")
BUNDLE = "cadaif.mcpb"


def icon():
    """A room seen as a model from above. Its open side makes it a C, down to 16 pixels."""
    size = 2048
    canvas = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=440, fill="#1f4d3d")
    room = [(0, 0), (6, 0), (6, 1.7), (1.7, 1.7), (1.7, 4.3), (6, 4.3), (6, 6), (0, 6)]
    unit, height = 168, 300

    def place(x, y, up=0):
        return size / 2 + (x - y) * 0.866 * unit, 380 + (x + y) * 0.5 * unit + height - up

    walls = []
    for (x, y), (x2, y2) in zip(room, room[1:] + room[:1], strict=True):
        if x2 < x or y2 > y:  # Only these sides face the viewer.
            walls.append((x + y + x2 + y2, y2 > y, (x, y), (x2, y2)))
    draw.polygon([place(0, 0), place(6, 0), place(6, 6), place(0, 6)], fill="#173c2f")
    for _, right, a, b in sorted(walls):
        face = [place(*a), place(*b), place(*b, height), place(*a, height)]
        draw.polygon(face, fill="#a9bfb4" if right else "#d3a66f")
    draw.polygon([place(x, y, height) for x, y in room], fill="#ffffff")
    small = canvas.resize((512, 512), Image.Resampling.LANCZOS)
    small.quantize(128, method=Image.Quantize.FASTOCTREE).save(ROOT / "icon.png", optimize=True)


def run(*arguments):
    subprocess.run([str(CLI), *map(str, arguments)], cwd=ROOT, check=True)


async def verify_entry_point(bundle, folder):
    """Run the actual bundled code with the locally installed Python dependencies."""
    extracted = folder / "extension check"
    with ZipFile(bundle) as archive:
        archive.extractall(extracted)
    entry = json.loads((extracted / "manifest.json").read_text(encoding="utf-8"))["server"][
        "entry_point"
    ]
    transport = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-B", str(extracted / entry)],
        cwd=folder,
        env={"INSAAT_WORKSPACE": str(folder), "INSAAT_BACKEND": "ezdxf"},
    )
    async with Client(transport, read_timeout_seconds=30) as client:
        if (
            len((await client.list_tools()).tools) != 12
            or len((await client.list_prompts()).prompts) != 6
        ):
            raise RuntimeError("Bundled server registration failed")
        for name, args in [
            ("aec_plan_builder", {"path": "check.dxf"}),
            ("aec_takeoff", {"output": "check.xlsx"}),
        ]:
            result = await client.call_tool(name, args)
            if result.is_error:
                raise RuntimeError(result.content[0].text)
        if result.structured_content["boundary_area"] != 83.6:
            raise RuntimeError("Invalid bundle takeoff")
    print("Bundled entry point verified via stdio.")


def main():
    DIST.mkdir(exist_ok=True)
    icon()
    run("validate", "manifest.json")
    with tempfile.TemporaryDirectory(dir=DIST) as stage:
        temp = Path(stage)
        pack = temp / "Friend-Starter-Pack"
        shutil.copytree(ROOT / "installers", pack, ignore=shutil.ignore_patterns(".DS_Store"))
        package = pack / "Package"
        shutil.copytree(
            ROOT / "src" / "insaat_autocad_mcp",
            package / "src" / "insaat_autocad_mcp",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )
        for file in (
            "pyproject.toml",
            "build_backend.py",
            "manifest.json",
            "launch.py",
            "icon.png",
        ):
            shutil.copy2(ROOT / file, package / file)
        bundle = temp / BUNDLE
        run("pack", package, bundle)
        run("info", bundle)
        check_entry_sizes(bundle)
        with ZipFile(bundle) as archive:
            for file in (
                "manifest.json",
                "icon.png",
                "pyproject.toml",
                "launch.py",
                "build_backend.py",
                "src/insaat_autocad_mcp/lisp/mcp_dispatch.lsp",
                "src/insaat_autocad_mcp/dashboard.html",
                "src/insaat_autocad_mcp/review.md",
                "src/insaat_autocad_mcp/aec/report.html",
                "src/insaat_autocad_mcp/NOTICE-U-C4N.txt",
            ):
                archive.getinfo(file)
            if (
                json.loads(archive.read("manifest.json"))["manifest_version"] != "0.4"
                or archive.testzip()
            ):
                raise RuntimeError("Bundle failed verification")
        asyncio.run(verify_entry_point(bundle, temp))
        extension = pack / "1-Click-Claude-Desktop-Extension"
        extension.mkdir()
        shutil.copy2(bundle, extension / BUNDLE)
        sample = pack / "Sample-Workspace"
        shutil.copytree(ROOT / "claude_workspace_template", sample)
        _, elapsed = dashboard(sample, pack=True)
        for file in (
            "sample_villa_plan.dxf",
            "sample_villa_plan.png",
            "sample_takeoff.xlsx",
            ".mcp.json",
            "CLAUDE.md",
            ".claude/skills/aec-autocad-copilot/SKILL.md",
            ".claude/agents/drawing-reviewer.md",
            "AGENTS.md",
            ".agents/skills/aec-autocad-copilot/SKILL.md",
            ".codex/agents/drawing-reviewer.toml",
            ".codex/config.toml",
        ):
            if not (sample / file).stat().st_size:
                raise RuntimeError(f"Missing sample {file}")
        (pack / "Setup-Mac.command").chmod(0o755)
        windows, preview = build_windows(temp, bundle, sample, run)
        shutil.copy2(windows, pack / windows.name)
        shutil.copy2(preview, pack / preview.name)
        archive = Path(
            shutil.make_archive(str(temp / "Friend-Starter-Pack"), "zip", temp, pack.name)
        )
        for item in (pack, bundle, archive, windows, preview):
            target = DIST / item.name
            if target.is_dir():
                target.rename(temp / "previous-pack")
            os.replace(item, target)
        print(f"Verified sample in {elapsed:.2f} s. Release in {DIST}")


if __name__ == "__main__":
    main()
