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
    """A crane hanging the moon, in charcoal on paper. Thick enough to read at 16 pixels."""
    paper, coal, light, sky = "#e9e3d4", "#22211e", "#f7f3e9", "#86b4db"
    canvas = Image.new("RGBA", (1024, 1024))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((0, 0, 1023, 1023), radius=210, fill=paper)
    draw.ellipse((410, 330, 930, 850), fill=sky)
    draw.line((70, 300, 954, 292), fill=coal, width=62)
    draw.line((300, 118, 292, 960), fill=coal, width=74)
    draw.line((300, 118, 96, 296), fill=coal, width=26)
    draw.line((300, 118, 800, 286), fill=coal, width=26)
    draw.rectangle((70, 300, 190, 420), fill=coal)
    draw.line((670, 300, 670, 430), fill=coal, width=26)
    draw.ellipse((510, 420, 834, 744), fill=light, outline=coal, width=40)
    for x, y, r in ((625, 545, 34), (735, 590, 24), (655, 655, 28)):
        draw.ellipse((x - r, y - r, x + r, y + r), fill="#b9b3a3")
    # The planet, cut to the rounded corners.
    planet = Image.new("RGBA", canvas.size)
    ImageDraw.Draw(planet).ellipse((-560, 880, 1440, 2880), fill=coal)
    canvas = Image.composite(Image.alpha_composite(canvas, planet), canvas, canvas.getchannel("A"))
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
