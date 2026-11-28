# Set up Music Helper v2 on this PC, or bring it up to date after a `git pull`. Idempotent: each
# step skips what is already done. No admin needed (the firewall rule, once, is printed).
#
#   .\scripts\setup.ps1                 # check tools, install, build, certificate, shortcuts
#   .\scripts\setup.ps1 -InstallTools   # also install missing tools with winget
#   .\scripts\setup.ps1 -AtLogin        # also open the monitor (and so the server) at log-in
#
# Stop the server first (monitor: Stop, or close it): a running server locks files on Windows.
param([switch]$InstallTools, [switch]$AtLogin)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$port = 8443

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Reload-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User')
}
function Invoke-Checked($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." }
}

Reload-Path

Step 'Tools'
$tools = [ordered]@{        # command -> winget id
    git    = 'Git.Git'
    uv     = 'astral-sh.uv'
    npm    = 'OpenJS.NodeJS.LTS'
    ffmpeg = 'Gyan.FFmpeg'
    deno   = 'DenoLand.Deno'  # yt-dlp solves YouTube's JavaScript challenges with it
    mkcert = 'FiloSottile.mkcert'
}
$missing = @($tools.Keys | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
if ($missing -and $InstallTools) {
    foreach ($t in $missing) {
        Write-Host "installing $t ($($tools[$t]))"
        winget install --id $tools[$t] -e --accept-source-agreements --accept-package-agreements
    }
    Reload-Path
    $missing = @($tools.Keys | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
}
if ($missing) {
    Write-Host 'Missing:' -ForegroundColor Red
    foreach ($t in $missing) { Write-Host "  winget install $($tools[$t])" }
    throw 'Install them (or re-run with -InstallTools), open a new terminal, then re-run this script.'
}
Write-Host "ok: $($tools.Keys -join ', ')"

if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
    throw "The server is running (port $port): stop it in the monitor (Stop), then re-run."
}

Step 'Server: Python packages (uv sync)'
uv sync --directory (Join-Path $repo 'server'); Invoke-Checked 'uv sync'

Step 'Server: model weights'
& (Join-Path $PSScriptRoot 'fetch-models.ps1')

Step 'Tablet app: packages and build'
$web = Join-Path $repo 'web'
$installed = Join-Path $web 'node_modules\.package-lock.json'
if (-not (Test-Path $installed) -or
    (Get-Item (Join-Path $web 'package-lock.json')).LastWriteTime -gt (Get-Item $installed).LastWriteTime) {
    npm --prefix $web ci; Invoke-Checked 'npm ci'
} else {
    Write-Host 'ok: packages up to date'
}
npm --prefix $web run build; Invoke-Checked 'npm run build'

Step 'HTTPS certificate'
$certs = Join-Path $env:LOCALAPPDATA 'MusicHelper\certs'
if (Test-Path (Join-Path $certs 'server.pem')) {
    Write-Host "ok: $certs\server.pem (re-run scripts\make-cert.ps1 if this PC's address changed)"
} else {
    & (Join-Path $PSScriptRoot 'make-cert.ps1')
    Write-Host "Tablet, once: copy $certs\MusicHelper-CA.crt to it, then Settings > Security and privacy >" -ForegroundColor Yellow
    Write-Host '  More security settings > Install from device storage > CA certificate.' -ForegroundColor Yellow
}

Step 'Firewall (tablet over Wi-Fi)'
if (Get-NetFirewallRule -DisplayName "Music Helper (TCP $port)" -ErrorAction SilentlyContinue) {
    Write-Host 'ok: inbound rule present'
} else {
    Write-Host 'No inbound rule yet. Once, in any PowerShell (Windows asks for admin rights):' -ForegroundColor Yellow
    $rule = Join-Path $PSScriptRoot 'firewall-rule.ps1'
    Write-Host "  Start-Process powershell -Verb RunAs -ArgumentList '-ExecutionPolicy Bypass -File `"$rule`"'"
    Write-Host '  (not needed for the USB link)'
}

Step 'Shortcuts'
& (Join-Path $PSScriptRoot 'install-shortcut.ps1') -AtLogin:$AtLogin

Write-Host "`nDone. Double-click 'Music Helper' on the desktop (or in the Start menu)." -ForegroundColor Green
