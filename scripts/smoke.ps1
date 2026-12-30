#Requires -Version 5.1
<#
.SYNOPSIS
    End-to-end smoke test for BloodRewind (no unlocked desktop needed).
    Runs the real GUI for a few seconds with a synthetic raw-BGRA fixture feeding the capture
    worker (same filter -> OCR -> JPEG -> SQLite path), then checks the database, search,
    stats and headless palette snapshot.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1
    powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1 -SkipBuild -Seconds 6
#>
param(
    [switch]$SkipBuild,
    [int]$Seconds = 7,
    [string]$OutDir = "docs\preview"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $SkipBuild) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "scripts\build.ps1") | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "build failed" }
}

$exe = Join-Path $root "dist\bloodrewind.exe"
if (-not (Test-Path $exe)) { throw "missing $exe (run scripts\build.ps1)" }
$bgra = Join-Path $root "fixtures\probe-1080-dark.bgra"
if (-not (Test-Path $bgra)) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "scripts\make_fixtures.ps1") | Out-Null
}
if (-not (Test-Path $bgra)) { throw "missing fixture $bgra" }

$data = Join-Path $root ".devdata\smoke"
if (Test-Path $data) { Remove-Item -Recurse -Force $data }
New-Item -ItemType Directory -Force -Path $data | Out-Null

$env:BLOODREWIND_DATA = $data
$env:BLOODREWIND_DEBUG = "1"
$env:BLOODREWIND_AUTOQUIT_MS = "$($Seconds * 1000)"
$env:BLOODREWIND_FIXTURE_BGRA = $bgra
$env:BLOODREWIND_FIXTURE_W = "1920"
$env:BLOODREWIND_FIXTURE_H = "1080"

$outFile = Join-Path $data "gui.out"
$errFile = Join-Path $data "gui.err"
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden -RedirectStandardOutput $outFile -RedirectStandardError $errFile
$peakMb = 0.0
while (-not $p.HasExited -and $sw.ElapsedMilliseconds -lt ($Seconds * 1000 + 15000)) {
    Start-Sleep -Milliseconds 400
    try {
        $p.Refresh()
        $mb = [math]::Round($p.WorkingSet64 / 1MB, 1)
        if ($mb -gt $peakMb) { $peakMb = $mb }
    } catch {}
}
if (-not $p.HasExited) { try { $p.Kill() } catch {}; throw "GUI smoke run did not exit" }
$sw.Stop()
$p.WaitForExit(5000) | Out-Null
$p.Refresh()
$exitCode = $p.ExitCode
if ($null -eq $exitCode) { $exitCode = 0 } # Start-Process without -Wait can lose ExitCode in Windows PowerShell
if ($exitCode -ne 0) { throw "GUI exited with code $exitCode" }
Write-Host ("GUI ran {0:N0} ms, exit {1}, peak working set {2} MB" -f $sw.ElapsedMilliseconds, $exitCode, $peakMb)

$stats = & $exe --stats 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "stats failed: $stats" }
Write-Host $stats.Trim()
if ($stats -notmatch 'frames:\s+1') { throw "expected exactly one stored smoke frame" }

$search = & $exe --search "invoice 4821" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "search failed: $search" }
if ($search -notmatch 'fixture\.exe' -or $search -notmatch '1 result') { throw "unexpected search output: $search" }
Write-Host "search ok: fixture frame found by OCR text"

$outText = (Get-Content $outFile -ErrorAction SilentlyContinue) -join "`n"
if ($outText -notmatch 'worker joined, ingested=1') { throw "worker did not ingest fixture frame: $outText" }

# Headless palette snapshot with a real thumbnail
$snapDir = Join-Path $root $OutDir
New-Item -ItemType Directory -Force -Path $snapDir | Out-Null
$env:BLOODREWIND_SNAPSHOT_BGRA = $bgra
$env:BLOODREWIND_SNAPSHOT_W = "1920"
$env:BLOODREWIND_SNAPSHOT_H = "1080"
$snap = & $exe --snapshot $snapDir 2>&1 | Out-String
if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $snapDir "palette.png"))) { throw "snapshot failed: $snap" }
Write-Host ("snapshot ok: " + (Join-Path $snapDir "palette.png"))

Write-Host "SMOKE OK" -ForegroundColor Green
