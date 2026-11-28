# Download the model weights used by the server into server\models (gitignored).
# Idempotent: files already present with the right sha256 are kept.
#
#   .\scripts\fetch-models.ps1
#
# BTC (Bi-directional Transformer for Chord recognition), MIT License,
# https://github.com/jayg996/BTC-ISMIR19 pinned at commit 2682317. The model code is vendored in
# server\src\music_helper_server\vendor\btc; only the weights are downloaded here.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$models = Join-Path $root 'server\models'

$files = @(
    @{
        Path   = 'btc\btc_model_large_voca.pt'
        Url    = 'https://github.com/jayg996/BTC-ISMIR19/raw/2682317be668032e6e4b269ded36adaa2ad57df0/test/btc_model_large_voca.pt'
        Sha256 = '1673d23f8f9a55ae7f9e8b80a51da616debb22675b8d8b67ea6ce0ef37b0ab51'
    },
    # Beat This! (beat + downbeat tracking), MIT, https://github.com/CPJKU/beat_this, checkpoint
    # "final0" (trained on all its datasets except GTZAN). Model code vendored in vendor\beat_this.
    @{
        Path   = 'beat_this\final0.ckpt'
        Url    = 'https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt'
        Sha256 = '8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331'
    }
)

foreach ($f in $files) {
    $dest = Join-Path $models $f.Path
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    if ((Test-Path $dest) -and ((Get-FileHash -Algorithm SHA256 $dest).Hash -eq $f.Sha256)) {
        Write-Host "ok       $($f.Path)"
        continue
    }
    Write-Host "download $($f.Path)"
    $tmp = "$dest.part"
    Invoke-WebRequest -Uri $f.Url -OutFile $tmp -UseBasicParsing
    $hash = (Get-FileHash -Algorithm SHA256 $tmp).Hash
    if ($hash -ne $f.Sha256) {
        Remove-Item $tmp
        throw "sha256 mismatch for $($f.Path): got $hash, expected $($f.Sha256)"
    }
    Move-Item -Force $tmp $dest
    Write-Host "saved    $dest"
}
