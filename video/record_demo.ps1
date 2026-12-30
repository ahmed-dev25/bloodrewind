#Requires -Version 5.1
<#
Records the REAL BloodRewind demo on the live desktop with ffmpeg (ddagrab, 1920x1080 @ 60 fps):
  - the stage shows synthetic blood-themed "work screens" (Notes, Invoice, Terminal, Chat)
  - the real bloodrewind.exe captures them silently (GDI + Windows OCR + SQLite FTS5)
  - the real palette opens with Ctrl+Shift+Space, types "blue velvet" and shows ranked results
Writes work\rec.mp4, work\events.json and work\demo-data\ (test DB, isolated from the user's data).
Run from the video folder:  powershell -ExecutionPolicy Bypass -File record_demo.ps1
#>
param(
    [string]$Exe = (Join-Path (Split-Path -Parent $PSScriptRoot) "dist\bloodrewind.exe"),
    [double]$Duration = 28.4,
    [switch]$SkipRecord   # choreography + DB check only (no ffmpeg)
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$work = Join-Path $root "work"
$stageScript = Join-Path $root "stage_player.ps1"
$sceneFile = Join-Path $work "scene.txt"
$recPath = Join-Path $work "rec.mp4"
$eventsPath = Join-Path $work "events.json"
$ffLog = Join-Path $work "ffmpeg.log"
New-Item -ItemType Directory -Force -Path $work | Out-Null

Add-Type @"
using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;
public static class RwRec {
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder sb, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string cls, string title);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
    [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, UIntPtr e);
    [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte sc, uint f, UIntPtr e);
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X; public int Y; }
    public static IntPtr Find(uint pid, string title) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            uint wp; GetWindowThreadProcessId(h, out wp);
            if (wp == pid) { var t = new StringBuilder(256); GetWindowTextW(h, t, 256); if (t.ToString() == title) { found = h; return false; } }
            return true;
        }, IntPtr.Zero);
        return found;
    }
    public static IntPtr FindByTitle(string title) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            var t = new StringBuilder(256); GetWindowTextW(h, t, 256);
            if (t.ToString() == title) { found = h; return false; }
            return true;
        }, IntPtr.Zero);
        return found;
    }
    public static string FgTitle() {
        var sb = new StringBuilder(512);
        GetWindowTextW(GetForegroundWindow(), sb, 512);
        return sb.ToString();
    }
    // Makes the stage window the real foreground window (so the recorded frame carries
    // "powershell.exe / Work Stage" instead of whatever console happened to be in front).
    // Retries with a synthetic Alt tap to get past the Windows foreground lock.
    public static bool Focus(IntPtr h) {
        for (int i = 0; i < 25; i++) {
            keybd_event(0x12, 0x38, 0, UIntPtr.Zero);
            keybd_event(0x12, 0x38, 2, UIntPtr.Zero);
            BringWindowToTop(h);
            SetForegroundWindow(h);
            if (GetForegroundWindow() == h) return true;
            System.Threading.Thread.Sleep(15);
        }
        return GetForegroundWindow() == h;
    }
    public static void Hotkey(byte m1, byte s1, byte m2, byte s2, byte vk, byte sk) {
        keybd_event(m1, s1, 0, UIntPtr.Zero);
        keybd_event(m2, s2, 0, UIntPtr.Zero);
        keybd_event(vk, sk, 0, UIntPtr.Zero);
        keybd_event(vk, sk, 2, UIntPtr.Zero);
        keybd_event(m2, s2, 2, UIntPtr.Zero);
        keybd_event(m1, s1, 2, UIntPtr.Zero);
    }
    public static void Key(byte vk, byte sc) { keybd_event(vk, sc, 0, UIntPtr.Zero); keybd_event(vk, sc, 2, UIntPtr.Zero); }
}
"@
try { [void][RwRec]::SetProcessDpiAwarenessContext([IntPtr](-4)) } catch { }

$script:t0 = [DateTime]::UtcNow
$script:events = New-Object System.Collections.ArrayList

function NowRel { return ([DateTime]::UtcNow - $script:t0).TotalSeconds }
function Log([string]$kind, [string]$label, [int]$x = -1, [int]$y = -1) {
    [void]$script:events.Add([ordered]@{ kind = $kind; label = $label; x = $x; y = $y; t = [Math]::Round((NowRel), 3) })
}
function At([double]$t) {
    $target = $script:t0.AddSeconds($t)
    while ($true) {
        $left = ($target - [DateTime]::UtcNow).TotalMilliseconds
        if ($left -le 0.0) { break }
        if ($left -gt 20.0) { Start-Sleep -Milliseconds ([int]($left - 12.0)) }
        elseif ($left -gt 2.0) { [System.Threading.Thread]::Sleep(1) }
    }
}
function SetScene([string]$val) {
    # The stage player reads scene.txt every ~30 ms; retry briefly in case a read holds the file.
    for ($k = 0; $k -lt 80; $k++) {
        try { [System.IO.File]::WriteAllText($sceneFile, $val); return } catch { Start-Sleep -Milliseconds 3 }
    }
}
function MoveTo([int]$x, [int]$y, [double]$dur) {
    $c = New-Object RwRec+POINT; [void][RwRec]::GetCursorPos([ref]$c)
    $x0 = $c.X; $y0 = $c.Y
    $steps = [Math]::Max(6, [int]($dur * 55))
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    for ($i = 1; $i -le $steps; $i++) {
        $u = $i / $steps
        $e = 0.5 - 0.5 * [Math]::Cos([Math]::PI * $u)
        [void][RwRec]::SetCursorPos([int][Math]::Round($x0 + ($x - $x0) * $e), [int][Math]::Round($y0 + ($y - $y0) * $e))
        $target = $dur * 1000.0 * $i / $steps
        while ($sw.Elapsed.TotalMilliseconds -lt $target) { [System.Threading.Thread]::Sleep(1) }
    }
    [void][RwRec]::SetCursorPos($x, $y)
}

$dataDir = Join-Path $work "demo-data"
if (Test-Path $dataDir) { Remove-Item -Recurse -Force $dataDir }
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$savedCursor = New-Object RwRec+POINT; [void][RwRec]::GetCursorPos([ref]$savedCursor)
$stageProc = $null; $app = $null; $ff = $null
$oldData = $env:BLOODREWIND_DATA
try {
    Get-Process bloodrewind -ErrorAction SilentlyContinue | Stop-Process -Force
    if (Test-Path $recPath) { Remove-Item -Force $recPath }
    Remove-Item Env:BLOODREWIND_FIXTURE_BGRA, Env:BLOODREWIND_FIXTURE_W, Env:BLOODREWIND_FIXTURE_H, Env:BLOODREWIND_AUTOQUIT_MS -ErrorAction SilentlyContinue

    # pre-roll: black slate on the stage
    SetScene "0"
    $pwshExe = (Get-Process -Id $PID).Path
    # Do not pass -WindowStyle Hidden here: the stage form must really be shown (topmost, fullscreen).
    $stageProc = Start-Process -FilePath $pwshExe -ArgumentList @("-NoProfile", "-Sta", "-ExecutionPolicy", "Bypass", "-File", "`"$stageScript`"", "-Dir", "`"$work`"", "-Control", "`"$sceneFile`"") -PassThru
    $stageHwnd = [IntPtr]::Zero
    for ($i = 0; $i -lt 80 -and $stageHwnd -eq [IntPtr]::Zero; $i++) { Start-Sleep -Milliseconds 100; $stageHwnd = [RwRec]::FindByTitle("Work Stage") }
    if ($stageHwnd -eq [IntPtr]::Zero) { throw "stage window not found" }
    Start-Sleep -Milliseconds 500
    $fgOk = [RwRec]::Focus($stageHwnd)
    Write-Host ("stage foreground: " + $fgOk + " [" + [RwRec]::FgTitle() + "]")
    [void][RwRec]::SetCursorPos(1660, 940)

    # launch the real BloodRewind app against the isolated data directory
    $env:BLOODREWIND_DATA = $dataDir
    $env:BLOODREWIND_DEBUG = "1"
    $app = Start-Process -FilePath $Exe -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work "gui.out") -RedirectStandardError (Join-Path $work "gui.err")
    Start-Sleep -Milliseconds 3200   # let the worker take its first capture + tray + hotkeys settle

    if (-not $SkipRecord) {
        $total = 0.8 + $Duration + 0.4
        $ffArgs = @("-hide_banner", "-loglevel", "error", "-y", "-filter_complex", "`"ddagrab=0:framerate=60:draw_mouse=1,hwdownload,format=bgra`"",
            "-t", ("{0:F2}" -f $total), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv420p", "-g", "60", "`"$recPath`"")
        if (Test-Path $ffLog) { Remove-Item $ffLog -Force }
        $ff = Start-Process -FilePath "ffmpeg" -ArgumentList $ffArgs -PassThru -WindowStyle Hidden -RedirectStandardError $ffLog
        Start-Sleep -Milliseconds 900   # let ddagrab start on the black slate
    }

    # ---- t0: scene 1 appears (editor aligns on the first non-black frame) -------------------
    # Re-assert focus in case the app launch or the console took it during the pre-roll.
    if (-not [RwRec]::Focus($stageHwnd)) { Write-Host ("warn: stage not foreground before t0 [" + [RwRec]::FgTitle() + "]") }
    $script:t0 = [DateTime]::UtcNow
    SetScene "1"; Log "scene" "scene:1"
    At 5.6;  SetScene "2"; Log "scene" "scene:2"
    At 11.2; SetScene "3"; Log "scene" "scene:3"
    At 16.8; SetScene "4"; Log "scene" "scene:4"
    At 22.3; MoveTo 1180 420 0.5
    At 23.0
    Log "hotkey" "palette:open" 1180 420
    [RwRec]::Hotkey(0x11, 0x1D, 0x10, 0x2A, 0x20, 0x39)   # Ctrl+Shift+Space
    At 23.9
    Write-Host ("foreground after hotkey: " + [RwRec]::FgTitle())
    if ([RwRec]::FgTitle() -ne "BloodRewind") { throw ("palette did not take foreground: " + [RwRec]::FgTitle()) }
    Log "ui" "palette:visible"

    At 25.0
    Log "type" "query:start"
    Add-Type -AssemblyName System.Windows.Forms
    foreach ($ch in "blue velvet".ToCharArray()) {
        [System.Windows.Forms.SendKeys]::SendWait([string]$ch)
        Start-Sleep -Milliseconds 65
    }
    Log "type" "query:end"
    At 27.3
    Log "ui" "results:shown"
    At $Duration
    Log "end" "take"

    if ($ff -ne $null) {
        if (-not $ff.WaitForExit(9000)) { try { $ff.Kill() } catch {} }
        Write-Host ("ffmpeg exited: " + $ff.HasExited)
    }
} finally {
    Start-Sleep -Milliseconds 200
    if ($app -and -not $app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
    if ($ff -and -not $ff.HasExited) { try { $ff.Kill() } catch {} }
    SetScene "exit"
    Start-Sleep -Milliseconds 400
    if ($stageProc -and -not $stageProc.HasExited) { Stop-Process -Id $stageProc.Id -Force -ErrorAction SilentlyContinue }
    [void][RwRec]::SetCursorPos($savedCursor.X, $savedCursor.Y)
    if ($null -eq $oldData) { Remove-Item Env:BLOODREWIND_DATA -ErrorAction SilentlyContinue } else { $env:BLOODREWIND_DATA = $oldData }
    Remove-Item Env:BLOODREWIND_DEBUG -ErrorAction SilentlyContinue
    $doc = [ordered]@{
        duration_s = $Duration
        events = $script:events
    }
    ($doc | ConvertTo-Json -Depth 6) | Set-Content -Path $eventsPath -Encoding utf8
    Write-Host "events -> $eventsPath"
}

# verify what the real app captured and can find
$env:BLOODREWIND_DATA = $dataDir
Write-Host "=== stats"
& $Exe --stats 2>&1 | ForEach-Object { Write-Host $_ }
Write-Host "=== search 'blue velvet'"
& $Exe --search "blue velvet" -n 5 2>&1 | ForEach-Object { Write-Host $_ }
Write-Host "=== search '0x8007'"
& $Exe --search "0x8007" -n 5 2>&1 | ForEach-Object { Write-Host $_ }
Write-Host "=== gui.out"
Get-Content (Join-Path $work "gui.out") -ErrorAction SilentlyContinue | Select-Object -First 6 | ForEach-Object { Write-Host $_ }
