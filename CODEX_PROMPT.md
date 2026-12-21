# One-Shot Codex Prompt — Build Turnkey AutoCAD & AEC MCP Package (`insaat-autocad-mcp`)

Copy everything inside the prompt block below (or run `codex "$(cat CODEX_PROMPT.md)"` directly from `/Users/kemalyagizdaskiran/Desktop/insaat_mcp`) to have Codex build, test, validate, and package the entire turnkey deliverable in one shot.

---

```markdown
You are operating inside `/Users/kemalyagizdaskiran/Desktop/insaat_mcp`. Build a complete, production-ready, turnkey AutoCAD & AEC (Architecture, Engineering & Construction) MCP package (`insaat-autocad-mcp`) designed for a **non-technical construction/engineering business team** using **Claude Desktop** and **Claude Code** under **Claude Team / Pro / Max subscriptions** (zero API keys required).

Read `docs/ARCHITECTURE.md` first, then inspect the local pre-cloned reference repositories and pre-installed toolchains before writing code. Do NOT rely on network access—everything you need is already installed locally.

## 1. Pre-Installed Local Environment (Use These Directly)

- **Python 3.13 virtualenv (`./.venv/bin/python`, `./.venv/bin/pytest`, `./.venv/bin/ruff`):**
  - `mcp==2.4.0` (Note: in `mcp` v2, use `from mcp.server.mcpserver import MCPServer, Image` — `mcp.server.fastmcp` was removed in `mcp` v2 — OR use standalone `fastmcp==4.2.10` via `from fastmcp import FastMCP` / `fastmcp.utilities.types.Image`; verify exact signatures via `./.venv/bin/python -c "..."` before coding!)
  - `ezdxf==1.4.5` (with drawing/matplotlib add-ons)
  - `matplotlib==3.11.2` & `Pillow==13.0.0` (IMPORTANT: always set `os.environ.setdefault("MPLCONFIGDIR", <writable_cache_dir>)` before importing `matplotlib` so headless/sandboxed environments and Claude Desktop never stall or warn on `~/.matplotlib`)
  - `openpyxl==3.1.5` (for formatted `.xlsx` construction quantity takeoff workbooks)
  - `PyMuPDF==2.3` (import as `import pymupdf`, NOT deprecated `import fitz`)
  - `pydantic==2.14.4`, `structlog==26.1.0`, `httpx==0.29.0`, `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `ruff==0.17.8`
  - On Windows (`sys.platform == "win32"`), `pywin32` (`win32com.client`, `pythoncom`) is conditionally imported with graceful fallback on macOS/Linux.
- **Anthropic MCP Bundle CLI (`./node_modules/.bin/mcpb`):**
  - Manifest v0.4 JSON schema is located locally at `./node_modules/@anthropic-ai/mcpb/schemas/mcpb-manifest-v0.4.schema.json` and docs at `./node_modules/@anthropic-ai/mcpb/README.md`.
- **Pre-Cloned SOTA Reference Repositories (`./references/` — gitignored, inspect & adapt best patterns):**
  1. `references/U-C4N-Autocad-MCP/` — Study `backends/com_backend.py`, `backends/ezdxf_backend.py`, `backends/checkpoints.py`, `security.py`, `security_lisp.py`, `engineering/arch/` (walls, rooms, openings, schedule), `engineering/critique.py`, `engineering/understand/takeoff.py` & `diff.py`, `discovery/`, and `.claude/skills/autocad-mcp-premium/`.
  2. `references/puran-water-autocad-mcp/` — Study `src/autocad_mcp/server.py` (consolidated tool dispatch), `src/autocad_mcp/backends/file_ipc.py`, and `lisp-code/mcp_dispatch.lsp`, `mcp_worker.lsp`, `attribute_tools.lsp`, `revision_tools.lsp` (unlocks **AutoCAD LT 2024+** on Windows!).
  3. `references/daobataotie-CAD-MCP/` — Study `src/cad_controller.py` for multi-CAD Windows COM ProgID detection (`AutoCAD.Application`, `ZWCAD.Application`, `Gcad.Application`).
  4. `references/PabloDeCortes-autocad-2026-mcp/` — Study headless `accoreconsole.exe` invocation patterns.

---

## 2. Target Project Structure to Build

Create a clean, modular, installable Python package + MCPB extension + non-technical Friend Starter Pack:

```text
insaat_mcp/
├── pyproject.toml                         # Hatchling/PEP 621 package `insaat-autocad-mcp` with CLI entrypoints `insaat-autocad-mcp` and `insaat-cad-doctor`
├── manifest.json                          # Valid MCPB v0.4 manifest (`./node_modules/.bin/mcpb validate manifest.json` MUST pass)
├── src/
│   └── insaat_autocad_mcp/
│       ├── __init__.py
│       ├── __main__.py
│       ├── config.py                      # Env + user_config resolution, allowed workspace roots, language (en/tr), writable cache/backup dirs
│       ├── security.py                    # Path confinement (`ALLOWED_PATHS`), automatic `.cad_backups/` snapshots before writes, safe LISP AST/token validator (block shell/registry/network/outside-path I/O)
│       ├── server.py                      # MCP stdio server exposing the 12 subscription-safe annotated tools + MCP prompts + resources
│       ├── router.py                      # 4-tier auto-detecting backend router (`auto` | `com` | `lisp_ipc` | `accore` | `ezdxf`)
│       ├── backends/
│       │   ├── base.py                    # Unified async/sync CADBackend protocol & structured result models
│       │   ├── ezdxf_backend.py           # Full cross-platform DXF engine + transparent ODA File Converter DWG↔DXF bridge + in-memory undo checkpoints
│       │   ├── com_backend.py             # Windows COM live engine supporting AutoCAD, Civil 3D, ZWCAD, GstarCAD with COM message filter & undo groups
│       │   ├── lisp_ipc_backend.py        # Windows AutoCAD LT 2024+ File-IPC queue driver + bundled `lisp/mcp_dispatch.lsp`
│       │   └── accore_backend.py          # Windows `acCoreConsole.exe` headless native `.dwg` batch `.scr`/`.lsp` runner
│       ├── aec/
│       │   ├── renderer.py                # High-DPI PNG rendering (`ezdxf.addons.drawing` + Matplotlib/Pillow, plus live COM viewport capture on Win32) with dark/light paper modes & bbox zoom
│       │   ├── critique.py                # Deterministic geometry QA: unclosed room polylines, duplicate/zero-length segments, layer-0 leaks, text collisions, unit sanity, dimension truth checks
│       │   ├── takeoff.py                 # AEC quantity takeoff (metraj): block counts/attributes, linear lengths by layer, net closed polyline & hatch areas (m²/ft²), formatted `.xlsx` (openpyxl) + `.csv` export
│       │   ├── plan_builder.py            # Parametric architectural builder: double-line walls, door/window openings + swings, structural grid axes, room area stamps, title block
│       │   ├── standards.py               # Layer standardization & dry-run/apply remapping presets (`AIA`, `ISO13567`, `TR_INSAAT` e.g. A-DUVAR, S-KOLON, A-KAPI, A-PENCERE, M-TESISAT, E-ELEKTRIK)
│       │   ├── pdf_ingest.py              # `pymupdf` vector line/path extraction, text callout extraction, PDF page PNG rendering, and drawing revision diff (`drawing_diff`)
│       │   └── catalog.py                 # Progressive `catalog_search` registry (`search`, `describe`, `invoke`) for extended recipes (revision clouds, batch titleblock update, sheet index, P&ID/MEP helpers)
│       ├── lisp/
│       │   └── mcp_dispatch.lsp           # Self-contained AutoLISP File-IPC worker for AutoCAD LT 2024+ & Full AutoCAD
│       └── doctor.py                      # Friendly CLI + HTML dashboard generator (`insaat-cad-doctor`): detects OS, CAD installs, ODA converter, runs a 5-second sample floorplan + XLSX takeoff self-test, and writes/opens `QuickStart-Dashboard.html`
├── claude_workspace_template/             # Ready-to-copy folder for Claude Code / Team projects
│   ├── .mcp.json                          # Pre-wired project MCP config for Claude Code
│   ├── CLAUDE.md                          # Non-technical team copilot rules enforcing Inspect → Backup → Execute → Render PNG → Critique → Deliver
│   └── .claude/
│       └── skills/
│           └── aec-autocad-copilot/
│               └── SKILL.md               # Step-by-step AEC drafting, takeoff (metraj), layer cleanup, and PDF redline workflow skill
├── installers/
│   ├── Setup-Windows.bat                  # Double-click Windows wizard for non-technical users (sets up uv/venv, optional AutoCAD LT Startup LISP registration, creates Desktop/Documents CAD workspace, runs doctor, opens QuickStart-Dashboard.html)
│   ├── install_windows.ps1                # Underlying clean PowerShell helper called by Setup-Windows.bat (with native folder-picker dialog fallback)
│   └── Setup-Mac.command                  # Double-click macOS wizard (`chmod +x`) that sets up workspace, runs self-test, and opens QuickStart-Dashboard.html
├── scripts/
│   └── build_release.py                   # Builds `dist/insaat-autocad.mcpb` via `mcpb` AND assembles `dist/Friend-Starter-Pack/` ready to zip & send to the friend
└── tests/
    ├── test_ezdxf_engine.py               # CRUD, checkpoints/undo, layer standard remapping (dry_run + apply)
    ├── test_aec_plan_critique_takeoff.py  # Builds a multi-room floor plan, renders PNG, verifies non-empty valid PNG bytes, runs critique QA, generates `.xlsx` takeoff & verifies openpyxl cell totals
    ├── test_pdf_ingest_and_diff.py        # Generates a vector PDF via pymupdf, extracts vector geometry/text, and runs drawing revision diff
    ├── test_security_and_lisp_guard.py    # Path traversal blocking, automatic backup creation, dangerous AutoLISP rejection (shell/registry/outside paths), prompt-injection-in-MTEXT sanitization
    └── test_mcp_server_e2e.py             # Spawns/connects to the actual MCP server, verifies tool count <= 14 (subscription-safe token footprint!), verifies `readOnlyHint`/`destructiveHint` annotations, and executes an end-to-end tool workflow
```

---

## 3. Critical Engineering Requirements

1. **Subscription-Safe Tool Footprint (Hard Gate):**
   - Keep top-level advertised MCP tools to **12 tools** (`cad_status`, `drawing_manage`, `drawing_inspect`, `drawing_render`, `drawing_critique`, `entity_action`, `layer_standard`, `aec_takeoff`, `aec_plan_builder`, `pdf_redline_ingest`, `cad_script_exec`, `catalog_search`) as specified in `docs/ARCHITECTURE.md`.
   - Every tool MUST carry accurate MCP `ToolAnnotations` (`title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`) so Claude Desktop doesn't spam non-technical users with scary confirmation modals on read-only inspections, renders, or takeoffs.
   - Expose **4 built-in MCP Prompts** (`takeoff_to_excel`, `clean_drawing_layers`, `draft_floor_plan`, `audit_and_critique`) so non-technical users see ready-made slash/starter actions right inside Claude Desktop's `+` menu!
2. **Visual + Deterministic Feedback Loop:**
   - `drawing_render` must return inline MCP `Image` content (PNG) alongside concise metadata (extents, entity count, output path) so Claude visually inspects every drawing edit.
   - Mutating operations in `entity_action` and `aec_plan_builder` should support `include_render: bool = False` and always auto-create a restore checkpoint + `.cad_backups/` file copy before overwriting an existing file on disk.
3. **Bilingual Business Polish (English + Turkish Construction Support):**
   - Support `INSAAT_LANG=en|tr` (configured in `manifest.json` `user_config`).
   - Include built-in `TR_INSAAT` and `AIA` layer presets and bilingual Excel `.xlsx` takeoff column headers (e.g., EN: *Category / Layer / Item / Count / Length (m) / Area (m²)*; TR: *Kategori / Katman / Kalem / Adet / Uzunluk (m) / Alan (m²)*) with styled headers, auto-sized columns, and summary formulas in `openpyxl`.
4. **Valid `.mcpb` Bundle (`manifest.json` v0.4):**
   - Strictly conform to `./node_modules/@anthropic-ai/mcpb/schemas/mcpb-manifest-v0.4.schema.json`.
   - Include `user_config` fields (`workspace_dir` of type `"directory"`, `preferred_backend` of type `"string"`, `language` of type `"string"`) mapped cleanly into `server.mcp_config.env` via `${user_config.workspace_dir}`, etc.
   - Generate a clean PNG icon (`icon.png`, e.g., 256x256 geometric CAD blueprint icon created programmatically via Pillow) referenced by `manifest.json`.
   - Validate with `./node_modules/.bin/mcpb validate manifest.json` and pack `dist/insaat-autocad.mcpb` via `scripts/build_release.py`.
5. **Turnkey `dist/Friend-Starter-Pack/` Output:**
   - `scripts/build_release.py` must assemble `dist/Friend-Starter-Pack/` containing:
     - `1-Click-Claude-Desktop-Extension/insaat-autocad.mcpb`
     - `Setup-Windows.bat`, `install_windows.ps1`, `Setup-Mac.command`
     - `Sample-Workspace/` (with `sample_villa_plan.dxf` pre-generated by `plan_builder`, `sample_takeoff.xlsx`, `.mcp.json`, `CLAUDE.md`, `.claude/skills/aec-autocad-copilot/SKILL.md`)
     - `QuickStart-Dashboard.html` (clean, self-contained offline visual guide + diagnostic report + 1-click copy buttons for starter prompts in both English and Turkish)
     - `HOW_TO_USE.md` (plain-language 3-step guide for a non-technical business owner setting up Claude Desktop & Claude Team / Claude Code).

---

## 4. Definition of Done (Run & Verify Everything Before Concluding)

Before finishing, run all of the following locally and fix any failures until every check is 100% green:
1. `./.venv/bin/pip install -e . --no-build-isolation --no-deps` (so `insaat_autocad_mcp` is installed editable offline in `.venv`).
2. `./.venv/bin/ruff check src tests scripts`
3. `./.venv/bin/pytest -q` (all unit + e2e MCP server + PNG render + XLSX takeoff + PDF ingest + security tests passing).
4. `./node_modules/.bin/mcpb validate manifest.json`
5. `./.venv/bin/python scripts/build_release.py` (verifying `dist/insaat-autocad.mcpb` passes `./node_modules/.bin/mcpb info dist/insaat-autocad.mcpb` and `dist/Friend-Starter-Pack/` is completely populated with sample `.dxf`, `.png`, `.xlsx`, and `QuickStart-Dashboard.html`).
```
