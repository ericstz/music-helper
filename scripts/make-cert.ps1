# HTTPS for the tablet (story A1): a local certificate authority (mkcert) and a server certificate.
#
#   .\scripts\make-cert.ps1                 # certificate for this PC's addresses
#   .\scripts\make-cert.ps1 -TrustOnThisPC  # also trust the CA in Windows (Chrome/Edge on this PC
#                                           # then accept https://127.0.0.1:8443 without a warning;
#                                           # Windows shows a confirmation dialog)
#
# Writes %LOCALAPPDATA%\MusicHelper\certs\server.pem + server-key.pem (the server picks them up and
# switches to HTTPS) and copies the CA certificate to ...\certs\MusicHelper-CA.crt for the tablet.
# Re-run it if this PC's IP address changes. Never commit these files.
param([switch]$TrustOnThisPC)
$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not (Get-Command mkcert -ErrorAction SilentlyContinue)) { throw 'mkcert not found: winget install FiloSottile.mkcert' }

$certs = Join-Path $env:LOCALAPPDATA 'MusicHelper\certs'
New-Item -ItemType Directory -Force -Path $certs | Out-Null

# names the tablet (or this PC) may use to reach the server
$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress
$names = @($ips) + @('127.0.0.1', 'localhost', $env:COMPUTERNAME.ToLower(), "$($env:COMPUTERNAME.ToLower()).local") | Select-Object -Unique

if ($TrustOnThisPC) { mkcert -install }
mkcert -cert-file (Join-Path $certs 'server.pem') -key-file (Join-Path $certs 'server-key.pem') @names
Copy-Item (Join-Path (mkcert -CAROOT) 'rootCA.pem') (Join-Path $certs 'MusicHelper-CA.crt') -Force

Write-Host ""
Write-Host "Certificate for: $($names -join ', ')"
Write-Host "Server files:    $certs\server.pem, server-key.pem"
Write-Host "For the tablet:  $certs\MusicHelper-CA.crt"
Write-Host "Restart the server: it now serves https://$($ips | Select-Object -First 1):8443/"
