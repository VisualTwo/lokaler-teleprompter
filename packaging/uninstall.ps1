# Entfernt die Installation. Einstellungen, Protokolle und selbst eingespielte
# Modelle in %LOCALAPPDATA%\LokalerTeleprompter bleiben erhalten.
$ErrorActionPreference = 'Stop'
$ziel = Join-Path $env:LOCALAPPDATA 'Programs\LokalerTeleprompter'
if (Get-Process -Name Teleprompter -ErrorAction SilentlyContinue) {
    throw 'Bitte den Teleprompter zuerst beenden.'
}
$verknuepfung = Join-Path ([Environment]::GetFolderPath('Programs')) 'Lokaler Teleprompter.lnk'
if (Test-Path $verknuepfung) { Remove-Item -Force $verknuepfung }
if (Test-Path (Join-Path $ziel 'Teleprompter.exe')) {
    Set-Location $env:TEMP
    Remove-Item -Recurse -Force $ziel
}
Write-Host 'Entfernt. Persönliche Einstellungen liegen noch in %LOCALAPPDATA%\LokalerTeleprompter.'
