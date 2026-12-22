# Click through the real app by its accessible button names and save what Windows shows.
param($Exe = "dist/CADAIF-Windows.exe")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing, System.Windows.Forms, UIAutomationClient, UIAutomationTypes
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class Win { public struct R { public int L,T,Rt,B; }
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string c, IntPtr t); }
"@
[void][Win]::SetProcessDPIAware()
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
function Desktop($name) {
    $area = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object Drawing.Bitmap $area.Width, $area.Height
    [Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
    $image.Save("$PWD/screens/$name.png")
}
function Find($name) {
    $root = $auto::FromHandle((Window))
    $match = New-Object System.Windows.Automation.PropertyCondition $auto::NameProperty, $name
    $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $match)
}
function Click($name) {
    $button = Find $name
    if (-not $button) { throw "No button named $name" }
    # The message Windows sends for a click. Posted, so a dialog cannot hold up this script.
    [void][Win]::PostMessage([IntPtr]$button.Current.NativeWindowHandle, 0xF5, 0, 0)
    Start-Sleep -Milliseconds 700
}
try {
    Save "1-start"
    Click "Türkçe"; Save "2-start-tr"
    Click "English"
    Click "Change"
    Start-Sleep 2
    $picker = [Win]::FindWindow("#32770", 0)
    if ($picker -eq 0) { throw "The folder window did not open" }
    Desktop "2b-folder"
    [void][Win]::PostMessage($picker, 0x10, 0, 0)
    Start-Sleep 1
    Click "Set up with Claude"; Save "3-no-claude-help"
    Click "Copy extension file path"; Save "4-copied"
    Click "Back"; Save "5-install"
    Click "Already installed? Try the sample"; Save "6-work"
    $state = Get-Content (Join-Path $env:LOCALAPPDATA "InsaatCAD/Guide/active-project.json") | ConvertFrom-Json
    # Stand in for Claude finding the tools.
    [IO.File]::WriteAllText((Join-Path $state.Folder ".insaat-$($state.Id).ready"), "12")
    Start-Sleep 4
    Save "7-done"
    Desktop "8-desktop"
    $state | Format-List
    Get-ChildItem -Force $state.Folder | Select-Object Name, Length | Format-Table
    if (Find "Copy Excel request") { throw "The app did not notice the connection" }
} finally {
    if (-not $app.HasExited) { $app.Kill() }
}
