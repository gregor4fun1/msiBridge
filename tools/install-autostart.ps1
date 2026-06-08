<#
.SYNOPSIS
  DEV-ONLY. Autostart the bridge from the SOURCE venv exe
  (.venv\Scripts\msi-bridge.exe) for local development. End users should build
  and install the standalone bundle instead: installer\build.ps1 then
  installer\install.ps1.

  Install the MSI Bridge as a logon-triggered Scheduled Task + open its
  firewall port. Idempotent: re-running updates the existing entries.
  MUST run from an elevated PowerShell (HKLM writes need admin).
.PARAMETER Port
  TCP port the bridge listens on (default 8765). Must match MSI_BRIDGE_PORT.
#>
[CmdletBinding()]
param(
    [int]$Port = 8765,
    [string]$TaskName = "MSI Bridge"
)
$ErrorActionPreference = "Stop"

# Require elevation.
$admin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    throw "Run this from an elevated PowerShell (Run as administrator)."
}

# Resolve the project root (this script lives in <root>\tools).
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\msi-bridge.exe"
if (-not (Test-Path $exe)) {
    throw "Bridge exe not found at $exe. Run 'pip install -e .' first."
}

# Scheduled Task: at logon of the current user, highest privileges.
$action = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Registered Scheduled Task '$TaskName' -> $exe"

# Firewall: allow inbound TCP on the bridge port.
$ruleName = "MSI Bridge ($Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort $Port -Profile Private | Out-Null
Write-Host "Firewall rule '$ruleName' allows inbound TCP $Port (Private profile)."

Write-Host "Done. Start now with: Start-ScheduledTask -TaskName '$TaskName'"
