"""Make one Windows desktop helper with the extension and both sets of samples inside."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from base64 import b64encode
from pathlib import Path
from zipfile import ZipFile

from mcp import Client, StdioServerParameters
from openpyxl import load_workbook
from PIL import Image

from insaat_autocad_mcp.doctor import self_test

ROOT = Path(__file__).resolve().parents[1]
NAME = "CADAIF-Windows.exe"
TEMPLATE = ROOT / "claude_workspace_template"
MODEL = ROOT / "windows/model"


def check_entry_sizes(bundle):
    """Claude Desktop 1.12603 silently hangs on compressed entries of 16 KiB or more."""
    with ZipFile(bundle) as archive:
        large = [i.filename for i in archive.infolist() if i.compress_size >= 16384]
    if large:
        raise RuntimeError(f"Entries too large for some Claude Desktop versions: {large}")


SCREENS = (
    "start",
    "install",
    "done",
    "doneboth",
    "update",
    "updateboth",
    "updating",
    "gpt",
    "gptwork",
    "gptwait",
    "gpthelp",
    "work",
    "pdf",
    "help",
    "lt",
)


def walkthrough(build):
    """Show the screens drawn by the compiled app code, for people reviewing it on a Mac."""
    pages = {
        f"{lang}-{screen}": (build / f"{lang}-{screen}.svg").read_text(encoding="utf-8-sig")
        for lang in ("en", "tr")
        for screen in SCREENS
    }
    photos = "".join(
        f'<image id="{name}" width="440" height="360" href="data:image/jpeg;base64,'
        f'{b64encode((MODEL / f"{name}.jpg").read_bytes()).decode()}"/>'
        for name in sorted(set(re.findall(r'href="#(\w+)"', "".join(pages.values()))))
    )
    html = (ROOT / "windows/preview.html").read_text(encoding="utf-8")
    html = html.replace("@PHOTOS@", photos)
    html = html.replace("@PAGES@", json.dumps(pages).replace("<", "\\u003c"))
    preview = build / "Windows-Preview.html"
    preview.write_text(html, encoding="utf-8")
    return preview


def compile_guide(build, bundle, en):
    compiler = shutil.which("mcs") or shutil.which("csc")
    if not compiler and os.name == "nt":
        compiler = str(Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe")
    if not compiler:
        raise RuntimeError(
            "Building the Windows app requires the Mono C# compiler or .NET Framework csc."
        )
    flags = [
        compiler,
        "-nologo",
        "-optimize+",
        "-warnaserror+",
        "-codepage:65001",
        "-r:System.Web.Extensions.dll",
    ]
    if Path(compiler).stem == "mcs":
        flags.append("-sdk:4.7.2")
    ico = build / "icon.ico"
    with Image.open(ROOT / "icon.png") as im:
        im.save(
            ico,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    tr = build / "tr"
    tr.mkdir()
    for name, content in self_test("tr")[0].items():
        (tr / name).write_bytes(content)
    resources = {
        "portable.mcpb": bundle,
        "brand.png": ROOT / "icon.png",
        "PackageContents.xml": ROOT / "installers/PackageContents.xml",
        "AGENTS.md": TEMPLATE / "AGENTS.md",
        "SKILL.md": TEMPLATE / ".agents/skills/aec-autocad-copilot/SKILL.md",
        "drawing-reviewer.toml": TEMPLATE / ".codex/agents/drawing-reviewer.toml",
    }
    resources.update((picture.name, picture) for picture in MODEL.glob("*.jpg"))
    for language, directory in [("tr", tr), ("en", en)]:
        for name in ("sample_villa_plan.dxf", "sample_villa_plan.png", "sample_takeoff.xlsx"):
            resources[f"{language}.{name}"] = directory / name
    app = build / NAME
    subprocess.run(
        [
            *flags,
            "-target:winexe",
            "-platform:anycpu",
            "-r:System.Drawing.dll",
            "-r:System.Windows.Forms.dll",
            "-r:System.IO.Compression.dll",
            f"-out:{app}",
            f"-win32icon:{ico}",
            *(f"-resource:{file},{key}" for key, file in resources.items()),
            *sorted((ROOT / "windows").glob("*.cs")),
        ],
        cwd=build,
        check=True,
    )
    tester = build / "GuideCheck.exe"
    subprocess.run(
        [
            *flags,
            f"-out:{tester}",
            f"-r:{app}",
            "-r:System.IO.Compression.dll",
            ROOT / "tests/windows/GuideCheck.cs",
        ],
        cwd=build,
        check=True,
    )
    return app, tester


def build_windows(build, bundle, sample, validator):
    app, tester = compile_guide(build, bundle, sample)
    check = [*(["mono"] if os.name != "nt" else []), str(tester), str(build)]
    subprocess.run([*check, "prepare"], cwd=build, check=True)
    state = json.loads((build / "preferences/active-project.json").read_text(encoding="utf-8-sig"))
    project = Path(state["Folder"])
    extracted = build / "private extension"
    check_entry_sizes(build / "preferences" / state["Id"] / "Insaat-CAD.mcpb")
    with (
        ZipFile(build / "preferences" / state["Id"] / "Insaat-CAD.mcpb") as private,
        ZipFile(bundle) as public,
    ):
        if set(private.namelist()) != set(public.namelist()) or any(
            private.read(f) != public.read(f) for f in public.namelist() if f != "manifest.json"
        ):
            raise RuntimeError("The Windows guide changed bundled code")
        private.extractall(extracted)
    validator("validate", extracted / "manifest.json")
    manifest = json.loads((extracted / "manifest.json").read_text(encoding="utf-8"))
    server = manifest["server"]
    env = server["mcp_config"]["env"]
    if (
        "user_config" in manifest
        or env["INSAAT_WORKSPACE"] != str(project)
        or env["INSAAT_LANG"] != "tr"
    ):
        raise RuntimeError("Personalized extension is missing settings")
    asyncio.run(check_tools(server, env, extracted, project))
    subprocess.run([*check, "verify"], cwd=build, check=True)
    print("Private extension discovered all 12 tools and exported the Turkish sample correctly.")
    return app, walkthrough(build)


async def check_tools(server, env, extracted, project):
    client = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-B", str(extracted / server["entry_point"])],
        cwd=extracted,
        env=env,
    )
    async with Client(client, read_timeout_seconds=45) as session:
        await session.list_tools()
        result = await session.call_tool(
            "aec_takeoff", {"path": "sample_villa_plan.dxf", "output": "Takeoffs/first.xlsx"}
        )
        if result.is_error or result.structured_content["boundary_area"] != 83.6:
            raise RuntimeError("Windows starter drawing failed its first request")
        wb = load_workbook(project / "Takeoffs/first.xlsx")
        if wb.active["A1"].value != "Kategori":
            raise RuntimeError("Incorrect workbook language")
