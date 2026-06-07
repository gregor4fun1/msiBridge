# All-Sync Phase 3c — rig-test gates (PowerShell helpers)
#
# Preconditions: bridge running ELEVATED on 127.0.0.1:8765; MSI Center background
# services + LEDKeeper2 running; MSI Center UI CLOSED (it overwrites ML3.cfg).
#
# Usage:  dot-source this file, then call the gates:
#     . .\tools\rig-allsync-tests.ps1
#     Preflight
#     Gate1 ; Gate2 ; Gate6 ...   (run one at a time, watch the LEDs)
#     Reset-AllSync               (disable All-Sync when done)

$Base   = 'http://127.0.0.1:8765'
$LedKey = 'HKLM:\SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED'
$Ml3    = 'C:\MSI\MSI Center\Mystic Light\Profile\ML3.cfg'

# ---- helpers ---------------------------------------------------------------

function Show-AllSyncState {
    Write-Host "`n--- registry (LED key) ---" -ForegroundColor Cyan
    $p = Get-ItemProperty -Path $LedKey -ErrorAction SilentlyContinue
    foreach ($n in 'AllSyncChan','SyncMode','SyncStatus','CurrentAllSyncStyleIndex',
                   'StartAllSync','CurrentAllSyncR','CurrentAllSyncG','CurrentAllSyncB') {
        "{0,-26} = {1}" -f $n, $p.$n
    }
    Write-Host "--- ML3.cfg ---" -ForegroundColor Cyan
    if (Test-Path $Ml3) { Get-Content $Ml3 } else { "  (missing)" }
    Write-Host "--- GET /led/allsync ---" -ForegroundColor Cyan
    try { Invoke-RestMethod "$Base/led/allsync" | ConvertTo-Json -Depth 8 }
    catch { Write-Host "  ERROR: $($_.Exception.Message)" -ForegroundColor Red }
}

function Post-AllSync([string]$json) {
    Write-Host ">> POST /led/allsync $json" -ForegroundColor Yellow
    Invoke-RestMethod "$Base/led/allsync" -Method Post -ContentType 'application/json' -Body $json
    Start-Sleep -Seconds 2          # SetAllSync sleeps ~1s before streaming
    Show-AllSyncState
}

function Reset-AllSync {
    Write-Host ">> DELETE /led/allsync (disable)" -ForegroundColor Yellow
    Invoke-RestMethod "$Base/led/allsync" -Method Delete
    Start-Sleep -Seconds 2
    Show-AllSyncState
}

function Set-AreaColor([string]$type, [int]$index, [int]$r, [int]$g, [int]$b) {
    $body = @{ type = $type; index = $index; r = $r; g = $g; b = $b } | ConvertTo-Json -Compress
    Write-Host ">> POST /led/color $body" -ForegroundColor Yellow
    Invoke-RestMethod "$Base/led/color" -Method Post -ContentType 'application/json' -Body $body
    Start-Sleep -Seconds 2
    Show-AllSyncState
}

# ---- preflight -------------------------------------------------------------

function Preflight {
    Write-Host "=== Preflight ===" -ForegroundColor Green
    Write-Host "health:" -ForegroundColor Cyan
    Invoke-RestMethod "$Base/healthz" | ConvertTo-Json
    Write-Host "device ids (type field):" -ForegroundColor Cyan
    (Invoke-RestMethod "$Base/devices").areas |
        Select-Object type,index,display_name | Format-Table -AutoSize
    if (Test-Path $Ml3) {
        Copy-Item $Ml3 "$Ml3.bak" -Force
        Write-Host "baseline ML3.cfg saved to $Ml3.bak" -ForegroundColor Green
    }
    Show-AllSyncState
}

# ---- Gate 1: Steady colour live (the make-or-break loop) --------------------
# PASS: MB+GPU turn magenta within ~1-2s; StartAllSync self-clears to "".
function Gate1 {
    Write-Host "=== Gate 1: Steady magenta on all 3 devices ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Steady","params":{"color":[255,0,255]}}'
}

# ---- Gate 2: animated modes ------------------------------------------------
# PASS: the animation actually runs synced across MB+GPU.
function Gate2 {
    Write-Host "=== Gate 2a: Breath cyan ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Breath","params":{"color":[0,255,255]}}'
    Read-Host "watch breathing, then ENTER for Flashing"
    Write-Host "=== Gate 2b: Flashing red ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Flashing","params":{"color":[255,0,0]}}'
    Read-Host "watch flashing, then ENTER for Wave/ColorCycle (no colour)"
    Write-Host "=== Gate 2c: Wave (rainbow, no param) ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Wave"}'
    Read-Host "watch wave, then ENTER for ColorCycle"
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"ColorCycle"}'
}

# ---- Gate 3: SyncStatus / SyncMode inspection ------------------------------
# Compare what the bridge writes vs what MSI Center writes for the same state.
# Step A: set via the bridge and snapshot.
# Step B: set the SAME state in MSI Center UI, then run Show-AllSyncState, diff.
function Gate3 {
    Write-Host "=== Gate 3: bridge-written SyncStatus/SyncMode ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Steady","params":{"color":[0,255,0]}}'
    Write-Host "Expected (rig capture): SyncMode=1  SyncStatus=0,1,2,3,4,5,6|M0110,V0115,T0116" -ForegroundColor Magenta
    Write-Host "Now set the same all-Steady-green in MSI Center UI and compare." -ForegroundColor Magenta
}

# ---- Gate 4: Corsair RAM follow --------------------------------------------
# PASS: the RAM kit follows the synced colour (not stuck on its last colour).
function Gate4 {
    Write-Host "=== Gate 4: does RAM follow the synced colour? ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Steady","params":{"color":[0,0,255]}}'
    Read-Host "Is the RAM blue too? note Y/N, then ENTER"
}

# ---- Gate 6: auto-free -----------------------------------------------------
# PASS: MB area turns green; GPU+RAM stay on the synced colour;
#       AllSyncChan loses MS-7D93_1 but keeps the VGA + DRAM segments.
function Gate6 {
    Write-Host "=== Gate 6: auto-free one device on a per-area write ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Steady","params":{"color":[255,0,255]}}'
    Read-Host "all 3 magenta? ENTER to write GREEN to MB area 0 (PCH) only"
    Write-Host ">> POST /led/color MSI_MB[0] = green" -ForegroundColor Yellow
    Invoke-RestMethod "$Base/led/color" -Method Post -ContentType 'application/json' `
        -Body '{"type":"MSI_MB","index":0,"r":0,"g":255,"b":0}'
    Start-Sleep -Seconds 2
    Show-AllSyncState
    Write-Host "Expect: AllSyncChan has NO 'MS-7D93_1' but still has VGA + DRAM segments." -ForegroundColor Magenta
}

# ---- Auto-free walk: normal per-area writes while All-Sync is ON -----------
# Confirms the design intent: /led/color (and /led/style, /led/brightness,
# /led/speed — same apply_bulk path) "just work" while synced; only the targeted
# device leaves the sync, the others stay synced (partial sync).
# PASS each step: the written device shows the new colour; the still-synced
# devices keep the synced colour; AllSyncChan loses exactly the written device's
# segment and keeps the rest; after the last device, only ABLdevice remains and
# SyncMode flips to 3.
function Test-AutoFree {
    Write-Host "=== Auto-free: write normally while All-Sync is ON ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Steady","params":{"color":[255,0,255]}}'
    Read-Host "all 3 magenta? ENTER -> GREEN to GPU (MSI_VGA[0])"
    Set-AreaColor MSI_VGA 0 0 255 0
    Write-Host "Expect: GPU green; MB+RAM still magenta; AllSyncChan dropped the VGA (10DE...) segment." -ForegroundColor Magenta

    Read-Host "ok? ENTER -> BLUE to RAM (MSI_DRAM[0])"
    Set-AreaColor MSI_DRAM 0 0 0 255
    Write-Host "Expect: RAM blue; MB still magenta; AllSyncChan dropped DRAM, kept MB." -ForegroundColor Magenta

    Read-Host "ok? ENTER -> CYAN to MB area 0 (PCH)"
    Set-AreaColor MSI_MB 0 0 255 255
    Write-Host "Expect: PCH cyan; AllSyncChan = only ABLdevice; SyncMode=3 (nothing synced)." -ForegroundColor Magenta

    Read-Host "ok? ENTER -> YELLOW to MB area 2 (JRGB1), now fully un-synced (plain write)"
    Set-AreaColor MSI_MB 2 255 255 0
    Write-Host "Expect: a normal per-area write, no All-Sync involvement." -ForegroundColor Magenta
}

# ---- Gate 7: CPUTemp + Music params ----------------------------------------
function Gate7 {
    Write-Host "=== Gate 7a: CPUTemp bands (green/blue/red @ 50/70/90) ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"CPUTemp","params":{"cpu_temp":{"colors":[[0,255,0],[0,0,255],[255,0,0]],"thresholds":[50,70,90]}}}'
    Read-Host "colour tracks CPU temp band? ENTER for Music (custom 4 colours)"
    Write-Host "=== Gate 7b: Music, 4 custom colours, last toggle off ===" -ForegroundColor Green
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Music","params":{"music":{"rainbow":false,"colors":[[255,0,0],[0,255,0],[0,0,255],[255,255,255]],"toggles":[true,true,true,false]}}}'
    Read-Host "ENTER for Music rainbow (auto)"
    Post-AllSync '{"devices":["MSI_MB","MSI_VGA","MSI_DRAM"],"mode":"Music","params":{"music":{"rainbow":true,"colors":[[255,0,0],[0,255,0],[0,0,255],[255,255,255]],"toggles":[true,true,true,true]}}}'
}

# ---- Gate 5 (UI clobber) + Gate 8 (Vanguard) -------------------------------
# Gate 5: run all gates above with MSI Center UI CLOSED (primary). Optionally
#         repeat Gate1 with the UI OPEN to confirm/quantify the overwrite.
# Gate 8: launch Riot Vanguard (start the Riot client), then re-run Gate1 + Gate6
#         and confirm no interference.
function Gate8 {
    Write-Host "=== Gate 8: re-run Gate1 + Gate6 with Vanguard active ===" -ForegroundColor Green
    Gate1
    Read-Host "Gate1 OK with Vanguard? ENTER for Gate6"
    Gate6
}

# ---- error-path sanity (should all be HTTP 422) ----------------------------
function Gate-Errors {
    Write-Host "=== Validation (expect 422 each) ===" -ForegroundColor Green
    foreach ($b in @(
        '{"devices":["MSI_MB"],"mode":"Nope","params":{}}',                       # unknown mode
        '{"devices":["MSI_NOPE"],"mode":"Steady","params":{"color":[1,2,3]}}',     # unknown device
        '{"devices":["MSI_MB"],"mode":"Steady","params":{"color":[256,0,0]}}',     # bad colour
        '{"devices":["MSI_MB"],"mode":"Steady","params":{"cpu_temp":{}}}',         # wrong param for mode
        '{"devices":["MSI_MB"],"mode":"Off","params":{"color":[1,2,3]}}'           # param on no-param mode
    )) {
        try { Invoke-RestMethod "$Base/led/allsync" -Method Post -ContentType 'application/json' -Body $b
              Write-Host "  UNEXPECTED 2xx for: $b" -ForegroundColor Red }
        catch { Write-Host "  422 OK: $b" -ForegroundColor Green }
    }
}

Write-Host "Loaded. Run: Preflight ; Gate1 ; Gate2 ; Gate3 ; Gate4 ; Gate6 ; Test-AutoFree ; Gate7 ; Gate-Errors ; Reset-AllSync" -ForegroundColor Green
