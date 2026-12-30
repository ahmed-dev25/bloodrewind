#Requires -Version 5.1
<#
.SYNOPSIS
    Build BloodRewind: native bridge (MSVC static lib) -> Blood check/test -> dist\bloodrewind.exe
.EXAMPLE
    pwsh -File scripts/build.ps1
    pwsh -File scripts/build.ps1 -SkipLint -SkipTest
#>
param(
    [switch]$SkipLint,
    [switch]$SkipTest,
    [switch]$SkipBridge,
    [string]$Output = "dist\bloodrewind.exe"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$blood = Join-Path $env:LOCALAPPDATA "Programs\Blood\bin\blood.exe"
if (-not (Test-Path $blood)) { throw "Blood 0.0.23 not found at $blood" }
foreach ($dir in @((Join-Path $env:LOCALAPPDATA "Programs\Blood\bin"), (Join-Path $env:LOCALAPPDATA "Programs\LLVM\bin"))) {
    if (Test-Path $dir) { $env:PATH = "$dir;$env:PATH" }
}

if (-not $SkipBridge) {
    Write-Host "==> compile native bridge" -ForegroundColor Cyan
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path $vswhere)) { throw "vswhere.exe not found (Visual Studio Build Tools required)" }
    $vsPath = & $vswhere -latest -products * -property installationPath | Select-Object -First 1
    $vsDev = Join-Path $vsPath "Common7\Tools\VsDevCmd.bat"
    if (-not (Test-Path $vsDev)) { throw "VsDevCmd.bat not found under $vsPath" }
    $kits = "C:\Program Files (x86)\Windows Kits\10\Include"
    $sdkVer = Get-ChildItem $kits -Directory | Sort-Object Name -Descending | Select-Object -First 1
    if (-not $sdkVer) { throw "Windows SDK headers not found under $kits" }
    $cppwinrt = Join-Path $sdkVer.FullName "cppwinrt"
    if (-not (Test-Path (Join-Path $cppwinrt "winrt\base.h"))) { throw "C++/WinRT headers not found at $cppwinrt" }
    New-Item -ItemType Directory -Force -Path (Join-Path $root "native\obj") | Out-Null
    $cmd = "call `"$vsDev`" -arch=x64 -no_logo >nul && cd /d `"$root`" && cl /nologo /c /std:c++17 /EHsc /O2 /MT /DUNICODE /D_UNICODE /I`"$cppwinrt`" native\bridge.cpp /Fo:native\obj\bridge.obj && lib /nologo /OUT:native\bloodrewind_bridge.lib native\obj\bridge.obj"
    cmd /c $cmd
    if ($LASTEXITCODE -ne 0) { throw "native bridge compilation failed" }
}

Write-Host "==> blood pkg fetch" -ForegroundColor Cyan
& $blood pkg fetch
if ($LASTEXITCODE -ne 0) { throw "blood pkg fetch failed" }

Write-Host "==> blood check" -ForegroundColor Cyan
& $blood check
if ($LASTEXITCODE -ne 0) { throw "blood check failed" }

if (-not $SkipTest) {
    Write-Host "==> blood test" -ForegroundColor Cyan
    & $blood test
    if ($LASTEXITCODE -ne 0) { throw "blood test failed" }
}

if (-not $SkipLint) {
    Write-Host "==> blood lint (advisory)" -ForegroundColor Cyan
    & $blood lint
    if ($LASTEXITCODE -ne 0) { Write-Host "blood lint reported findings (advisory)" -ForegroundColor Yellow }
}

Write-Host "==> blood build $Output" -ForegroundColor Cyan
$outPath = Join-Path $root $Output
New-Item -ItemType Directory -Force -Path (Split-Path $outPath) | Out-Null
& $blood build bloodrewind.main -o $outPath
if ($LASTEXITCODE -ne 0) { throw "blood build failed" }
$size = (Get-Item $outPath).Length
Write-Host ("OK -> {0} ({1:N0} bytes)" -f $Output, $size) -ForegroundColor Green
