# İnşaat CAD

Local MCP tools for Claude Desktop and Claude Code. The server needs no API key. It uses the official Python MCP SDK, ezdxf, Matplotlib, Pillow, openpyxl and PyMuPDF. The installation and review guide is available in [English and Turkish](installers/HOW_TO_USE.md).

## Windows pilot with Claude Desktop

Give the tester just [Insaat-CAD-Windows.exe](dist/Insaat-CAD-Windows.exe). It runs as a regular Windows desktop app with .NET Framework 4.7.2 or later. [Preview the English and Turkish screens](dist/Windows-Preview.html) in a browser on any computer.

1. Open the app, choose English or Türkçe and click **Set up with Claude**. It creates a new drawing folder under Documents by default. Existing projects stay in place.
2. Approve the extension in Claude Desktop. Keep the app open during the first download. If the extension doesn't open, use **Show install steps** in the app. A new chat can trigger tool discovery.
3. Click **Copy Excel request** and paste it into Claude. Send it and check **Excel results** for a new workbook. The sample has four rooms totalling **83.60 m²**. **Sample Excel** opens the prebuilt reference workbook.

Reopen the same app to choose your own DXF, DWG or PDF. The app copies the file into `Drawings` and prepares a request for the copy. You decide what to send to Claude. The tools can read and modify files in this project. Keep originals elsewhere.

The app prepares an extension for one project and language, with automatic engine selection. It stores the private extension and project path in `%LOCALAPPDATA%\InsaatCAD\Guide`. Keep that copy private. The setup indicator records the first time an MCP client lists the 12 tools. It does not monitor the current connection. Use **Setup help → Change setup** to prepare a new folder and reconnect.

The Windows app and extension are unsigned. Use a trusted copy and follow your office's policy. If installation is blocked, ask your administrator to review it. See [Claude's local extension instructions](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

## Mac, Claude Code and manual installation

Unzip [Friend-Starter-Pack.zip](dist/Friend-Starter-Pack.zip) and open `QuickStart-Dashboard.html`. Use the included extension with the sample workspace for manual Desktop setup, or run the platform installer to create a Claude Code workspace. Windows Desktop users who completed setup above can skip the ZIP.

The extension is an unsigned MCPB v0.4 UV package. First installation can require internet access to obtain Python, dependencies and build tools. It contains source code and metadata. No end-user API key, application credential, office drawing or developer virtual environment is bundled. The guide and file engine work offline after dependencies are installed. Content returned to a Claude client can be shared with its service.

## Operating modes

| Task | Mode | Requirements |
| --- | --- | --- |
| Inspect, edit and render a saved file, generate a plan, run QA, export Excel | ezdxf | DXF on all platforms. DWG exchange also needs ODA File Converter. |
| Live preview, inspect, critique and takeoff | COM with `live=true` | Windows, matching active drawing inside the workspace. Analysis reads a temporary DXF export. |
| Native structured edit batch | `cad_script_exec` with `live=true` | Windows COM on AutoCAD, Civil 3D, ZWCAD or GstarCAD. Use a saved, idle document, an explicit path and existing layers. |
| Restricted AutoLISP batch | Automatic adapter selection | Matching COM session, then active LT file worker, then Core Console for a closed DWG, then file engine. |
| PDF review and comparison | PyMuPDF | Select the same one-based page in two PDFs. Scanned pages give an image without OCR. |

Live COM supports lines, circles, arcs, straight polylines, text, move, copy, rotate, scale and erase in model space. Check the undo group in CAD before saving. A live error may leave a partially applied group. Use Undo and check before retrying. Native changes become available to the file tools after saving, closing and reopening the file. Custom objects can lose information during DWG conversion. Keep originals.

The LT worker is optional. Run INSAAT in one saved model-space drawing. Press Esc to finish. It checks the drawing path and uses session-specific request IDs. After a successful batch, stop the worker and inspect the drawing before saving. The worker and Core Console only receive numeric LINE and CIRCLE instructions. Arbitrary scripts and AutoLISP file I/O are unsupported. See [the installation notes](installers/HOW_TO_USE.md) for registration and removal.

## Tool guide

| Tools | How to use them |
| --- | --- |
| `cad_status`, `drawing_manage` | Check workspace and engines, open/create/save drawings, export a copy or PDF, manage checkpoints, purge unused blocks. |
| `drawing_inspect`, `drawing_render`, `drawing_critique` | Inspect units, check a full layout or detail, and flag common drafting problems. |
| `entity_action`, `layer_standard` | Edit by handle and preview bulk changes. Office presets include AIA, TR_INSAAT and a compact ISO 13567 field mapping. Confirm local naming rules before applying. |
| `aec_plan_builder`, `aec_takeoff` | Define rooms in mm on wall axes, or use explicit walls and opening offsets. Export metric or imperial model-space quantities. |
| `pdf_redline_ingest` | Extract vectors, annotations and revision text. Compare PDF pages or two drawings by record differences. A changed record appears as a removal and an addition. |
| `catalog_search`, `cad_script_exec` | Search and describe recipes. Invocation reads a schedule or prepares operations for review. Apply up to 500 file operations as one change. |

Read the MCP resources `insaat://guide/operations` and `insaat://guide/villa` for field names and an editable example. Starter prompts are `takeoff_to_excel`, `clean_drawing_layers`, `draft_floor_plan` and `audit_and_critique`.

### Data and recovery

- Restrict the workspace to trusted local project folders. Do not select your whole home directory. File edits save immediately. Use `save_copy` and then `open` on the copy. A plan with an existing path replaces that drawing.
- Drawing replacement saves the previous file under the adjacent `.cad_backups` directory. Backups are retained on disk. Copy a backup into a new project filename to recover after restarting. The active drawing has 20 undo levels and 32 named snapshots in memory. A new drawing or reopen resets history.
- Read-only analysis tools can create fresh report files and never overwrite an existing report. Use new names for subsequent exports.
- Net areas use island parity within the same boundary layer. Hatch totals stay separate. Overlapping regions require manual reconciliation. The model-space schedule includes hidden measurement layers and individual wall faces. Check which layers represent billable work. Block counts refer to insertions, without exploding nested definitions. The generated plan hides the measurement loops so that door thresholds stay clear.
- The QA checks are geometric heuristics. Text bounds are approximate. Review units, actual construction dimensions, revision scope, materials and quantities before relying on them.

### Configuration

| Variable | Value |
| --- | --- |
| `INSAAT_WORKSPACE` | Selected project folder. Defaults to the first allowed path or the process directory. |
| `ALLOWED_PATHS` | Optional extra local roots separated using the OS path separator. The selected folder must fall under one of them. |
| `INSAAT_LANG` | `en` or `tr` for prompts, default sample and workbooks. |
| `INSAAT_BACKEND` | `auto`, `com`, `lisp_ipc`, `accore`, `ezdxf` for restricted script routing. |
| `ODA_FILE_CONVERTER`, `ACCORECONSOLE_PATH` | Optional absolute paths to trusted local converter executables. |

## Development

Use Python 3.13 and the local MCPB CLI. Rebuilding the Windows app requires the .NET Framework C# compiler on Windows or Mono with `mcs`, `mono` and the 4.7.2 reference assemblies. Normal builds use Hatchling. A no-isolation build can fall back to a locally installed modern setuptools when Hatchling is absent. On a prepared workspace run these checks.

```sh
./.venv/bin/pip install -e . --no-build-isolation --no-deps
./.venv/bin/ruff check src tests scripts
./.venv/bin/pytest -q
./node_modules/.bin/mcpb validate manifest.json
./.venv/bin/python scripts/build_release.py
./node_modules/.bin/mcpb info dist/insaat-autocad.mcpb
```

The build checks both the portable and personalized extensions over stdio using local Python dependencies. It compiles the Windows app, tests setup in disposable folders, checks sample workbooks and generates a browser preview from the same screen definitions. Generated files under `dist` are replaced each build. Use `insaat-cad-doctor --workspace PATH --open` for a local self-test. A first font cache build can extend the usual few seconds.

[Windows and client acceptance checks](docs/ACCEPTANCE.md) cover the remaining installation and native tests. Mocked adapter tests exercise dispatch, backup, selection, queue claims, timeouts and staging without running Windows CAD software.

## Open-source reuse

The wall joins, openings, face finder, measurements and Windows COM message filter use MIT-licensed code from [AutoCAD MCP Pro](https://github.com/U-C4N/Autocad-MCP) at fb2d517. See [the included license](src/insaat_autocad_mcp/NOTICE-U-C4N.txt). The other local projects informed the consolidated dispatch, file queue and multi-CAD discovery. All packaged runtime modules are under `src/insaat_autocad_mcp`. The repositories in `references` are unnecessary at runtime.
