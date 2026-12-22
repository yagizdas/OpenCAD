# Turnkey SOTA AutoCAD & AEC MCP Architecture (`insaat-autocad-mcp`)

## 1. Design Goals (Built for a Non-Technical AEC / Construction Business)

**ChatGPT and Claude are equal clients.** Both use the same 12 tools, server instructions, drafting rules and review checklist. `CADAIF-Windows.exe` connects either or both: ChatGPT through the `config.toml` it shares with Codex, Claude Desktop through the `.mcpb` extension. Second checks run as subagents inside the user's own app and plan. The server never calls a model API.

1. **Zero-Config "Download & Click" Experience:**
   - **Claude Desktop (Team / Pro / Max seats):** Delivered as a single **`.mcpb` (MCP Bundle v0.4)** extension (`dist/cadaif.mcpb`). Non-technical staff drag-and-drop it onto Claude Desktop (or open *Settings → Extensions → Install Extension*), pick their project Drawings folder in Claude Desktop's native folder picker, and start chatting.
   - **One-Click Companion Installer (`Setup-Windows.bat` / `Setup-Mac.command`):** Auto-registers the AutoCAD LT LISP bridge into AutoCAD's Startup/Trusted Paths, checks for ODA File Converter (`DWG ↔ DXF`), configures a ready-to-open **Claude Code / Team project folder** (`.mcp.json`, `CLAUDE.md`, `.claude/skills/`), and opens a 1-page visual **Connection Doctor & Starter Prompts** dashboard.
2. **Subscription-Safe Token Budget (Protects Claude Team & Claude Code Rolling Limits):**
   - Exposing 240+ granular tools injects ~30k tokens into *every* turn and rapidly burns Claude's 5-hour rolling session cap.
   - Instead, the server exposes **12 consolidated, annotated core tools (~1,500 tokens total)** plus a progressive `catalog_search` discovery bridge (`search` / `describe` / `invoke`) and a sandboxed `cad_script_exec` batch runner.
3. **Closed-Loop SOTA Accuracy (`Inspect → Checkpoint → Draw/Script → Render PNG → Critique → Deliver`):**
   - Every mutation creates an automatic `.cad_backups/` snapshot + in-session undo checkpoint.
   - Multimodal visual feedback (`drawing_render` returning inline PNG `Image` content) is paired with deterministic geometric QA (`drawing_critique`) so Claude never delivers overlapping walls, unclosed room polylines, or misattributed dimensions blindly.
4. **Works Across Every Office CAD Setup (4-Tier Auto-Detecting Backend Router):**
   - Construction firms rarely have uniform licenses—principals may sit on Macs or laptops without AutoCAD, drafters may run **AutoCAD LT 2024+** or **ZWCAD/GstarCAD**, and senior engineers run **Full AutoCAD / Civil 3D**. The router auto-detects the best available engine at runtime.

---

## 2. System Topology

```mermaid
flowchart TD
    subgraph Clients["ChatGPT and Claude subscription clients (no API keys needed)"]
        GP["ChatGPT desktop app, Work and Codex\n(config.toml + AGENTS.md + reviewer)"]
        CD["Claude Desktop App\n(1-Click .mcpb Extension)"]
        CC["Claude Code CLI / VS Code\n(.mcp.json + CLAUDE.md + Skill)"]
    end

    subgraph Server["insaat-autocad-mcp (FastMCP / MCP v2 stdio Server)"]
        Tools["12 Consolidated Annotated Tools\n+ catalog_search + MCP Starter Prompts"]
        Guard["Safety & Quality Layer\nPath Sandbox • LISP AST Guard • Auto-Backup • Critique Gate"]
        Router["4-Tier Auto-Detecting CAD Backend Router"]
    end

    subgraph Backends["Execution Backends"]
        B1["Tier 1: Windows Live COM\nFull AutoCAD • Civil 3D • ZWCAD • GstarCAD"]
        B2["Tier 2: Windows File-IPC + AutoLISP\nAutoCAD LT 2024+ (mcp_dispatch.lsp)"]
        B3["Tier 3: Headless Native Batch\nacCoreConsole.exe (.scr / .lsp on .dwg)"]
        B4["Tier 4: Universal Offline Engine\nezdxf + ODA DWG↔DXF + PyMuPDF + Matplotlib PNG + OpenPyXL XLSX"]
    end

    GP -->|stdio JSON-RPC| Tools
    CD -->|stdio JSON-RPC| Tools
    CC -->|stdio JSON-RPC| Tools
    Tools --> Guard --> Router
    Router --> B1
    Router --> B2
    Router --> B3
    Router --> B4
```

---

## 3. Synthesis of Local Pulled Reference Repositories (`./references/`)

All four SOTA open-source implementations are pre-cloned in `./references/` for offline synthesis:

| Reference Repo | What We Adopt Into the Unified Package |
| :--- | :--- |
| `references/U-C4N-Autocad-MCP` | • `DISCOVERY_MODE=search` progressive tool discovery (`discovery/`)<br>• Architectural drafting & QA (`engineering/arch/` walls, rooms, openings, stairs, schedules; `engineering/critique.py`; `engineering/understand/takeoff.py` & `diff.py`)<br>• Security & LISP sandboxing (`security.py`, `security_lisp.py`, `backends/checkpoints.py`, `backends/com_backend.py`)<br>• Verified drafting workflow skill (`.claude/skills/autocad-mcp-premium/`) |
| `references/puran-water-autocad-mcp` | • Consolidated operation-dispatched tool surface (`src/autocad_mcp/server.py`)<br>• Focus-free **AutoCAD LT 2024+** File-IPC queue & AutoLISP worker (`src/autocad_mcp/backends/file_ipc.py`, `lisp-code/mcp_dispatch.lsp`, `mcp_worker.lsp`, `attribute_tools.lsp`, `revision_tools.lsp`) |
| `references/daobataotie-CAD-MCP` | • Multi-CAD COM ProgID probing (`AutoCAD.Application`, `ZWCAD.Application`, `Gcad.Application`) in `src/cad_controller.py` |
| `references/PabloDeCortes-autocad-2026-mcp` | • `acCoreConsole.exe` headless native `.dwg` script runner patterns for batch plotting/auditing |

---

## 4. The 12 Subscription-Safe Core Tools

| # | Tool | Annotations | Purpose |
| :--- | :--- | :--- | :--- |
| 1 | `cad_status` | `readOnlyHint: true` | Active backend (`com`, `lisp_ipc`, `accore`, `ezdxf`), CAD version, ODA converter availability, allowed workspace paths, active drawing state. |
| 2 | `drawing_manage` | `destructiveHint: false` | `open`, `create`, `info`, `save`, `save_copy`, `undo`, `redo`, `checkpoint_create`, `checkpoint_restore`, `export_pdf`, `convert_dwg_dxf`, `purge`. |
| 3 | `drawing_inspect` | `readOnlyHint: true` | Structured summary of layers, blocks/attributes, text/MTEXT, dimensions, closed room polylines, title blocks, units, and bounding extents. |
| 4 | `drawing_render` | `readOnlyHint: true` | Renders full layout/modelspace or bbox window `[xmin, ymin, xmax, ymax]` to high-DPI PNG and returns inline MCP `Image` content for Claude vision inspection. |
| 5 | `drawing_critique` | `readOnlyHint: true` | Deterministic QA gate: unclosed room boundaries, zero-length/duplicate segments, layer-0 leaks, overlapping labels, unit mismatches, and dimension truth mismatches. |
| 6 | `entity_action` | `destructiveHint: true` | Consolidated CRUD & query (`create_*`, `get`, `list`, `move`, `copy`, `rotate`, `scale`, `mirror`, `offset`, `fillet`, `erase`, `modify_where` with `dry_run` preview). |
| 7 | `layer_standard` | `destructiveHint: false` | Audit, create, lock/unlock, and remap layers to AEC standards (AIA, ISO 13567, and Turkish/EN construction presets: `A-WALL`/`A-DUVAR`, `S-COL`/`S-KOLON`, `A-DOOR`/`A-KAPI`, `M-HVAC`, `E-POWR`). |
| 8 | `aec_takeoff` | `readOnlyHint: true` | Construction quantity takeoff (*metraj*): block schedules, linear wall/pipe/cable lengths by layer, net room/hatch areas (`m²`/`ft²`), and formatted `.xlsx` (`openpyxl`) / `.csv` export. |
| 9 | `aec_plan_builder` | `destructiveHint: true` | High-level parametric AEC generator: double-line walls, door/window openings with swings, structural grid axes, room stamps (`m²`), and standard title blocks. |
| 10 | `pdf_redline_ingest` | `readOnlyHint: true` | Uses `pymupdf` (`PyMuPDF`) to extract vector lines/paths, text callouts, revision tables, and page PNGs from architectural/engineering PDFs, plus `drawing_diff` comparison. |
| 11 | `cad_script_exec` | `destructiveHint: true` | Sandboxed batch runner (executes validated `ezdxf` recipe operations or AST-checked AutoLISP inside an auto-checkpoint) so 100-part parametric edits take 1 turn instead of 100. |
| 12 | `catalog_search` | `readOnlyHint: true` | Progressive discovery (`search`, `describe`, `invoke`) over extended specialist recipes (sheet sets, revision clouds, mechanical/P&ID helpers) with near-zero idle token overhead. |

---

## 5. Non-Technical Packaging & Distribution (`dist/Friend-Starter-Pack/`)

1. **`cadaif.mcpb`** — Validated MCPB v0.4 bundle (`manifest.json` using `server.type: "uv"`, `user_config` directory picker for `workspace_dir`, `preferred_backend`, and `language` (`en`/`tr`)).
2. **`Setup-Windows.bat` & `Setup-Mac.command`** — Double-click zero-jargon setup scripts that:
   - Check/install `uv` if missing (or use bundled launcher), verify Python dependencies, and run `doctor.py`.
   - Optionally register `mcp_dispatch.lsp` into AutoCAD / AutoCAD LT's trusted startup path on Windows.
   - Generate a ready-to-use `My-CAD-Workspace/` folder preloaded with `.mcp.json`, `CLAUDE.md`, `.claude/skills/aec-autocad-copilot/SKILL.md`, a sample architectural floor plan (`sample_villa_plan.dxf`), and an output `Takeoffs/` folder.
   - Open `QuickStart-Dashboard.html` in the user's browser showing green connection lights and 6 one-click copyable business prompts (Quantity Takeoff to Excel, Layer Standard Cleanup, Floor Plan Sketching, PDF Markup Audit, Revision Diff, Title-Block Batch Update).
