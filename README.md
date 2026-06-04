# msiBridge

Local HTTP / WebSocket bridge that exposes the MSI Mystic Light USB-HID
protocol so any tool that can speak HTTP can drive motherboard LEDs.
Built on `cython-hidapi` and a hand-rolled wire-format implementation
of MSI's 185-byte Report-0x52 feature report — **no MSI Center runtime,
no .NET DLL, and no 32-bit Python required**.

## What it controls

- Motherboard LED headers exposed by the Nuvoton 7B10 LED MCU, including
  the typical PCH, Audio Line, JRGB and JARGB headers. On the verified
  board this surfaces as five independent areas.

## What it does NOT control

- **DRAM module RGB.** Lives on the SMBus, driven by per-vendor logic
  that piggybacks on the memory controller — different bus, different
  protocol.
- **Discrete GPU RGB.** Vendor-specific I²C tunneled through the GPU.
- Anything plugged into a USB ARGB controller that is not the
  motherboard's onboard MCU.

These are out of scope by design; they would each require their own
backend.

## Verified hardware

- **MS-7D93** (MSI Z790 GAMING PRO WIFI), 5 UI areas, end-to-end
  verified against real LEDs.
- Other MSI motherboards *should* work if they use the same Nuvoton
  7B10 LED MCU and accept the 185-byte Report-0x52 feature report, but
  none have been tested.

## Prerequisites

- Windows 10 or 11 (the launch examples below are PowerShell).
- 64-bit Python 3.13 or newer.
- The MSI services that own the LED HID handle must be stopped before
  the bridge can claim it. Run from an **elevated** PowerShell:

  ```powershell
  Stop-Service Mystic_Light_Service
  Stop-Service MSI_Center_Service
  ```

  If both the bridge and MSI Center run at once they fight over the
  single HID handle and you get partial / clobbered writes.

## Install

```powershell
git clone <repo-url> msiBridge
cd msiBridge
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

The vendored `sdk/hidapi.dll` is loaded automatically — the
`msi_bridge.sdk` package's `__init__.py` adds the `sdk/` directory to
the Windows DLL search path on import.

## Run

```powershell
# 1. Free the HID handle (elevated PowerShell):
Stop-Service Mystic_Light_Service
Stop-Service MSI_Center_Service

# 2. Start the bridge:
.\.venv\Scripts\python.exe -m uvicorn msi_bridge.main:app --host 127.0.0.1 --port 8765

# 3. Open the bundled web UI:
#    http://127.0.0.1:8765/
```

### REST endpoints

| Method | Path              | Body                                       | Returns                  |
|--------|-------------------|--------------------------------------------|--------------------------|
| GET    | `/healthz`        | —                                          | health + backend status  |
| GET    | `/devices`        | —                                          | cached area inventory    |
| GET    | `/led/state`      | `?type=...&index=...`                      | live state for one area  |
| POST   | `/led/color`      | `{type,index,r,g,b}` (0..255)              | 204                      |
| POST   | `/led/style`      | `{type,index,style}`                       | 204                      |
| POST   | `/led/brightness` | `{type,index,level}` (0..max_bright)       | 204                      |
| POST   | `/led/speed`      | `{type,index,speed}` (0..max_speed)        | 204                      |

#### curl

```bash
curl -X POST http://127.0.0.1:8765/led/color \
     -H "content-type: application/json" \
     -d '{"type":"MSI_MB","index":0,"r":255,"g":0,"b":128}'

curl -X POST http://127.0.0.1:8765/led/style \
     -H "content-type: application/json" \
     -d '{"type":"MSI_MB","index":0,"style":"Static"}'

curl -X POST http://127.0.0.1:8765/led/brightness \
     -H "content-type: application/json" \
     -d '{"type":"MSI_MB","index":0,"level":7}'

curl -X POST http://127.0.0.1:8765/led/speed \
     -H "content-type: application/json" \
     -d '{"type":"MSI_MB","index":0,"speed":3}'
```

#### PowerShell

```powershell
$body = @{ type = 'MSI_MB'; index = 0; r = 255; g = 0; b = 128 } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8765/led/color -Method Post `
    -ContentType 'application/json' -Body $body

$body = @{ type = 'MSI_MB'; index = 0; style = 'Static' } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8765/led/style -Method Post `
    -ContentType 'application/json' -Body $body
```

### WebSocket `/ws`

Bi-directional JSON. On connect the server sends a `hello` containing
the device inventory; clients send `color` / `frame` / `style` /
`brightness` / `speed` / `ping` messages and receive matching
`ack` / `error` envelopes echoing the `req_id`.

```json
{"type":"color","req_id":"...","area":{"type":"MSI_MB","index":0},"r":255,"g":0,"b":128}
{"type":"style","req_id":"...","area":{"type":"MSI_MB","index":0},"style":"Breathing"}
{"type":"brightness","req_id":"...","area":{"type":"MSI_MB","index":0},"level":7}
{"type":"speed","req_id":"...","area":{"type":"MSI_MB","index":0},"speed":3}
```

`frame` messages use **latest-wins per area**: under high send rates,
older frames are silently overwritten before reaching the MCU so the
visible LED state never lags behind your intent.

## Architecture

```
HTTP / WebSocket client
        |
        v
  FastAPI app  (src/msi_bridge/main.py, api/*)
        |
        v
  MysticLightController  (src/msi_bridge/sdk/controller.py)
        |
        v
  NativeHidBackend       (src/msi_bridge/sdk/native_hid_backend.py)
        |
        v
  Pure protocol builders (src/msi_bridge/sdk/native_hid_protocol.py)
        |
        v
  hidapi  ->  HidD_SetFeature  ->  Nuvoton 7B10 LED MCU
```

The interesting layers:

- **Protocol builders** are pure functions: given an area, color and
  style they return the exact 185-byte feature report to send. They
  have no IO and are 100% unit-tested.
- **NativeHidBackend** opens the HID device once, owns the persistent
  185-byte buffer (so single-area writes don't clobber other areas),
  and exposes a `set_area / set_brightness / set_speed / set_style`
  interface the controller uses.
- **Controller** is the same API the FastAPI routes used under the old
  .NET backend — swapping the backend was a single import change.

For the full wire-format reference (byte layout, area IDs, style table,
checksum), see
[`docs/superpowers/notes/2026-06-04-wire-protocol.md`](docs/superpowers/notes/2026-06-04-wire-protocol.md).

For the design rationale (why native HID, what the .NET path actually
did, how this was reverse-engineered), see
[`docs/superpowers/specs/2026-06-04-msi-bridge-native-hid-design.md`](docs/superpowers/specs/2026-06-04-msi-bridge-native-hid-design.md).

## Coexistence with MSI Center

The bridge and MSI Center cannot run at the same time — both want
exclusive ownership of the LED HID handle.

To switch **from the bridge to MSI Center**:

```powershell
# stop uvicorn (Ctrl+C in its window), then in elevated PowerShell:
Start-Service Mystic_Light_Service
Start-Service MSI_Center_Service
```

To switch **from MSI Center back to the bridge**:

```powershell
# close MSI Center, then in elevated PowerShell:
Stop-Service Mystic_Light_Service
Stop-Service MSI_Center_Service
# then start uvicorn as shown above.
```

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

The unit / controller / api / sdk test trees run against a `FakeBackend`
that mimics `NativeHidBackend`'s interface — they need no DLL and no
device. Integration tests under `tests/integration/` are gated behind
`pytest -m integration` and will only pass on a machine with a real
supported MSI motherboard and the MSI services stopped.

## Limitations

- DRAM RGB and discrete-GPU RGB are out of scope (different control
  paths).
- Per-LED frame writes (`POST` / WS `frame` against an addressable
  header) are not yet supported by the native backend.
- Only the MS-7D93 (Z790 GAMING PRO WIFI) has been verified end-to-end.
  Other boards may work; YMMV.
- Windows only. The hidapi backend is cross-platform in principle but
  the vendored DLL and the stop-the-services dance are Windows-specific.

## Project layout

```
sdk/        - vendored hidapi.dll + reverse-engineering reference docs
src/        - Python package source
tests/      - unit / controller / api / sdk / integration tests
tools/      - one-off scripts used while reverse-engineering MSI Center
web/        - minimal test UI (served at the bridge root)
docs/       - design specs and engineering notes
```
