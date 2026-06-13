"use strict";

const API = location.origin;
const DEVICE_LABEL = { MSI_MB: "MB", MSI_VGA: "GPU", MSI_DRAM: "DRAM" };
// All-Sync modes: [display label, API mode name]. MLG is board-gated -> excluded.
const ALLSYNC_MODES = [
  ["Off", "Off"], ["Wave", "Wave"], ["Steady", "Steady"], ["Breath", "Breath"],
  ["CPU Temperature", "CPUTemp"], ["Flashing", "Flashing"],
  ["Color Cycle", "ColorCycle"], ["Music", "Music"],
];
const ALLSYNC_PARAM = {  // mode name -> param kind (none => no param control)
  Steady: "color", Breath: "color", Flashing: "color",
  CPUTemp: "cpu_temp", Music: "music",
};

let AREAS = [];      // from /mystic-light/devices
let ALLSYNC = null;  // from /mystic-light/allsync
let activeTab = "allsync";

const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "html") n.innerHTML = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) n.setAttribute(k, v);
  }
  for (const kid of kids) n.append(kid);
  return n;
};

// ---- HTTP ----
async function api(method, path, body) {
  const opt = { method, headers: {} };
  if (body !== undefined) {
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(API + path, opt);
  const txt = await r.text();
  let data = null;
  try { data = txt ? JSON.parse(txt) : null; } catch (_) { /* non-json */ }
  if (!r.ok) {
    const detail = data && (data.message
      || (data.failures && data.failures.map((f) => f.message).join("; "))
      || (data.detail && JSON.stringify(data.detail))) || txt || "";
    throw new Error(`${r.status} ${detail}`.trim());
  }
  return data;
}

function showError(msg) {
  const e = $("#error");
  if (!msg) { e.hidden = true; e.textContent = ""; return; }
  e.hidden = false; e.textContent = msg;
}
function setStatus(text, ok) {
  const s = $("#status");
  s.textContent = text;
  s.className = "status " + (ok ? "ok" : "bad");
}

// ---- colour helpers ----
const hex = (n) => n.toString(16).padStart(2, "0");
const rgbToHex = (r, g, b) => `#${hex(r)}${hex(g)}${hex(b)}`;
const hexToRgb = (h) => [
  parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16),
];

// A colour picker bound to R/G/B number inputs; .get() -> [r,g,b].
function colorPicker(rgb) {
  const [r, g, b] = rgb || [255, 0, 0];
  const pick = el("input", { type: "color", value: rgbToHex(r, g, b) });
  const ri = el("input", { type: "number", min: 0, max: 255, value: r });
  const gi = el("input", { type: "number", min: 0, max: 255, value: g });
  const bi = el("input", { type: "number", min: 0, max: 255, value: b });
  const clamp = (v) => Math.max(0, Math.min(255, +v || 0));
  pick.addEventListener("input", () => {
    const [pr, pg, pb] = hexToRgb(pick.value);
    ri.value = pr; gi.value = pg; bi.value = pb;
  });
  const syncPick = () => { pick.value = rgbToHex(clamp(ri.value), clamp(gi.value), clamp(bi.value)); };
  [ri, gi, bi].forEach((i) => i.addEventListener("input", syncPick));
  const node = el("div", { class: "row" }, pick,
    el("span", { class: "muted" }, "R"), ri,
    el("span", { class: "muted" }, "G"), gi,
    el("span", { class: "muted" }, "B"), bi);
  return { node, get: () => [clamp(ri.value), clamp(gi.value), clamp(bi.value)] };
}

// ---- per-mode sub-param controls (per params_by_mode shape) ----
// Returns { node, get() } where get() -> { paramName: value } merged for the mode.
function paramControls(area, mode) {
  const shapes = (area.params_by_mode && area.params_by_mode[mode]) || [];
  const cur = area.current_params || {};
  const wrap = el("div", { class: "params" });
  const getters = [];
  if (!shapes.length) return { node: el("span"), get: () => ({}) };

  for (const sh of shapes) {
    const box = el("div", { class: "param" });
    box.append(el("label", {}, sh.name));
    if (sh.kind === "int") {
      const inp = el("input", { type: "number", min: sh.min, max: sh.max,
        value: (cur[sh.name] != null ? cur[sh.name] : sh.default) });
      box.append(inp);
      getters.push(() => ({ [sh.name]: +inp.value }));
    } else if (sh.kind === "zones") {
      const boxes = {};
      const row = el("div", { class: "row" });
      const v = cur[sh.name] || sh.default || {};
      for (const f of sh.fields) {
        const cb = el("input", { type: "checkbox" });
        cb.checked = v[f] !== false;
        boxes[f] = cb;
        row.append(el("label", { class: "row" }, cb, f));
      }
      box.append(row);
      getters.push(() => {
        const o = {}; for (const f of sh.fields) o[f] = boxes[f].checked; return { [sh.name]: o };
      });
    } else if (sh.kind === "rgb_list") {
      const seed = cur[sh.name] || sh.default || [[255, 0, 0]];
      const pickers = [];
      const row = el("div", { class: "swatches" });
      for (let i = 0; i < (sh.max_colors || 12); i++) {
        const c = seed[i] || [0, 0, 0];
        const p = el("input", { type: "color", value: rgbToHex(c[0], c[1], c[2]) });
        pickers.push(p); row.append(p);
      }
      box.append(row, el("div", { class: "muted" }, `up to ${sh.max_colors} colours`));
      getters.push(() => ({ [sh.name]: pickers.map((p) => hexToRgb(p.value)) }));
    } else if (sh.kind === "cpu_temp") {
      const v = cur[sh.name] || sh.default;
      const cps = v.colors.map((c) => el("input", { type: "color", value: rgbToHex(c[0], c[1], c[2]) }));
      const ths = v.thresholds.map((t) => el("input", { type: "number", min: 0,
        max: (sh.max_threshold || 127), value: t }));
      const row = el("div", { class: "row" });
      for (let i = 0; i < cps.length; i++) {
        row.append(el("span", { class: "row" }, cps[i], ths[i], el("span", { class: "muted" }, "°C")));
      }
      box.append(row);
      getters.push(() => ({ [sh.name]: {
        colors: cps.map((p) => hexToRgb(p.value)), thresholds: ths.map((t) => +t.value) } }));
    }
    wrap.append(box);
  }
  return { node: wrap, get: () => Object.assign({}, ...getters.map((g) => g())) };
}

// ---- tabs ----
function deviceTypesInOrder() {
  const seen = [];
  for (const a of AREAS) if (!seen.includes(a.type)) seen.push(a.type);
  return seen;
}
function buildTabs() {
  const nav = $("#tabs");
  nav.replaceChildren();
  const tab = (id, label) => {
    const b = el("button", { type: "button",
      onclick: () => { activeTab = id; render(); } }, label);
    if (activeTab === id) b.classList.add("active");
    return b;
  };
  nav.append(tab("allsync", "All-Sync"));
  for (const t of deviceTypesInOrder()) nav.append(tab(t, DEVICE_LABEL[t] || t));
}

// ---- per-device panel ----
function devicePanel(type) {
  const areas = AREAS.filter((a) => a.type === type);
  const panel = el("div");

  const ALL = "__all__";
  const areaSel = el("select");
  areaSel.append(el("option", { value: ALL }, "Select all"));
  for (const a of areas) areaSel.append(el("option", { value: String(a.index) }, a.display_name));

  const controls = el("div");
  const renderControls = () => {
    controls.replaceChildren();
    const isAll = areaSel.value === ALL;
    const rep = isAll ? areas[0] : areas.find((a) => String(a.index) === areaSel.value);
    if (!rep) return;

    // mode
    const modeSel = el("select");
    for (const m of rep.supported_modes) modeSel.append(el("option", { value: m }, m));
    if (rep.mode_name) modeSel.value = rep.mode_name;

    // colour
    const cp = colorPicker(rep.color ? [rep.color.r, rep.color.g, rep.color.b] : [255, 0, 0]);

    // brightness / speed
    let bri = null, spd = null;
    const sliders = el("div");
    if (rep.max_bright > 0) {
      bri = el("input", { type: "range", min: 0, max: rep.max_bright,
        value: (rep.brightness != null ? rep.brightness : rep.max_bright) });
      const out = el("span", { class: "muted" }, String(bri.value));
      bri.addEventListener("input", () => { out.textContent = bri.value; });
      sliders.append(el("div", { class: "field" },
        el("label", {}, "Brightness"), el("div", { class: "row" }, bri, out)));
    }
    if (rep.max_speed > 0) {
      spd = el("input", { type: "range", min: 0, max: rep.max_speed,
        value: (rep.speed != null ? rep.speed : 0) });
      const out = el("span", { class: "muted" }, String(spd.value));
      spd.addEventListener("input", () => { out.textContent = spd.value; });
      sliders.append(el("div", { class: "field" },
        el("label", {}, "Speed"), el("div", { class: "row" }, spd, out)));
    }

    // sub-params only for a specific area (they are area-specific)
    let params = { node: el("span"), get: () => ({}) };
    const paramHost = el("div");
    const rebuildParams = () => {
      if (isAll) { paramHost.replaceChildren(); return; }
      params = paramControls(rep, modeSel.value);
      paramHost.replaceChildren(params.node);
    };
    modeSel.addEventListener("change", rebuildParams);
    rebuildParams();

    const applyBtn = el("button", { type: "button", class: "primary" }, "Apply");
    applyBtn.addEventListener("click", async () => {
      applyBtn.disabled = true; showError("");
      try {
        const [r, g, b] = cp.get();
        const base = { mode: modeSel.value, r, g, b };
        if (bri) base.brightness = +bri.value;
        if (spd) base.speed = +spd.value;
        let items;
        if (isAll) {
          items = areas.map((a) => Object.assign({ type: a.type, index: a.index }, base));
        } else {
          const p = params.get();
          const item = Object.assign({ type: rep.type, index: rep.index }, base);
          if (Object.keys(p).length) item.params = p;
          items = [item];
        }
        await api("POST", "/mystic-light/apply", { areas: items });
        await load();
      } catch (e) { showError(e.message); }
      finally { applyBtn.disabled = false; }
    });

    controls.append(
      el("div", { class: "field" }, el("label", {}, "LED Style"), modeSel),
      el("div", { class: "field" }, el("label", {}, "Color"), cp.node),
      sliders,
      el("div", { class: "field" }, paramHost),
      el("div", { class: "actions" }, applyBtn),
    );
  };
  areaSel.addEventListener("change", renderControls);
  renderControls();

  panel.append(el("div", { class: "field" }, el("label", {}, "LED"), areaSel), controls);
  return panel;
}

// ---- All-Sync panel ----
function allSyncPanel() {
  const panel = el("div");
  const types = deviceTypesInOrder();
  const synced = (ALLSYNC && ALLSYNC.devices) || [];
  const curMode = (ALLSYNC && ALLSYNC.mode) || "Steady";
  const curParams = (ALLSYNC && ALLSYNC.params) || {};

  // device checkboxes
  const checks = {};
  const devRow = el("div", { class: "row" });
  for (const t of types) {
    const cb = el("input", { type: "checkbox" });
    cb.checked = synced.includes(t);
    checks[t] = cb;
    devRow.append(el("label", { class: "row" }, cb, DEVICE_LABEL[t] || t));
  }

  // mode buttons
  const modeBox = el("div", { class: "modes" });
  let selMode = curMode;
  const paramHost = el("div", { class: "field" });
  let paramGet = () => ({});

  const renderParam = () => {
    paramHost.replaceChildren();
    paramGet = () => ({});
    const kind = ALLSYNC_PARAM[selMode];
    if (kind === "color") {
      const c = (curParams.color) || [255, 0, 255];
      const cp = colorPicker(c);
      paramHost.append(el("label", {}, "Color"), cp.node);
      paramGet = () => ({ color: cp.get() });
    } else if (kind === "cpu_temp") {
      const v = curParams.cpu_temp
        || { colors: [[0, 255, 0], [0, 0, 255], [255, 0, 0]], thresholds: [50, 70, 90] };
      const cps = v.colors.map((x) => el("input", { type: "color", value: rgbToHex(x[0], x[1], x[2]) }));
      const ths = v.thresholds.map((t) => el("input", { type: "number", min: 0, max: 127, value: t }));
      const row = el("div", { class: "row" });
      for (let i = 0; i < 3; i++) row.append(el("span", { class: "row" }, cps[i], ths[i], el("span", { class: "muted" }, "°C")));
      paramHost.append(el("label", {}, "CPU Temp bands"), row);
      paramGet = () => ({ cpu_temp: { colors: cps.map((p) => hexToRgb(p.value)), thresholds: ths.map((t) => +t.value) } });
    } else if (kind === "music") {
      const v = curParams.music
        || { rainbow: true, colors: [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]], toggles: [true, true, true, true] };
      const rainbow = el("input", { type: "checkbox" }); rainbow.checked = !!v.rainbow;
      const cps = v.colors.map((x) => el("input", { type: "color", value: rgbToHex(x[0], x[1], x[2]) }));
      const tgs = v.toggles.map((t) => { const cb = el("input", { type: "checkbox" }); cb.checked = !!t; return cb; });
      const row = el("div", { class: "row" });
      for (let i = 0; i < 4; i++) row.append(el("span", { class: "row" }, cps[i], tgs[i]));
      paramHost.append(el("label", { class: "row" }, rainbow, "Rainbow (else 4 colours)"), row);
      paramGet = () => ({ music: { rainbow: rainbow.checked, colors: cps.map((p) => hexToRgb(p.value)), toggles: tgs.map((c) => c.checked) } });
    }
  };

  for (const [label, mode] of ALLSYNC_MODES) {
    const b = el("button", { type: "button" }, label);
    if (mode === selMode) b.classList.add("active");
    b.addEventListener("click", () => {
      selMode = mode;
      modeBox.querySelectorAll("button").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      renderParam();
    });
    modeBox.append(b);
  }
  renderParam();

  const applyBtn = el("button", { type: "button", class: "primary" }, "Apply");
  applyBtn.addEventListener("click", async () => {
    applyBtn.disabled = true; showError("");
    try {
      const devices = types.filter((t) => checks[t].checked);
      if (!devices.length) throw new Error("select at least one device");
      await api("POST", "/mystic-light/allsync", { devices, mode: selMode, params: paramGet() });
      await load();
    } catch (e) { showError(e.message); }
    finally { applyBtn.disabled = false; }
  });
  const disableBtn = el("button", { type: "button" }, "Disable All-Sync");
  disableBtn.addEventListener("click", async () => {
    disableBtn.disabled = true; showError("");
    try { await api("DELETE", "/mystic-light/allsync"); await load(); }
    catch (e) { showError(e.message); }
    finally { disableBtn.disabled = false; }
  });

  const state = synced.length
    ? `synced: ${synced.map((t) => DEVICE_LABEL[t] || t).join(", ")} · ${ALLSYNC.mode || "?"}`
    : "nothing synced";
  panel.append(
    el("div", { class: "field" }, el("label", {}, "Devices to sync"), devRow),
    el("div", { class: "field" }, el("label", {}, "Mode"), modeBox),
    paramHost,
    el("div", { class: "muted" }, state),
    el("div", { class: "actions" }, applyBtn, disableBtn),
  );
  return panel;
}

// ---- render + load ----
function render() {
  buildTabs();
  const panel = $("#panel");
  if (activeTab === "allsync") panel.replaceChildren(allSyncPanel());
  else panel.replaceChildren(devicePanel(activeTab));
}

async function load() {
  try {
    const h = await api("GET", "/healthz");
    const ok = h.status === "ok";
    setStatus(ok ? `ok · ${h.areas} areas` : `degraded: ${h.error || "?"}`, ok);
    const dev = await api("GET", "/mystic-light/devices");
    AREAS = dev.areas || [];
    try { ALLSYNC = await api("GET", "/mystic-light/allsync"); } catch (_) { ALLSYNC = null; }
    if (activeTab !== "allsync" && !deviceTypesInOrder().includes(activeTab)) activeTab = "allsync";
    showError("");
    render();
  } catch (e) {
    setStatus("connection failed", false);
    showError(e.message);
  }
}

$("#refresh").addEventListener("click", load);
load();
