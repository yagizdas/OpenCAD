#!/bin/bash
set -euo pipefail
trap 'echo "Setup could not finish. Check your internet connection and write access, then try again."; read -r -p "Press Return to close." || true' ERR
cd "$(dirname "$0")"
pack="$PWD"
home="$HOME/Library/Application Support/InsaatCAD"
mkdir -p "$home"
export PATH="$home/tools/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "Choose the parent folder for a new My-CAD-Workspace."
parent="$(osascript -e 'POSIX path of (choose folder with prompt "Choose a project folder / Proje klasörü seçin" default location (path to documents folder))')" || exit 0
lang="$(osascript -e 'button returned of (display dialog "Workbook language / Excel dili" buttons {"tr","en"} default button "en")')" || exit 0
folder="${parent}My-CAD-Workspace"
if [[ -e "$folder" ]]; then folder="$folder-$(date +%Y%m%d-%H%M%S)"; fi
echo "Preparing the local drawing tools. First setup may download Python and packages."
if ! command -v uv >/dev/null; then
  if command -v brew >/dev/null; then
    brew install uv
  elif xcode-select -p >/dev/null 2>&1 || [[ "$(command -v python3 || true)" != "/usr/bin/python3" ]]; then
    python3 -m venv "$home/tools"
    "$home/tools/bin/python" -m pip install uv
  else
    echo "Install the signed Python 3 package, then reopen Setup."
    open "https://www.python.org/downloads/macos/"
    false
  fi
fi
runtime="$home/runtime-1.0"
if [[ ! -x "$runtime/bin/python" ]]; then uv venv --python 3.13 "$runtime"; fi
uv pip install --python "$runtime/bin/python" "$pack/Package"
mkdir "$folder"
for item in .mcp.json CLAUDE.md .claude AGENTS.md .agents .codex; do
  ditto "$pack/Sample-Workspace/$item" "$folder/$item"
done
"$runtime/bin/python" -I -m insaat_autocad_mcp.doctor --workspace "$folder" --language "$lang" --configure-client --open
echo "Ready. Open $folder in ChatGPT, Codex or Claude Code, or select it in the Claude Desktop extension."
