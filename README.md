# msiBridge

Local HTTP / WebSocket bridge for the MSI Mystic Light SDK.
Exposes RGB control of your MSI motherboard to a separate web app.

## Requirements

- Windows 10 / 11 (64-bit)
- Python 3.11 or newer (x64)
- **MSI Center** installed **and running**, with the "Mystic Light" feature set installed
- The server **must run as Administrator** — without elevation, `MLAPI_Initialize` fails
- SDK DLL: `sdk/MysticLight_SDK_x64.dll` (shipped in this repo)

## Setup

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -e .
```

## Run

Open a PowerShell **as Administrator** and:

```powershell
cd path\to\msiBridge
.venv\Scripts\activate
python -m msi_bridge
```

The server listens on `http://127.0.0.1:8765` by default.

Open `web/index.html` in your browser to test (works from `file://`,
or visit `http://127.0.0.1:8765/web/index.html` if you mount static
files later).

## Configuration

All settings via environment variables (prefix `MSI_BRIDGE_`) or a
`.env` file in the working directory.

| Variable                  | Default                            |
|---------------------------|------------------------------------|
| `MSI_BRIDGE_DLL_PATH`     | `./sdk/MysticLight_SDK_x64.dll`    |
| `MSI_BRIDGE_HOST`         | `127.0.0.1`                        |
| `MSI_BRIDGE_PORT`         | `8765`                             |
| `MSI_BRIDGE_CORS_ORIGINS` | (regex: `localhost` / `127.0.0.1`) |
| `MSI_BRIDGE_LOG_LEVEL`    | `INFO`                             |

If `MSI_BRIDGE_CORS_ORIGINS` is set (comma-separated), it overrides the
default localhost regex.

## API

### HTTP

| Method | Path             | Body                                  | Returns                       |
|--------|------------------|---------------------------------------|-------------------------------|
| GET    | `/healthz`       | —                                     | health + SDK init status      |
| GET    | `/devices`       | —                                     | cached inventory              |
| GET    | `/led/state`     | `?type=…&index=…`                     | live SDK state for one area   |
| POST   | `/led/color`     | `{type,index,r,g,b}` (0..255)         | 204                           |
| POST   | `/led/style`     | `{type,index,style}`                  | 204                           |
| POST   | `/led/brightness`| `{type,index,level}` (0..max_bright)  | 204                           |
| POST   | `/led/speed`     | `{type,index,speed}` (0..max_speed)   | 204                           |

### WebSocket `/ws`

Bi-directional JSON. On connect the server sends a `hello` containing
the device inventory. Client sends commands:

```json
{"type":"color","req_id":"…","area":{"type":"MSI_MB","index":0},"r":255,"g":0,"b":128}
{"type":"frame","req_id":"…","area":{"type":"MSI_MB","index":0},
 "leds":[[255,0,0],[0,255,0],[0,0,255]]}
{"type":"style","req_id":"…","area":{…},"style":"Breathing"}
{"type":"brightness","req_id":"…","area":{…},"level":7}
{"type":"speed","req_id":"…","area":{…},"speed":3}
{"type":"ping","req_id":"…"}
```

Server replies with `ack`/`error` (echoing `req_id`) and broadcasts
`{"type":"control_lost","ts":"…"}` when MSI Center takes back control.

`frame` messages use **latest-wins per area**: under high send rates,
older frames are silently overwritten before reaching the SDK so the
visible LED state never lags behind your intent.

## Troubleshooting

| Symptom                                          | Likely cause                                       |
|--------------------------------------------------|----------------------------------------------------|
| `/healthz` reports `degraded` at startup         | MSI Center not installed/running; or not Admin     |
| `MLAPI_NO_IMPLEMENTED` in logs                   | MSI Center missing or version unsupported          |
| All `POST /led/*` return 503                     | SDK init failed — see `/healthz` `error` field     |
| `POST /led/color` returns 204 but no change      | Area is in animated style — POST `/led/style` first (or let the bridge auto-switch by retrying) |
| WebSocket `frame` returns 409                    | Area lacks "Direct All Sync" / "Direct Lighting Control" style |
| `POST /led/brightness` returns 409               | That area's `max_bright` is 0 (feature unsupported)|

## Development

```powershell
pip install -e ".[dev]"
pytest                                  # all non-integration tests
pytest -m integration                   # requires real MSI hardware
ruff check .
mypy src/
```

The integration tests live under `tests/integration/` and are skipped by
default; only run them on a machine with the actual DLL and MSI Center
running.

## Project layout

```
sdk/        — vendored DLLs + reference docs (use the .md, not the PDF)
src/        — Python package source
tests/      — unit / controller / api / integration tests
web/        — minimal test UI (open in browser)
docs/       — design spec and implementation plan
```
