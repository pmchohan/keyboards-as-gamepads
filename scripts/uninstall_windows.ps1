# Uninstall Keyboards as Gamepads on Windows
param(
    [switch]$Purge
)

$ErrorActionPreference = "Stop"

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\KeyboardsAsGamepads"
$Shortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Keyboards as Gamepads.lnk"
$ConfigDir = Join-Path $env:USERPROFILE ".config\keyboards-as-gamepads"

if (Test-Path $Shortcut) {
    Remove-Item -Force $Shortcut
    Write-Host "Removed Start Menu shortcut: $Shortcut"
}

if (Test-Path $InstallDir) {
    Remove-Item -Recurse -Force $InstallDir
    Write-Host "Removed install directory: $InstallDir"
}

if ($Purge -and (Test-Path $ConfigDir)) {
    Remove-Item -Recurse -Force $ConfigDir
    Write-Host "Removed config directory: $ConfigDir"
}

Write-Host "Uninstalled Keyboards as Gamepads."
Write-Host "Note: ViGEmBus and Interception drivers (if installed) can be removed via Windows Settings -> Apps."
