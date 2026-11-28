# Let the tablet reach the Music Helper server (story A1). Run as administrator, from anywhere:
#
#   Start-Process powershell -Verb RunAs -ArgumentList '-ExecutionPolicy Bypass -File "C:\Users\erics\workspace\music_helper\scripts\firewall-rule.ps1"'
#
# 1. Marks the current Wi-Fi network as Private (Windows applies "Private" rules only there; it is
#    the right category for a home network anyway).
# 2. Allows inbound TCP 8443 on Private networks, from the local subnet only.
# The window stays open at the end (and on any error) so the result can be read.
# Idempotent: re-running updates the rule. Undo: Remove-NetFirewallRule -DisplayName 'Music Helper (TCP 8443)'
param([int]$Port = 8443)
$ErrorActionPreference = 'Stop'

try {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) { throw 'Run this script as administrator (see the comment at the top).' }

    $net = Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -eq 'Internet' } | Select-Object -First 1
    if (-not $net) { $net = Get-NetConnectionProfile | Select-Object -First 1 }
    if ($net.NetworkCategory -ne 'Private') {
        Set-NetConnectionProfile -InterfaceIndex $net.InterfaceIndex -NetworkCategory Private
        Write-Host "Network '$($net.Name)' ($($net.InterfaceAlias)) set to Private"
    } else {
        Write-Host "Network '$($net.Name)' is already Private"
    }

    $name = "Music Helper (TCP $Port)"
    Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $name -Description 'Tablet access to the Music Helper server (music_helper repo, story A1)' `
        -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private -RemoteAddress LocalSubnet | Out-Null
    Write-Host "Firewall rule '$name' created: inbound TCP $Port, Private networks, local subnet only" -ForegroundColor Green
} catch {
    Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
}
Write-Host ''
Read-Host 'Press Enter to close'
