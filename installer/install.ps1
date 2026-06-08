<#
.SYNOPSIS
  Install the MSI Bridge standalone build system-wide and start it. Copies the
  one-dir bundle to %ProgramData%\MSI Bridge, grants write access (logs/.env),
  registers a logon Scheduled Task (RunLevel Highest), opens the firewall port,
  and starts the task. MUST run from an elevated PowerShell.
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

$dest = Join-Path $env:ProgramData "MSI Bridge"

# Stop a running instance before overwriting files.
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}

New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Recurse -Force (Join-Path $Source "*") $dest

# .env so pydantic-settings picks up the port (task WorkingDir=$dest). ASCII, no
# BOM: Windows PowerShell's -Encoding utf8 prepends a BOM that would corrupt the
# first key for pydantic-settings; the content is ASCII so -Encoding ascii is safe.
"MSI_BRIDGE_HOST=127.0.0.1`r`nMSI_BRIDGE_PORT=$Port`r`n" |
    Set-Content -Path (Join-Path $dest ".env") -Encoding ascii -NoNewline

# Grant BUILTIN\Users modify so the task-run process can write logs\ and .env.
icacls $dest /grant "*S-1-5-32-545:(OI)(CI)M" /T | Out-Null

$exe = Join-Path $dest "msi-bridge.exe"
$action = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $dest
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Registered Scheduled Task '$TaskName' -> $exe"

$ruleName = "MSI Bridge ($Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort $Port -Profile Private | Out-Null
Write-Host "Firewall rule '$ruleName' allows inbound TCP $Port (Private profile)."

Start-ScheduledTask -TaskName $TaskName
Write-Host "Installed to $dest and started. Health: http://127.0.0.1:$Port/healthz"
