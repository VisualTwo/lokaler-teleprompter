# Installation je Benutzer, ohne Administratorrechte.
$ErrorActionPreference = 'Stop'
$quelle = $PSScriptRoot
$ziel = Join-Path $env:LOCALAPPDATA 'Programs\LokalerTeleprompter'

if (-not (Test-Path (Join-Path $quelle 'Teleprompter.exe'))) {
    throw 'Dieses Skript im entpackten Programmordner ausführen.'
}
if (Get-Process -Name Teleprompter -ErrorAction SilentlyContinue) {
    throw 'Bitte den Teleprompter zuerst beenden.'
}
if ((Resolve-Path $quelle).Path -ne $ziel) {
    if (Test-Path $ziel) {
        # Nur einen Ordner ersetzen, der erkennbar unsere Installation ist.
        if (-not (Test-Path (Join-Path $ziel 'Teleprompter.exe'))) {
            throw "Zielordner $ziel enthält etwas anderes; bitte prüfen."
        }
        Remove-Item -Recurse -Force $ziel
    }
    New-Item -ItemType Directory -Force $ziel | Out-Null
    Copy-Item -Recurse -Force (Join-Path $quelle '*') $ziel
}

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'Lokaler Teleprompter.lnk'))
$link.TargetPath = Join-Path $ziel 'Teleprompter.exe'
$link.WorkingDirectory = $ziel
$link.Save()
Write-Host "Installiert nach $ziel (Startmenü: Lokaler Teleprompter)."
