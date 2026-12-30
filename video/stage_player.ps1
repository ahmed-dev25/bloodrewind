# Fullscreen borderless stage that shows slide<N>.png selected by a small control file.
# The real BloodRewind app records/OCRs this screen; the real palette opens on top of it.
#
# Every slide is its own pre-painted fullscreen topmost window, stacked 4..0 (slide 0 on top).
# Switching scenes only changes the Z-order of already-painted windows, which DWM presents
# atomically - repainting one window's bitmap top-to-bottom was slow on the VM and showed up
# as a visible top-down reveal in the 60 fps capture.
param(
    [string]$Dir = (Join-Path $PSScriptRoot "work"),
    [string]$Control = (Join-Path $PSScriptRoot "work\scene.txt")
)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class StageWin {
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
}
"@
try { [void][StageWin]::SetProcessDpiAwarenessContext([IntPtr](-4)) } catch { [void][StageWin]::SetProcessDPIAware() }
[System.Windows.Forms.Application]::EnableVisualStyles()

$script:slides = @{}
$files = [ordered]@{ "0" = "slide0.png"; "1" = "slide1.png"; "2" = "slide2.png"; "3" = "slide3.png"; "4" = "slide4.png" }
foreach ($k in @($files.Keys)) {
    $p = Join-Path $Dir $files[$k]
    if (-not (Test-Path -LiteralPath $p)) { continue }
    $src = [System.Drawing.Image]::FromFile($p)
    $bmp = New-Object System.Drawing.Bitmap($src.Width, $src.Height, [System.Drawing.Imaging.PixelFormat]::Format32bppPArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy
    $g.DrawImage($src, 0, 0, $src.Width, $src.Height)
    $g.Dispose()
    $src.Dispose()
    $script:slides[$k] = $bmp
}

$script:forms = @{}
foreach ($k in @($files.Keys)) {
    if (-not $script:slides.ContainsKey($k)) { continue }
    $f = New-Object System.Windows.Forms.Form
    # Only slide 0 keeps the plain "Work Stage" title so the recorder can always find its hwnd
    # (EnumWindows returns the first match in z-order, and the hidden slides sit above it).
    $f.Text = if ($k -eq "0") { "Work Stage" } else { "Work Stage $k" }
    $f.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::None
    $f.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $f.Bounds = New-Object System.Drawing.Rectangle(0, 0, 1920, 1080)
    $f.ShowInTaskbar = $false
    $f.TopMost = $true
    $f.KeyPreview = $false
    $f.BackColor = [System.Drawing.Color]::Black
    $f.DoubleBuffered = $true
    $f.Tag = $k
    $f.Add_Paint({
        param($s, $e)
        $im = $script:slides[[string]$s.Tag]
        if ($im -ne $null) { $e.Graphics.DrawImageUnscaled($im, 0, 0) }
    })
    $script:forms[$k] = $f
}

# Tab order in the z-order: slide 0 ends up on top, then 1, 2, 3, 4 underneath.
foreach ($k in @("4", "3", "2", "1", "0")) {
    if ($script:forms.ContainsKey($k)) { $script:forms[$k].Show() }
}

$script:current = "0"
$script:visible = $true

function Read-Ctl {
    try {
        $fs = [System.IO.File]::Open($Control, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $sr = New-Object System.IO.StreamReader($fs)
        $txt = $sr.ReadToEnd()
        $sr.Dispose()
        $fs.Dispose()
        return $txt.Trim()
    } catch { return $null }
}

function Raise-Form([string]$key) {
    $f = $script:forms[$key]
    if ($f -eq $null) { return }
    # HWND_TOPMOST + NOMOVE|NOSIZE|NOACTIVATE: move this already-painted window to the top of
    # the topmost band; DWM recomposes in one frame, no repaint happens.
    [void][StageWin]::SetWindowPos($f.Handle, [IntPtr](-1), 0, 0, 1920, 1080, 0x0013)
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 30
$timer.Add_Tick({
    $val = Read-Ctl
    if (-not $val -or $val -eq $script:current) { return }
    if ($val -eq "exit") {
        $script:current = $val
        $timer.Stop()
        foreach ($k in @($script:forms.Keys)) { $script:forms[$k].Close() }
        return
    }
    if ($val -eq "off") {
        $script:current = $val
        $script:visible = $false
        foreach ($k in @($script:forms.Keys)) { $script:forms[$k].Hide() }
        return
    }
    if ($val -eq "show" -or $val -eq "on") {
        if (-not $script:visible) {
            foreach ($k in @("4", "3", "2", "1", "0")) {
                if ($script:forms.ContainsKey($k)) { $script:forms[$k].Show() }
            }
            $script:visible = $true
        }
        Raise-Form "0"
        $script:current = "0"
        return
    }
    if ($val -match '^\d+$' -and $script:forms.ContainsKey($val)) {
        $script:current = $val
        if ($script:visible) { Raise-Form $val }
        return
    }
})
$script:timerRef = $timer
$timer.Start()
$form0 = if ($script:forms.ContainsKey("0")) { $script:forms["0"] } else { $script:forms["1"] }
[System.Windows.Forms.Application]::Run($form0)
