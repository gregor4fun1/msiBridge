# msiBridge API — integration guide (Home Assistant)

A build-spec for an LLM or developer wiring **Home Assistant** (Docker) to the
msiBridge HTTP API. It covers every endpoint, the exact JSON, the dynamic
"which parameter applies to which mode" discovery, and a recommended HA entity /
dashboard mapping.

> This describes the **HTTP API contract** — not the bundled web UI. HA talks to
> the bridge **server-side** (from the HA container), so it's plain HTTP/JSON.

---

## 1. Overview & connectivity

- **Base URL:** `http://<bridge-host>:8765` (default port `8765`).
- **Transport:** HTTP, JSON bodies, no authentication.
- **Reachability from HA-in-Docker:** HA usually runs on another host (Pi/NAS).
  The bridge binds loopback by default — to reach it over the LAN, start it with
  `MSI_BRIDGE_HOST=0.0.0.0` and open the firewall port (the installer opens it on
  the Private profile). **CORS is irrelevant** — HA's REST calls are server-side,
  not browser JS.
- **Write semantics — `202 Accepted`:** all write endpoints
  (`/mystic-light/color|style|brightness|speed|apply`, `POST /mystic-light/allsync`) **validate
  synchronously** (you still get `404`/`409`/`422` immediately) then apply
  **asynchronously** via a background pacer that coalesces rapid updates. A `202`
  means "accepted & validated", not "the LED already changed". **Read state back
  from `GET /mystic-light/devices`** (poll); there is no push/WebSocket for state.
- **Status codes:** `202` accepted · `404` unknown area/device · `409` not
  supported (e.g. a synced device with auto-free off) · `422` invalid body /
  param / out-of-range · `503` bridge not initialized (`degraded`).

### Health

`GET /healthz` →
```json
{ "status": "ok", "sdk_initialized": true, "areas": 7, "error": null,
  "pending": 0, "last_apply": { "ok": true, "error": null, "at": 1780.0, "areas": 1 } }
```
`status` is `"ok"` or `"degraded"` (with `error`). Poll this for availability;
HA should treat `degraded`/unreachable as "MSI Center not running yet".

---

## 2. Quick start

```bash
curl http://192.168.1.50:8765/healthz
curl http://192.168.1.50:8765/mystic-light/devices
# set the mainboard PCH zone to green:
curl -X POST http://192.168.1.50:8765/mystic-light/color \
  -H "Content-Type: application/json" \
  -d '{"type":"MSI_MB","index":0,"r":0,"g":255,"b":0}'
```

---

## 3. Device & area model

The hardware is a flat list of **areas**, each addressed by `(type, index)`:

| `type` | device | typical areas |
|---|---|---|
| `MSI_MB` | Mainboard | PCH(0), Audio Line(1), JRGB1(2), JARGB_V2_1(3), JARGB_V2_2(4) … |
| `MSI_VGA` | Discrete GPU | the card (index 0) |
| `MSI_DRAM` | RAM | each kit (index 0 …) |

Group areas by `type` to form a "device" (one MB with N zones, one GPU, one RAM
kit). The All-Sync API uses those `type` strings as **device ids**.

### `GET /mystic-light/devices`

```json
{
  "initialized": true,
  "init_error": null,
  "areas": [
    {
      "type": "MSI_MB", "index": 3, "display_name": "JARGB_V2_1",
      "device_name": "MSI MS-7D93",
      "supported_modes": ["Disable","Rainbow","Flame","Breathing","Static","CPUTemp", "..."],
      "supported_styles": ["...same as supported_modes (back-compat alias)..."],
      "led_names": [],
      "max_bright": 5, "max_speed": 3,
      "static_style": "Static", "per_led_style": null,
      "mode_index": 1, "mode_name": "Rainbow",
      "color": { "r": 51, "g": 204, "b": 89 },
      "brightness": 5, "speed": 2,
      "params_by_mode": { "Rainbow": [ { "name":"cycle_number","kind":"int","min":1,"max":255,"default":100 } ], "...": [] },
      "current_params": { "cycle_number": 100, "direction": null, "...": null }
    }
  ]
}
```

Per-area fields you need:

| field | meaning / use |
|---|---|
| `type`, `index` | the address for every write |
| `display_name` | label for the area |
| `supported_modes` | the mode list = a `light` **effect_list** |
| `mode_name` | current mode (current `effect`); `null` if unknown |
| `color` `{r,g,b}` | current colour (`null` when degraded) |
| `max_bright` | brightness range is `0..max_bright`; **`0` ⇒ no brightness control** (e.g. DRAM) |
| `max_speed` | speed range `0..max_speed`; `0` ⇒ no speed control |
| `brightness`, `speed` | current values (`null` if absent) |
| `params_by_mode` | **the discovery map** — see §5 |
| `current_params` | decoded current sub-param values (per area) |
| `static_style` | the mode name to use for a plain colour set (usually `"Static"`) |

---

## 4. Endpoint reference

All bodies are JSON. `type`/`index` identify the area.

| endpoint | body | effect |
|---|---|---|
| `GET /mystic-light/devices` | — | full state of every area (§3) |
| `GET /mystic-light/state?type=&index=` | — | one area's state `{type,index,color,style,brightness,speed}` |
| `POST /mystic-light/color` | `{type,index,r,g,b}` | set the area to a static colour (uses `static_style`) |
| `POST /mystic-light/style` | `{type,index,style,params?}` | set the mode; optional `params` (§5) |
| `POST /mystic-light/brightness` | `{type,index,level}` | `0..max_bright`; `422` if out of range / unsupported |
| `POST /mystic-light/speed` | `{type,index,speed}` | `0..max_speed` |
| `POST /mystic-light/apply` | `{areas:[item,…]}` | **atomic multi-field / multi-area** update (preferred) |
| `GET /mystic-light/allsync` | — | current All-Sync state (§6) |
| `POST /mystic-light/allsync` | `{devices,mode,params}` | set All-Sync (§6) |
| `DELETE /mystic-light/allsync` | — | disable All-Sync |
| `GET /healthz` | — | availability (§1) |
| `POST /recover` | — | re-init the bridge (after MSI Center restart) |

### `POST /mystic-light/apply` — the workhorse

One call sets mode + colour + brightness + speed + params for one or many areas,
atomically (one hardware trigger). **Preferred** for HA "set everything" actions.

```json
{
  "areas": [
    { "type": "MSI_MB", "index": 0, "mode": "Static", "r": 255, "g": 0, "b": 0,
      "brightness": 5 },
    { "type": "MSI_VGA", "index": 0, "mode": "Wave", "r": 0, "g": 0, "b": 255,
      "params": { "direction": 1 } }
  ]
}
```

Item rules:
- `r,g,b` must be sent **together or not at all** (each `0..255`).
- `params` require `mode` in the **same item** (§5).
- `brightness`/`speed` only where `max_bright`/`max_speed` > 0.
- On any invalid item → `422 {"failures":[{index,code,message},…]}` and **nothing**
  is written. Otherwise `202`.

---

## 5. Parameter discovery — "which param, when?" (the core)

Most modes carry **sub-parameters** beyond colour (an LED-cycle count, a palette,
CPU-temp bands, a wave direction, GPU zone toggles). **Do not hardcode** which
mode has which param — it is **rig-specific** and advertised per area.

### The rule

> For a given **area** and a chosen **mode**, the accepted parameters are exactly
> `area.params_by_mode[mode]`. If the mode is absent from the map, it takes **no**
> params. Render one control per entry, keyed by its `kind`. Seed values from
> `area.current_params`.

`params_by_mode` is `{ "<ModeName>": [ <shape>, … ] }`. Each `<shape>`:

| `kind` | shape fields | value to send in `params` | suggested control |
|---|---|---|---|
| `int` | `name, min, max, default` | `{ "<name>": <int> }` | number / slider |
| `rgb_list` | `name, max_colors, default` | `{ "<name>": [[r,g,b],…] }` (≤ `max_colors`) | list of colour pickers |
| `cpu_temp` | `name, colors(3), thresholds(3), max_threshold, default` | `{ "cpu_temp": {"colors":[[r,g,b]×3],"thresholds":[t0,t1,t2]} }` | 3 colours + 3 °C numbers |
| `zones` | `name, fields:[…], default` | `{ "<name>": {"<field>":bool,…} }` | one checkbox per field |

Real examples (this rig):
- **JARGB strip, `Rainbow`** → `[{name:"cycle_number",kind:"int",min:1,max:255,default:100}]` → send `{"cycle_number":30}`.
- **GPU, `Wave`** → `direction` (`int` 0/1) **and** `disable_zones` (`zones` front/side).
- **GPU, `ColorCycle`** → `palette` (`rgb_list`, max 12) + `disable_zones`.
- **GPU — every mode** includes `disable_zones`.
- **Mainboard, `Flame`** → `palette`; **`CPUTemp`** → `cpu_temp`.

### Discovery algorithm (pseudocode an integration follows)

```
state   = GET /mystic-light/devices
area    = state.areas[(type,index)]
mode    = chosen mode (must be in area.supported_modes)
shapes  = area.params_by_mode.get(mode, [])      # [] => no params
for shape in shapes:
    control = build_control(shape.kind, shape)    # min/max/max_colors/fields/default
    seed    = area.current_params.get(shape.name) # current value, may be null
# on submit:
params = { shape.name: gathered_value for each shape }   # omit untouched if you want partial
POST /mystic-light/apply { "areas":[{type,index, mode, r,g,b, params}] }
```

Notes:
- **Partial updates** are fine: omitted params keep their current value.
- Validation is server-side too — a wrong/out-of-range/wrong-mode param → `422`
  with a message; surface it.
- A control should appear **only** while its mode is selected. In HA that means
  conditional cards keyed on the light's `effect` (§7).

---

## 6. All-Sync (cross-device colour sync)

Drives several devices with one shared colour/animation (MSI Center's "All Sync").

- **`GET /mystic-light/allsync`** → `{ "devices": ["MSI_MB","MSI_DRAM"], "mode": "Steady", "params": { "color": [255,0,255] } }` (empty `devices` ⇒ nothing synced).
- **`POST /mystic-light/allsync`** `{ "devices":[type,…], "mode":"<Mode>", "params":{…} }` → `202`.
- **`DELETE /mystic-light/allsync`** → disable.

`devices` are the `type` strings (`MSI_MB`, `MSI_VGA`, `MSI_DRAM`). `mode` is one of:

| mode | param key | value |
|---|---|---|
| `Off`, `Wave`, `ColorCycle` | — | omit `params` (or `{}`) |
| `Steady`, `Breath`, `Flashing` | `color` | `{"color":[r,g,b]}` |
| `CPUTemp` | `cpu_temp` | `{"cpu_temp":{"colors":[[r,g,b]×3],"thresholds":[t0,t1,t2]}}` |
| `Music` | `music` | `{"music":{"rainbow":bool,"colors":[[r,g,b]×4],"toggles":[bool×4]}}` |

Example: `{"devices":["MSI_MB","MSI_DRAM"],"mode":"Breath","params":{"color":[255,0,255]}}`.
(All-Sync has **no** brightness/speed/direction.)

**Auto-free (default on):** a per-area write (`/mystic-light/color`, `/mystic-light/style`, …) to a
device that is currently synced automatically removes just that device from the
sync, then applies — the others stay synced. So you can mix: All-Sync some
devices, drive others per-area.

---

## 7. Home Assistant mapping (recommended)

HA talks server-side over HTTP; there is no push, so **poll `GET /mystic-light/devices`**
(scan interval ~5–10 s) for state, and re-poll right after a command.

### Entity model

| bridge concept | HA entity | mapping |
|---|---|---|
| each **area** | a **`light`** | `rgb_color` ↔ `r,g,b`; `brightness` ↔ scale HA `0–255` ⇄ bridge `0–max_bright`; `effect_list` = `supported_modes`; `effect` = `mode_name`. Set colour → `/mystic-light/color`; set effect → `/mystic-light/style`; combined → `/mystic-light/apply`. |
| **brightness** when `max_bright==0` (DRAM) | omit `brightness` support on that light | the light is colour+effect only |
| **sub-params** (`params_by_mode`) | `number` / `select` helper entities, one per param | gate visibility on the light's `effect` (Lovelace conditional). On change, send a `/mystic-light/apply` with the area's current `mode` + the param. |
| **All-Sync** | a dedicated `light` ("All-Sync") + a `select` (mode) + a multi-toggle for devices | colour → `params.color`; mode → the All-Sync mode; "off"/disable → `DELETE /mystic-light/allsync` |
| **availability** | `/healthz` `status=="ok"` | mark entities unavailable when `degraded`/unreachable |

### Two ways to build it

1. **Custom component (recommended for the dynamic params).** A small Python
   integration: on setup, `GET /mystic-light/devices`; create one `LightEntity` per area
   (effect_list from `supported_modes`); for each area+param in `params_by_mode`,
   create a `NumberEntity`/`SelectEntity` whose availability follows the light's
   effect. Commands → `/mystic-light/apply`. A `DataUpdateCoordinator` polls `/mystic-light/devices`.
   This is the only way to fully reflect the per-mode param logic.
2. **YAML / no-code (covers the basics).** `rest_command:` for each action +
   template `light`s reading a `rest` sensor of `/mystic-light/devices`. Sub-params become
   `input_number`/`input_select` + an automation that fires the matching
   `rest_command`. Simpler, but conditional params are clunky.

### Lovelace dashboard sketch

```
┌─ All-Sync ──────────────────────────────┐
│ devices: [x]MB [ ]GPU [x]DRAM            │
│ mode: ( Steady ▼ )   colour: ■           │
│ [ Apply ]   [ Disable ]                  │
└──────────────────────────────────────────┘
┌─ Mainboard ─────────────────────────────┐
│ light.msi_mb_pch    ■  effect:(Static ▼) │
│ light.msi_mb_jargb1 ■  effect:(Rainbow ▼)│
│   └ (effect==Rainbow) number: cycle_number│  ← conditional card
└──────────────────────────────────────────┘
┌─ GPU ───────────────────────────────────┐
│ light.msi_vga_0 ■ effect:(Wave ▼)        │
│   └ (effect==Wave) select: direction     │  ← conditional
│   └ disable_zones: [x]front [x]side      │
└──────────────────────────────────────────┘
```
Per-device cards; conditional sub-param cards keyed on each light's `effect`
(read `area.params_by_mode[effect]` to know which to show).

---

## 8. Caveats

- **Corsair RAM is driven only via All-Sync, not per-area.** A per-area
  `/mystic-light/color`/`/mystic-light/style` to `MSI_DRAM` updates `SettingData` (so `/mystic-light/devices`
  *reports* the new colour) but the physical RAM does **not** change — the Corsair
  path is driven through the All-Sync/Corsair-SDK streaming path. **For HA, control
  RAM via `POST /mystic-light/allsync {"devices":["MSI_DRAM"], …}`** (single-device sync;
  other devices keep their own colours). MB/GPU per-area work normally.
- **MSI Center window must not be open** while driving All-Sync — its own apply
  overwrites the profile the bridge writes. The background services / LEDKeeper2
  **must** be running (else `/healthz` is `degraded`).
- **iCUE** must run for Corsair RAM (it is the actual RAM controller; the bridge
  drives it through iCUE's SDK).
- **Admin / Windows-only:** the bridge writes HKLM and runs on the Windows host
  with MSI Center; HA just needs the HTTP URL.
- **`degraded`:** at boot the bridge waits for MSI Center; `/healthz` returns
  `degraded` until ready and `/mystic-light/devices` may be empty. HA should poll and recover.
