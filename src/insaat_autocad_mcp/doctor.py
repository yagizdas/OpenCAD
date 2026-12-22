"""Local installation check and self-contained, bilingual project guide."""

import argparse
import io
import json
import platform
import sys
import time
import webbrowser
from base64 import b64encode
from html import escape
from pathlib import Path

from openpyxl import load_workbook

from .aec.critique import critique
from .aec.plan_builder import build_plan
from .aec.renderer import render
from .aec.takeoff import export, takeoff
from .backends.accore_backend import executable
from .backends.com_backend import discover
from .backends.ezdxf_backend import dxf_bytes, oda_executable
from .config import Config
from .security import Workspace


def installations():
    apps = discover()
    if sys.platform == "win32":
        import os
        import winreg

        for key in ("acad.exe", "acadlt.exe", "zwcad.exe", "gcad.exe"):
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + key,
                ):
                    apps.append(key)
            except OSError:
                pass
        apps.extend(
            p.parent.name
            for p in Path(os.environ["ProgramFiles"]).glob("Autodesk/*/acad*.exe")
            if p.name.lower() in ("acad.exe", "acadlt.exe")
        )
    if sys.platform == "darwin":
        apps.extend(p.name for p in Path("/Applications/Autodesk").glob("AutoCAD*"))
    return sorted(set(apps))


def self_test(lang):
    start = time.monotonic()
    doc = build_plan(lang=lang)
    report = takeoff(doc)
    xlsx = export(report, lang=lang)
    book = load_workbook(io.BytesIO(xlsx))
    boundaries = sum(row[5] for row in book.active.values if row[0] in ("boundary", "Sınır"))
    if abs(boundaries - 83.6) > 1e-6 or not critique(doc)["ok"]:
        raise RuntimeError("The floor area or drawing checks failed")
    png, meta = render(doc, theme="dark")
    if not png.startswith(b"\x89PNG") or not meta["entity_count"]:
        raise RuntimeError("Could not render the floor plan")
    return {
        "sample_villa_plan.dxf": dxf_bytes(doc),
        "sample_villa_plan.png": png,
        "sample_takeoff.xlsx": xlsx,
    }, time.monotonic() - start


def dashboard(root, lang="en", *, pack=False):
    root = Path(root).resolve()
    root.mkdir(exist_ok=True, parents=True)
    (root / "Takeoffs").mkdir(exist_ok=True)
    samples, elapsed = self_test(lang)
    ws = Workspace(Config((root,), lang))
    for name, data in samples.items():
        dest = root / name
        if not dest.exists():
            ws.publish(dest, data, drawing=dest.suffix == ".dxf")
    apps = installations() if not pack else []
    values = {
        "system": (
            "macOS " + platform.mac_ver()[0]
            if sys.platform == "darwin"
            else platform.system() + " " + platform.release()
        )
        if not pack
        else "",
        "apps": ", ".join(apps[:5]),
        "oda": bool(oda_executable()) if not pack else False,
        "core": bool(executable()) if not pack else False,
        "pack": pack,
        "lang": lang,
        "elapsed": f"{elapsed:.2f}",
        "root": str(root) if not pack else "Sample-Workspace",
    }
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    page = template.replace(
        "@DATA@", json.dumps(values, ensure_ascii=False).replace("<", "\\u003c")
    )
    page = page.replace("@PLAN@", b64encode(samples["sample_villa_plan.png"]).decode())
    prefix = "Sample-Workspace/" if pack else ""
    page = page.replace("@LINK@", escape(prefix))
    path = (root.parent if pack else root) / "QuickStart-Dashboard.html"
    if path.is_symlink():
        raise PermissionError("Choose a regular dashboard file")
    path.write_text(page, encoding="utf-8")
    return path, elapsed


def configure_client(root, lang, python):
    path = root / ".mcp.json"
    if path.is_symlink():
        raise PermissionError("Choose a regular config file")
    config = json.loads(path.read_text(encoding="utf-8"))
    server = config["mcpServers"]["insaat-cad"]
    server.update(command=str(python), args=["-I", "-m", "insaat_autocad_mcp"])
    server["env"].update(INSAAT_LANG=lang, INSAAT_WORKSPACE=str(root))
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def configure_chatgpt(root, lang, python):
    """Point the project's own ChatGPT and Codex settings at this computer's tools."""
    path = root / ".codex/config.toml"
    if path.is_symlink():
        raise PermissionError("Choose a regular config file")
    if not path.is_file():
        return
    values = {
        "command": str(python),
        "args": ["-I", "-m", "insaat_autocad_mcp"],
        "INSAAT_WORKSPACE": str(root),
        "INSAAT_LANG": lang,
    }
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        key = line.partition(" = ")[0]
        if key in values:
            # JSON strings and lists of strings are also valid TOML.
            lines[number] = f"{key} = {json.dumps(values[key], ensure_ascii=False)}"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Check the local drawing workspace")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--language", choices=["en", "tr"])
    parser.add_argument("--configure-client", action="store_true")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    cfg = Config.load()
    folder = (args.workspace or cfg.root).resolve()
    lang = args.language or cfg.lang
    try:
        if args.configure_client:
            configure_client(folder, lang, sys.executable)
            configure_chatgpt(folder, lang, sys.executable)
        page, elapsed = dashboard(folder, lang)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        parser.exit(1, f"CAD check failed. Check folder permissions and setup. {exc}\n")
    print(f"DXF, PNG, Excel OK · 83.60 m² · {elapsed:.2f}s\n{page}")
    if args.open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    main()
