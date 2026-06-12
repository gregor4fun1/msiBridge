<#
.SYNOPSIS
  Install the MSI Bridge standalone build and start it. Program files go to
  %ProgramFiles%\MSI Bridge (read-only); writable data (.env + logs) lives in
  %ProgramData%\MSI Bridge. Registers a logon Scheduled Task (RunLevel Highest)
  whose working directory is the data dir, opens the firewall port, and starts
  the task. MUST run from an elevated PowerShell.
.PARAMETER Port    TCP port the bridge listens on (default 8765).
.PARAMETER Source  Built bundle dir (default: <repo>\dist\msi-bridge).
#>
[CmdletBinding()]
param(
    [int]$Port = 8765,
    [string]$Source = "",
    [string]$TaskName = "MSI Bridge"
)
$ErrorActionPreference = "Stop"

$admin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Run this from an elevated PowerShell (Run as administrator)." }

if (-not $Source) { $Source = Join-Path (Split-Path -Parent $PSScriptRoot) "dist\msi-bridge" }
if (-not (Test-Path (Join-Path $Source "msi-bridge.exe"))) {
    throw "Bundle not found at $Source. Build it first: installer\build.ps1"
}

$app  = Join-Path $env:ProgramFiles "MSI Bridge"   # program files (read-only)
$data = Join-Path $env:ProgramData  "MSI Bridge"   # writable: .env + logs

# Stop a running instance so the exe in Program Files isn't locked.
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}

# Program files: clean copy (drop stale _internal files from a previous version).
if (Test-Path $app) { Remove-Item -Recurse -Force $app }
New-Item -ItemType Directory -Force -Path $app | Out-Null
Copy-Item -Recurse -Force (Join-Path $Source "*") $app

# Writable data dir (.env + logs); keep it if it already exists (preserve logs).
New-Item -ItemType Directory -Force -Path $data | Out-Null
# .env read from the task's WorkingDirectory ($data). ASCII, no BOM: Windows
# PowerShell's -Encoding utf8 prepends a BOM that would corrupt the first key
# for pydantic-settings; the content is ASCII so -Encoding ascii is safe.
"MSI_BRIDGE_HOST=127.0.0.1`r`nMSI_BRIDGE_PORT=$Port`r`n" |
    Set-Content -Path (Join-Path $data ".env") -Encoding ascii -NoNewline
# Grant BUILTIN\Users modify on the DATA dir only (logs + .env). Program Files
# stays read-only (the task runs elevated and never writes there).
icacls $data /grant "*S-1-5-32-545:(OI)(CI)M" /T | Out-Null

$exe = Join-Path $app "msi-bridge.exe"
$action = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $data
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Registered Scheduled Task '$TaskName' -> $exe (WorkingDirectory $data)"

$ruleName = "MSI Bridge ($Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort $Port -Profile Private | Out-Null
Write-Host "Firewall rule '$ruleName' allows inbound TCP $Port (Private profile)."

Start-ScheduledTask -TaskName $TaskName
Write-Host "Installed: program in $app, data (.env + logs) in $data. Health: http://127.0.0.1:$Port/healthz"
