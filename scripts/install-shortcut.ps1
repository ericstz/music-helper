# "Music Helper" shortcuts: they open the PC monitor (story A2), which starts the server.
#
#   .\scripts\install-shortcut.ps1                  # desktop + Start menu
#   .\scripts\install-shortcut.ps1 -AtLogin         # also at Windows log-in (monitor minimized)
#   .\scripts\install-shortcut.ps1 -RemoveAtLogin   # stop opening it at log-in
#
# No admin needed. Needs `uv sync --directory server` first (the shortcuts run
# server\.venv\Scripts\pythonw.exe). scripts\setup.ps1 calls this.
param([switch]$AtLogin, [switch]$RemoveAtLogin)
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

$shell = New-Object -ComObject WScript.Shell
function New-Shortcut($folder, $arguments) {
    $link = Join-Path $folder 'Music Helper.lnk'
    $sc = $shell.CreateShortcut($link)
    $sc.TargetPath = $pythonw                  # pythonw: no console window
    $sc.Arguments = "-m music_helper_server.monitor $arguments".Trim()
    $sc.WorkingDirectory = $server
    $sc.IconLocation = "$icon,0"
    $sc.Description = 'Music Helper: start the server and watch the tablet'
    $sc.Save()
    Write-Host "Created $link"
}

New-Shortcut ([Environment]::GetFolderPath('Desktop')) ''
New-Shortcut ([Environment]::GetFolderPath('Programs')) ''   # Start menu: search "Music Helper"

$startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Music Helper.lnk'
if ($AtLogin) {
    New-Shortcut ([Environment]::GetFolderPath('Startup')) '--minimized'
} elseif ($RemoveAtLogin -and (Test-Path $startup)) {
    Remove-Item $startup
    Write-Host "Removed $startup"
}
