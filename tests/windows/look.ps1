# Click through the real app by its accessible button names and save what Windows shows.
param($Exe = "dist/CADAIF-Windows.exe")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem, System.Drawing, System.Windows.Forms, UIAutomationClient, UIAutomationTypes
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class Win { public struct R { public int L,T,Rt,B; }
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern bool SystemParametersInfo(uint a, uint n, IntPtr on, uint save);
[DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string c, IntPtr t); }
"@
[void][Win]::SetProcessDPIAware()
# Test computers have animations off. Most people have them on.
foreach ($effect in 0x103F, 0x1003) { [void][Win]::SystemParametersInfo($effect, 0, 1, 0) }
"Animations: $([Windows.Forms.SystemInformation]::IsMenuAnimationEnabled), remote: $([Windows.Forms.SystemInformation]::TerminalServerSession)"
New-Item -ItemType Directory -Force screens | Out-Null
$app = Start-Process $Exe -PassThru
$auto = [System.Windows.Automation.AutomationElement]
function Window {
    for ($i = 0; $i -lt 40; $i++) {
        $app.Refresh()
        if ($app.HasExited) { throw "The app closed with code $($app.ExitCode)" }
        if ($app.MainWindowHandle -ne 0) { return $app.MainWindowHandle }
        Start-Sleep -Milliseconds 500
    }
    throw "No window appeared"
}
function Save($name) {
    Start-Sleep -Milliseconds 1200
    $h = Window
    $r = New-Object Win+R
    [void][Win]::GetWindowRect($h, [ref]$r)
    $image = New-Object Drawing.Bitmap ($r.Rt - $r.L), ($r.B - $r.T)
    $g = [Drawing.Graphics]::FromImage($image)
    $dc = $g.GetHdc()
    [void][Win]::PrintWindow($h, $dc, 2)
    $g.ReleaseHdc($dc)
    $image.Save("$PWD/screens/$name.png")
    "$name $($image.Width)x$($image.Height)"
}
# Fail when the model looks the same in two pictures.
function Moved($first, $second) {
    $a = New-Object Drawing.Bitmap "$PWD/screens/$first.png"
    $b = New-Object Drawing.Bitmap "$PWD/screens/$second.png"
    $changed = 0
    for ($x = 20; $x -lt 420; $x += 5) { for ($y = 180; $y -lt 480; $y += 5) {
        if ([Math]::Abs($a.GetPixel($x, $y).G - $b.GetPixel($x, $y).G) -gt 6) { $changed++ }
    } }
    $a.Dispose(); $b.Dispose()
    "$first to ${second}: $changed points changed"
    if ($changed -lt 40) { throw "The model did not move" }
}
function Desktop($name) {
    $area = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object Drawing.Bitmap $area.Width, $area.Height
    [Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
    $image.Save("$PWD/screens/$name.png")
}
function Find($name) {
    $root = $auto::FromHandle((Window))
    $match = New-Object System.Windows.Automation.PropertyCondition $auto::NameProperty, $name
    $found = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $match)
    if ($found) { return $found }
    # The two app cards carry a second line.
    $all = [System.Windows.Automation.Condition]::TrueCondition
    $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $all) |
        Where-Object { $_.Current.Name -match "^$([regex]::Escape($name))\W+One " } | Select-Object -First 1
}
function Await($name, $seconds) {
    for ($i = 0; $i -lt $seconds; $i++) { if (Find $name) { return }; Start-Sleep 1 }
    Desktop "failed"
    throw "Waited $seconds seconds for $name"
}
# Start the tools exactly as the ChatGPT settings file says, and use one.
function Connect {
    $config = Get-Content -Raw "$HOME/.codex/config.toml"
    $python = [regex]::Match($config, 'command = "(.*)"').Groups[1].Value.Replace("\\", "\")
    & $python "$PSScriptRoot/connect.py"
    if ($LASTEXITCODE) { throw "The ChatGPT connection did not work" }
}
function Age($extension) {
    $zip = [IO.Compression.ZipFile]::Open($extension, "Update")
    $entry = $zip.GetEntry("manifest.json")
    $reader = New-Object IO.StreamReader $entry.Open()
    $text = $reader.ReadToEnd() -replace '"version":"[0-9.]+"', '"version":"1.0.0"'
    $reader.Dispose(); $entry.Delete()
    $writer = New-Object IO.StreamWriter $zip.CreateEntry("manifest.json").Open()
    $writer.Write($text); $writer.Dispose(); $zip.Dispose()
}
function Click($name) {
    $button = Find $name
    if (-not $button) { throw "No button named $name" }
    # The message Windows sends for a click. Posted, so a dialog cannot hold up this script.
    [void][Win]::PostMessage([IntPtr]$button.Current.NativeWindowHandle, 0xF5, 0, 0)
    Start-Sleep -Milliseconds 700
}
try {
    Save "0-building"; Start-Sleep 4; Save "1-start"; Moved "0-building" "1-start"
    Click "Türkçe"; Save "2-start-tr"
    Click "English"
    Click "Change"
    Start-Sleep 2
    $picker = [Win]::FindWindow("#32770", 0)
    if ($picker -eq 0) { throw "The folder window did not open" }
    Desktop "2b-folder"
    [void][Win]::PostMessage($picker, 0x10, 0, 0)
    Start-Sleep 1
    Click "Claude"; Save "3-no-claude-help"
    Click "Copy extension file path"; Save "4-copied"
    Click "Back"; Save "5-install"; Start-Sleep 5; Save "5b-daylight"; Moved "5-install" "5b-daylight"
    Click "Already installed? Try the sample"; Save "6-work"
    $state = Get-Content (Join-Path $env:LOCALAPPDATA "InsaatCAD/Guide/active-project.json") | ConvertFrom-Json
    # Stand in for Claude finding the tools.
    [IO.File]::WriteAllText((Join-Path $state.Folder ".insaat-$($state.Id).ready"), "12")
    Start-Sleep 4
    Save "7-done"
    # Now the same for ChatGPT, with the real download and settings file.
    Click "Connect ChatGPT too"; Save "8-chatgpt"
    Click "Download and connect"; Await "Copy test message" 300; Save "9-restart"
    npx --yes @openai/codex mcp get cadaif --json
    if ($LASTEXITCODE) { throw "Codex could not read the settings" }
    Connect; Await "Show Claude setup" 15; Save "10-both"
    if (-not (Test-Path (Join-Path $state.Folder ".codex/agents/drawing-reviewer.toml"))) { throw "No ChatGPT reviewer" }

    # Make both connections old and open the app again.
    $app.Kill(); $app.WaitForExit()
    Get-ChildItem "$env:LOCALAPPDATA/InsaatCAD/Guide/*/Insaat-CAD.mcpb" | ForEach-Object { Age $_.FullName }
    $script:app = Start-Process $Exe -PassThru
    Await "Update Claude" 15; Save "11-update-both"
    Click "Update ChatGPT"; Await "Copy test message" 300; Connect
    Await "Update Claude" 15; Save "12-claude-next"
    if (Find "Update ChatGPT") { throw "ChatGPT still looks old" }
    $state | Format-List
    Get-ChildItem -Force $state.Folder | Select-Object Name, Length | Format-Table
    if (Find "Copy Excel request") { throw "The app did not notice the connection" }
} finally {
    if (-not $app.HasExited) { $app.Kill() }
}
