<#
.SYNOPSIS
  DEV-ONLY counterpart to tools\install-autostart.ps1 (source-venv autostart).
  For the standalone install use installer\uninstall.ps1.

  Remove the MSI Bridge Scheduled Task and firewall rule. Elevated.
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
if (-not $admin) { throw "Run this from an elevated PowerShell." }

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed Scheduled Task '$TaskName'."
} else {
    Write-Host "No Scheduled Task '$TaskName'."
}

$ruleName = "MSI Bridge ($Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
Write-Host "Removed firewall rule '$ruleName' (if present)."
