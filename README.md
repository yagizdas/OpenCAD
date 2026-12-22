<p align="center"><img src="icon.png" width="96" alt="CADAIF icon"></p>

<h1 align="center">CADAIF</h1>

<p align="center">
  Ask Claude or ChatGPT to draft, check and measure your CAD drawings.<br>
  For architecture and construction teams, in English and Turkish.<br>
  <sub>CAD + AI. Say it like <i>kadayıf</i>, the Turkish dessert.</sub>
</p>

<p align="center">
  <a href="https://github.com/yagizdas/OpenCAD/releases/latest/download/CADAIF-Windows.exe"><b>Download for Windows</b></a>
  ·
  <a href="https://github.com/yagizdas/OpenCAD/releases/latest/download/Friend-Starter-Pack.zip">Mac and Claude Code</a>
  ·
  <a href="installers/HOW_TO_USE.md">Guide / Kılavuz</a>
  ·
  <a href="installers/PROMPTS.md">Prompts / İstekler</a>
</p>

![A four-room villa plan drawn with CADAIF, with room areas, doors, windows and grid lines](docs/sample-plan.png)

CADAIF gives Claude, and ChatGPT in beta, a set of local CAD tools. Describe the job in plain language and get drawings, previews and Excel quantity sheets in your project folder. You can work with DXF files without owning AutoCAD.

## What you can do

- **Measure rooms you can check.** Get room areas in Excel, plus a clickable plan that shows where every number comes from. If nobody drew room outlines, CADAIF finds rooms from the walls and flags anything it had to guess.
- **See what a revision changed.** Compare two drawings room by room, with the changes coloured on the plan.
- **Send a drawing in chat.** Attach or name a DXF, DWG or PDF, and CADAIF copies it into your project.
- **Draft floor plans.** Describe the rooms or attach a sketch with sizes. The AI draws it, checks its own work and delivers a DXF.
- **Check drawings.** Flag common drafting problems before a drawing goes out.
- **Search a whole project.** Find a sheet, room or note across every drawing and PDF, and see sheets that exist in more than one file.
- **Tidy layers.** Apply AIA, Turkish (`TR_INSAAT`) or compact ISO 13567 presets, with a preview first.
- **Review PDFs.** Read redlines and compare two pages.
- **Edit in your CAD.** On Windows, make live edits in AutoCAD, Civil 3D, ZWCAD or GstarCAD.

![Revision report: changed rooms are coloured on the plan and listed with old and new areas](docs/revision-report.png)

Try asking:

> Make an Excel quantity takeoff of sample_villa_plan.dxf.

> Check this drawing for problems and show me where they are.

> Compare plan-R0.dxf with plan-R1.dxf and make a revision report.

> Turn this sketch into a DXF. Ask me about any missing sizes first.

For longer jobs, copy a [ready-made prompt](installers/PROMPTS.md) in English or Turkish.

## Get started

### Windows with Claude Desktop

1. Download [CADAIF-Windows.exe](https://github.com/yagizdas/OpenCAD/releases/latest/download/CADAIF-Windows.exe) and open it.
2. Choose English or Türkçe, click **Set up with Claude** and approve the extension in Claude Desktop.
3. When you see the green tick, you’re done. Close the app and ask Claude to work on your projects.

Your drawings live in the project folder, `Documents\CADAIF` by default. After setup you only need Claude Desktop open.

You need .NET Framework 4.7.2 or later, a Claude Desktop account and an internet connection for the first setup.

**Updating:** download the new app and open it. If your tools are older, the app offers an update. Your project folder stays the same.

### Windows with ChatGPT (beta)

1. Install the [ChatGPT desktop app](https://chatgpt.com/download) and sign in.
2. Open CADAIF, choose **Set up with ChatGPT (beta)** and click **Download and connect**. If you already use Claude, choose **Connect ChatGPT too** instead.
3. Quit ChatGPT completely, reopen it and start a chat in Work or Codex.

CADAIF downloads [uv](https://github.com/astral-sh/uv), Python and its packages, about 400 MB on disk. It then adds itself to the settings file ChatGPT shares with Codex, after saving a backup. ChatGPT in the browser can't use local tools, and normal Chat may not either.

### Mac, Claude Code or manual setup

Download [Friend-Starter-Pack.zip](https://github.com/yagizdas/OpenCAD/releases/latest/download/Friend-Starter-Pack.zip), unzip it and open `QuickStart-Dashboard.html`. It walks you through the Claude Desktop extension or the Claude Code installer.

All downloads are on the [releases page](https://github.com/yagizdas/OpenCAD/releases/latest).

## Compatibility

| What you want to do | What you need |
| --- | --- |
| Open, edit, draw, check and export DXF | Windows or Mac. No CAD software. |
| Read DWG files | [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter), or AutoCAD installed on Windows. Saving as DXF first is the most dependable. Without ODA, edits go to a DXF copy next to the DWG. |
| Save DWG files | ODA File Converter |
| PDFs to scale, A4 to A0 | Windows or Mac. No CAD software. AutoCAD plot styles need a live plot. |
| Live edits, dimensions, sheets and plots in an open drawing | Windows with full AutoCAD, Civil 3D, ZWCAD or GstarCAD. The newest live features still need testing on Windows. |
| Live lines and circles in AutoCAD LT | AutoCAD LT 2024 or later, with the optional plug-in |
| Review PDFs | Nothing extra. Scanned pages are shown as images, without text recognition. |

## Your files and privacy

- The tools run on your computer and need no API key. **What they return to Claude or ChatGPT, including drawing content and previews, is sent to that service.** Follow your company's policy for confidential projects.
- CADAIF edits files only in your project folder. When you name a drawing, it can also look for that DXF, DWG or PDF by file name in Downloads, Desktop, Documents and ChatGPT's attachments, and copy it in. The original stays as it is.
- Choose a dedicated project folder, not your whole home folder.
- CADAIF keeps a small search index in `.cad_index` in the project folder. You can delete it at any time.
- **Edits save immediately.** Replaced drawings are backed up in `.cad_backups`, but keep your originals somewhere else.
- The Windows app and the extension are **unsigned**, so your computer may warn you or your office may block them.
- Checks and quantities are aids, not sign-off. A qualified person should review dimensions, units and totals.

## For developers

The server is written in Python on the official MCP SDK, with ezdxf, Matplotlib, Pillow, openpyxl and PyMuPDF. It offers 12 tools and 6 starter prompts. See the [architecture notes](docs/ARCHITECTURE.md).

Development uses Python 3.13:

```sh
python3.13 -m venv .venv
./.venv/bin/pip install -r requirements.txt
npm install
./.venv/bin/ruff check src tests scripts
./.venv/bin/pytest -q
./.venv/bin/python scripts/build_release.py
```

Building the Windows app also needs the .NET Framework C# compiler, or Mono on Mac. Before a release, run the [acceptance checks](docs/ACCEPTANCE.md).

<details>
<summary>Configuration variables</summary>

| Variable | Value |
| --- | --- |
| `INSAAT_WORKSPACE` | Project folder. Defaults to the first allowed path or the process directory. |
| `ALLOWED_PATHS` | Extra local roots, separated by the OS path separator. The project folder must fall under one of them. |
| `INSAAT_LANG` | `en` or `tr` for prompts, the sample drawing and workbooks. |
| `INSAAT_BACKEND` | `auto`, `com`, `lisp_ipc`, `accore` or `ezdxf`. |
| `ODA_FILE_CONVERTER`, `ACCORECONSOLE_PATH` | Absolute paths to trusted local executables. |

</details>

## Credits

The wall joins, openings, face finder, measurements and Windows COM message filter use MIT-licensed code from [AutoCAD MCP Pro](https://github.com/U-C4N/Autocad-MCP). See [the license notice](src/insaat_autocad_mcp/NOTICE-U-C4N.txt).
