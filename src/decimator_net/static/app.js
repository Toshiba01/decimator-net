const HX_TABS = ["Status", "Control", "Scaling/TPG", "Aspect", "Audio", "Audio Meters", "Graticules", "Text Overlays", "Setup"];
const LX_TABS = ["Status", "Control", "Setup"];
const MV_TABS = ["Status", "Multiview", "Setup"];
const state = { snapshot: null, serial: null, tab: "Status", writing: false, aspectPreview: true, openSelectMenu: null };
const EDITABLE_SELECTOR = 'input, select, textarea, [contenteditable="true"]';
const STATUS_REFRESH_INTERVAL_MS = 250;
const profileDrafts = new Map();
const profileResults = new Map();
const byId = id => document.getElementById(id);

function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = sessionStorage.getItem("decimator-net-api-token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined && value !== null) node.textContent = String(value);
  return node;
}

function field(grid, label, value, select = false) {
  grid.append(element("div", "field-label", label));
  const text = value === null || value === undefined || value === "" ? "—" : value;
  grid.append(element("div", `control-value${select ? " select-like" : ""}${text === "—" ? " unknown" : ""}`, text));
}
function umdDiagnostics(configuration) {
  const registers = String(configuration.raw_registers_hex ?? "");
  if (registers.length < 0xd0 * 2 || !/^[0-9a-f]+$/i.test(registers)) return { bytes: "", text: "" };
  const bytes = registers.slice(0xc0 * 2, 0xd0 * 2).match(/.{2}/g)?.map(byte => Number.parseInt(byte, 16)) ?? [];
  if (bytes.length !== 16) return { bytes: "", text: "" };
  let length = bytes.length;
  while (length > 0 && bytes[length - 1] === 0x20) length -= 1;
  const text = bytes.slice(0, length).map(byte => {
    if (byte === 0x5c) return "\\\\";
    if (byte >= 0x20 && byte <= 0x7e) return String.fromCharCode(byte);
    return `\\x${byte.toString(16).padStart(2, "0").toUpperCase()}`;
  }).join("");
  return { bytes: bytes.map(byte => byte.toString(16).padStart(2, "0").toUpperCase()).join(" "), text };
}
const LX_MODES = ["Auto Select", "SDI to HDMI / HDMI to SDI", "SDI to HDMI and SDI", "HDMI to HDMI and SDI"];
const HX_SOURCES = ["sdi_input", "hdmi_input", "scaler"];
const HX_SOURCE_LABELS = ["SDI IN", "HDMI IN", "Scaler/TPG"];
const HX_HDMI_TYPE_CODES = ["DVI_RGB_444", "HDMI_RGB_444_2ch", "HDMI_YCbCr_444_2ch", "HDMI_YCbCr_422_2ch", "HDMI_RGB_444_8ch", "HDMI_YCbCr_444_8ch", "HDMI_YCbCr_422_8ch"];
const HX_HDMI_TYPE_LABELS = ["DVI RGB 4:4:4", "HDMI RGB 4:4:4, 2 channels", "HDMI YCbCr 4:4:4, 2 channels", "HDMI YCbCr 4:2:2, 2 channels", "HDMI RGB 4:4:4, 8 channels", "HDMI YCbCr 4:4:4, 8 channels", "HDMI YCbCr 4:2:2, 8 channels"];
const HX_SCALER_REFERENCES = ["source", "free_run", "sdi_input", "hdmi_input"];
const HX_SCALER_REFERENCE_LABELS = ["Source", "Free Run", "SDI IN", "HDMI IN"];
const HX_LCD_OFF_TIMES = ["5 seconds", "15 seconds", "30 seconds", "1 minute", "5 minutes", "10 minutes", "30 minutes", "NEVER"];
const HX_LCD_OFF_CODES = ["T_5s", "T_15s", "T_30s", "T_1m", "T_5m", "T_10m", "T_30m", "NEVER"];
const HX_OVERLAY_TARGETS = ["sdi_input", "hdmi_input", "scaler", "none"];
const HX_OVERLAY_TARGET_LABELS = ["SDI IN", "HDMI IN", "Scaler/TPG", "None"];
const LEGACY_BACKGROUND_CODES = [0, ...Array.from({length: 17}, (_, index) => index + 8)];
function backgroundMenuIndex(config, optionKey, rawKey) {
  const optionCode = config[optionKey];
  if (Number.isInteger(optionCode)) return optionCode;
  const rawCode = Number(config[rawKey]);
  if (rawCode === 0) return 0;
  return rawCode >= 8 && rawCode <= 31 ? rawCode - 7 : -1;
}
function selectField(grid, labelText, id, options, currentIndex, device, url, key, success, extraPayload = {}, valueCodes = null) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const select = element("select", "editable-select");
  select.id = id;
  for (const [index, option] of options.entries()) select.append(new Option(option, String(index)));
  if (currentIndex < 0) select.append(new Option("Unknown", "-1"));
  select.value = String(currentIndex);
  select.disabled = state.snapshot?.source === "fixture" || currentIndex < 0;
  select.onchange = async () => {
      const menuIndex = Number(select.value);
      const requested = valueCodes ? valueCodes[menuIndex] : menuIndex;
    state.writing = true;
    select.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, ...(url === "/api/hx/test-audio" ? {output: id.includes("sdi") ? "sdi" : "hdmi"} : {}), ...extraPayload, [key]: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      select.value = String(currentIndex);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; select.disabled = false; }
  };
  grid.append(select);
}
function numberField(grid, labelText, id, currentValue, minimum, maximum, device, url, key, success, step = 1) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const input = element("input", "editable-select");
  input.type = "number";
  input.id = id;
  input.min = String(minimum);
  input.max = String(maximum);
  input.step = String(step);
  input.value = String(currentValue);
  input.disabled = state.snapshot?.source === "fixture" || currentValue === null || currentValue === undefined;
  input.onchange = async () => {
    const requested = Number(input.value);
    const stepsFromMinimum = (requested - minimum) / step;
    if (!Number.isFinite(requested) || requested < minimum || requested > maximum
        || Math.abs(stepsFromMinimum - Math.round(stepsFromMinimum)) > 1e-8) {
      input.value = String(currentValue);
      return;
    }
    state.writing = true;
    input.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, [key]: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      input.value = String(currentValue);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; }
  };
  grid.append(input);
}
function actionButtonField(grid, labelText, id, device, url, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const button = element("button", "editable-select", "Apply preset");
  button.id = id;
  button.type = "button";
  button.disabled = state.snapshot?.source === "fixture" || state.writing;
  button.onclick = async () => {
    state.writing = true;
    button.disabled = true;
    byId("read-state").textContent = `Applying ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; button.disabled = false; }
  };
  grid.append(button);
}
function textInputField(grid, labelText, id, currentValue, device, url, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const controls = element("div", "text-input-row");
  const input = element("input", "editable-select");
  input.type = "text";
  input.id = id;
  input.maxLength = 16;
  input.minLength = 0;
  input.pattern = "[ -~]{0,16}";
  input.value = String(currentValue ?? "");
  input.disabled = state.snapshot?.source === "fixture" || state.writing;
  const button = element("button", "editable-select", "Save text");
  button.type = "button";
  button.disabled = input.disabled;
  button.onclick = async () => {
    const requested = input.value;
    if (requested.length > 16 || /[^ -~]/.test(requested)) {
      byId("read-state").textContent = "UMD text must be at most 16 printable ASCII characters";
      return;
    }
    state.writing = true;
    input.disabled = true;
    button.disabled = true;
    byId("read-state").textContent = "Writing HX UMD text…";
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, text: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; button.disabled = false; }
  };
  controls.append(input, button);
  grid.append(controls);
}
function audioMeterSelectField(grid, labelText, id, labels, values, currentValue, device, setting, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const select = element("select", "editable-select");
  select.id = id;
  for (const [index, option] of labels.entries()) select.append(new Option(option, String(index)));
  const currentIndex = values.findIndex(value => value === currentValue);
  if (currentIndex < 0) select.append(new Option("Unknown", "-1"));
  select.value = String(currentIndex);
  select.disabled = state.snapshot?.source === "fixture" || currentIndex < 0;
  select.onchange = async () => {
    const requestedIndex = Number(select.value);
    const requested = values[requestedIndex];
    if (requested === undefined) return;
    state.writing = true;
    select.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch("/api/hx/audio-meters", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, field: setting, value: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      select.value = String(currentIndex);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; select.disabled = false; }
  };
  grid.append(select);
}
function audioMeterNumberField(grid, labelText, id, currentValue, minimum, maximum, step, device, setting, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const input = element("input", "editable-select");
  input.type = "number";
  input.id = id;
  input.min = String(minimum);
  input.max = String(maximum);
  input.step = String(step);
  input.value = String(currentValue);
  input.disabled = state.snapshot?.source === "fixture" || currentValue === null || currentValue === undefined;
  input.onchange = async () => {
    const requested = Number(input.value);
    const stepPosition = (requested - minimum) / step;
    if (!Number.isFinite(requested) || requested < minimum || requested > maximum
        || Math.abs(stepPosition - Math.round(stepPosition)) > 1e-8) {
      input.value = String(currentValue);
      return;
    }
    state.writing = true;
    input.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch("/api/hx/audio-meters", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, field: setting, value: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      input.value = String(currentValue);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; }
  };
  grid.append(input);
}
function lxModeField(grid, device) {
  selectField(grid, "Output", "lx-output-mode", LX_MODES,
    LX_MODES.indexOf(device.configuration?.output_mode), device,
    "/api/lx/output-mode", "mode", "MD-LX output mode");
}

function heading(grid, name) { grid.append(element("h2", "section-heading", name)); }
function note(grid, text) { grid.append(element("p", "note", text)); }
function currentDevice() { return state.snapshot?.devices?.find(d => d.serial === state.serial) || null; }
function display(input) { return input?.display ?? "—"; }
function titleCase(value) { return value ? value.replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase()).replace(/\bHdmi\b/g, "HDMI").replace(/\bSdi\b/g, "SDI") : null; }
// Snapshots written before multiviewer support have no family key; those
// devices are converters. The model string is whatever the USB device
// reports, so multiviewers are recognised by family and never by model name.
function isMultiviewer(device) { return device?.family === "multiviewer"; }

function renderMultiviewerStatus(panel, device) {
  const grid = element("div", "form-grid");
  const config = device.configuration || {};
  field(grid, "Custom Name", device.custom_name || "");
  field(grid, "Model", device.model);
  field(grid, "Firmware Version", device.firmware);
  if (config.device_type !== null && config.device_type !== undefined) field(grid, "Device Type", config.device_type);
  if (config.max_windows !== null && config.max_windows !== undefined) field(grid, "Maximum Windows", config.max_windows);
  note(grid, "Input status is not mapped for multiviewers yet, so no SDI or HDMI input rows are shown.");
  panel.append(grid);
}

function mvCodeField(grid, labelText, id, code, maximum, device, url, success) {
  // The options are the raw register codes. Their meanings on the hardware
  // are not mapped, so no names are attached to them.
  if (Number.isInteger(maximum) && maximum >= 0 && Number.isInteger(code) && code >= 0 && code <= maximum) {
    selectField(grid, labelText, id, Array.from({length: maximum + 1}, (_, index) => String(index)),
      code, device, url, "code", success);
  } else field(grid, labelText, code);
}

// Fallback for snapshots that do not carry the layout names: the plain code
// selects, with no names attached to the numbers.
function renderMultiviewCodes(panel, device) {
  const grid = element("div", "form-grid");
  const config = device.configuration || {};
  heading(grid, "Multiview");
  if (config.max_windows !== null && config.max_windows !== undefined) field(grid, "Maximum Windows", config.max_windows);
  mvCodeField(grid, "Number of Windows Code", "mv-num-windows-code", config.num_windows_code,
    config.num_windows_code_max, device, "/api/mv/num-windows", "Multiviewer number-of-windows code");
  mvCodeField(grid, "Multiview Layout Code", "mv-layout-code", config.mv_layout_code,
    config.mv_layout_code_max, device, "/api/mv/layout", "Multiviewer layout code");
  note(grid, "These values are the device's stored codes. Their names are not mapped yet, so the raw numbers are shown and a code number should not be read as a window count or a layout name. Each write is verified by a fresh register read.");
  panel.append(grid);
}

// ---------------------------------------------------------------------------
// Multiview tab: layout picker, input stage and local layout designer.
//
// What is known comes from Decimator's public manuals and the open-source
// decimctl register layout; none of it has been checked on a unit. Window
// count, layout and input codes are taken to be the manual's menu number
// minus one. Custom layouts 9 to 30 live inside the unit and cannot be read,
// and there is no known command for sending window coordinates, so the
// designer only saves designs in this browser.
// ---------------------------------------------------------------------------
const MV_DESIGN_FORMAT = "decimator-net-mv-design";
const MV_DESIGN_COLLECTION_FORMAT = "decimator-net-mv-designs";
const MV_DESIGN_VERSION = 1;
const MV_DESIGN_STORAGE_KEY = "decimator-net-mv-designs";
const MV_MODES = {"1920x1080": [1920, 1080], "1280x720": [1280, 720], "720x480": [720, 480], "720x576": [720, 576]};
const MV_MODE_NAMES = Object.keys(MV_MODES);
const MV_MAX_WINDOWS = 16;
const MV_MIN_SIZE = 16;
const MV_FINE_SNAP = 2;
const MV_COARSE_SNAP = 20;
const MV_FIRST_CUSTOM_SLOT = 9;
const MV_LAST_CUSTOM_SLOT = 30;
const MV_NAME_MAX = 40;
const MV_NOTICE_MS = 10000;
const MV_HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
// Per-device page state. It lives here, not in the DOM, because the panel is
// rebuilt on every status poll.
const mvUi = new Map();
// Pointers (and a held Space key) that went down inside the Multiview page.
// While any is active render() is deferred, so a poll can neither interrupt a
// drag nor replace a button between press and release.
const mvPointer = {ids: new Set(), keyHeld: false, renderPending: false, lastEvent: 0};
let mvSwap = null;
let mvSuppressClick = false;
let mvDesignCache = null;
// The control that had keyboard focus when a re-render could not give it
// back (it was disabled during a write); retried on the following renders.
let mvLostFocus = null;

function mvUiFor(serial) {
  if (!mvUi.has(serial)) mvUi.set(serial, {selectedWindow: 1, notice: null, design: null, drag: null, confirmDelete: null});
  return mvUi.get(serial);
}
function mvClamp(value, minimum, maximum) { return Math.max(minimum, Math.min(maximum, value)); }
function mvEven(value) { return Math.round(value / 2) * 2; }
function mvMaxWindows(config) {
  return Number.isInteger(config?.max_windows) && config.max_windows >= 1 && config.max_windows <= MV_MAX_WINDOWS
    ? config.max_windows : MV_MAX_WINDOWS;
}
function mvWindowCount(config) {
  const code = config?.num_windows_code;
  return Number.isInteger(code) && code >= 0 && code < MV_MAX_WINDOWS ? code + 1 : null;
}
function mvWindowsLabel(count) { return count === 1 ? "1 window" : `${count} windows`; }

// --- Arrangements, as [x, y, width, height] fractions of the frame ---------
function mvGridRects(columns, rows, x0 = 0, y0 = 0, width = 1, height = 1) {
  const rects = [];
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      rects.push([x0 + column * width / columns, y0 + row * height / rows, width / columns, height / rows]);
    }
  }
  return rects;
}
// Layout 1 for each window count, transcribed from the diagram in the public
// DMON-16S control panel manual. Schematic, window 1 first.
function mvDefaultRects(count) {
  const grid = mvGridRects;
  switch (count) {
    case 1: return [[0, 0, 1, 1]];
    case 2: return grid(2, 1);
    case 3: return [[0, 0, 2 / 3, 1], [2 / 3, 0, 1 / 3, 1 / 2], [2 / 3, 1 / 2, 1 / 3, 1 / 2]];
    case 4: return grid(2, 2);
    case 5: return [[1 / 4, 0, 1 / 2, 1], [0, 0, 1 / 4, 1 / 2], [3 / 4, 0, 1 / 4, 1 / 2], [0, 1 / 2, 1 / 4, 1 / 2], [3 / 4, 1 / 2, 1 / 4, 1 / 2]];
    case 6: return [...grid(2, 1, 0, 0, 1, 2 / 3), ...grid(4, 1, 0, 2 / 3, 1, 1 / 3)];
    case 7: return [...grid(3, 1, 0, 0, 1, 1 / 2), ...grid(4, 1, 0, 1 / 2, 1, 1 / 2)];
    case 8: return grid(4, 2);
    case 9: return grid(3, 3);
    case 10: return [...grid(2, 1, 0, 0, 1, 1 / 2), ...grid(4, 2, 0, 1 / 2, 1, 1 / 2)];
    case 11: return [...grid(3, 1, 0, 0, 1, 1 / 3), ...grid(4, 2, 0, 1 / 3, 1, 2 / 3)];
    case 12: return grid(4, 3);
    case 13: return [[1 / 4, 0, 1 / 2, 1 / 2], [0, 0, 1 / 4, 1 / 4], [3 / 4, 0, 1 / 4, 1 / 4], [0, 1 / 4, 1 / 4, 1 / 4], [3 / 4, 1 / 4, 1 / 4, 1 / 4],
      ...grid(4, 2, 0, 1 / 2, 1, 1 / 2)];
    case 14: return [[0, 0, 1 / 2, 1 / 2], [1 / 2, 0, 1 / 2, 1 / 2], [0, 1 / 2, 1 / 3, 1 / 3], [2 / 3, 1 / 2, 1 / 3, 1 / 3],
      ...grid(2, 2, 1 / 3, 1 / 2, 1 / 3, 1 / 3), ...grid(6, 1, 0, 5 / 6, 1, 1 / 6)];
    case 15: return [...grid(3, 2, 0, 0, 1, 2 / 3), [1 / 3, 2 / 3, 1 / 3, 1 / 3],
      [0, 2 / 3, 1 / 6, 1 / 6], [1 / 6, 2 / 3, 1 / 6, 1 / 6], [2 / 3, 2 / 3, 1 / 6, 1 / 6], [5 / 6, 2 / 3, 1 / 6, 1 / 6],
      [0, 5 / 6, 1 / 6, 1 / 6], [1 / 6, 5 / 6, 1 / 6, 1 / 6], [2 / 3, 5 / 6, 1 / 6, 1 / 6], [5 / 6, 5 / 6, 1 / 6, 1 / 6]];
    case 16: return grid(4, 4);
    default: return null;
  }
}
// What can be drawn for a layout name and window count. The name decides the
// drawing, so an unexpected name is drawn as unknown instead of guessed.
function mvLayoutModel(name, count) {
  const text = String(name ?? "");
  if (/^Custom\b/.test(text)) return {kind: "custom"};
  if (!Number.isInteger(count) || count < 1 || count > MV_MAX_WINDOWS) return {kind: "unknown"};
  if (text === "Top to Bottom") return {kind: "preset", rects: mvGridRects(1, count), border: false, gap: false};
  if (text === "Left to Right") return {kind: "preset", rects: mvGridRects(count, 1), border: false, gap: false};
  const match = /^(100|90)%(?: with (Border|Gap|Border \+ Gap))?$/.exec(text);
  if (!match) return {kind: "unknown"};
  const scale = match[1] === "90" ? 0.9 : 1;
  const inset = (1 - scale) / 2;
  return {
    kind: "preset",
    rects: mvDefaultRects(count).map(([x, y, w, h]) => [inset + x * scale, inset + y * scale, w * scale, h * scale]),
    border: /Border/.test(match[2] || ""),
    gap: /Gap/.test(match[2] || ""),
  };
}
function mvDesignModel(design) {
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  return {
    kind: "local", border: false, gap: false,
    rects: design.windows.map(win => [win.x / frameWidth, win.y / frameHeight, win.width / frameWidth, win.height / frameHeight]),
  };
}
function mvRectsToWindows(rects, mode) {
  const [frameWidth, frameHeight] = MV_MODES[mode];
  // Round the edges, not the sizes, so windows that share an edge keep sharing it.
  return rects.map(([x, y, w, h]) => {
    const left = mvEven(x * frameWidth), top = mvEven(y * frameHeight);
    const right = mvEven((x + w) * frameWidth), bottom = mvEven((y + h) * frameHeight);
    return {x: left, y: top, width: right - left, height: bottom - top, borderX: 0, borderY: 0};
  });
}

function mvSvg(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
  if (text !== undefined) node.textContent = String(text);
  return node;
}
// Decorative drawing; the button or group around it carries the text alternative.
function mvThumbnail(model, slotNumber) {
  const svg = mvSvg("svg", {viewBox: "0 0 160 90", class: "mv-thumb-svg", "aria-hidden": "true", focusable: "false"});
  svg.append(mvSvg("rect", {x: 0, y: 0, width: 160, height: 90, fill: "#1f1f1f"}));
  if (model.kind !== "preset" && model.kind !== "local") {
    svg.append(mvSvg("rect", {x: 5, y: 5, width: 150, height: 80, fill: "none", stroke: "#8f8f8f", "stroke-width": 1.5, "stroke-dasharray": "6 5"}));
    svg.append(mvSvg("text", {x: 80, y: 47, "text-anchor": "middle", "font-size": 30, fill: "#d4d4d4"}, model.kind === "custom" ? slotNumber : "?"));
    svg.append(mvSvg("text", {x: 80, y: 68, "text-anchor": "middle", "font-size": 14, fill: "#ababab"}, model.kind === "custom" ? "Custom" : "Unknown"));
    return svg;
  }
  const inset = model.gap ? 2 : 0;
  const stroke = model.border ? 1.8 : 0.8;
  model.rects.forEach(([x, y, w, h], index) => {
    const width = Math.max(1, w * 160 - 2 * inset - stroke);
    const height = Math.max(1, h * 90 - 2 * inset - stroke);
    const left = x * 160 + inset + stroke / 2;
    const top = y * 90 + inset + stroke / 2;
    svg.append(mvSvg("rect", {x: left, y: top, width, height, fill: "#5e5e5e",
      stroke: model.border ? "#f2f2f2" : "#262626", "stroke-width": stroke}));
    const size = Math.min(height * 0.6, width * 0.55, 15);
    if (size >= 5) {
      svg.append(mvSvg("text", {x: left + width / 2, y: top + height / 2 + size * 0.35, "text-anchor": "middle",
        "font-size": size.toFixed(1), fill: "#f0f0f0"}, index + 1));
    }
  });
  return svg;
}

// --- Device writes -----------------------------------------------------------
function mvNotify(serial, text, kind) {
  mvUiFor(serial).notice = {text, kind, at: Date.now()};
  byId("read-state").textContent = text;
}
// Same exchange as selectField: POST, take the returned device as the fresh
// state, hold state.writing for the duration. The result is kept as a notice
// because the next poll would otherwise overwrite the status bar text.
async function mvRunWrites(device, steps, label, success, partialFailure = null) {
  if (state.writing || state.snapshot?.source === "fixture") return false;
  state.writing = true;
  mvNotify(device.serial, `Writing ${label}…`, "busy");
  render();
  let completed = 0;
  try {
    for (const step of steps) {
      const response = await apiFetch(step.url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, ...step.payload}),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      if (position >= 0) state.snapshot.devices[position] = result;
      completed += 1;
    }
    state.writing = false;
    mvNotify(device.serial, `${success} verified`, "ok");
    render();
    return true;
  } catch (error) {
    state.writing = false;
    mvNotify(device.serial, completed && partialFailure ? partialFailure(error.message) : `Write failed: ${error.message}`, "error");
    render();
    // Show what the unit holds now rather than what was asked for.
    await refresh();
    return false;
  } finally { state.writing = false; }
}
function mvWriteSelect(container, labelText, id, options, currentIndex, onPick) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  const select = element("select", "editable-select");
  select.id = id;
  for (const [index, option] of options.entries()) select.append(new Option(option, String(index)));
  if (currentIndex < 0 || currentIndex >= options.length) { select.append(new Option("Unknown", "-1")); select.value = "-1"; }
  else select.value = String(currentIndex);
  select.disabled = state.snapshot?.source === "fixture" || state.writing || select.value === "-1";
  select.onchange = () => {
    const picked = Number(select.value);
    if (picked >= 0 && picked !== currentIndex) onPick(picked);
  };
  container.append(label, select);
  return select;
}
function mvSwapInputs(device, first, second) {
  const sources = device.configuration?.window_sources;
  const firstCode = sources?.[first - 1], secondCode = sources?.[second - 1];
  if (!Number.isInteger(firstCode) || !Number.isInteger(secondCode)) return;
  if (firstCode === secondCode) {
    mvNotify(device.serial, `Windows ${first} and ${second} already show Input ${firstCode + 1}; nothing was written.`, "ok");
    render();
    return;
  }
  mvRunWrites(device, [
    {url: "/api/mv/window-source", payload: {window: first, code: secondCode}},
    {url: "/api/mv/window-source", payload: {window: second, code: firstCode}},
  ], `swap of windows ${first} and ${second}`,
  `Swap: window ${first} now Input ${secondCode + 1}, window ${second} now Input ${firstCode + 1},`,
  message => `Swap incomplete: window ${first} was set to Input ${secondCode + 1} and verified, but setting window ${second} to Input ${firstCode + 1} failed: ${message}. Both windows may now show the same input; the picture shows the latest state read from the unit.`);
}

// --- Locally saved designs -----------------------------------------------------
function mvOverlaps(windows) {
  // Window 1 may sit behind the others, so only windows 2 and above are compared.
  const overlaps = new Map();
  for (let first = 1; first < windows.length; first += 1) {
    for (let second = first + 1; second < windows.length; second += 1) {
      const a = windows[first], b = windows[second];
      if (a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height) {
        if (!overlaps.has(first)) overlaps.set(first, []);
        if (!overlaps.has(second)) overlaps.set(second, []);
        overlaps.get(first).push(second);
        overlaps.get(second).push(first);
      }
    }
  }
  return overlaps;
}
function mvOverlapPairs(overlaps) {
  const pairs = [];
  for (const [index, others] of overlaps) for (const other of others) if (other > index) pairs.push(`${index + 1} and ${other + 1}`);
  return pairs;
}
// Returns a normalised copy of a design, or throws an Error that says what is wrong.
function mvValidateDesign(value, where = "The design") {
  const fail = message => { throw new Error(`${where} ${message}`); };
  if (!value || typeof value !== "object" || Array.isArray(value)) fail("is not a JSON object.");
  if (value.format !== MV_DESIGN_FORMAT) fail(`does not have "format": "${MV_DESIGN_FORMAT}".`);
  if (value.version !== MV_DESIGN_VERSION) fail(`has an unsupported version; this page reads version ${MV_DESIGN_VERSION} only.`);
  if (typeof value.name !== "string" || !value.name.trim()) fail("has no name.");
  const name = value.name.trim();
  if (name.length > MV_NAME_MAX) fail(`has a name longer than ${MV_NAME_MAX} characters.`);
  if (typeof value.mode !== "string" || !Object.hasOwn(MV_MODES, value.mode)) fail(`has an unknown mode; expected one of ${MV_MODE_NAMES.join(", ")}.`);
  const [frameWidth, frameHeight] = MV_MODES[value.mode];
  if (!Array.isArray(value.windows) || value.windows.length < 1 || value.windows.length > MV_MAX_WINDOWS) fail(`must have a "windows" list of 1 to ${MV_MAX_WINDOWS} entries.`);
  const windows = value.windows.map((entry, index) => {
    const label = `window ${index + 1}`;
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) fail(`has a ${label} that is not an object.`);
    for (const key of ["x", "y", "width", "height"]) {
      if (!Number.isInteger(entry[key]) || entry[key] < 0) fail(`has a ${label} whose ${key} is not a whole number of pixels, 0 or more.`);
    }
    if (entry.width < MV_MIN_SIZE || entry.height < MV_MIN_SIZE) fail(`has a ${label} smaller than ${MV_MIN_SIZE} pixels.`);
    if (entry.x + entry.width > frameWidth || entry.y + entry.height > frameHeight) fail(`has a ${label} that extends outside the ${value.mode} frame.`);
    const border = {};
    for (const key of ["borderX", "borderY"]) {
      const amount = entry[key] ?? 0;
      if (!Number.isInteger(amount) || amount < 0 || amount > 255) fail(`has a ${label} whose ${key} is not a whole number from 0 to 255.`);
      border[key] = amount;
    }
    return {x: entry.x, y: entry.y, width: entry.width, height: entry.height, ...border};
  });
  const slot = value.slot ?? null;
  if (slot !== null && (!Number.isInteger(slot) || slot < MV_FIRST_CUSTOM_SLOT || slot > MV_LAST_CUSTOM_SLOT)) {
    fail(`has a slot that is not a whole number from ${MV_FIRST_CUSTOM_SLOT} to ${MV_LAST_CUSTOM_SLOT}.`);
  }
  const pairs = mvOverlapPairs(mvOverlaps(windows));
  if (pairs.length) fail(`has overlapping windows (${pairs.join("; ")}). Only window 1 may overlap other windows.`);
  return {format: MV_DESIGN_FORMAT, version: MV_DESIGN_VERSION, name, mode: value.mode, windows, slot};
}
// Reads the saved designs once and caches them. Missing, corrupt or
// unavailable storage gives an empty list and a message, never an exception.
function mvStore() {
  if (mvDesignCache) return mvDesignCache;
  const store = {designs: [], problem: null};
  let text = null;
  try { text = window.localStorage.getItem(MV_DESIGN_STORAGE_KEY); }
  catch { store.problem = "Browser storage is not available here, so designs cannot be saved in this browser. Export JSON still works."; }
  if (text) {
    try {
      const parsed = JSON.parse(text);
      if (!parsed || parsed.format !== MV_DESIGN_COLLECTION_FORMAT || parsed.version !== MV_DESIGN_VERSION || !Array.isArray(parsed.designs)) {
        throw new Error("unexpected structure");
      }
      let unreadable = 0;
      for (const entry of parsed.designs) {
        try { store.designs.push(mvValidateDesign(entry)); } catch { unreadable += 1; }
      }
      if (unreadable) store.problem = `${unreadable} saved ${unreadable === 1 ? "design" : "designs"} could not be read and ${unreadable === 1 ? "is" : "are"} not listed. Saving or deleting a design will remove ${unreadable === 1 ? "it" : "them"} from this browser.`;
    } catch (error) {
      store.designs = [];
      store.problem = `The designs saved in this browser could not be read (${error.message}). The stored data is left untouched until you save a design, which replaces it.`;
    }
  }
  mvDesignCache = store;
  return store;
}
// Returns null on success, or the reason the designs could not be stored.
function mvPersistDesigns(designs) {
  try {
    window.localStorage.setItem(MV_DESIGN_STORAGE_KEY, JSON.stringify({
      format: MV_DESIGN_COLLECTION_FORMAT, version: MV_DESIGN_VERSION, designs}));
  } catch (error) { return error?.message || "browser storage is not available"; }
  mvDesignCache = {designs, problem: null};
  return null;
}
function mvLocalDesignFor(slot, count) {
  const matches = mvStore().designs.filter(design => design.slot === slot && design.windows.length === count);
  return matches.length ? {design: matches[matches.length - 1], others: matches.length - 1} : null;
}
function mvDownloadJson(filename, value) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type: "application/json"}));
  const link = element("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function mvUniqueName(name, taken) {
  if (!taken.has(name)) return name;
  for (let copy = 2; ; copy += 1) {
    const suffix = ` (${copy})`;
    const candidate = name.slice(0, MV_NAME_MAX - suffix.length) + suffix;
    if (!taken.has(candidate)) return candidate;
  }
}
// Validates the whole file before storing anything. Returns a message for the
// user; throws an Error with the reason when the file is rejected.
function mvImportDesigns(text) {
  let parsed;
  try { parsed = JSON.parse(text); } catch { throw new Error("The file is not valid JSON."); }
  let incoming;
  if (parsed && typeof parsed === "object" && parsed.format === MV_DESIGN_COLLECTION_FORMAT) {
    if (parsed.version !== MV_DESIGN_VERSION) throw new Error(`The file has an unsupported version; this page reads version ${MV_DESIGN_VERSION} only.`);
    if (!Array.isArray(parsed.designs) || !parsed.designs.length) throw new Error('The file has no "designs" list, or the list is empty.');
    incoming = parsed.designs.map((entry, index) => mvValidateDesign(entry, `Design ${index + 1} in the file`));
  } else incoming = [mvValidateDesign(parsed)];
  const designs = [...mvStore().designs];
  const taken = new Set(designs.map(design => design.name));
  const renamed = [];
  for (const design of incoming) {
    const name = mvUniqueName(design.name, taken);
    if (name !== design.name) renamed.push(`“${design.name}” as “${name}”`);
    taken.add(name);
    designs.push({...design, name});
  }
  const failure = mvPersistDesigns(designs);
  if (failure) throw new Error(`The file is valid, but the designs could not be stored in this browser: ${failure}.`);
  return `Imported ${incoming.length} ${incoming.length === 1 ? "design" : "designs"} into this browser${renamed.length ? `; a saved design already had the name, so imported ${renamed.join(", ")}` : ""}. Nothing was sent to the unit.`;
}

// --- Designer state ------------------------------------------------------------
function mvNewDesign(mode, count) {
  // template names the untouched starting arrangement, or is null once edited.
  return {mode, name: "", slot: null, coarse: false, selected: 0, message: "", template: "default",
    windows: mvRectsToWindows(mvDefaultRects(count), mode)};
}
function mvDesignFor(device) {
  const ui = mvUiFor(device.serial);
  if (!ui.design) {
    const config = device.configuration || {};
    ui.design = mvNewDesign("1920x1080", mvClamp(mvWindowCount(config) ?? 4, 1, mvMaxWindows(config)));
  }
  return ui.design;
}
function mvDesignRecord(design) {
  return {
    format: MV_DESIGN_FORMAT, version: MV_DESIGN_VERSION, name: design.name.trim(), mode: design.mode,
    windows: design.windows.map(win => ({x: win.x, y: win.y, width: win.width, height: win.height,
      borderX: win.borderX ?? 0, borderY: win.borderY ?? 0})),
    slot: design.slot,
  };
}
const MV_TEMPLATES = {
  default: mvDefaultRects,
  rows: count => mvGridRects(1, count),
  columns: count => mvGridRects(count, 1),
};
function mvSetDesignCount(design, count) {
  const previous = design.windows.length;
  design.message = "";
  if (design.template) {
    // Still an untouched starting arrangement: redraw it for the new count.
    design.windows = mvRectsToWindows(MV_TEMPLATES[design.template](count), design.mode);
  } else if (count < previous) design.windows.length = count;
  else if (count > previous) {
    // An edited design keeps its windows. The added ones are placed as in the
    // default arrangement for the new count; any overlap is flagged.
    const defaults = mvRectsToWindows(mvDefaultRects(count), design.mode);
    for (let index = previous; index < count; index += 1) design.windows.push(defaults[index]);
    design.message = `Added ${count - previous === 1 ? `window ${count}` : `windows ${previous + 1} to ${count}`} where the default arrangement puts ${count - previous === 1 ? "it" : "them"}; your existing windows were kept. Move any that overlap.`;
  }
  design.selected = mvClamp(design.selected, 0, count - 1);
}
function mvSetDesignMode(design, mode) {
  const [oldWidth, oldHeight] = MV_MODES[design.mode];
  const [newWidth, newHeight] = MV_MODES[mode];
  for (const win of design.windows) {
    const left = mvClamp(mvEven(win.x * newWidth / oldWidth), 0, newWidth - MV_MIN_SIZE);
    const top = mvClamp(mvEven(win.y * newHeight / oldHeight), 0, newHeight - MV_MIN_SIZE);
    const right = mvClamp(mvEven((win.x + win.width) * newWidth / oldWidth), left + MV_MIN_SIZE, newWidth);
    const bottom = mvClamp(mvEven((win.y + win.height) * newHeight / oldHeight), top + MV_MIN_SIZE, newHeight);
    Object.assign(win, {x: left, y: top, width: right - left, height: bottom - top});
  }
  design.mode = mode;
}
function mvSetDesignField(design, index, key, value) {
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const win = design.windows[index];
  if (!win || !Number.isFinite(value)) return;
  if (key === "x") win.x = mvClamp(mvEven(value), 0, frameWidth - win.width);
  else if (key === "y") win.y = mvClamp(mvEven(value), 0, frameHeight - win.height);
  else if (key === "width") win.width = mvClamp(mvEven(value), MV_MIN_SIZE, frameWidth - win.x);
  else if (key === "height") win.height = mvClamp(mvEven(value), MV_MIN_SIZE, frameHeight - win.y);
}
// Moves or resizes the dragged window from its position at pointer-down by a
// distance in frame pixels: snapped, then kept inside the frame.
function mvApplyDrag(design, drag, dx, dy) {
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const step = design.coarse ? MV_COARSE_SNAP : MV_FINE_SNAP;
  const snap = value => Math.round(value / step) * step;
  const start = drag.start;
  const win = design.windows[drag.index];
  if (!win) return;
  if (drag.handle === "move") {
    win.x = mvClamp(snap(start.x + dx), 0, frameWidth - start.width);
    win.y = mvClamp(snap(start.y + dy), 0, frameHeight - start.height);
    return;
  }
  let left = start.x, top = start.y, right = start.x + start.width, bottom = start.y + start.height;
  if (drag.handle.includes("w")) left = mvClamp(snap(left + dx), 0, right - MV_MIN_SIZE);
  if (drag.handle.includes("e")) right = mvClamp(snap(right + dx), left + MV_MIN_SIZE, frameWidth);
  if (drag.handle.includes("n")) top = mvClamp(snap(top + dy), 0, bottom - MV_MIN_SIZE);
  if (drag.handle.includes("s")) bottom = mvClamp(snap(bottom + dy), top + MV_MIN_SIZE, frameHeight);
  Object.assign(win, {x: left, y: top, width: right - left, height: bottom - top});
}
function mvDesignKey(design, event) {
  const directions = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
  const direction = directions[event.key];
  const win = design.windows[design.selected];
  if (!direction || !win || event.altKey || event.ctrlKey || event.metaKey) return false;
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const step = design.coarse ? MV_COARSE_SNAP : MV_FINE_SNAP;
  if (event.shiftKey) {
    win.width = mvClamp(win.width + direction[0] * step, MV_MIN_SIZE, frameWidth - win.x);
    win.height = mvClamp(win.height + direction[1] * step, MV_MIN_SIZE, frameHeight - win.y);
  } else {
    win.x = mvClamp(win.x + direction[0] * step, 0, frameWidth - win.width);
    win.y = mvClamp(win.y + direction[1] * step, 0, frameHeight - win.height);
  }
  return true;
}

// Window 1 may be partly hidden behind the others. Returns where its number
// should sit so that it shows: the centre if that is free, otherwise a corner.
function mvLabelSpot(design) {
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const win = design.windows[0];
  // Roughly the room the number needs, in frame pixels.
  const halfWidth = frameWidth * 0.04, halfHeight = frameHeight * 0.07;
  const left = win.x + halfWidth * 1.3, right = win.x + win.width - halfWidth * 1.3;
  const top = win.y + halfHeight * 1.3, bottom = win.y + win.height - halfHeight * 1.3;
  const spots = [["", win.x + win.width / 2, win.y + win.height / 2],
    ["at-nw", left, top], ["at-ne", right, top], ["at-sw", left, bottom], ["at-se", right, bottom]];
  for (const [spot, x, y] of spots) {
    if (!design.windows.slice(1).some(other => x + halfWidth > other.x && x - halfWidth < other.x + other.width
        && y + halfHeight > other.y && y - halfHeight < other.y + other.height)) return spot;
  }
  return "";
}
// Brings the designer's existing DOM in line with its state without
// rebuilding it, so focus, pointer capture and the caret are kept.
// The section is passed while it is being built, before it is in the page.
function mvSyncDesigner(design, section = byId("mv-designer")) {
  if (!section) return;
  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const overlaps = mvOverlaps(design.windows);
  for (const node of section.querySelectorAll(".mv-dwin")) {
    const index = Number(node.dataset.index);
    const win = design.windows[index];
    if (!win) continue;
    node.style.left = `${win.x / frameWidth * 100}%`;
    node.style.top = `${win.y / frameHeight * 100}%`;
    node.style.width = `${win.width / frameWidth * 100}%`;
    node.style.height = `${win.height / frameHeight * 100}%`;
    const others = overlaps.get(index);
    node.classList.toggle("selected", index === design.selected);
    node.classList.toggle("overlap", Boolean(others));
    if (index === 0) {
      const spot = mvLabelSpot(design);
      for (const name of ["at-nw", "at-ne", "at-sw", "at-se"]) node.classList.toggle(name, name === spot);
    }
    node.setAttribute("aria-pressed", String(index === design.selected));
    node.setAttribute("aria-label", `Window ${index + 1}: X ${win.x}, Y ${win.y}, width ${win.width}, height ${win.height}${others ? `, overlaps window ${others.map(other => other + 1).join(" and ")}` : ""}`);
    node.querySelector(".mv-dwin-flag").textContent = others ? "overlap" : "";
  }
  for (const row of section.querySelectorAll("tr[data-index]")) {
    const index = Number(row.dataset.index);
    const win = design.windows[index];
    if (!win) continue;
    const others = overlaps.get(index);
    row.classList.toggle("selected", index === design.selected);
    row.classList.toggle("overlap", Boolean(others));
    row.querySelector(".mv-overlap-cell").textContent = others ? `Overlaps ${others.map(other => other + 1).join(", ")}` : "—";
    for (const input of row.querySelectorAll("input")) {
      if (input !== document.activeElement) input.value = String(win[input.dataset.field]);
    }
  }
  const pairs = mvOverlapPairs(overlaps);
  const named = Boolean(design.name.trim());
  const problem = section.querySelector("#mv-design-problem");
  if (problem) {
    problem.classList.toggle("mv-problem", pairs.length > 0);
    problem.textContent = pairs.length
      ? `Overlap: windows ${pairs.join("; ")} overlap. Windows 2 and above must not overlap each other; only window 1 may sit behind the others. Save and Export are blocked until this is fixed.`
      : named ? "No overlaps between windows 2 and above."
        : "No overlaps between windows 2 and above. Enter a name to save or export this design.";
  }
  const blocked = pairs.length > 0 || !named;
  for (const key of ["design-save", "design-export"]) {
    const button = section.querySelector(`[data-mv-key="${key}"]`);
    if (button) button.disabled = blocked;
  }
  const remove = section.querySelector('[data-mv-key="design-delete"]');
  if (remove) remove.disabled = !mvStore().designs.some(saved => saved.name === design.name.trim());
}

function mvButton(label, key, onClick, disabled = false) {
  const button = element("button", "editable-select mv-button", label);
  button.type = "button";
  button.dataset.mvKey = key;
  button.disabled = disabled;
  button.onclick = onClick;
  return button;
}
function mvControl(container, labelText, control, id) {
  const wrap = element("div", "mv-control");
  const label = element("label", "mv-control-label", labelText);
  label.htmlFor = id;
  control.id = id;
  control.dataset.mvKey = id;
  wrap.append(label, control);
  container.append(wrap);
  return control;
}

function mvRenderDesigner(root, device) {
  const ui = mvUiFor(device.serial);
  const config = device.configuration || {};
  const design = mvDesignFor(device);
  const store = mvStore();
  const layoutNames = Array.isArray(config.mv_layout_options) ? config.mv_layout_options : [];
  const slotName = slot => typeof layoutNames[slot - 1] === "string" ? `${slot}: ${layoutNames[slot - 1]}` : `${slot}: Custom ${slot}`;
  // Every designer action goes through here: it cancels a pending delete
  // confirmation, runs, then rebuilds the page from the new state.
  const act = (change, keepConfirm = false) => () => {
    if (!keepConfirm) ui.confirmDelete = null;
    change();
    render();
  };
  const section = element("section", "mv-section mv-designer");
  section.id = "mv-designer";
  heading(section, "Layout designer");
  section.append(element("p", "mv-text", "Draw a custom arrangement and keep it in this browser. Nothing in this section writes to the unit."));

  const controls = element("div", "mv-design-controls");
  const modeSelect = element("select", "editable-select");
  for (const mode of MV_MODE_NAMES) modeSelect.append(new Option(mode, mode));
  modeSelect.value = design.mode;
  modeSelect.onchange = act(() => mvSetDesignMode(design, modeSelect.value));
  mvControl(controls, "Mode", modeSelect, "mv-design-mode");
  const countSelect = element("select", "editable-select");
  const countLimit = Math.max(mvMaxWindows(config), design.windows.length);
  for (let count = 1; count <= countLimit; count += 1) countSelect.append(new Option(mvWindowsLabel(count), String(count)));
  countSelect.value = String(design.windows.length);
  countSelect.onchange = act(() => mvSetDesignCount(design, Number(countSelect.value)));
  mvControl(controls, "Windows", countSelect, "mv-design-count");
  const slotSelect = element("select", "editable-select");
  slotSelect.append(new Option("None", ""));
  for (let slot = MV_FIRST_CUSTOM_SLOT; slot <= MV_LAST_CUSTOM_SLOT; slot += 1) slotSelect.append(new Option(slotName(slot), String(slot)));
  slotSelect.value = design.slot === null ? "" : String(design.slot);
  slotSelect.onchange = act(() => { design.slot = slotSelect.value === "" ? null : Number(slotSelect.value); });
  mvControl(controls, "Intended custom slot (optional)", slotSelect, "mv-design-slot");
  const nameInput = element("input", "editable-select");
  nameInput.type = "text";
  nameInput.maxLength = MV_NAME_MAX;
  nameInput.autocomplete = "off";
  nameInput.spellcheck = false;
  nameInput.value = design.name;
  nameInput.oninput = () => { design.name = nameInput.value; ui.confirmDelete = null; mvSyncDesigner(design); };
  mvControl(controls, "Design name", nameInput, "mv-design-name");
  section.append(controls);

  const starts = element("div", "mv-button-row");
  starts.append(element("span", "mv-row-label", "Start from"));
  const startFrom = template => act(() => {
    design.windows = mvRectsToWindows(MV_TEMPLATES[template](design.windows.length), design.mode);
    Object.assign(design, {template, selected: 0, message: ""});
  });
  starts.append(
    mvButton("Default arrangement", "design-start-default", startFrom("default")),
    mvButton("Top to Bottom", "design-start-rows", startFrom("rows")),
    mvButton("Left to Right", "design-start-columns", startFrom("columns")));
  const snapLabel = element("label", "mv-check");
  const snapToggle = element("input");
  snapToggle.type = "checkbox";
  snapToggle.checked = design.coarse;
  snapToggle.dataset.mvKey = "design-snap";
  snapToggle.onchange = () => { design.coarse = snapToggle.checked; };
  snapLabel.append(snapToggle, element("span", "", `Snap to ${MV_COARSE_SNAP} pixels (otherwise ${MV_FINE_SNAP})`));
  starts.append(snapLabel);
  section.append(starts);

  const [frameWidth, frameHeight] = MV_MODES[design.mode];
  const workspace = element("div", "mv-workspace");
  const canvasColumn = element("div", "mv-canvas-column");
  const canvas = element("div", "mv-canvas");
  canvas.id = "mv-canvas";
  canvas.style.aspectRatio = frameWidth === 720 ? "4 / 3" : "16 / 9";
  canvas.setAttribute("role", "group");
  canvas.setAttribute("aria-label", `Design canvas, ${design.mode}, ${mvWindowsLabel(design.windows.length)}. The table beside it lists the same positions.`);
  design.windows.forEach((win, index) => {
    const node = element("div", "mv-dwin");
    node.tabIndex = 0;
    node.dataset.index = String(index);
    node.dataset.mvKey = `dwin-${index}`;
    node.setAttribute("role", "button");
    node.setAttribute("aria-describedby", "mv-canvas-help");
    node.append(element("span", "mv-dwin-number", index + 1), element("span", "mv-dwin-flag"));
    for (const handle of MV_HANDLES) {
      const grip = element("span", `mv-handle mv-handle-${handle}`);
      grip.dataset.handle = handle;
      grip.setAttribute("aria-hidden", "true");
      node.append(grip);
    }
    canvas.append(node);
  });
  const select = index => { if (design.selected !== index) { design.selected = index; mvSyncDesigner(design); } };
  canvas.addEventListener("focusin", event => {
    const node = event.target.closest?.(".mv-dwin");
    if (node) select(Number(node.dataset.index));
  });
  canvas.addEventListener("keydown", event => {
    if (!event.target.classList?.contains("mv-dwin")) return;
    if (mvDesignKey(design, event)) { event.preventDefault(); ui.confirmDelete = null; design.template = null; mvSyncDesigner(design); }
  });
  canvas.addEventListener("pointerdown", event => {
    const node = event.target.closest?.(".mv-dwin");
    if (!node || ui.drag || (event.pointerType === "mouse" && event.button !== 0)) return;
    const index = Number(node.dataset.index);
    const bounds = canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    event.preventDefault();
    select(index);
    node.focus({preventScroll: true});
    try { node.setPointerCapture(event.pointerId); } catch { /* the pointer is already gone */ }
    ui.confirmDelete = null;
    ui.drag = {
      pointerId: event.pointerId, index, handle: event.target.dataset?.handle || "move",
      clientX: event.clientX, clientY: event.clientY, start: {...design.windows[index]},
      scaleX: frameWidth / bounds.width, scaleY: frameHeight / bounds.height,
    };
    canvas.classList.add("dragging");
  });
  canvas.addEventListener("pointermove", event => {
    const drag = ui.drag;
    if (!drag || event.pointerId !== drag.pointerId) return;
    mvApplyDrag(design, drag, (event.clientX - drag.clientX) * drag.scaleX, (event.clientY - drag.clientY) * drag.scaleY);
    design.template = null;
    mvSyncDesigner(design);
  });
  const endDrag = event => {
    if (!ui.drag || event.pointerId !== ui.drag.pointerId) return;
    ui.drag = null;
    canvas.classList.remove("dragging");
    // The page was not rebuilt during the drag; do it once the pointer is released.
    mvPointer.renderPending = true;
  };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("lostpointercapture", endDrag);
  canvasColumn.append(canvas);
  const help = element("p", "mv-text", `Drag a window to move it and drag a handle to resize it. With a window focused, the arrow keys move it and Shift with an arrow key resizes it. Positions snap to even pixels and stay inside the ${design.mode} frame.${frameWidth === 720 ? " This mode is drawn 4:3; the pixel numbers are what count." : ""}`);
  help.id = "mv-canvas-help";
  canvasColumn.append(help);
  workspace.append(canvasColumn);

  const table = element("table", "mv-table");
  table.append(element("caption", "sr-only", "Window positions in pixels"));
  const head = element("tr");
  for (const title of ["Window", "X", "Y", "Width", "Height", "Overlap"]) {
    const cell = element("th", "", title);
    cell.scope = "col";
    head.append(cell);
  }
  const tableHead = element("thead");
  tableHead.append(head);
  const tableBody = element("tbody");
  design.windows.forEach((win, index) => {
    const row = element("tr");
    row.dataset.index = String(index);
    const rowHead = element("th", "", index + 1);
    rowHead.scope = "row";
    row.append(rowHead);
    for (const [key, title, limit] of [["x", "X", frameWidth], ["y", "Y", frameHeight], ["width", "width", frameWidth], ["height", "height", frameHeight]]) {
      const cell = element("td");
      const input = element("input", "editable-select");
      input.type = "number";
      input.min = key === "width" || key === "height" ? String(MV_MIN_SIZE) : "0";
      input.max = String(limit);
      input.step = String(MV_FINE_SNAP);
      input.dataset.field = key;
      input.dataset.mvKey = `cell-${index}-${key}`;
      input.setAttribute("aria-label", `Window ${index + 1} ${title}`);
      cell.append(input);
      row.append(cell);
    }
    row.append(element("td", "mv-overlap-cell"));
    tableBody.append(row);
  });
  table.append(tableHead, tableBody);
  table.addEventListener("focusin", event => {
    const row = event.target.closest?.("tr[data-index]");
    if (row) select(Number(row.dataset.index));
  });
  table.addEventListener("input", event => {
    const row = event.target.closest?.("tr[data-index]");
    if (!row || event.target.value === "") return;
    ui.confirmDelete = null;
    design.template = null;
    mvSetDesignField(design, Number(row.dataset.index), event.target.dataset.field, Number(event.target.value));
    mvSyncDesigner(design);
  });
  table.addEventListener("change", event => {
    // Show the value that was actually applied (even, inside the frame).
    const row = event.target.closest?.("tr[data-index]");
    const win = row && design.windows[Number(row.dataset.index)];
    if (win) event.target.value = String(win[event.target.dataset.field]);
  });
  const tableColumn = element("div", "mv-table-column");
  tableColumn.append(table);
  workspace.append(tableColumn);
  section.append(workspace);

  const problem = element("p", "mv-text mv-design-problem");
  problem.id = "mv-design-problem";
  section.append(problem);

  const savedName = design.name.trim();
  const actions = element("div", "mv-button-row");
  actions.append(mvButton("Save", "design-save", act(() => {
    if (mvOverlaps(design.windows).size || !design.name.trim()) return;
    const record = mvDesignRecord(design);
    const kept = store.designs.filter(saved => saved.name !== record.name);
    const replaced = kept.length !== store.designs.length;
    const failure = mvPersistDesigns([...kept, record]);
    design.message = failure
      ? `Could not save in this browser: ${failure}. Export JSON to keep this design.`
      : `${replaced ? "Replaced" : "Saved"} “${record.name}” in this browser. It has not been sent to the unit.`;
  })));
  const deleteDesign = name => act(() => {
    if (ui.confirmDelete !== name) {
      ui.confirmDelete = name;
      design.message = `Press Confirm delete to remove “${name}” from this browser. Any other action cancels.`;
      return;
    }
    ui.confirmDelete = null;
    const failure = mvPersistDesigns(mvStore().designs.filter(saved => saved.name !== name));
    design.message = failure ? `Could not delete: ${failure}.` : `Deleted “${name}” from this browser.`;
  }, true);
  actions.append(mvButton(ui.confirmDelete === savedName && savedName ? "Confirm delete" : "Delete", "design-delete", deleteDesign(savedName)));
  actions.append(mvButton("Export JSON", "design-export", act(() => {
    if (mvOverlaps(design.windows).size || !design.name.trim()) return;
    const record = mvDesignRecord(design);
    mvDownloadJson(`mv-design-${record.name.replace(/[^A-Za-z0-9._-]+/g, "-") || "design"}.json`, record);
    design.message = `Exported “${record.name}” as a JSON file.`;
  })));
  actions.append(mvButton("Export all saved", "design-export-all", act(() => {
    mvDownloadJson("mv-designs.json", {format: MV_DESIGN_COLLECTION_FORMAT, version: MV_DESIGN_VERSION, designs: mvStore().designs});
    design.message = `Exported ${store.designs.length} saved ${store.designs.length === 1 ? "design" : "designs"} as a JSON file.`;
  }), store.designs.length === 0));
  const fileInput = element("input");
  fileInput.type = "file";
  fileInput.id = "mv-design-import-file";
  fileInput.accept = ".json,application/json";
  fileInput.hidden = true;
  fileInput.tabIndex = -1;
  fileInput.onchange = async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    ui.confirmDelete = null;
    try {
      if (file.size > 1024 * 1024) throw new Error("The file is larger than 1 MB, which is too large for a layout design.");
      design.message = mvImportDesigns(await file.text());
    } catch (error) { design.message = `Import rejected: ${error.message}`; }
    render();
  };
  actions.append(mvButton("Import JSON", "design-import", () => fileInput.click()), fileInput);
  section.append(actions);

  const sendRow = element("div", "mv-send-row");
  const send = mvButton("Send to device", "design-send", null, true);
  send.setAttribute("aria-describedby", "mv-send-help");
  const sendHelp = element("p", "mv-text", "Not available yet: the command for sending window coordinates to the unit is not known, so this button stays disabled. Designs are saved in this browser and can be exported. In the meantime the numbers in the table can be typed into the Layouts tab of Decimator's USB Control Panel.");
  sendHelp.id = "mv-send-help";
  sendRow.append(send, sendHelp);
  section.append(sendRow);

  const message = element("p", "mv-text mv-design-message", design.message);
  message.id = "mv-design-message";
  section.append(message);

  const saved = element("div", "mv-saved");
  saved.append(element("h3", "mv-subheading", `Saved designs in this browser (${store.designs.length})`));
  if (store.problem) saved.append(element("p", "mv-text mv-problem", store.problem));
  if (!store.designs.length) saved.append(element("p", "mv-text", "None yet. Save a design, or import a JSON file."));
  else {
    const list = element("ul", "mv-saved-list");
    store.designs.forEach((record, index) => {
      const item = element("li", "mv-saved-item");
      const info = element("div", "mv-saved-info");
      info.append(element("strong", "", record.name),
        element("span", "", `${record.mode}, ${mvWindowsLabel(record.windows.length)}${record.slot === null ? "" : `, intended for slot ${slotName(record.slot)}`}`));
      const open = mvButton("Open", `saved-open-${index}`, act(() => {
        Object.assign(design, {mode: record.mode, name: record.name, slot: record.slot, selected: 0, template: null,
          windows: record.windows.map(win => ({...win})), message: `Opened “${record.name}”.`});
      }));
      open.setAttribute("aria-label", `Open ${record.name}`);
      const download = mvButton("Export", `saved-export-${index}`, act(() => {
        mvDownloadJson(`mv-design-${record.name.replace(/[^A-Za-z0-9._-]+/g, "-") || "design"}.json`, record);
        design.message = `Exported “${record.name}” as a JSON file.`;
      }));
      download.setAttribute("aria-label", `Export ${record.name}`);
      const confirming = ui.confirmDelete === record.name;
      const remove = mvButton(confirming ? "Confirm delete" : "Delete", `saved-delete-${index}`, deleteDesign(record.name));
      remove.setAttribute("aria-label", `${confirming ? "Confirm delete" : "Delete"} ${record.name}`);
      item.append(info, open, download, remove);
      list.append(item);
    });
    saved.append(list);
  }
  section.append(saved);
  root.append(section);
  mvSyncDesigner(design, section);
}

function mvStageTile(ui, windowNumber, sources) {
  const code = sources ? sources[windowNumber - 1] : undefined;
  const inputText = Number.isInteger(code) ? `Input ${code + 1}` : null;
  const tile = element("button", "mv-tile");
  tile.type = "button";
  tile.dataset.window = String(windowNumber);
  tile.dataset.mvKey = `stage-${windowNumber}`;
  tile.setAttribute("aria-pressed", String(ui.selectedWindow === windowNumber));
  tile.setAttribute("aria-label", `Window ${windowNumber}, ${inputText ?? "input not reported"}`);
  tile.append(element("span", "mv-tile-number", windowNumber), element("span", "mv-tile-input", inputText ?? "Input —"));
  tile.onclick = () => {
    if (mvSuppressClick) return;
    ui.selectedWindow = windowNumber;
    render();
  };
  tile.onpointerdown = event => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    if (state.writing || state.snapshot?.source === "fixture" || !Number.isInteger(code)) return;
    mvSwap = {serial: state.serial, from: windowNumber, pointerId: event.pointerId, x: event.clientX, y: event.clientY, active: false, target: null};
  };
  return tile;
}

function renderMultiview(panel, device) {
  const config = device.configuration || {};
  const ui = mvUiFor(device.serial);
  const root = element("div", "mv-root");
  const names = config.mv_layout_options;
  const count = mvWindowCount(config);
  const layoutCode = config.mv_layout_code;
  // Older snapshots carry only the raw codes. Without the layout names there
  // is nothing honest to draw, so those get the plain code selects.
  if (!Array.isArray(names) || !names.length || !names.every(name => typeof name === "string")
      || count === null || !Number.isInteger(layoutCode)) {
    renderMultiviewCodes(root, device);
    mvRenderDesigner(root, device);
    panel.append(root);
    return;
  }
  const fixture = state.snapshot?.source === "fixture";
  const canWrite = !fixture && !state.writing;
  const maxWindows = mvMaxWindows(config);
  const sources = Array.isArray(config.window_sources) ? config.window_sources : null;

  const grid = element("div", "form-grid");
  heading(grid, "Multiview");
  const countCodeMax = Number.isInteger(config.num_windows_code_max) ? config.num_windows_code_max : MV_MAX_WINDOWS - 1;
  const countChoices = Math.max(count, Math.min(maxWindows, countCodeMax + 1));
  mvWriteSelect(grid, "Number of Windows", "mv-num-windows",
    Array.from({length: countChoices}, (_, index) => mvWindowsLabel(index + 1)), count - 1,
    code => mvRunWrites(device, [{url: "/api/mv/num-windows", payload: {code}}],
      `number of windows (${mvWindowsLabel(code + 1)})`, `Number of windows (${mvWindowsLabel(code + 1)})`));
  root.append(grid);

  const pickerSection = element("section", "mv-section");
  heading(pickerSection, `Layout for ${mvWindowsLabel(count)}`);
  const picker = element("div", "mv-picker");
  picker.setAttribute("role", "group");
  picker.setAttribute("aria-label", `Layout for ${mvWindowsLabel(count)}`);
  const layoutCodeMax = Number.isInteger(config.mv_layout_code_max) ? config.mv_layout_code_max : names.length - 1;
  let currentModel = {kind: "unknown"};
  let currentLocal = null;
  names.forEach((name, code) => {
    const number = code + 1;
    let model = mvLayoutModel(name, count);
    const local = model.kind === "custom" ? mvLocalDesignFor(number, count) : null;
    const drawn = local ? mvDesignModel(local.design) : model;
    const current = code === layoutCode;
    if (current) { currentModel = model; currentLocal = local; }
    const button = element("button", "mv-thumb");
    button.type = "button";
    button.dataset.mvKey = `layout-${code}`;
    button.disabled = !canWrite || code > layoutCodeMax;
    button.setAttribute("aria-pressed", String(current));
    button.setAttribute("aria-label", `Layout ${number}: ${name}${
      local ? `, drawn from your local design ${local.design.name}, not confirmed on the unit`
        : model.kind === "custom" ? ", arrangement stored in the unit, cannot be read"
          : model.kind === "unknown" ? ", no drawing available" : ""}${current ? ", current layout" : ""}`);
    const frame = element("span", "mv-thumb-frame");
    frame.append(mvThumbnail(drawn, number));
    if (local) frame.append(element("span", "mv-thumb-badge", "Local"));
    // The current layout is marked by a tick in the label as well as by the
    // highlight, without changing the height of the thumbnail.
    const label = element("span", "mv-thumb-label");
    if (current) label.append(element("span", "mv-thumb-current", "✓ "));
    label.append(`${number}: ${name}`);
    button.append(frame, label);
    if (local) button.append(element("span", "mv-thumb-sub", `Local design “${local.design.name}”${local.others ? ` (+${local.others} more)` : ""}, not confirmed on the unit`));
    button.onclick = () => {
      if (current) return;
      mvRunWrites(device, [{url: "/api/mv/layout", payload: {code}}], `layout ${number}: ${name}`, `Layout ${number}: ${name}`);
    };
    picker.append(button);
  });
  pickerSection.append(picker);
  root.append(pickerSection);

  const stageSection = element("section", "mv-section");
  heading(stageSection, "Windows and inputs");
  const layoutLabel = layoutCode < names.length ? `Layout ${layoutCode + 1}: ${names[layoutCode]}` : `Layout code ${layoutCode} (no name in this snapshot)`;
  ui.selectedWindow = mvClamp(ui.selectedWindow, 1, count);
  const stageRow = element("div", "mv-stage-row");
  const stageColumn = element("div", "mv-stage-column");
  const stage = element("div", "mv-stage");
  stage.id = "mv-stage";
  stage.setAttribute("role", "group");
  const drawn = currentLocal ? mvDesignModel(currentLocal.design) : currentModel;
  let caption;
  if (drawn.kind === "preset" || drawn.kind === "local") {
    stage.setAttribute("aria-label", `${layoutLabel}, ${mvWindowsLabel(count)}${currentLocal ? `, drawn from your local design ${currentLocal.design.name}` : ""}`);
    stage.classList.toggle("mv-bordered", Boolean(drawn.border));
    stage.classList.toggle("mv-gapped", Boolean(drawn.gap));
    stage.classList.toggle("mv-stage-local", drawn.kind === "local");
    drawn.rects.forEach(([x, y, w, h], index) => {
      const tile = mvStageTile(ui, index + 1, sources);
      tile.style.left = `${x * 100}%`;
      tile.style.top = `${y * 100}%`;
      tile.style.width = `${w * 100}%`;
      tile.style.height = `${h * 100}%`;
      stage.append(tile);
    });
    caption = currentLocal
      ? `${layoutLabel}, drawn from your local design “${currentLocal.design.name}”. The unit's stored arrangement for this slot cannot be read, so the unit may show something different.`
      : `${layoutLabel}, ${mvWindowsLabel(count)}. Schematic drawing, not a video monitor.`;
  } else {
    stage.classList.add("mv-stage-list");
    stage.setAttribute("aria-label", `${layoutLabel}, ${mvWindowsLabel(count)}, listed without positions`);
    stage.append(element("p", "mv-stage-message", drawn.kind === "custom"
      ? `${layoutLabel}: the unit's stored arrangement for this slot cannot be read, so the windows are listed here without positions.`
      : `${layoutLabel}: no drawing is available for this layout, so the windows are listed here without positions.`));
    const list = element("div", "mv-tile-list");
    for (let windowNumber = 1; windowNumber <= count; windowNumber += 1) list.append(mvStageTile(ui, windowNumber, sources));
    stage.append(list);
    caption = drawn.kind === "custom"
      ? "The manual says a custom slot that was never edited matches a preset, but this software cannot tell whether a slot was edited."
      : "";
  }
  stageColumn.append(stage);
  if (caption) stageColumn.append(element("p", "mv-text", caption));
  stageRow.append(stageColumn);

  const assign = element("div", "mv-assign");
  assign.append(element("h3", "mv-subheading", `Window ${ui.selectedWindow} selected`));
  const selectedCode = sources ? sources[ui.selectedWindow - 1] : undefined;
  if (Number.isInteger(selectedCode)) {
    const sourceCodeMax = Number.isInteger(config.window_source_code_max) ? config.window_source_code_max : MV_MAX_WINDOWS - 1;
    const inputChoices = Math.max(selectedCode + 1, Math.min(maxWindows, sourceCodeMax + 1));
    const windowNumber = ui.selectedWindow;
    const inputSelect = mvWriteSelect(assign, `Input for window ${windowNumber}`, "mv-window-source",
      Array.from({length: inputChoices}, (_, index) => `Input ${index + 1}`), selectedCode,
      code => mvRunWrites(device, [{url: "/api/mv/window-source", payload: {window: windowNumber, code}}],
        `window ${windowNumber} input (Input ${code + 1})`, `Window ${windowNumber} input (Input ${code + 1})`));
    inputSelect.dataset.mvFocusFallback = `stage-${windowNumber}`;
    assign.append(element("p", "mv-text", "Select a window in the picture, then choose its input here. Dragging one window onto another swaps their two inputs."));
  } else {
    assign.append(element("p", "mv-text", sources
      ? `The unit did not report an input for window ${ui.selectedWindow}.`
      : "This status snapshot does not include the window inputs, so they cannot be shown or changed here."));
  }
  const swapHint = element("p", "mv-text mv-swap-hint");
  swapHint.id = "mv-swap-hint";
  assign.append(swapHint);
  if (fixture) assign.append(element("p", "mv-text", "Fixture preview: writes to the unit are disabled."));
  // The result of the last write. It sits at the end of this column so that
  // showing or hiding it never moves the picture or the picker.
  const notice = ui.notice;
  if (notice && (notice.kind === "error" || Date.now() - notice.at < MV_NOTICE_MS)) {
    const line = element("div", `mv-notice mv-notice-${notice.kind}`);
    line.append(element("span", "", notice.text));
    if (notice.kind === "error") line.append(mvButton("Dismiss", "notice-dismiss", () => { ui.notice = null; render(); }));
    assign.append(line);
  }
  stageRow.append(assign);
  stageSection.append(stageRow);
  stageSection.append(element("p", "mv-text mv-disclaimer", "Window counts, layout names and input names follow the menu order in Decimator's public manuals and have not been confirmed on a unit; the drawings are schematic. Every write is verified by a fresh register read."));
  root.append(stageSection);

  mvRenderDesigner(root, device);
  panel.append(root);
}

// render() is deferred while a pointer or the Space key is held down inside
// the Multiview page; it runs once they are released.
function mvRenderBlocked() {
  if (!mvPointer.ids.size && !mvPointer.keyHeld) return false;
  // A press whose release never arrived must not freeze the page: outside a
  // drag, stop waiting once the pointer has been silent for a few seconds.
  const dragging = mvSwap || [...mvUi.values()].some(ui => ui.drag);
  if (!dragging && !mvPointer.keyHeld && Date.now() - mvPointer.lastEvent > 3000) { mvPointer.ids.clear(); return false; }
  mvPointer.renderPending = true;
  return true;
}
function mvRelease(pointerId = null) {
  if (pointerId === null) { mvPointer.ids.clear(); mvPointer.keyHeld = false; }
  else mvPointer.ids.delete(pointerId);
  if (mvPointer.ids.size || mvPointer.keyHeld || !mvPointer.renderPending) return;
  mvPointer.renderPending = false;
  render();
}
// The panel is rebuilt on every render, which would drop keyboard focus four
// times a second. Remember which Multiview control had it and give it back.
function mvFocusBeforeRender() {
  const active = document.activeElement;
  if (active && byId("panel").contains(active)) return {key: active.dataset.mvKey || null, fallback: active.dataset.mvFocusFallback || null};
  return !active || active === document.body ? mvLostFocus : null;
}
function mvAfterRender(focus) {
  const device = currentDevice();
  mvLostFocus = null;
  if (!isMultiviewer(device) || state.tab !== "Multiview") return;
  let restored = !focus?.key && !focus?.fallback;
  for (const key of [focus?.key, focus?.fallback]) {
    if (!key || restored) continue;
    const target = [...byId("panel").querySelectorAll("[data-mv-key]")].find(node => node.dataset.mvKey === key);
    if (target && !target.disabled) { target.focus({preventScroll: true}); restored = true; }
  }
  if (!restored) mvLostFocus = focus;
  const notice = mvUi.get(device.serial)?.notice;
  if (notice && Date.now() - notice.at < MV_NOTICE_MS) byId("read-state").textContent = notice.text;
}
function mvClearSwapMarks() {
  for (const node of document.querySelectorAll(".mv-tile.mv-drag-source, .mv-tile.mv-drop-target")) node.classList.remove("mv-drag-source", "mv-drop-target");
  const hint = byId("mv-swap-hint");
  if (hint) hint.textContent = "";
}

function renderStatus(panel, device) {
  if (isMultiviewer(device)) { renderMultiviewerStatus(panel, device); return; }
  const grid = element("div", "form-grid");
  field(grid, "Custom Name", device.custom_name || "");
  field(grid, "Firmware Version", device.firmware);
  field(grid, "SDI Input Status", display(device.inputs?.sdi));
  field(grid, "HDMI Input Status", display(device.inputs?.hdmi));
  panel.append(grid);
  if (device.model === "MD-HX") {
    const summary = element("section", "signal-summary");
    summary.append(element("h2", "", "Observed signal path"));
    const hx = device.inputs?.hdmi?.display || "unknown";
    const lx = state.snapshot?.devices?.find(d => d.model === "MD-LX");
    summary.append(element("p", "", `HX HDMI input: ${hx}. ${lx?.online ? `LX HDMI input: ${display(lx.inputs?.hdmi)}.` : "LX status unavailable."} These are measured inputs; output routing is shown under Control.`));
    panel.append(summary);
  }
}

function renderControl(panel, device) {
  // The branches below are converter controls; a multiviewer has none of them.
  if (isMultiviewer(device)) { renderMultiview(panel, device); return; }
  const grid = element("div", "form-grid");
  const config = device.configuration || {};
  if (device.model === "MD-HX") {
    heading(grid, "Output Routing");
    selectField(grid, "SDI Output Source", "hx-sdi-source", HX_SOURCE_LABELS,
      HX_SOURCES.indexOf(config.sdi_output_source), device,
      "/api/hx/sdi-output-source", "source", "MD-HX SDI route");
    selectField(grid, "HDMI Output Source", "hx-hdmi-source", HX_SOURCE_LABELS,
      HX_SOURCES.indexOf(config.hdmi_output_source), device,
      "/api/hx/hdmi-output-source", "source", "MD-HX HDMI route");
    selectField(grid, "Scaler Source", "hx-scaler-source", HX_SOURCE_LABELS.slice(0, 2),
      HX_SOURCES.slice(0, 2).indexOf(config.scaler_source), device,
      "/api/hx/scaler-source", "source", "MD-HX scaler source");
    selectField(grid, "Scaler Reference", "hx-scaler-reference", HX_SCALER_REFERENCE_LABELS,
      HX_SCALER_REFERENCES.indexOf(config.scaler_reference), device,
      "/api/hx/scaler-reference", "reference", "MD-HX scaler reference");
    selectField(grid, "Apply Overlays To", "hx-overlay-target", HX_OVERLAY_TARGET_LABELS,
      HX_OVERLAY_TARGETS.indexOf(config.overlay_target), device,
      "/api/hx/overlay-target", "target", "MD-HX overlay target");
    heading(grid, "Output Settings");
    selectField(grid, "HDMI Output Type", "hx-hdmi-type", HX_HDMI_TYPE_LABELS,
      HX_HDMI_TYPE_CODES.indexOf(config.hdmi_output_type), device,
      "/api/hx/hdmi-output-type", "code", "MD-HX HDMI output type");
    selectField(grid, "3G-SDI Output Level", "hx-output-3g-b", ["A", "B"],
      Number(Boolean(config.output_3g_b)), device,
      "/api/hx/output-3g-b", "level", "MD-HX 3G-SDI output level");
    selectField(grid, "Output 1 Loop Enable", "hx-output-1-loop", ["Off", "On"],
      Number(Boolean(config.loop_enable)), device,
      "/api/hx/output-1-loop", "enabled", "MD-HX Output 1 loop");
    note(grid, "HX V2 output routing uses corrected register offsets. HDMI and SDI routes were checked against the LX inputs and restored. Overlay destination and UMD enable were checked visually through the scaler output.");
  } else {
    heading(grid, "Output Routing");
    lxModeField(grid, device);
    note(grid, "Auto Select is a configured mode. Its active route depends on the available input signal.");
  }
  panel.append(grid);
}

function renderScaling(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Scaling");
  const config = device.configuration || {};
  const formats = config.scaler_output_format_options || [];
  if (formats.length) selectField(grid, "Output Format", "hx-scaler-format", formats,
    formats.indexOf(config.scaler_output_format), device,
    "/api/hx/scaler-output-format", "code", "MD-HX scaler format");
  else field(grid, "Output Format", config.scaler_output_format, true);
  selectField(grid, "1080i Input as 1080psf", "hx-1080i-as-psf", ["Off", "On"],
    Number(Boolean(config.psf_in_enable)), device,
    "/api/hx/1080i-as-psf", "enabled", "MD-HX 1080i/PSF setting");
  const filterOptions = config.horizontal_filter_options || [];
  if (filterOptions.length) selectField(grid, "Horizontal Filter", "hx-horizontal-filter", filterOptions,
    filterOptions.indexOf(config.horizontal_filter), device,
    "/api/hx/horizontal-filter", "code", "MD-HX horizontal filter");
  else field(grid, "Horizontal Filter", titleCase(config.horizontal_filter));
  numberField(grid, "Motion Detect Level (0–1023)", "hx-motion-detect-level", config.motion_detect_level,
    0, 1023, device, "/api/hx/motion-detect-level", "level", "MD-HX motion detect level");
  field(grid, "Scaler Routed to an Output", device.configuration?.scaler_routed === undefined ? null : device.configuration.scaler_routed ? "Yes" : "No");
  selectField(grid, "Horizontal Flip", "hx-horizontal-flip", ["Off", "On"],
    Number(Boolean(config.horizontal_flip)), device,
    "/api/hx/horizontal-flip", "enabled", "MD-HX horizontal flip");
  selectField(grid, "Vertical Flip", "hx-vertical-flip", ["Off", "On"],
    Number(Boolean(config.vertical_flip)), device,
    "/api/hx/vertical-flip", "enabled", "MD-HX vertical flip");
  note(grid, "Horizontal Filter was changed to High and restored to Auto. Motion Detect Level was tested at 0 and 1023 during moving HDMI playback, then restored to 32. Readbacks passed and the input stayed locked, though single frames did not establish a clear threshold-specific picture change. Both controls use fresh register readback. Horizontal and vertical flips were checked visibly and restored Off. The configured scaler format does not establish the actual format on either output.");
  heading(grid, "Test Pattern Generator");
  selectField(grid, "Enabled", "hx-tpg-enabled", ["Off", "On"],
    Number(Boolean(config.tpg_enabled)), device,
    "/api/hx/tpg-enabled", "enabled", "MD-HX test pattern generator");
  if (config.tpg_pattern_options?.length) selectField(grid, "Pattern", "hx-tpg-pattern",
    config.tpg_pattern_options, config.tpg_pattern_code, device,
    "/api/hx/tpg-pattern", "code", "MD-HX test pattern");
  else field(grid, "Pattern", config.tpg_pattern);
  const audioOptions = config.test_audio_options || [];
  selectField(grid, "SDI Test Audio", "hx-sdi-test-audio", audioOptions,
    audioOptions.indexOf(config.sdi_test_audio), device,
    "/api/hx/test-audio", "code", "SDI test audio");
  selectField(grid, "HDMI Test Audio", "hx-hdmi-test-audio", audioOptions,
    audioOptions.indexOf(config.hdmi_test_audio), device,
    "/api/hx/test-audio", "code", "HDMI test audio");
  note(grid, "TPG On/Off and the Black pattern were checked on the capture card. Other pattern names follow the MD-HX manual menu order; their pictures have not been checked individually.");
  panel.append(grid);
}
function renderSetup(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Device");
  field(grid, "Model", device.model);
  field(grid, "Serial", device.serial);
  field(grid, "Firmware Version", device.firmware);
  if (!isMultiviewer(device) && device.model === "MD-HX") {
    selectField(grid, "Auto Save Settings Enable", "hx-auto-save", ["Off", "On"],
      Number(Boolean(device.configuration?.auto_save)), device,
      "/api/hx/auto-save", "enabled", "MD-HX Auto Save setting");
    const lcdCode = HX_LCD_OFF_CODES.indexOf(device.configuration?.lcd_off_time);
    selectField(grid, "LCD Off Time", "hx-lcd-off-time", HX_LCD_OFF_TIMES,
      lcdCode, device, "/api/hx/lcd-off-time", "code", "MD-HX LCD off time");
    selectField(grid, "Back to Status Time", "hx-return-to-status-time",
      device.configuration?.return_to_status_time_options || HX_LCD_OFF_TIMES,
      Number(device.configuration?.return_to_status_time_code ?? 0), device,
      "/api/hx/return-to-status-time", "code", "MD-HX Back to Status time");
    note(grid, "These settings are written to the HX and verified by a fresh register read. LCD Off Time controls the front panel backlight timeout.");
  }
  heading(grid, "Configuration Profile");
  const profileLabel = element("label", "field-label", "Profile JSON");
  profileLabel.htmlFor = "device-profile-json";
  grid.append(profileLabel);
  const profileArea = element("textarea", "editable-select");
  profileArea.id = "device-profile-json";
  profileArea.rows = 10;
  profileArea.spellcheck = false;
  profileArea.value = profileDrafts.get(device.serial) ?? "";
  profileArea.oninput = () => profileDrafts.set(device.serial, profileArea.value);
  function setProfileDraft(json) {
    profileDrafts.set(device.serial, json);
    if (state.serial === device.serial) {
      const editor = byId("device-profile-json");
      if (editor) editor.value = json;
    }
  }
  const multiviewer = isMultiviewer(device);
  profileArea.placeholder = JSON.stringify({
    format: "decimator-net-profile", version: 1, model: device.model, name: "My setup",
    steps: [multiviewer ? { control: "/api/mv/layout", payload: { code: 0 } }
      : { control: device.model === "MD-LX" ? "/api/lx/output-mode" : "/api/hx/hdmi-output-source",
        payload: device.model === "MD-LX" ? { mode: 3 } : { source: 2 } }],
  }, null, 2);
  grid.append(profileArea);
  let builtInProfileButton = null;
  const builtInProfiles = {
    "MD-HX": {
      path: "/md-hx-observed-defaults.json",
      note: "This profile records mapped MD-HX settings read after UCP Load Defaults on 2026-11-14. It replays those mapped values; it is not a native reset and does not change unmapped settings. Loading only fills the editor. Review the JSON and click Apply profile to write settings.",
    },
    "MD-LX": {
      path: "/md-lx-observed-defaults.json",
      note: "This profile records the MD-LX output mode read after UCP Load Defaults on 2026-11-18. Output mode is the only mapped MD-LX setting in this profile. Loading only fills the editor. Review the JSON and click Apply profile to write settings.",
    },
  };
  // There is no built-in defaults profile for multiviewers, whatever model
  // string the device reports.
  const builtInProfile = multiviewer ? null : builtInProfiles[device.model];
  if (builtInProfile) {
    const builtInLabel = element("label", "field-label", `Built-in ${device.model} Profile`);
    grid.append(builtInLabel);
    builtInProfileButton = element("button", "editable-select", "Load observed defaults into editor");
    builtInProfileButton.type = "button";
    builtInProfileButton.onclick = async () => {
      builtInProfileButton.disabled = true;
      try {
        const response = await fetch(builtInProfile.path, {cache: "no-store"});
        const profile = await response.json();
        if (!response.ok) throw new Error(profile.error || `HTTP ${response.status}`);
        if (profile.model !== device.model || !Array.isArray(profile.steps)) {
          throw new Error(`The built-in profile does not match this ${device.model}`);
        }
        setProfileDraft(JSON.stringify(profile, null, 2));
        showProfileResult(`Loaded ${profile.steps.length} mapped settings into the editor. Review them, then click Apply profile to write them.`);
      } catch (error) {
        showProfileResult(`Could not load built-in profile: ${error.message}`);
      } finally {
        builtInProfileButton.disabled = state.writing;
      }
    };
    grid.append(builtInProfileButton);
    note(grid, builtInProfile.note);
  }
  const fileLabel = element("label", "field-label", "Load Profile File");
  fileLabel.htmlFor = "device-profile-file";
  grid.append(fileLabel);
  const fileInput = element("input", "editable-select");
  fileInput.type = "file";
  fileInput.id = "device-profile-file";
  fileInput.accept = ".json,application/json";
  fileInput.disabled = state.snapshot?.source === "fixture" || state.writing;
  fileInput.onchange = async () => {
    const file = fileInput.files?.[0];
    if (file) setProfileDraft(await file.text());
  };
  grid.append(fileInput);
  const exportLabel = element("label", "field-label", "Export Current Settings");
  grid.append(exportLabel);
  const exportButton = element("button", "editable-select", "Export profile JSON");
  exportButton.type = "button";
  exportButton.disabled = state.snapshot?.source === "fixture" || state.writing;
  exportButton.onclick = async () => {
    exportButton.disabled = true;
    byId("read-state").textContent = `Exporting profile for ${device.serial}…`;
    try {
      const response = await apiFetch(`/api/profile/export?serial=${encodeURIComponent(device.serial)}`, { cache: "no-store" });
      const profile = await response.json();
      if (!response.ok) throw new Error(profile.error || `HTTP ${response.status}`);
      const json = JSON.stringify(profile, null, 2);
      setProfileDraft(json);
      const blob = new Blob([json], {type: "application/json"});
      const url = URL.createObjectURL(blob);
      const link = element("a");
      link.href = url;
      link.download = `${device.model}-${device.serial}-profile.json`;
      link.click();
      URL.revokeObjectURL(url);
      byId("read-state").textContent = `Exported ${profile.steps.length} mapped settings${profile.warnings?.length ? `; ${profile.warnings.join("; ")}` : ""}`;
    } catch (error) {
      byId("read-state").textContent = `Profile export failed: ${error.message}`;
    } finally { exportButton.disabled = false; }
  };
  grid.append(exportButton);
  const applyLabel = element("label", "field-label", "Apply to Selected Device");
  grid.append(applyLabel);
  const applyButton = element("button", "editable-select", "Apply profile");
  applyButton.type = "button";
  applyButton.disabled = state.snapshot?.source === "fixture" || state.writing;
  const profileResult = element("div", "control-value", profileResults.get(device.serial) ?? "No profile applied");
  profileResult.id = "device-profile-result";
  function showProfileResult(message) {
    profileResults.set(device.serial, message);
    if (state.serial === device.serial) {
      const currentResult = byId("device-profile-result");
      if (currentResult) currentResult.textContent = message;
    }
  }
  applyButton.onclick = async () => {
    if (state.writing) return;
    let profile;
    try { profile = JSON.parse(profileArea.value); }
    catch { showProfileResult("Profile is not valid JSON"); return; }
    state.writing = true;
    applyButton.disabled = true;
    fileInput.disabled = true;
    if (builtInProfileButton) builtInProfileButton.disabled = true;
    showProfileResult(`Applying profile to ${device.serial}…`);
    try {
      const response = await apiFetch("/api/profile/apply", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, profile}),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        const step = Number.isInteger(result.failed_step) ? ` at step ${result.failed_step + 1}` : "";
        const completed = Array.isArray(result.applied) ? ` (${result.applied.length} steps applied)` : "";
        showProfileResult(`Profile failed${step}${completed}: ${result.error || `HTTP ${response.status}`}`);
      } else {
        const count = result.applied.length;
        showProfileResult(`Applied ${count} profile ${count === 1 ? "step" : "steps"} to ${device.serial}.`);
      }
    } catch (error) {
      showProfileResult(`Could not confirm profile result: ${error.message}`);
    } finally {
      state.writing = false;
      applyButton.disabled = false;
      fileInput.disabled = false;
      if (builtInProfileButton) builtInProfileButton.disabled = false;
      await refresh();
    }
  };
  grid.append(applyButton);
  grid.append(element("div", "field-label", "Profile Result"), profileResult);
  note(grid, "Profiles apply ordered control steps through existing read-back setters. A failure stops later steps; earlier successful writes remain applied. Match the profile model to the selected device before applying.");
  panel.append(grid);
}
function renderAspect(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Aspect Conversion");
  const sdOptions = device.configuration?.sd_in_aspect_options || ["4:3", "14:9", "16:9"];
  const sdOutOptions = device.configuration?.sd_out_aspect_options || ["4:3", "14:9", "16:9"];
  selectField(grid, "SD IN ASPECT", "hx-aspect-sd-in", sdOptions,
    Number(device.configuration?.sd_in_aspect_code), device,
    "/api/hx/aspect-sd-in", "code", "MD-HX SD IN ASPECT");
  selectField(grid, "SD OUT ASPECT", "hx-aspect-sd-out", sdOutOptions,
    Number(device.configuration?.sd_out_aspect_code), device,
    "/api/hx/aspect-sd-out", "code", "MD-HX SD OUT ASPECT");
  const imageOptions = device.configuration?.in_image_aspect_options || [];
  selectField(grid, "IN IMAGE ASPECT", "hx-aspect-image-in", imageOptions,
    Number(device.configuration?.in_image_aspect_code), device,
    "/api/hx/aspect-image-in", "code", "MD-HX IN IMAGE ASPECT");
  const outputImageOptions = device.configuration?.out_image_aspect_options || [];
  // UCP uses a descriptive label for the first output-aspect choice, while
  // decimctl exposes its shorter front-panel label. The code ordering is the
  // same, so this changes only the visible text, not the value sent to device.
  const outputImageDisplayOptions = outputImageOptions.map((label, index) =>
    index === 0 ? "Fit (Letter/Pillar Box or Anamorphic)" : label);
  selectField(grid, "OUT IMAGE ASPECT", "hx-aspect-image-out", outputImageDisplayOptions,
    Number(device.configuration?.out_image_aspect_code), device,
    "/api/hx/aspect-image-out", "code", "MD-HX OUT IMAGE ASPECT");
  panel.append(grid);

  const configuration = device.configuration || {};
  const inputSource = configuration.scaler_source === "sdi_input" ? "sdi" : "hdmi";
  const input = device.inputs?.[inputSource];
  const inputMode = input?.locked ? input.format : null;
  const inputFrame = aspectFromMode(inputMode, sdOptions[Number(configuration.sd_in_aspect_code)]);
  const outputMode = configuration.scaler_output_format || null;
  const outputFrame = aspectFromMode(outputMode, sdOutOptions[Number(configuration.sd_out_aspect_code)]);
  const inChoice = imageAspectChoice(imageOptions[Number(configuration.in_image_aspect_code)], inputFrame.ratio);
  const outCode = Number(configuration.out_image_aspect_code);
  const outChoice = outputImageDisplayOptions[outCode] || "Unknown";
  const outBehavior = aspectOutputBehavior(outCode, inChoice.ratio, outputFrame.ratio);

  const previewSection = element("section", "aspect-demo");
  const previewHeading = element("div", "aspect-demo-heading");
  previewHeading.append(element("h2", "section-heading", "Aspect Demonstration"));
  const previewLabel = element("label", "aspect-preview-toggle");
  const previewToggle = element("input");
  previewToggle.type = "checkbox";
  previewToggle.checked = state.aspectPreview;
  previewToggle.setAttribute("aria-label", "Show aspect preview");
  previewToggle.addEventListener("change", () => {
    state.aspectPreview = previewToggle.checked;
    previewSection.classList.toggle("preview-hidden", !state.aspectPreview);
  });
  previewLabel.append(previewToggle, element("span", "", "Preview"));
  previewHeading.append(previewLabel);
  previewSection.append(previewHeading);

  const previews = element("div", "aspect-previews");
  previews.append(aspectPreviewCard("INPUT", inputMode || "Input signal unavailable",
    inputFrame.ratio, inChoice.ratio, inChoice.label, "input", "fit"));
  const flow = element("div", "aspect-preview-flow", "›");
  flow.setAttribute("aria-hidden", "true");
  previews.append(flow);
  previews.append(aspectPreviewCard("OUTPUT", outputMode || "Scaler output mode unavailable",
    outputFrame.ratio, outBehavior.contentRatio, outChoice, "output", outBehavior.kind,
    outBehavior.align, outBehavior.stretchX));
  previewSection.append(previews);
  note(previewSection, "Illustrative framing preview based on the detected input mode, scaler output mode, and selected image-aspect options. It is a diagram, not a live video monitor.");
  panel.append(previewSection);
}

function aspectFromMode(mode, sdAspect) {
  const match = String(mode || "").match(/(\d{3,4})\s*x\s*(\d{3,4})\s*([ip])?/i);
  if (match) {
    const width = Number(match[1]);
    const height = Number(match[2]);
    if (width > 0 && height > 0) {
      // SD raster dimensions do not express display aspect; use the device's
      // SD input/output aspect selection when it is available.
      if (width === 720 && (height === 480 || height === 576) && match[3]?.toLowerCase() === "i") {
        const ratio = aspectValue(sdAspect, 4 / 3);
        return {ratio, label: ratioText(ratio)};
      }
      return {ratio: width / height, label: `${width}×${height} (${ratioText(width / height)})`};
    }
  }
  const ratio = 16 / 9;
  return {ratio, label: `${ratioText(ratio)} (estimated)`};
}

function aspectValue(value, fallback = 16 / 9) {
  if (typeof value === "number" && Number.isFinite(value) && value > 0) return value;
  const text = String(value || "");
  const decimal = text.match(/\(\s*(\d+(?:\.\d+)?)\s*\)/);
  if (decimal && Number(decimal[1]) > 0) return Number(decimal[1]);
  const ratio = text.match(/(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)/);
  if (ratio && Number(ratio[2]) > 0) return Number(ratio[1]) / Number(ratio[2]);
  const plain = text.match(/^\s*(\d+(?:\.\d+)?)\s*$/);
  return plain && Number(plain[1]) > 0 ? Number(plain[1]) : fallback;
}

function ratioText(value) {
  const known = [[4 / 3, "4:3"], [14 / 9, "14:9"], [16 / 9, "16:9"], [1, "1:1"], [2.057, "2.057:1"]];
  return known.find(([ratio]) => Math.abs(value - ratio) < 0.012)?.[1] || `${value.toFixed(3)}:1`;
}

function imageAspectChoice(label, inputRatio) {
  if (!label || label === "Input") return {ratio: inputRatio, label: label || "Unknown"};
  return {ratio: aspectValue(label, inputRatio), label};
}

function aspectOutputBehavior(code, contentRatio, outputRatio) {
  switch (code) {
    case 1: return {kind: "crop", align: "center", contentRatio: contentRatio};
    case 2: return {kind: "crop", align: "start", contentRatio};
    case 3: return {kind: "crop", align: "end", contentRatio};
    case 4: return {kind: "fit", contentRatio: 16 / 9};
    case 5:
      // Captures at 16:9 show Stretch matching the top or left crop,
      // with both narrower and wider input image overrides.
      if (outputRatio === 16 / 9) return {kind: "crop", align: "start", contentRatio};
      return {kind: "stretch", contentRatio: outputRatio, stretchX: outputRatio / contentRatio};
    default: return {kind: "fit", contentRatio};
  }
}

function aspectPreviewCard(title, mode, frameRatio, contentRatio, aspectLabel, side, fit, align = "center", stretchX = 1) {
  const card = element("section", `aspect-preview-card ${side}`);
  card.append(element("div", "aspect-preview-title", title));
  card.append(element("div", "aspect-preview-mode", mode));
  const stage = element("div", `aspect-stage ${fit === "crop" ? `crop-${align}` : ""}`);
  stage.style.setProperty("--frame-ratio", String(frameRatio));
  const content = element("div", `aspect-content ${fit === "stretch" ? "stretched" : ""}`);
  content.style.setProperty("--content-ratio", String(contentRatio));
  content.style.setProperty("--circle-stretch-x", String(Math.max(0.45, Math.min(2.2, stretchX))));
  let contentWidth = 100;
  let contentHeight = 100;
  if (fit === "fit") {
    if (contentRatio > frameRatio) contentHeight = frameRatio / contentRatio * 100;
    else contentWidth = contentRatio / frameRatio * 100;
  } else if (fit === "crop") {
    if (contentRatio > frameRatio) contentWidth = contentRatio / frameRatio * 100;
    else contentHeight = frameRatio / contentRatio * 100;
  }
  content.style.width = `${contentWidth}%`;
  content.style.height = `${contentHeight}%`;
  const circle = element("div", "aspect-circle");
  circle.setAttribute("aria-hidden", "true");
  content.append(circle);
  stage.append(content);
  stage.setAttribute("role", "img");
  stage.setAttribute("aria-label", `${title.toLowerCase()} frame ${ratioText(frameRatio)}, image aspect ${aspectLabel}`);
  card.append(stage);
  const footer = element("div", "aspect-preview-caption");
  footer.append(element("span", "", "Image aspect"), element("strong", "", aspectLabel));
  card.append(footer);
  return card;
}
function renderAudio(panel, device) {
  const grid = element("div", "form-grid");
  const pairs = device.configuration?.audio_pairs || {};
  const choices = (device.configuration?.audio_pair_options || []).map(titleCase);
  heading(grid, "HDMI Output Audio Pairs");
  for (const [index, value] of (pairs.hdmi || []).entries()) {
    selectField(grid, `Pair ${index + 1}`, `hx-hdmi-audio-pair-${index + 1}`, choices,
      (device.configuration?.audio_pair_options || []).indexOf(value), device, "/api/hx/audio-pair", "code",
      `MD-HX HDMI audio pair ${index + 1}`, {output: "hdmi", pair: index + 1});
  }
  heading(grid, "SDI Output Audio Pairs");
  for (const [index, value] of (pairs.sdi || []).entries()) {
    selectField(grid, `Pair ${index + 1}`, `hx-sdi-audio-pair-${index + 1}`, choices,
      (device.configuration?.audio_pair_options || []).indexOf(value), device, "/api/hx/audio-pair", "code",
      `MD-HX SDI audio pair ${index + 1}`, {output: "sdi", pair: index + 1});
  }
  note(grid, "Audio pairs route source pairs from embedded groups 1–4, or turn an output pair Off. MD-HX V2 writes use decimctl's masked register setter and fresh readback.");
  panel.append(grid);
}
function renderGraticules(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Graticules");
  heading(grid, "Aspect actions");
  actionButtonField(grid, "Anamorphic", "hx-graticule-anamorphic", device,
    "/api/hx/graticules/anamorphic", "Anamorphic graticule action");
  actionButtonField(grid, "16:9 LB on 4:3", "hx-graticule-16-9-lb-on-4-3", device,
    "/api/hx/graticules/16-9-lb-on-4-3", "16:9 LB on 4:3 preset");
  actionButtonField(grid, "4:3 PB on 16:9", "hx-graticule-4-3-pb-on-16-9", device,
    "/api/hx/graticules/4-3-pb-on-16-9", "4:3 PB on 16:9 preset");
  note(grid, "Anamorphic restores the observed default Safe Action and Safe Title bounds; the other actions set horizontal or vertical bounds.");
  const enabled = Boolean(device.configuration?.graticules?.safe_action_enabled);
  selectField(grid, "Safe Action", "hx-graticule-safe-action", ["Off", "On"],
    Number(enabled), device, "/api/hx/graticules/safe-action", "enabled",
    "MD-HX Safe Action graticule");
  const safeTitleEnabled = Boolean(device.configuration?.graticules?.safe_title_enabled);
  selectField(grid, "Safe Title", "hx-graticule-safe-title", ["Off", "On"],
    Number(safeTitleEnabled), device, "/api/hx/graticules/safe-title", "enabled",
    "MD-HX Safe Title graticule");
  const centreCrossEnabled = Boolean(device.configuration?.graticules?.centre_cross_enabled);
  selectField(grid, "Centre Cross", "hx-graticule-centre-cross", ["Off", "On"],
    Number(centreCrossEnabled), device, "/api/hx/graticules/centre-cross", "enabled",
    "MD-HX Centre Cross graticule");
  const safeActionColor = device.configuration?.graticules?.safe_action_color_code;
  const colorOptions = device.configuration?.graticules?.safe_action_color_options || [];
  selectField(grid, "SA Color", "hx-graticule-sa-color", colorOptions,
    safeActionColor, device, "/api/hx/graticules/safe-action-color", "code",
    "MD-HX Safe Action graticule colour");
  const safeTitleColor = device.configuration?.graticules?.safe_title_color_code;
  const safeTitleColorOptions = device.configuration?.graticules?.safe_title_color_options || [];
  selectField(grid, "ST Color", "hx-graticule-st-color", safeTitleColorOptions,
    safeTitleColor, device, "/api/hx/graticules/safe-title-color", "code",
    "MD-HX Safe Title graticule colour");
  const centreCrossColor = device.configuration?.graticules?.centre_cross_color_code;
  const centreCrossColorOptions = device.configuration?.graticules?.centre_cross_color_options || [];
  selectField(grid, "CC Color", "hx-graticule-cc-color", centreCrossColorOptions,
    centreCrossColor, device, "/api/hx/graticules/centre-cross-color", "code",
    "MD-HX Centre Cross graticule colour");
  const outsideSaColor = device.configuration?.graticules?.outside_safe_action_color_code;
  const outsideSaColorOptions = device.configuration?.graticules?.outside_safe_action_color_options || [];
  selectField(grid, "Outside SA Color", "hx-graticule-outside-sa-color", outsideSaColorOptions,
    outsideSaColor, device, "/api/hx/graticules/outside-safe-action-color", "code",
    "MD-HX Outside Safe Action graticule colour");
  numberField(grid, "SA Vert Start (%)", "hx-graticule-sa-vert-start", device.configuration?.graticules?.safe_action_vertical_start_percent,
    0, 100, device, "/api/hx/graticules/sa-vert-start", "value", "MD-HX Safe Action vertical start", 0.5);
  numberField(grid, "SA Horz Start (%)", "hx-graticule-sa-horz-start", device.configuration?.graticules?.safe_action_horizontal_start_percent,
    0, 100, device, "/api/hx/graticules/sa-horz-start", "value", "MD-HX Safe Action horizontal start", 0.5);
  numberField(grid, "SA Horz End (%)", "hx-graticule-sa-horz-end", device.configuration?.graticules?.safe_action_horizontal_end_percent,
    0, 100, device, "/api/hx/graticules/sa-horz-end", "value", "MD-HX Safe Action horizontal end", 0.5);
  numberField(grid, "SA Vert End (%)", "hx-graticule-sa-vert-end", device.configuration?.graticules?.safe_action_vertical_end_percent,
    0, 100, device, "/api/hx/graticules/sa-vert-end", "value", "MD-HX Safe Action vertical end", 0.5);
  numberField(grid, "ST Horz Start (%)", "hx-graticule-st-horz-start", device.configuration?.graticules?.safe_title_horizontal_start_percent,
    0, 100, device, "/api/hx/graticules/st-horz-start", "value", "MD-HX Safe Title horizontal start", 0.5);
  numberField(grid, "ST Horz End (%)", "hx-graticule-st-horz-end", device.configuration?.graticules?.safe_title_horizontal_end_percent,
    0, 100, device, "/api/hx/graticules/st-horz-end", "value", "MD-HX Safe Title horizontal end", 0.5);
  numberField(grid, "ST Vert Start (%)", "hx-graticule-st-vert-start", device.configuration?.graticules?.safe_title_vertical_start_percent,
    0, 100, device, "/api/hx/graticules/st-vert-start", "value", "MD-HX Safe Title vertical start", 0.5);
  numberField(grid, "ST Vert End (%)", "hx-graticule-st-vert-end", device.configuration?.graticules?.safe_title_vertical_end_percent,
    0, 100, device, "/api/hx/graticules/st-vert-end", "value", "MD-HX Safe Title vertical end", 0.5);
  note(grid, "Safe Action, Safe Title, and Centre Cross use bit 0 at bytes 0x50, 0x55, and 0x5a. Their colors use bits 1–5 at those bytes. Outside SA Color uses bits 0–4 at byte 0x5b: None is raw 0 and the remaining menu choices map to raw 8–31. SA geometry uses bytes 0x51–0x54; ST Horz Start, Vert Start, Horz End, and Vert End use bytes 0x56–0x59 in 0.5% units. Writes preserve other graticule fields.");
  panel.append(grid);
}

function renderAudioMeters(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Audio Meter Groups");
  const config = device.configuration?.audio_meters || {};
  const onOffLabels = ["Off", "On"];
  const onOffValues = [0, 1];
  for (const [index, enabled] of (config.groups_enabled || []).entries()) {
    audioMeterSelectField(grid, `Group ${index + 1}`, `hx-audio-meter-group-${index + 1}`,
      onOffLabels, onOffValues, Number(Boolean(enabled)), device, `group_${index + 1}`,
      `MD-HX Audio Meter Group ${index + 1}`);
  }
  audioMeterSelectField(grid, "Show Scale", "hx-audio-meter-scale", onOffLabels, onOffValues,
    Number(Boolean(config.scale_enabled)), device, "scale", "MD-HX Audio Meter scale");
  heading(grid, "Meter Display");
  const selectCode = (label, id, options, code, setting, success, codes = null) => {
    const values = codes || options.map((_, index) => index);
    audioMeterSelectField(grid, label, id, options, values, code, device, setting, success);
  };
  selectCode("Style", "hx-audio-meter-style", config.style_options || [], config.style_code,
    "style", "MD-HX Audio Meter style");
  selectCode("Combination", "hx-audio-meter-combination", config.combination_options || [], config.combination_code,
    "combination", "MD-HX Audio Meter combination");
  selectCode("Transparency", "hx-audio-meter-transparency", ["0%", "25%", "50%"], config.transparency_code,
    "transparency", "MD-HX Audio Meter transparency", [3, 2, 1]);
  selectCode("Bar Scale", "hx-audio-meter-bar-scale", config.bar_scale_options || [], config.bar_scale_code,
    "bar_scale", "MD-HX Audio Meter bar scale");
  selectCode("Bar Ballistics", "hx-audio-meter-bar-ballistics", config.ballistics_options || [], config.bar_ballistics_code,
    "bar_ballistics", "MD-HX Audio Meter bar ballistics");
  selectCode("Float Ballistics", "hx-audio-meter-float-ballistics", config.ballistics_options || [], config.float_ballistics_code,
    "float_ballistics", "MD-HX Audio Meter float ballistics");
  selectCode("Reference Level", "hx-audio-meter-reference-level", config.reference_level_options || [], config.reference_level_code,
    "reference_level", "MD-HX Audio Meter reference level");
  heading(grid, "Meter Geometry and Thresholds");
  audioMeterNumberField(grid, "Yellow Start (dBFS)", "hx-audio-meter-yellow-start", config.yellow_start_dbfs,
    -100, 0, 0.5, device, "yellow_start_dbfs", "MD-HX yellow threshold");
  audioMeterNumberField(grid, "Green Start (dBFS)", "hx-audio-meter-green-start", config.green_start_dbfs,
    -100, 0, 0.5, device, "green_start_dbfs", "MD-HX green threshold");
  selectCode("Bar Thickness", "hx-audio-meter-bar-thickness", Array.from({length: 12}, (_, i) => String((i + 1) * 2)),
    config.bar_thickness, "bar_thickness", "MD-HX bar thickness",
    Array.from({length: 12}, (_, i) => (i + 1) * 2));
  audioMeterNumberField(grid, "Margin (%)", "hx-audio-meter-margin", config.margin_percent,
    0, 25, 0.5, device, "margin_percent", "MD-HX meter margin");
  note(grid, "Thresholds and margin can be set in half steps.");
  panel.append(grid);
}

function renderTextOverlays(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Text Overlay");
  const config = device.configuration || {};
  const inputFormatOptions = config.input_format_overlay_options || [];
  if (inputFormatOptions.length) selectField(grid, "Input Format Status", "hx-input-format-overlay", inputFormatOptions,
    config.input_format_overlay_code, device,
    "/api/hx/input-format-overlay", "code", "MD-HX input-format overlay");
  const inputForegroundOptions = config.input_format_foreground_options || [];
  if (inputForegroundOptions.length) selectField(grid, "Input Format Foreground Colour", "hx-input-format-foreground", inputForegroundOptions,
    config.input_format_foreground_code, device,
    "/api/hx/input-format-foreground", "code", "MD-HX input-format foreground colour");
  const inputBackgroundOptions = config.input_format_background_options || [];
  if (inputBackgroundOptions.length) {
    const menuCodeAvailable = Number.isInteger(config.input_format_background_option_code);
    const options = menuCodeAvailable ? inputBackgroundOptions : inputBackgroundOptions.slice(0, LEGACY_BACKGROUND_CODES.length);
    selectField(grid, "Input Format Background Colour", "hx-input-format-background", options,
      backgroundMenuIndex(config, "input_format_background_option_code", "input_format_background_code"), device,
      "/api/hx/input-format-background", "code", "MD-HX input-format background colour", {},
      menuCodeAvailable ? null : LEGACY_BACKGROUND_CODES);
  }
  selectField(grid, "Text Overlay Enable", "hx-umd-enabled", ["Off", "On"],
    Number(Boolean(config.umd_enabled)), device,
    "/api/hx/umd-enabled", "enabled", "MD-HX text overlay enable");
  textInputField(grid, "UMD Text (up to 16 characters)", "hx-umd-text", config.umd_text, device,
    "/api/hx/umd-text", "MD-HX UMD text");
  const diagnostics = umdDiagnostics(config);
  field(grid, "Stored UMD Bytes (0xc0–0xcf)", diagnostics.bytes);
  field(grid, "Stored UMD Escaped Text", diagnostics.text);
  const foregroundOptions = config.umd_foreground_options || [];
  selectField(grid, "Text Foreground Colour", "hx-umd-foreground", foregroundOptions,
    config.umd_foreground_code, device,
    "/api/hx/umd-foreground", "code", "MD-HX UMD foreground colour");
  const backgroundOptions = config.umd_background_options || [];
  const menuCodeAvailable = Number.isInteger(config.umd_background_option_code);
  const options = menuCodeAvailable ? backgroundOptions : backgroundOptions.slice(0, LEGACY_BACKGROUND_CODES.length);
  selectField(grid, "Text Background Colour", "hx-umd-background", options,
    backgroundMenuIndex(config, "umd_background_option_code", "umd_background_code"), device,
    "/api/hx/umd-background", "code", "MD-HX UMD background colour", {},
    menuCodeAvailable ? null : LEGACY_BACKGROUND_CODES);
  const noSignalColors = config.no_signal_color_options || [];
  selectField(grid, "No Signal Foreground Colour", "hx-no-signal-foreground", noSignalColors,
    config.no_signal_foreground_code, device,
    "/api/hx/no-signal-foreground", "code", "MD-HX No Signal foreground colour");
  selectField(grid, "No Signal Background Colour", "hx-no-signal-background", noSignalColors,
    config.no_signal_background_code, device,
    "/api/hx/no-signal-background", "code", "MD-HX No Signal background colour");
  note(grid, "The editor accepts up to 16 printable ASCII characters. Stored bytes and escaped text are shown above. A front-panel test confirmed that NUL (\\x00) stops the rendered overlay while later bytes remain stored; each write is checked with a fresh register readback.");
  panel.append(grid);
}

function renderUnmapped(panel, name) {
  const box = element("div", "empty");
  box.append(element("h2", "", name));
  box.append(element("p", "", "This MD-HX hardware menu is listed in the operating manual, but its register fields are not yet mapped from the public manual and the open-source decimctl layout. Controls will appear here as those mappings are established."));
  panel.append(box);
}

function renderOffline(panel, device) {
  const box = element("div", "empty");
  box.append(element("h2", "", `${device.model} is offline`));
  box.append(element("p", "", device.error || "The USB status read did not complete."));
  if (device.last_seen_at) box.append(element("p", "", `Last seen: ${new Date(device.last_seen_at).toLocaleTimeString()}`));
  panel.append(box);
}

function render() {
  if (mvRenderBlocked()) return;
  const mvFocus = mvFocusBeforeRender();
  const devices = state.snapshot?.devices || [];
  byId("device-count").textContent = String(devices.length);
  if (!devices.some(d => d.serial === state.serial)) state.serial = devices[0]?.serial || null;
  const select = byId("device-select");
  select.replaceChildren();
  if (!devices.length) select.append(new Option("No devices found", ""));
  for (const device of devices) select.append(new Option(`${device.model} (${device.serial})${device.online ? "" : " — Offline"}`, device.serial));
  if (state.serial) select.value = state.serial;
  const device = currentDevice();
  const tabs = byId("tabs");
  tabs.replaceChildren();
  const names = isMultiviewer(device) ? MV_TABS : device?.model === "MD-HX" ? HX_TABS : LX_TABS;
  if (!names.includes(state.tab)) state.tab = "Status";
  for (const name of names) {
    const button = element("button", "", name);
    button.type = "button";
    button.setAttribute("aria-selected", String(state.tab === name));
    button.onclick = () => { state.tab = name; render(); };
    tabs.append(button);
  }
  const panel = byId("panel");
  panel.replaceChildren();
  if (!device) renderUnmapped(panel, "No USB devices found");
  else if (!device.online) renderOffline(panel, device);
  else if (state.tab === "Status") renderStatus(panel, device);
  else if (state.tab === "Control") renderControl(panel, device);
  else if (state.tab === "Multiview") renderMultiview(panel, device);
  else if (state.tab === "Scaling/TPG") renderScaling(panel, device);
  else if (state.tab === "Aspect") renderAspect(panel, device);
  else if (state.tab === "Audio") renderAudio(panel, device);
  else if (state.tab === "Audio Meters") renderAudioMeters(panel, device);
  else if (state.tab === "Graticules") renderGraticules(panel, device);
  else if (state.tab === "Text Overlays") renderTextOverlays(panel, device);
  else if (state.tab === "Setup") renderSetup(panel, device);
  else renderUnmapped(panel, state.tab);
  const online = devices.filter(item => item.online).length;
  byId("read-state").textContent = state.snapshot?.discovery_error ? `USB discovery error: ${state.snapshot.discovery_error}` : state.snapshot?.source === "fixture" ? "Fixture preview" : !devices.length ? "No Decimator devices detected" : online < devices.length ? `${online} of ${devices.length} devices online` : "Read";
  byId("sample-time").textContent = state.snapshot?.sampled_at ? `Sampled ${new Date(state.snapshot.sampled_at).toLocaleTimeString()}` : "";
  mvAfterRender(mvFocus);
}

async function refresh() {
  if (state.writing) return;
  try {
    const response = await apiFetch("/api/status", { cache: "no-store" });
    if (response.status === 401) throw new Error("Network access passphrase required or rejected; enter it above and save for this session.");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const snapshot = await response.json();
    if (state.writing) return;
    state.snapshot = snapshot;
    // Do not rebuild the controls while the user is editing or choosing a
    // native menu option. The status poll would otherwise replace
    // focused text fields and dismiss dropdowns before the user can finish.
    if (state.openSelectMenu || document.activeElement?.matches(EDITABLE_SELECTOR)) return;
    render();
  } catch (error) {
    byId("read-state").textContent = `Connection error: ${error.message}`;
  }
}

byId("device-select").addEventListener("change", event => { state.serial = event.target.value; state.tab = "Status"; render(); });
byId("api-token").value = sessionStorage.getItem("decimator-net-api-token") || "";
byId("save-api-token").addEventListener("click", () => {
  const token = byId("api-token").value;
  if (token) sessionStorage.setItem("decimator-net-api-token", token);
  else sessionStorage.removeItem("decimator-net-api-token");
  refresh();
});
byId("clear-api-token").addEventListener("click", () => {
  sessionStorage.removeItem("decimator-net-api-token");
  byId("api-token").value = "";
  refresh();
});
document.addEventListener("focusout", event => {
  if (event.target?.matches(EDITABLE_SELECTOR) && !state.writing) setTimeout(() => {
    if (!state.openSelectMenu && !state.writing && !document.activeElement?.matches(EDITABLE_SELECTOR)) render();
  }, 250);
});
document.addEventListener("pointerdown", event => {
  state.openSelectMenu = event.target?.matches("select.editable-select") ? event.target : null;
});
document.addEventListener("change", event => {
  if (event.target === state.openSelectMenu) state.openSelectMenu = null;
});
document.addEventListener("keydown", event => {
  if (event.target === state.openSelectMenu && ["Escape", "Enter", "Tab"].includes(event.key)) {
    state.openSelectMenu = null;
  } else if (event.target?.matches("select.editable-select") && ["ArrowDown", "ArrowUp", " ", "Enter"].includes(event.key)) {
    state.openSelectMenu = event.target;
  }
});
// Multiview page: hold back re-rendering between press and release, and run
// the drag-to-swap gesture on the stage.
document.addEventListener("pointerdown", event => {
  if (event.target?.closest?.(".mv-root") && !event.target.matches(EDITABLE_SELECTOR) && !event.target.closest("button:disabled")) {
    mvPointer.ids.add(event.pointerId);
    mvPointer.lastEvent = Date.now();
  }
}, true);
document.addEventListener("pointermove", event => {
  if (mvPointer.ids.has(event.pointerId)) mvPointer.lastEvent = Date.now();
  // A mouse that moves with no button held has been released somewhere the
  // page did not see; do not stay blocked.
  if (mvPointer.ids.size && event.pointerType === "mouse" && event.buttons === 0) { mvSwap = null; mvClearSwapMarks(); setTimeout(mvRelease, 0); return; }
  if (!mvSwap || event.pointerId !== mvSwap.pointerId) return;
  if (!mvSwap.active && Math.hypot(event.clientX - mvSwap.x, event.clientY - mvSwap.y) < 8) return;
  mvSwap.active = true;
  const over = document.elementFromPoint(event.clientX, event.clientY)?.closest?.(".mv-tile");
  const target = over ? Number(over.dataset.window) : null;
  mvSwap.target = target && target !== mvSwap.from ? target : null;
  mvClearSwapMarks();
  document.querySelector(`.mv-tile[data-window="${mvSwap.from}"]`)?.classList.add("mv-drag-source");
  if (mvSwap.target) over.classList.add("mv-drop-target");
  const hint = byId("mv-swap-hint");
  if (hint) hint.textContent = mvSwap.target
    ? `Release to swap the inputs of window ${mvSwap.from} and window ${mvSwap.target}.`
    : `Dragging window ${mvSwap.from}: drop it on another window to swap their inputs.`;
}, true);
for (const type of ["pointerup", "pointercancel"]) {
  window.addEventListener(type, event => {
    const swap = mvSwap && event.pointerId === mvSwap.pointerId ? mvSwap : null;
    if (swap) {
      mvSwap = null;
      mvClearSwapMarks();
      if (swap.active) {
        // The release that ends a drag must not also count as a click.
        mvSuppressClick = true;
        setTimeout(() => { mvSuppressClick = false; }, 0);
        const device = currentDevice();
        if (type === "pointerup" && swap.target && device?.serial === swap.serial) mvSwapInputs(device, swap.from, swap.target);
      }
    }
    // Release after the click that follows pointerup has been delivered.
    if (mvPointer.ids.has(event.pointerId)) setTimeout(() => mvRelease(event.pointerId), 0);
  }, true);
}
window.addEventListener("blur", () => { mvSwap = null; mvClearSwapMarks(); mvRelease(); });
document.addEventListener("keydown", event => {
  if (event.key === " " && event.target?.matches?.(".mv-root button")) mvPointer.keyHeld = true;
}, true);
document.addEventListener("keyup", event => {
  if (event.key === " " && mvPointer.keyHeld) setTimeout(() => { mvPointer.keyHeld = false; mvRelease(-1); }, 0);
}, true);
window.addEventListener("storage", event => {
  if (event.key === null || event.key === MV_DESIGN_STORAGE_KEY) mvDesignCache = null;
});
refresh();
setInterval(refresh, STATUS_REFRESH_INTERVAL_MS);
