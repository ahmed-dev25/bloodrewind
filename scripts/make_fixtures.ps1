#Requires -Version 5.1
<#
.SYNOPSIS
    Generates synthetic OCR fixtures under fixtures/ (no personal data).
    - probe-text.png        1100x320 quick OCR sanity image
    - probe-1080-dark.png   1920x1080 dark "desktop" with sample text
    - probe-1080-dark.bgra  1920x1080 raw BGRA (for --capture-once / GUI smoke / snapshot thumbnails)
#>
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "fixtures"
New-Item -ItemType Directory -Force -Path $dir | Out-Null

function Save-Bgra([string]$pngPath, [string]$bgraPath) {
    $bmp = New-Object System.Drawing.Bitmap $pngPath
    $rect = New-Object System.Drawing.Rectangle 0, 0, $bmp.Width, $bmp.Height
    $data = $bmp.LockBits($rect, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $bytes = New-Object byte[] ($data.Stride * $bmp.Height)
    [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
    $bmp.UnlockBits($data)
    [System.IO.File]::WriteAllBytes($bgraPath, $bytes)
    $bmp.Dispose()
    Write-Host ("wrote {0} ({1:N0} bytes)" -f (Split-Path $bgraPath -Leaf), $bytes.Length)
}

# 1) small sanity image
$bmp = New-Object System.Drawing.Bitmap 1100, 320
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.TextRenderingHint = 'AntiAliasGridFit'
$g.Clear([System.Drawing.Color]::White)
$f1 = New-Object System.Drawing.Font("Segoe UI", 30, [System.Drawing.FontStyle]::Bold)
$f2 = New-Object System.Drawing.Font("Segoe UI", 24, [System.Drawing.FontStyle]::Regular)
$g.DrawString("BloodRewind OCR probe", $f1, [System.Drawing.Brushes]::Black, 30, 30)
$g.DrawString("blue velvet 4821 error 0x8007", $f2, [System.Drawing.Brushes]::Black, 30, 110)
$g.DrawString("The quick brown fox jumps over the lazy dog.", $f2, [System.Drawing.Brushes]::Black, 30, 180)
$g.Dispose()
$bmp.Save((Join-Path $dir "probe-text.png"), [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()

# 2) 1920x1080 dark desktop-like image
$bmp = New-Object System.Drawing.Bitmap 1920, 1080
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.TextRenderingHint = 'AntiAliasGridFit'
$g.Clear([System.Drawing.Color]::FromArgb(12, 12, 12))
$f1 = New-Object System.Drawing.Font("Segoe UI", 28, [System.Drawing.FontStyle]::Bold)
$f2 = New-Object System.Drawing.Font("Segoe UI", 22, [System.Drawing.FontStyle]::Regular)
$g.DrawString("BloodRewind desktop probe", $f1, [System.Drawing.Brushes]::WhiteSmoke, 40, 30)
$lines = @(
    "ERROR 0x8007 in module kernelbase.dll",
    "Invoice #A-10428 due 2027-01-15 amount 4821.00 USD",
    "Meeting with Sarah at 14:30 in Conference Room B",
    "The quick brown fox jumps over the lazy dog",
    "git commit -m 'fix: remember the last thirty seconds'",
    "release v0.1.0 build 20261229-1630"
)
$y = 110
foreach ($l in $lines) {
    $g.DrawString($l, $f2, [System.Drawing.Brushes]::WhiteSmoke, 40, $y)
    $y += 48
}
$g.Dispose()
$png = Join-Path $dir "probe-1080-dark.png"
$bmp.Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Save-Bgra $png (Join-Path $dir "probe-1080-dark.bgra")
Write-Host "fixtures ready in $dir"
