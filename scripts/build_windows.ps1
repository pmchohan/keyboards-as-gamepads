# Build Windows app (.exe) and uninstaller (.exe) using PyInstaller
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$DistDir = Join-Path $RootDir "dist"
$BuildDir = Join-Path $RootDir "build\windows"

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    Write-Error "pyinstaller not found. Install with: pip install pyinstaller"
}

New-Item -ItemType Directory -Force -Path $DistDir, $BuildDir | Out-Null

# 1. Build main GUI executable
pyinstaller `
    --noconfirm `
    --clean `
    --windowed `
    --name "KeyboardsAsGamepads" `
    --paths (Join-Path $RootDir "src") `
    --add-data "$(Join-Path $RootDir 'assets\icon.svg');assets" `
    --distpath $DistDir `
    --workpath $BuildDir `
    --specpath $BuildDir `
    (Join-Path $RootDir "src\keyboards_as_gamepads\gui.py")

# 2. Build standalone uninstaller executable
pyinstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --name "UninstallKeyboardsAsGamepads" `
    --distpath (Join-Path $DistDir "KeyboardsAsGamepads") `
    --workpath (Join-Path $BuildDir "uninstall") `
    --specpath $BuildDir `
    (Join-Path $RootDir "scripts\uninstall_windows.py")

Write-Host "Built app        : $(Join-Path $DistDir 'KeyboardsAsGamepads\KeyboardsAsGamepads.exe')"
Write-Host "Built uninstaller: $(Join-Path $DistDir 'KeyboardsAsGamepads\UninstallKeyboardsAsGamepads.exe')"
