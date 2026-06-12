# msiBridge

Local HTTP / WebSocket bridge that drives MSI Mystic Light LEDs by writing
MSI Center's own `SettingData` registry blob and triggering its LEDKeeper2
daemon. It is an HTTP facade over MSI Center's documented IPC path — **it
coexists with MSI Center, loads no kernel driver, and is Riot-Vanguard
friendly**.

> **Disclaimer:** Unofficial, community-built, and **not affiliated with,
> endorsed by, or supported by MSI (Micro-Star International)**. "MSI",
> "Mystic Light", and related names are trademarks of their respective owners.
> The bridge works by reverse-engineering MSI Center's local registry/profile
> interfaces, so an MSI Center update may change those interfaces and break it.
> No proprietary MSI code, SDK, or data files are redistributed here. Provided
> "as is", without warranty of any kind — use at your own risk.

## What it controls

- **Mainboard** LED areas (e.g. PCH, Audio Line, JRGB1, JARGB_V2_1,
  JARGB_V2_2 on the verified board).
- **Discrete GPU** RGB (via MSI Center's NvAPI/I²C path).
- **DRAM** RGB (via MSI Center's Corsair/SMBus path).

All hardware is driven through MSI's signed driver stack; the bridge only
edits the registry and fires the apply trigger.

## Prerequisites

- **Windows** + **MSI Center installed** (with Mystic Light). The bridge
  reads MSI Center's support DB and registry state; it cannot run without it.
- What must be **running** is MSI Center's **background stack** — the
  `MSI_Center_Service` / `Mystic_Light_Service` services and the
  `LEDKeeper2.exe` daemon that actually pushes LED state to the hardware.
  The **MSI Center window does not need to be open** (these keep running in
  the background after you close it, which is why your RGB persists). The
  bridge only goes `degraded` if that background stack is fully stopped.
- The bridge must run **with administrator privileges** (HKLM writes). The
  Task Scheduler entry below sets this automatically.
- The bridge needs no MSI runtime DLL and no 32-bit Python.

## Build & install the standalone exe (end users)

No Python needed on the target machine — only MSI Center. Build the self-contained
bundle, then install it (elevated):

```
# 1) Build (in a dev checkout with the venv set up):
powershell -ExecutionPolicy Bypass -File installer\build.ps1
#    -> dist\msi-bridge\ (msi-bridge.exe + _internal\)

# 2) Install + start (elevated PowerShell):
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -Port 8765
```

This installs the program to `%ProgramFiles%\MSI Bridge` (read-only) and writable
data (`.env` + logs) to `%ProgramData%\MSI Bridge`, registers a logon Scheduled
Task (runs elevated so HKLM writes succeed), opens the firewall port, and starts
the bridge. It runs silently in the background; logs go to
`%ProgramData%\MSI Bridge\logs\msi-bridge.log`. `GET http://127.0.0.1:8765/healthz`
returns `ok` once MSI Center is up, else `degraded` while it retries.

Uninstall (elevated): `powershell -ExecutionPolicy Bypass -File installer\uninstall.ps1`

## Run from source (developers)

```
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe -m msi_bridge        # run directly, or:
# DEV-ONLY autostart from the venv exe (elevated):
powershell -ExecutionPolicy Bypass -File tools\install-autostart.ps1 -Port 8765
```

## LAN access (e.g. from a Raspberry Pi UI)

Set these before the task starts (e.g. in a project `.env`):

```
MSI_BRIDGE_HOST=0.0.0.0
MSI_BRIDGE_CORS_ORIGINS=http://<pi-host>:<port>
```

The installer opens the configured TCP port on the Private firewall profile.

## Endpoints

- `GET /devices` — live state of every area (mainboard zones + GPU + RAM).
- `GET /led/state?type=&index=` — live state of one area.
- `POST /led/color` `{type,index,r,g,b}` — set one area's colour.
- `POST /led/style` `{type,index,style}` — set one area's mode.
- `POST /led/brightness` / `POST /led/speed` — per-area, range-checked.
- `POST /led/apply` `{areas:[{type,index,mode?,r?,g?,b?,brightness?,speed?}]}`
  — atomic multi-area update (one registry write + one trigger). Validates
  every item first; 422 with a `failures` list if any is invalid (writes
  nothing), else 202.
- `GET /healthz` — `ok` / `degraded`, plus `pending` (areas waiting to apply)
  and `last_apply` (the background pacer's last result).

- **Sub-parameters:** `/led/style` and `/led/apply` items accept an optional
  `params` object for mode-specific settings — `direction` (GPU Wave / RAM
  Rainbow), `cycle_number` (JARGB strips), `palette` (Flame / GPU Color Cycle),
  `cpu_temp` (`{colors, thresholds}`), `disable_zones` (`{front, side}`, GPU).
  `params` require the item's `mode`; unknown/out-of-range/wrong-mode params →
  `422`. Partial updates are fine (omitted params keep their value). `GET
  /devices` lists each area's `params_by_mode` (each param shape includes a
  `default` the UI can pre-fill) and decoded `current_params`.

- **Accept semantics:** the write endpoints (`/led/color|style|brightness|speed|apply`)
  return **`202 Accepted`** — the change is validated immediately (you still get
  `404`/`409`/`422` for a bad area/mode/range) and then applied by a background
  pacer that coalesces rapid updates to the latest state and applies them as fast
  as MSI Center acknowledges each write (no more dropped triggers / `-2` timeouts
  under rapid input). The live LED state is `GET /devices`; the last apply's
  result is in `GET /healthz` (`last_apply`, `pending`).

### All-Sync (cross-device colour sync)

Mirror MSI Center's "All Sync" page over HTTP.

- `GET /led/allsync` → `{devices, mode, params}` — the current synced set + mode + its param.
- `POST /led/allsync` `{devices:[...], mode, params}` → `202`. `devices` are device ids
  (`MSI_MB`, `MSI_VGA`, `MSI_DRAM`). `mode` ∈ Off, Wave, Steady, Breath, CPUTemp, Flashing,
  ColorCycle, Music. `params` is the mode's parameter:
  `{"color":[r,g,b]}` (Steady/Breath/Flashing), `{"cpu_temp":{colors:[3×rgb],thresholds:[3]}}`
  (CPUTemp), `{"music":{rainbow:bool, colors:[4×rgb], toggles:[4×bool]}}` (Music); omit for
  Off/Wave/ColorCycle. All-Sync has no speed/brightness/direction.
- `DELETE /led/allsync` → `202` — disable All-Sync.

**Auto-free (default on):** a per-area write (`/led/color`, `/led/style`, …) to a device that
is currently synced automatically removes just that device from the sync, then applies — other
devices stay synced. Disable with `MSI_BRIDGE_MSI_AUTO_FREE_ALLSYNC=false` (then a synced
target returns `409`).

**Caveats:** the MSI Center **UI must not be open** alongside the bridge (it overwrites
`ML3.cfg`); LEDKeeper2 / background services must be running; admin required. Riot Vanguard:
no expected conflict (userland registry + file writes only).

## Web UI

Open `http://127.0.0.1:8765/` in a browser (served by the bridge). It exposes
every function: per-device mode + colour + brightness/speed + mode
sub-parameters, and the All-Sync page (choose devices, mode, colour). It loads
the current state on open and after each Apply; use **Refresh** to re-read.

Disable it (API only) by setting `MSI_BRIDGE_UI_ENABLED=false` (then `/` returns
404 and the `/healthz`, `/devices`, `/led/*` endpoints keep working).

## Verified hardware

- **MS-7D93** (MSI Z790 GAMING PRO WIFI) + **RTX 4070 Ti Gaming X Trio** +
  **Corsair Vengeance RGB DDR5**. 5/5 colour + 2/2 mode-change PoCs.

## Notes

- **Tested MSI Center version:** MSI Center 2.x. An MSI Center update can change
  the SettingData format or the support-DB key; the bridge degrades cleanly
  (`/healthz` → `degraded`) rather than crashing if that happens.
- **iCUE conflict:** if Corsair iCUE is running it claims the Corsair SDK
  exclusively and RAM colour changes via the bridge will not reach the
  modules. Quit iCUE and restart MSI Center to restore RAM control.
- **Concurrent edits:** editing LEDs in MSI Center's UI while the bridge is
  active is fine (last write wins); the Pi UI sees correct state on the next
  `GET /devices`.


## Configuration

All settings via environment variables (prefix `MSI_BRIDGE_`) or a
`.env` file in the working directory.

| Variable                  | Default                            |
|---------------------------|------------------------------------|
| `MSI_BRIDGE_HOST`         | `127.0.0.1`                        |
| `MSI_BRIDGE_PORT`         | `8765`                             |
| `MSI_BRIDGE_CORS_ORIGINS` | (regex: `localhost` / `127.0.0.1`) |
| `MSI_BRIDGE_LOG_LEVEL`    | `DEBUG`                            |

If `MSI_BRIDGE_CORS_ORIGINS` is set (comma-separated), it overrides the
default localhost regex.

## Testing

```powershell
pytest                      # all non-integration tests; no hardware needed
pytest -m integration       # requires real MSI hardware
ruff check .
mypy src/
```

The unit / controller / api / sdk test trees run against a mock SettingData
backend — they need no MSI Center installed and no hardware. Integration
tests under `tests/integration/` are gated behind `pytest -m integration`
and require a machine with MSI Center installed and a supported MSI motherboard.

## Limitations

- Per-LED frame writes (`POST` / WS `frame` against an addressable
  header) are not yet supported by the registry backend.
- Only the MS-7D93 (Z790 GAMING PRO WIFI) + RTX 4070 Ti Gaming X Trio +
  Corsair Vengeance RGB DDR5 has been verified end-to-end. Other boards
  may work; YMMV.
- Windows only (MSI Center is Windows-only).

## Project layout

```
src/        - Python package source
tests/      - unit / controller / api / sdk / integration tests
tools/      - installer script + one-off scripts used while researching MSI Center
web/        - minimal test UI (served at the bridge root)
docs/       - design specs, notes, and SettingData format reference
```
