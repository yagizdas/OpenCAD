$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$homeDir = Join-Path $env:LOCALAPPDATA 'InsaatCAD'
New-Item -ItemType Directory -Force -Path $homeDir | Out-Null
$parent = [Environment]::GetFolderPath('MyDocuments')
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = 'Choose a parent folder for My-CAD-Workspace'
$dialog.SelectedPath = $parent
try {
    if ($dialog.ShowDialog() -ne 'OK') { exit 0 }
    $parent = $dialog.SelectedPath
} catch {
    Write-Host "Using Documents: $parent"
} finally { $dialog.Dispose() }
$project = Join-Path $parent 'My-CAD-Workspace'
if (Test-Path -LiteralPath $project) { $project += '-' + (Get-Date -Format yyyyMMdd-HHmmss) }
$lang = 'en'
if ([Windows.Forms.MessageBox]::Show('Use Turkish for Excel and prompts? / Excel ve istemler Turkce olsun mu?', 'CADAIF', 'YesNo') -eq 'Yes') { $lang = 'tr' }
Write-Host 'Preparing local CAD tools. First setup may download Python and packages.'
$env:Path += ";$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:USERPROFILE\.local\bin"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id astral-sh.uv --exact --source winget --scope user
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv "$homeDir\tools"
        & "$homeDir\tools\Scripts\python.exe" -m pip install uv
        $env:Path = "$homeDir\tools\Scripts;$env:Path"
    }
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Install uv with Windows App Installer and reopen Setup.' }
$runtime = Join-Path $homeDir 'runtime-1.0'
$python = Join-Path $runtime 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    uv venv --python 3.13 $runtime
    if ($LASTEXITCODE -ne 0) { throw 'Python setup failed.' }
}
uv pip install --python $python "$PSScriptRoot\Package"
if ($LASTEXITCODE -ne 0) { throw 'CAD package setup failed.' }
New-Item -ItemType Directory -Path $project | Out-Null
Get-ChildItem -LiteralPath "$PSScriptRoot\Sample-Workspace" -Force | Where-Object { $_.Name -in @(".mcp.json", "CLAUDE.md", ".claude", "AGENTS.md", ".agents", ".codex") } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $project -Recurse
}
if ([Windows.Forms.MessageBox]::Show('Register the optional AutoCAD LT 2024+ startup plug-in for your user account? Close AutoCAD before accepting.', 'CADAIF', 'YesNo') -eq 'Yes') {
    $bundle = Join-Path $env:APPDATA 'Autodesk\ApplicationPlugins\InsaatCAD.bundle'
    if (Test-Path -LiteralPath $bundle) {
        Write-Host 'Existing plug-in preserved.'
    } else {
        New-Item -ItemType Directory -Path "$bundle\Contents" -Force | Out-Null
        Copy-Item -LiteralPath "$PSScriptRoot\Package\src\insaat_autocad_mcp\lisp\mcp_dispatch.lsp" -Destination "$bundle\Contents"
        Copy-Item -LiteralPath "$PSScriptRoot\PackageContents.xml" -Destination $bundle
    }
    [Windows.Forms.MessageBox]::Show('Restart AutoCAD and run INSAAT in a saved drawing. If unavailable, use APPLOAD and add mcp_dispatch.lsp to Startup Suite. See HOW_TO_USE.md.') | Out-Null
}
& $python -I -m insaat_autocad_mcp.doctor --workspace $project --language $lang --configure-client --open
if ($LASTEXITCODE -ne 0) { throw 'The drawing test failed.' }
[Windows.Forms.MessageBox]::Show("Ready. Use this folder in ChatGPT, Codex, Claude Desktop or Claude Code:$([Environment]::NewLine)$project") | Out-Null
