<#
.SYNOPSIS
  Uninstall the MSI Bridge standalone build: stop + remove the Scheduled Task,
  remove the firewall rule, and delete %ProgramData%\MSI Bridge. Elevated.
.PARAMETER Port  Firewall port to remove (default 8765).
#>
[CmdletBinding()]
param(
    [int]$Port = 8765,
    [string]$TaskName = "MSI Bridge"
)
$ErrorActionPreference = "Stop"

$admin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Run this from an elevated PowerShell (Run as administrator)." }

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed Scheduled Task '$TaskName'."
} else {
    Write-Host "No Scheduled Task '$TaskName'."
}

$ruleName = "MSI Bridge ($Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
Write-Host "Removed firewall rule '$ruleName' (if present)."

$dest = Join-Path $env:ProgramData "MSI Bridge"
if (Test-Path $dest) {
    Remove-Item -Recurse -Force $dest
    Write-Host "Deleted $dest."
}
Write-Host "Uninstalled."
