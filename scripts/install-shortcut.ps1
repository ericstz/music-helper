# Desktop shortcut "Music Helper": opens the PC monitor (story A2), which starts the server.
#
# Run once (no admin needed):  .\scripts\install-shortcut.ps1
# Needs `uv sync --directory server` first (the shortcut runs server\.venv\Scripts\pythonw.exe).

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$server = Join-Path $repo 'server'
$pythonw = Join-Path $server '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) {
    throw "Missing $pythonw : run 'uv sync --directory server' first."
}

# the app icon, drawn by the monitor itself
$dataDir = if ($env:MH_DATA_DIR) { $env:MH_DATA_DIR } else { Join-Path $env:LOCALAPPDATA 'MusicHelper' }
$icon = Join-Path $dataDir 'music-helper.ico'
& (Join-Path $server '.venv\Scripts\python.exe') -m music_helper_server.monitor --write-icon $icon
if ($LASTEXITCODE -ne 0) { throw 'Could not write the icon.' }

$desktop = [Environment]::GetFolderPath('Desktop')
$link = Join-Path $desktop 'Music Helper.lnk'
$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($link)
$sc.TargetPath = $pythonw                      # pythonw: no console window
$sc.Arguments = '-m music_helper_server.monitor'
$sc.WorkingDirectory = $server
$sc.IconLocation = "$icon,0"
$sc.Description = 'Music Helper: start the server and watch the tablet'
$sc.Save()
Write-Host "Created $link"
