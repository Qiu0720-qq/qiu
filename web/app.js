const serverBadge = document.getElementById("serverBadge");
const serverTime = document.getElementById("serverTime");
const onlineCount = document.getElementById("onlineCount");
const deviceCount = document.getElementById("deviceCount");
const deviceList = document.getElementById("deviceList");
const rtkState = document.getElementById("rtkState");
const rtkAuthState = document.getElementById("rtkAuthState");
const rtkStatusNote = document.getElementById("rtkStatusNote");
const tsState = document.getElementById("tsState");
const tsStatusNote = document.getElementById("tsStatusNote");
const tsControlNote = document.getElementById("tsControlNote");
const tsCommandResponse = document.getElementById("tsCommandResponse");
const tsResponseAscii = document.getElementById("tsResponseAscii");
const tsResponseHex = document.getElementById("tsResponseHex");
const atrHorizontalAngle = document.getElementById("atrHorizontalAngle");
const atrVerticalAngle = document.getElementById("atrVerticalAngle");
const psCenterHz = document.getElementById("psCenterHz");
const psCenterV = document.getElementById("psCenterV");
const psRangeHz = document.getElementById("psRangeHz");
const psRangeV = document.getElementById("psRangeV");
const tsActionStatusGrid = document.getElementById("tsActionStatusGrid");
const rtkFields = document.getElementById("rtkFields");
const tsFields = document.getElementById("tsFields");
const rtkRaw = document.getElementById("rtkRaw");
const logList = document.getElementById("logList");
const logHint = document.getElementById("logHint");
const summaryCards = document.getElementById("summaryCards");
const reloadConfigBtn = document.getElementById("reloadConfigBtn");

// Saved ATR parameters (degrees + radians), populated by ATR Setting modal Save
let atrSavedParams = null;
// Saved PS Window parameters (degrees), populated by PS Setting modal Save
let psSavedParams = null;
// Local UI status for each tracked feature: "idle" | "ok" | "running" | "failed"
let atrLocalStatus = "idle";
let psWindowLocalStatus = "idle";
let trackingLocalStatus = "idle";
let latestSnapshot = null;

function formatValue(value) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "number") {
    return Number.isInteger(value) ? `${value}` : value.toFixed(4);
  }
  if (typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }
  return `${value}`;
}

function degreesToRadians(degrees) {
  return degrees * (Math.PI / 180);
}

function parseAngleDegree(input) {
  if (!input || typeof input !== "string") {
    throw new Error("invalid angle input: empty");
  }
  const cleaned = input.trim().replace(/°$/, "");
  const value = parseFloat(cleaned);
  if (isNaN(value)) {
    throw new Error(`invalid angle input: "${input}" cannot be converted to number`);
  }
  return value;
}

function setStatusPill(element, state, label = null) {
  const resolved = state || "disconnected";
  element.textContent = label || resolved;
  element.className = `status-pill ${resolved.replace("_", "-")}`;
}

function createField(label, value) {
  const item = document.createElement("div");
  item.className = "field-item";
  item.innerHTML = `<span>${label}</span><strong>${formatValue(value)}</strong>`;
  return item;
}

function createScrollField(label, value) {
  const formatted = formatValue(value);
  const item = document.createElement("div");
  item.className = "field-item scroll-field";
  item.innerHTML = `<span>${label}</span><div class="scroll-wrapper"><strong title="${formatted.replace(/"/g, '&quot;')}">${formatted}</strong></div>`;
  requestAnimationFrame(() => {
    const wrapper = item.querySelector(".scroll-wrapper");
    const strong = item.querySelector("strong");
    if (strong && wrapper && strong.scrollWidth > wrapper.clientWidth) {
      wrapper.style.setProperty("--scroll-distance", `-${strong.scrollWidth - wrapper.clientWidth}px`);
      wrapper.classList.add("is-overflowing");
    }
  });
  return item;
}

// Creates a field-item showing a status value with optional sub-rows like "Hz: 30°"
function createStatusField(label, status, subRows) {
  const item = document.createElement("div");
  item.className = "field-item";
  const subHtml = (subRows || []).map(([k, v]) =>
    `<div class="status-sub-row"><span class="status-sub-key">${k}:</span> <span class="status-sub-val">${v}</span></div>`
  ).join("");
  item.innerHTML = `<span>${label}</span><strong>${formatValue(status)}</strong>${subHtml}`;
  return item;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok || !payload.success) {
    throw new Error(payload.message || `Request failed: ${response.status}`);
  }
  return payload.data;
}

function findFirstDeviceByType(type) {
  return (latestSnapshot?.devices || []).find((device) => device.type === type) || null;
}

function describeDeviceEndpoint(device) {
  if (!device) {
    return "-";
  }
  if (device.protocol === "bluetooth_serial" || device.protocol === "serial") {
    return `${device.com_port || "COM?"} @ ${formatValue(device.baudrate)} baud`;
  }
  return `${device.ip}:${device.port}`;
}

function renderDeviceList(devices) {
  deviceCount.textContent = `${devices.length} devices`;
  deviceList.innerHTML = "";

  for (const device of devices) {
    const state = device.type === "total_station"
      ? device.transport_status || "disconnected"
      : device.data_link_status || device.connection_state || "disconnected";
    const item = document.createElement("article");
    item.className = "device-item";
    item.innerHTML = `
      <div class="device-title">
        <div>
          <h3>${device.name}</h3>
          <p>${device.id}</p>
        </div>
        <span class="status-pill ${state.replace("_", "-")}">${state}</span>
      </div>
      <div class="device-meta">Protocol: ${device.protocol}</div>
      <div class="device-meta">Endpoint: ${describeDeviceEndpoint(device)}</div>
      <div class="device-meta">Last Seen: ${formatValue(device.last_seen)}</div>
      <div class="device-meta">Last Error: ${formatValue(device.last_error)}</div>
      ${
        device.type === "rtk"
          ? `<div class="device-meta">Auth: ${formatValue(device.auth_status)}</div>
             <div class="device-meta">Auth Note: ${formatValue(device.auth_message)}</div>`
          : `<div class="device-meta">TCP: ${formatValue(device.transport_status)}</div>
             <div class="device-meta">Protocol: ${formatValue(device.protocol_status)}</div>
             <div class="device-meta">Tracking: ${formatValue(device.tracking_status)}</div>
             <div class="device-meta">ATR: ${formatValue(device.atr_status)}</div>
             <div class="device-meta">Power Search: ${formatValue(device.power_search_status)}</div>
             <div class="device-meta">PS Window: ${formatValue(device.ps_window_status)}</div>
             <div class="device-meta">Last Command: ${formatValue(device.last_command_sent)}</div>
             <div class="device-meta">Last RC: ${formatValue(device.last_rc)}</div>
             <div class="device-meta">RC Explanation: ${formatValue(device.last_rc_message)}</div>`
      }
    `;
    deviceList.appendChild(item);
  }
}

function renderSummaryCards(snapshot) {
  const cards = [
    {
      label: "RTK Status",
      value: findFirstDeviceByType("rtk")?.data_link_status || "disconnected",
    },
    {
      label: "RTK Auth",
      value: findFirstDeviceByType("rtk")?.auth_status || "pending",
    },
    {
      label: "TS TCP",
      value: findFirstDeviceByType("total_station")?.transport_status || "disconnected",
    },
    {
      label: "TS Protocol",
      value: findFirstDeviceByType("total_station")?.protocol_status || "idle",
    },
    {
      label: "TS RC",
      value: findFirstDeviceByType("total_station")?.last_rc,
    },
    {
      label: "Latest GNSS Timestamp",
      value: snapshot.latest_observations?.rtk?.parsed_data?.timestamp || snapshot.latest_observations?.rtk?.timestamp,
    },
    {
      label: "Latest TS Timestamp",
      value: findFirstDeviceByType("total_station")?.last_seen,
    },
  ];

  summaryCards.innerHTML = "";
  for (const card of cards) {
    const node = document.createElement("div");
    node.className = "summary-card";
    node.innerHTML = `<span>${card.label}</span><strong>${formatValue(card.value)}</strong>`;
    summaryCards.appendChild(node);
  }
}

function renderRtkCard(observation) {
  const parsed = observation?.parsed_data || {};
  const rtkDevice = findFirstDeviceByType("rtk");
  const dataLinkStatus = rtkDevice?.data_link_status || rtkDevice?.connection_state || "disconnected";
  const authStatus = rtkDevice?.auth_status || parsed.auth_status || "not_started";
  const authMessage = rtkDevice?.auth_message || parsed.auth_message || "Waiting for RTK auth state...";
  setStatusPill(rtkState, dataLinkStatus, `Data Link ${dataLinkStatus}`);
  setStatusPill(rtkAuthState, authStatus, `Auth ${authStatus}`);
  rtkStatusNote.textContent = authMessage;
  rtkFields.innerHTML = "";
  const rows = [
    ["Data Link Status", dataLinkStatus],
    ["Auth Status", authStatus],
    ["Latitude", parsed.latitude],
    ["Longitude", parsed.longitude],
    ["Altitude", parsed.ellipsoidal_height ?? parsed.altitude],
    ["Fix Type", parsed.fix_type],
    ["Satellites", parsed.num_satellites],
    ["HDOP", parsed.hdop],
    ["PDOP", parsed.pdop],
    ["VDOP", parsed.vdop],
    ["Sat In View", parsed.satellites_in_view],
    ["Fix Mode", parsed.fix_mode],
    ["Version", parsed.version_info?.raw],
    ["DevInfo", parsed.device_info?.raw],
    ["Quality", parsed.quality],
  ];
  rows.forEach(([label, value]) => rtkFields.appendChild(createField(label, value)));
  rtkRaw.textContent = observation?.raw_message || "Waiting for RTK data...";
}

function renderTsCard() {
  const tsDevice = findFirstDeviceByType("total_station");
  const transportStatus = tsDevice?.transport_status || "disconnected";
  const protocolStatus = tsDevice?.protocol_status || "idle";
  setStatusPill(tsState, transportStatus, `TCP ${transportStatus}`);
  tsStatusNote.textContent =
    transportStatus === "connected" && protocolStatus === "timeout"
      ? "TCP connected, command timeout / no RTS response."
      : transportStatus === "connected" && protocolStatus === "waiting_response"
        ? "TCP connected, waiting for RTS response."
        : transportStatus === "connected" && protocolStatus === "parse_error"
          ? `TCP connected, RTS parse error. Last error: ${formatValue(tsDevice?.last_error)}`
          : transportStatus === "connected" && protocolStatus === "ok"
            ? "TCP connected, RTS response received."
            : transportStatus === "listening"
              ? "RTS server listening, waiting for total station client."
              : transportStatus === "connecting"
                ? "Connecting to total station TCP server..."
                : "Total station TCP disconnected.";

  tsFields.innerHTML = "";

  // Override statuses based on local UI state (idle/ok/running/failed)
  const trackingStatus = trackingLocalStatus;
  const atrStatus = atrLocalStatus;
  const psWindowStatus = psWindowLocalStatus;

  const atrSubRows = atrSavedParams
    ? [["Hz", `${(atrSavedParams.hzDeg ?? 0).toFixed(2)}°`], ["V", `${(atrSavedParams.vDeg ?? 0).toFixed(2)}°`]]
    : null;
  const psSubRows = psSavedParams
    ? [
        ["cHz", `${psSavedParams.centerHz.toFixed(2)}°`],
        ["cV",  `${psSavedParams.centerV.toFixed(2)}°`],
        ["rHz", `${psSavedParams.rangeHz.toFixed(2)}°`],
        ["rV",  `${psSavedParams.rangeV.toFixed(2)}°`],
      ]
    : null;

  const rows = [
    ["Transport Status", transportStatus, null],
    ["Protocol Status", protocolStatus, null],
    ["Tracking Status", trackingStatus, null],
    ["ATR Status", atrStatus, atrSubRows],
    ["Power Search Status", tsDevice?.power_search_status, null],
    ["PS Window Status", psWindowStatus, psSubRows],
    ["IP", tsDevice?.ip, null],
    ["Port", tsDevice?.port, null],
    ["Last Seen", tsDevice?.last_seen, null],
    ["Last Error", tsDevice?.last_error, null],
    ["Last Command Sent", tsDevice?.last_command_sent, null],
    ["Last RC Code", tsDevice?.last_rc, null],
    ["RC Explanation", tsDevice?.last_rc_message, null],
  ];
  const longTextLabels = new Set(["Last Error", "Last Command Sent", "RC Explanation"]);
  rows.forEach(([label, value, subRows]) => {
    if (longTextLabels.has(label)) {
      tsFields.appendChild(createScrollField(label, value));
    } else {
      tsFields.appendChild(createStatusField(label, value, subRows));
    }
  });

  tsResponseAscii.textContent = tsDevice?.last_response_ascii || "Waiting for RTS response...";
  tsResponseHex.textContent = tsDevice?.last_response_hex || "Waiting for RTS response...";
  renderTsActionStatusGrid(tsDevice);
}

function renderLogs(logs) {
  logList.innerHTML = "";
  for (const log of logs || []) {
    const level = (log.level || "INFO").toLowerCase();
    const item = document.createElement("div");
    item.className = `log-item ${level}`;
    item.innerHTML = `
      <div class="log-meta">${formatValue(log.timestamp)} - ${formatValue(log.level)}${log.device_id ? ` - ${log.device_id}` : ""}</div>
      <div class="log-message">${formatValue(log.message)}</div>
    `;
    logList.appendChild(item);
  }
}

function renderTsCommandResult(result) {
  tsCommandResponse.textContent = JSON.stringify(result, null, 2);
}

function renderTsActionStatusGrid(tsDevice) {
  tsActionStatusGrid.innerHTML = "";
  const rows = [
    ["transport_status", tsDevice?.transport_status || "disconnected"],
    ["protocol_status", tsDevice?.protocol_status || "idle"],
    ["tracking_status", trackingLocalStatus],
    ["atr_status", atrLocalStatus],
    ["power_search_status", tsDevice?.power_search_status || "idle"],
    ["ps_window_status", psWindowLocalStatus],
  ];
  rows.forEach(([label, value]) => tsActionStatusGrid.appendChild(createField(label, value)));
}

function renderSnapshot(snapshot) {
  latestSnapshot = snapshot;
  window._latestSnapshotRef = snapshot;   // shared with measurePoint.js
  document.dispatchEvent(new CustomEvent('snapshotUpdated', { detail: snapshot }));
  setStatusPill(serverBadge, "connected", "Running");
  serverTime.textContent = formatValue(snapshot.server_time);
  onlineCount.textContent = `${snapshot.online_device_count || 0} / ${snapshot.device_count || 0}`;
  renderDeviceList(snapshot.devices || []);
  renderSummaryCards(snapshot);
  renderRtkCard(snapshot.latest_observations?.rtk || null);
  renderTsCard();
  renderLogs(snapshot.recent_logs || []);
}

async function refreshStatus() {
  try {
    const status = await api("/status");
    renderSnapshot(status);
  } catch (error) {
    setStatusPill(serverBadge, "error", "Offline");
    logHint.textContent = error.message;
  }
}

async function commandDevice(device, action) {
  if (!device) {
    alert("Target device is not configured.");
    return;
  }
  try {
    await api(`/devices/${device.id}/${action}`, { method: "POST" });
    await refreshStatus();
  } catch (error) {
    alert(error.message);
  }
}

async function sendTsCommand(command, timeout = 5) {
  const tsDevice = findFirstDeviceByType("total_station");
  if (!tsDevice) {
    alert("Total station device is not configured.");
    return;
  }
  try {
    const result = await api(`/devices/${tsDevice.id}/send-command`, {
      method: "POST",
      body: JSON.stringify({ command, timeout, await_response: true }),
    });
    renderTsCommandResult(result);
    tsControlNote.textContent = `Command sent: ${command.trim()}`;
    await refreshStatus();
  } catch (error) {
    tsCommandResponse.textContent = error.message;
    tsControlNote.textContent = error.message;
    alert(error.message);
  }
}

async function invokeTsAction(path, payload, fallbackNote) {
  const tsDevice = findFirstDeviceByType("total_station");
  if (!tsDevice) {
    alert("Total station device is not configured.");
    return;
  }
  try {
    const result = await api(`/devices/${tsDevice.id}/${path}`, {
      method: "POST",
      body: JSON.stringify(payload || {}),
    });
    renderTsCommandResult(result);
    tsControlNote.textContent = result?.ui_status || fallbackNote || "RTS action completed.";
    await refreshStatus();
  } catch (error) {
    tsCommandResponse.textContent = error.message;
    tsControlNote.textContent = error.message;
    alert(error.message);
  }
}

async function handleControlClick(event) {
  const button = event.target.closest("button[data-command]");
  if (!button) {
    return;
  }

  const rtkDevice = findFirstDeviceByType("rtk");
  const tsDevice = findFirstDeviceByType("total_station");
  const command = button.dataset.command;

  if (command === "connect-rtk") {
    await commandDevice(rtkDevice, "connect");
  } else if (command === "disconnect-rtk") {
    await commandDevice(rtkDevice, "disconnect");
  } else if (command === "connect-ts") {
    await commandDevice(tsDevice, "connect");
  } else if (command === "disconnect-ts") {
    await commandDevice(tsDevice, "disconnect");
  } else if (command === "ts-change-face") {
    await invokeTsAction("change-face", {}, "face changed");
  } else if (command === "ts-lock-in-track") {
    const _ltDevice = findFirstDeviceByType("total_station");
    if (!_ltDevice) { tsControlNote.textContent = "Total station not configured."; return; }
    trackingLocalStatus = "running";
    try {
      const _ltResult = await api(`/devices/${_ltDevice.id}/lock-in-track`, { method: "POST", body: JSON.stringify({}) });
      renderTsCommandResult(_ltResult);
      tsControlNote.textContent = _ltResult?.ui_status || "tracking";
      trackingLocalStatus = "ok";
      await refreshStatus();
    } catch (_ltErr) {
      tsCommandResponse.textContent = _ltErr.message;
      tsControlNote.textContent = _ltErr.message;
      trackingLocalStatus = "failed";
      alert(_ltErr.message);
    }
  } else if (command === "ts-power-search") {
    await invokeTsAction("power-search", {}, "power search running");
  } else if (command === "ts-atr-search") {
    if (!atrSavedParams) {
      alert("Please open ATR Setting and save angle parameters first.");
      return;
    }
    const _atrDevice = findFirstDeviceByType("total_station");
    if (!_atrDevice) { tsControlNote.textContent = "Total station not configured."; return; }
    atrLocalStatus = "running";
    try {
      const _atrCmd = `%R1Q,9029:${atrSavedParams.hzRad},${atrSavedParams.vRad},0\r\n`;
      const _atrResult = await api(`/devices/${_atrDevice.id}/send-command`, {
        method: "POST",
        body: JSON.stringify({ command: _atrCmd, timeout: 5, await_response: true }),
      });
      renderTsCommandResult(_atrResult);
      tsControlNote.textContent = `ATR Search sent`;
      atrLocalStatus = "ok";
      await refreshStatus();
    } catch (_atrErr) {
      tsCommandResponse.textContent = _atrErr.message;
      tsControlNote.textContent = `ATR error: ${_atrErr.message}`;
      atrLocalStatus = "failed";
    }
  } else if (command === "ts-set-ps-window") {
    // now handled by modal btnPsSave
  } else if (command === "ts-execute-ps") {
    const _psDevice = findFirstDeviceByType("total_station");
    if (!_psDevice) { tsControlNote.textContent = "Total station not configured."; return; }
    psWindowLocalStatus = "running";
    try {
      const _psResult = await api(`/devices/${_psDevice.id}/ps-execute`, { method: "POST", body: JSON.stringify({}) });
      renderTsCommandResult(_psResult);
      tsControlNote.textContent = _psResult?.ui_status || "ps execution started";
      psWindowLocalStatus = "ok";
      await refreshStatus();
    } catch (_psErr) {
      tsCommandResponse.textContent = _psErr.message;
      tsControlNote.textContent = _psErr.message;
      psWindowLocalStatus = "failed";
      alert(_psErr.message);
    }
  }
}

async function reloadConfig() {
  try {
    await api("/config/reload", { method: "POST" });
    await refreshStatus();
  } catch (error) {
    alert(error.message);
  }
}

function connectWebSocket() {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${window.location.host}/ws/realtime`);

  socket.onopen = () => {
    logHint.textContent = "WebSocket live";
  };

  socket.onmessage = (message) => {
    const payload = JSON.parse(message.data);
    if (payload.event === "snapshot") {
      renderSnapshot(payload.data);
    }
  };

  socket.onclose = () => {
    setStatusPill(serverBadge, "error", "WS Closed");
    logHint.textContent = "WebSocket reconnecting...";
    setTimeout(connectWebSocket, 2000);
  };

  socket.onerror = () => {
    logHint.textContent = "WebSocket error";
  };
}

document.body.addEventListener("click", handleControlClick);
reloadConfigBtn.addEventListener("click", reloadConfig);

// --- Modal helpers ---
const modalAtr = document.getElementById("modalAtr");
const modalPs = document.getElementById("modalPs");

function openModal(modal) { modal.classList.add("modal-open"); }
function closeModal(modal) { modal.classList.remove("modal-open"); }

document.getElementById("btnAtrSetting").addEventListener("click", () => openModal(modalAtr));
document.getElementById("btnPsSetting").addEventListener("click", () => openModal(modalPs));

document.getElementById("btnAtrSave").addEventListener("click", () => {
  try {
    const hzDeg = parseAngleDegree(atrHorizontalAngle.value);
    const vDeg = parseAngleDegree(atrVerticalAngle.value);
    atrSavedParams = { hzDeg, vDeg, hzRad: degreesToRadians(hzDeg), vRad: degreesToRadians(vDeg) };
    atrLocalStatus = "ok";
    closeModal(modalAtr);
    tsControlNote.textContent = `ATR params saved: Hz=${hzDeg}° (${atrSavedParams.hzRad.toFixed(6)} rad), V=${vDeg}° (${atrSavedParams.vRad.toFixed(6)} rad)`;
    renderTsCard();
  } catch (error) {
    alert(`ATR Setting error: ${error.message}`);
  }
});

document.getElementById("btnPsSave").addEventListener("click", async () => {
  try {
    const centerHz = parseAngleDegree(psCenterHz.value);
    const centerV = parseAngleDegree(psCenterV.value);
    const rangeHz = parseAngleDegree(psRangeHz.value);
    const rangeV = parseAngleDegree(psRangeV.value);
    await invokeTsAction(
      "ps-window-v2",
      {
        center_hz_deg: centerHz,
        center_v_deg: centerV,
        range_hz_deg: rangeHz,
        range_v_deg: rangeV,
        center_hz_rad: degreesToRadians(centerHz),
        center_v_rad: degreesToRadians(centerV),
        range_hz_rad: degreesToRadians(rangeHz),
        range_v_rad: degreesToRadians(rangeV),
      },
      "ps window configured",
    );
    psSavedParams = { centerHz, centerV, rangeHz, rangeV };
    psWindowLocalStatus = "ok";
    closeModal(modalPs);
    renderTsCard();
  } catch (error) {
    alert(`PS Window settings error: ${error.message}`);
    tsControlNote.textContent = error.message;
  }
});

// Close modal via Cancel / X buttons and backdrop click
document.body.addEventListener("click", (e) => {
  const closeBtn = e.target.closest("[data-modal-close]");
  if (closeBtn) {
    const modal = document.getElementById(closeBtn.dataset.modalClose);
    if (modal) closeModal(modal);
    return;
  }
  if (e.target.classList.contains("modal-overlay")) {
    closeModal(e.target);
  }
});

// ESC key closes any open modal
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  [modalAtr, modalPs, document.getElementById("modalCalib"), document.getElementById("modalProjectCRS")].forEach((m) => { if (m?.classList.contains("modal-open")) closeModal(m); });
});

refreshStatus();
connectWebSocket();

// ── Station Setup ──────────────────────────────────────────────────────────
const btnRtkCapture    = document.getElementById("btnRtkCapture");
const rtkCaptureStatus = document.getElementById("rtkCaptureStatus");
const stE0             = document.getElementById("stE0");
const stN0             = document.getElementById("stN0");
const stH0             = document.getElementById("stH0");
const stHI             = document.getElementById("stHI");
const btnStationSet    = document.getElementById("btnStationSet");
const stationSetStatus = document.getElementById("stationSetStatus");

// Backsight Setup elements
const bsEInput         = document.getElementById("bsE");
const bsNInput         = document.getElementById("bsN");
const btnBsOrient      = document.getElementById("btnBsOrient");
const bsOrientStatus   = document.getElementById("bsOrientStatus");
const bsAzimuthDisplay = document.getElementById("bsAzimuthDisplay");
const bsAzDeg          = document.getElementById("bsAzDeg");
const bsAzRad          = document.getElementById("bsAzRad");

/**
 * Prepend a debug log entry to the System Log panel.
 * Uses the same DOM structure as renderLogs() so styling matches.
 */
function _rtkLog(level, message) {
  if (!logList) return;
  const item = document.createElement("div");
  item.className = `log-item ${level.toLowerCase()}`;
  const ts = new Date().toISOString().replace("T", " ").slice(0, 23);
  item.innerHTML = `
    <div class="log-meta">${ts} - ${level} - station-setup</div>
    <div class="log-message">${message}</div>`;
  // Prepend so newest appears at top (same order as server logs via WebSocket)
  logList.insertBefore(item, logList.firstChild);
}

// Collect GGA-based RTK samples for 10 s, project through CRS then calibration
btnRtkCapture.addEventListener("click", async () => {
  rtkCaptureStatus.textContent = "collecting…";
  btnRtkCapture.disabled = true;

  const samples = [];
  const DURATION_MS = 10000;
  const POLL_MS     = 500;
  const deadline    = Date.now() + DURATION_MS;

  try {
    // ── Step 1: collect ─────────────────────────────────────────────────────
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      const status = await api("/status");
      const parsed = status?.latest_observations?.rtk?.parsed_data;
      if (!parsed) continue;
      const lat = parseFloat(parsed.latitude);
      const lon = parseFloat(parsed.longitude);
      const alt = parseFloat(parsed.ellipsoidal_height ?? parsed.altitude);
      if (!isNaN(lat) && !isNaN(lon) && !isNaN(alt)) {
        samples.push({ lat, lon, alt });
      }
      const remaining = Math.ceil((deadline - Date.now()) / 1000);
      rtkCaptureStatus.textContent = `collecting… ${remaining}s (${samples.length} pts)`;
    }

    if (samples.length === 0) {
      rtkCaptureStatus.textContent = "failed — no valid GGA data";
      _rtkLog("WARNING", "RTK capture: no valid GGA samples collected in 10 s");
      return;
    }

    // ── Step 2: average ─────────────────────────────────────────────────────
    rtkCaptureStatus.textContent = "averaging…";
    const avgB = samples.reduce((s, p) => s + p.lat, 0) / samples.length;
    const avgL = samples.reduce((s, p) => s + p.lon, 0) / samples.length;
    const avgH = samples.reduce((s, p) => s + p.alt, 0) / samples.length;
    _rtkLog("INFO",
      `RTK averaged BLH (${samples.length} pts):  B=${avgB.toFixed(9)}°  L=${avgL.toFixed(9)}°  H=${avgH.toFixed(4)} m`);

    // ── Step 3: GK projection via project CRS ───────────────────────────────
    rtkCaptureStatus.textContent = "projecting…";
    const pcrs  = window.projectCRS;
    const calib = window.appliedCalibration;

    const crsLabel  = pcrs?.summaryLabel || "not set";
    const calibInfo = calib
      ? `applied @ ${calib.appliedAt || "?"}`
      : "none";
    _rtkLog("INFO",
      `RTK pipeline context:  CRS="${crsLabel}"  calibration=${calibInfo}`);

    const hasCRS = !!(pcrs && pcrs.enabled &&
                      pcrs.projection?.code !== "NONE" &&
                      pcrs.projection?.centralMeridian != null &&
                      typeof blhToProjectCoords === "function");

    let gridE = null, gridN = null, gridH = avgH;

    if (hasCRS) {
      const r = blhToProjectCoords(avgB, avgL, avgH, pcrs);
      if (r.error) {
        rtkCaptureStatus.textContent = `failed — CRS projection: ${r.error}`;
        _rtkLog("ERROR", `RTK CRS projection failed: ${r.error}`);
        return;
      }
      gridE = r.E;
      gridN = r.N;
      gridH = avgH;           // pass through ellipsoidal H; vertical calib handles it
      _rtkLog("INFO",
        `RTK CRS projected:  E=${gridE.toFixed(4)}  N=${gridN.toFixed(4)}  H(ell)=${gridH.toFixed(4)}  [${crsLabel}]`);
    } else if (!calib?.horizontal) {
      // Neither CRS nor calibration — cannot produce project coords
      const msg = pcrs && !pcrs.enabled
        ? "Project CRS not enabled — configure and apply CRS first"
        : "No Project CRS configured — configure CRS or apply Site Calibration first";
      rtkCaptureStatus.textContent = `failed — ${msg}`;
      _rtkLog("WARNING", `RTK capture aborted: ${msg}`);
      return;
    }

    // ── Step 4: apply Site Calibration (horizontal then vertical) ───────────
    let finalE = gridE, finalN = gridN, finalH = gridH;

    if (calib) {
      const hp = calib.horizontal;
      const vp = calib.vertical;

      if (hp && gridE != null && gridN != null) {
        // 4-param similarity applied to GK grid coords
        // Model: localE = Tx + a*gridE - b*gridN
        //        localN = Ty + b*gridE + a*gridN
        const { Tx, Ty, a, b } = hp;
        finalE = Tx + a * gridE - b * gridN;
        finalN = Ty + b * gridE + a * gridN;
        _rtkLog("INFO",
          `RTK calibration (horizontal):  E=${finalE.toFixed(4)}  N=${finalN.toFixed(4)}`+
          `  [Tx=${Tx.toFixed(4)} Ty=${Ty.toFixed(4)} a=${a.toExponential(6)} b=${b.toExponential(6)}]`);
      } else if (hp && gridE == null) {
        // No CRS projection available — fallback: apply calib directly to BLH (legacy, warns)
        const { Tx, Ty, a, b } = hp;
        finalE = Tx + a * avgB - b * avgL;
        finalN = Ty + b * avgB + a * avgL;
        _rtkLog("WARNING",
          `RTK calibration (horizontal, no CRS — raw BLH fallback):  E=${finalE.toFixed(4)}  N=${finalN.toFixed(4)}`);
      }

      if (vp) {
        const vertUsesGrid = calib.verticalUsedProjection && finalE != null;
        if (calib.verticalModel === "constant") {
          finalH = avgH + vp.c;
        } else if (calib.verticalModel === "plane") {
          if (vertUsesGrid) {
            finalH = avgH + vp.c + (vp.coeffE || 0) * finalE + (vp.coeffN || 0) * finalN;
          } else {
            finalH = avgH + vp.c + (vp.coeffE || vp.dE || 0) * avgB + (vp.coeffN || vp.dN || 0) * avgL;
          }
        }
        _rtkLog("INFO",
          `RTK calibration (vertical, model=${calib.verticalModel}):  H=${finalH.toFixed(4)}`+
          `  [c=${vp.c.toFixed(4)}${calib.verticalModel === "plane" ? ` coeffE=${(vp.coeffE||0).toExponential(4)} coeffN=${(vp.coeffN||0).toExponential(4)} vertUsesGrid=${vertUsesGrid}` : ""}]`);
      } else if (!hasCRS) {
        // No vertical calib and no CRS — H stays as ellipsoidal, warn
        _rtkLog("WARNING", "RTK capture: no vertical calibration — H0 will be ellipsoidal height");
      }

    } else if (!hasCRS) {
      // Should not reach here (already returned above), but guard anyway
      rtkCaptureStatus.textContent = "failed — no CRS and no calibration";
      return;
    } else {
      // CRS projected, no calib — use grid coords directly
      finalE = gridE;
      finalN = gridN;
      finalH = gridH;
      _rtkLog("INFO", "RTK: no calibration applied — using CRS grid coords for E0/N0");
      _rtkLog("WARNING", "RTK: H0 is ellipsoidal height — apply Site Calibration for engineering height");
    }

    if (finalE == null || finalN == null || finalH == null) {
      rtkCaptureStatus.textContent = "failed — projection/calibration did not produce complete result";
      return;
    }

    // ── Step 5: fill inputs ─────────────────────────────────────────────────
    stE0.value = finalE.toFixed(4);
    stN0.value = finalN.toFixed(4);
    stH0.value = finalH.toFixed(4);

    _rtkLog("INFO",
      `RTK filled station:  E0=${stE0.value}  N0=${stN0.value}  H0=${stH0.value}`);

    // Build accurate status label
    const steps = [`${samples.length} pts averaged`];
    if (hasCRS)  steps.push("CRS projected");
    if (calib?.horizontal) steps.push("calibration applied");
    rtkCaptureStatus.textContent = `done — ${steps.join(", ")}`;

  } catch (err) {
    rtkCaptureStatus.textContent = `failed — ${err.message}`;
    _rtkLog("ERROR", `RTK capture exception: ${err.message}`);
  } finally {
    btnRtkCapture.disabled = false;
  }
});

// Send %R1Q,2010:E0,N0,H0,Hi\r\n
btnStationSet.addEventListener("click", async () => {
  const e0 = stE0.value.trim();
  const n0 = stN0.value.trim();
  const h0 = stH0.value.trim();
  const hi = stHI.value.trim();

  if (!e0 || !n0 || !h0 || !hi) {
    stationSetStatus.textContent = "failed — fill E0, N0, H0, HI first";
    return;
  }

  const tsDevice = findFirstDeviceByType("total_station");
  if (!tsDevice) {
    stationSetStatus.textContent = "failed — total station not configured";
    return;
  }

  stationSetStatus.textContent = "sending…";
  btnStationSet.disabled = true;

  try {
    const cmd = `%R1Q,2010:${e0},${n0},${h0},${hi}\r\n`;
    const result = await api(`/devices/${tsDevice.id}/send-command`, {
      method: "POST",
      body: JSON.stringify({ command: cmd, timeout: 10, await_response: true }),
    });
    // RC=0 means success
    const rc = result?.rc ?? result?.return_code ?? result?.RC;
    if (rc === 0 || rc === "0") {
      stationSetStatus.textContent = "ok — station set";
    } else {
      stationSetStatus.textContent = `failed — RC ${rc ?? "unknown"}`;
    }
    await refreshStatus();
  } catch (err) {
    stationSetStatus.textContent = `failed — ${err.message}`;
  } finally {
    btnStationSet.disabled = false;
  }
});

// ── Backsight Orientation ──────────────────────────────────────────────────
btnBsOrient.addEventListener("click", async () => {
  // N-first variable naming to match N, E, Z convention
  const stationN = parseFloat(stN0.value);   // N0 field = northing
  const stationE = parseFloat(stE0.value);   // E0 field = easting
  const bsN      = parseFloat(bsNInput.value); // BS N = northing
  const bsE      = parseFloat(bsEInput.value); // BS E = easting

  // Validation
  if (isNaN(stationN) || isNaN(stationE)) {
    bsOrientStatus.textContent = "failed — set station E0/N0 first";
    return;
  }
  if (isNaN(bsN) || isNaN(bsE)) {
    bsOrientStatus.textContent = "failed — enter BS N and BS E";
    return;
  }
  const dE = bsE - stationE;   // easting  delta
  const dN = bsN - stationN;   // northing delta
  if (dE === 0 && dN === 0) {
    bsOrientStatus.textContent = "failed — backsight coincides with station";
    return;
  }

  // North-based clockwise azimuth in radians: atan2(east, north) — NOT atan2(north, east)
  // Test: stationN=1000 stationE=1000, bsN=1000 bsE=1003.227 → dE=3.227 dN=0 → π/2 = 90° ✓
  let azRad = Math.atan2(dE, dN);
  if (azRad < 0) azRad += Math.PI * 2;
  const azDeg = (azRad * 180 / Math.PI).toFixed(6);
  azRad = parseFloat(azRad.toFixed(10));

  // Show computed azimuth for user verification
  bsAzDeg.textContent = azDeg;
  bsAzRad.textContent = azRad;
  bsAzimuthDisplay.style.display = "";

  _rtkLog("INFO", `[BS] stationN=${stationN} stationE=${stationE} | bsN=${bsN} bsE=${bsE} | dN=${dN.toFixed(4)} dE=${dE.toFixed(4)} | azimuthRad=${azRad} azimuthDeg=${azDeg}`);

  const tsDevice = findFirstDeviceByType("total_station");
  if (!tsDevice) {
    bsOrientStatus.textContent = "failed — total station not configured";
    return;
  }

  bsOrientStatus.textContent = "sending…";
  btnBsOrient.disabled = true;

  try {
    const cmd = `%R1Q,2113:${azRad}\r\n`;
    _rtkLog("INFO", `[BS] sending: ${cmd.trim()}`);
    const result = await api(`/devices/${tsDevice.id}/send-command`, {
      method: "POST",
      body: JSON.stringify({ command: cmd, timeout: 10, await_response: true }),
    });
    const rc = result?.rc ?? result?.return_code ?? result?.RC;
    const rawAscii = result?.response_ascii ?? result?.ascii ?? "";
    const rawHex   = result?.response_hex  ?? result?.hex   ?? "";
    _rtkLog("INFO", `[BS] response ASCII=${rawAscii} HEX=${rawHex} RC=${rc}`);
    if (rc === 0 || rc === "0") {
      bsOrientStatus.textContent = `orientation set — ${azDeg}° (${azRad} rad)`;
    } else {
      bsOrientStatus.textContent = `orientation failed — RC ${rc ?? "unknown"}`;
    }
    await refreshStatus();
  } catch (err) {
    _rtkLog("ERROR", `[BS] send-command error: ${err.message}`);
    bsOrientStatus.textContent = `orientation failed — ${err.message}`;
  } finally {
    btnBsOrient.disabled = false;
  }
});

// ── Point Library panel ───────────────────────────────────────────────────────

const ptLibTableBody = document.getElementById('ptLibTableBody');
const ptLibCount     = document.getElementById('ptLibCount');

function _fmtCoord(v) {
  if (v == null || isNaN(v)) return '—';
  return Number(v).toFixed(4);
}

function _fmtTime(isoStr) {
  if (!isoStr) return '—';
  try {
    const d = new Date(isoStr);
    return d.toLocaleString();
  } catch (_) { return isoStr; }
}

function renderPointLibrary() {
  const projectId = window.currentProjectId || 'default';
  if (!window.PointLibrary) return;

  const points = window.PointLibrary.getPointsByProject(projectId);
  ptLibCount.textContent = `${points.length} point${points.length !== 1 ? 's' : ''}`;

  if (!points.length) {
    ptLibTableBody.innerHTML =
      '<tr><td colspan="7" class="pt-lib-empty">No points saved yet.</td></tr>';
    return;
  }

  ptLibTableBody.innerHTML = points.map(p => `
    <tr>
      <td>${escapeHtml(p.pointName)}</td>
      <td>${_fmtCoord(p.e)}</td>
      <td>${_fmtCoord(p.n)}</td>
      <td>${_fmtCoord(p.h)}</td>
      <td>${escapeHtml(p.source || 'RTS')}</td>
      <td>${_fmtTime(p.measuredAt)}</td>
      <td>
        <button class="pt-lib-del-btn" title="Delete" data-ptid="${escapeHtml(p.id)}">✕</button>
      </td>
    </tr>
  `).join('');
}

// Escape helper (may already exist in app.js — define idempotently)
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  };
}

// Refresh when a point is saved
document.addEventListener('pointLibraryChanged', () => renderPointLibrary());

// Delete button handler (event delegation)
ptLibTableBody.addEventListener('click', e => {
  const btn = e.target.closest('.pt-lib-del-btn');
  if (!btn) return;
  const ptId = btn.dataset.ptid;
  if (!ptId) return;
  const pt = window.PointLibrary.getPointById(ptId);
  if (!pt) return;
  if (!confirm(`Delete point "${pt.pointName}"?`)) return;
  window.PointLibrary.deletePoint(ptId);
  renderPointLibrary();
});

// Initial render on page load
renderPointLibrary();

// ── Export CSV ─────────────────────────────────────────────────────────────
document.getElementById('btnExportCsv').addEventListener('click', () => {
  try {
    const projectId = window.currentProjectId || 'default';
    const points = window.PointLibrary ? window.PointLibrary.getPointsByProject(projectId) : [];

    if (!points.length) {
      alert('No points to export');
      _rtkLog('WARN', `[Export] projectId=${projectId} — no points to export`);
      return;
    }

    // Filter out points with missing/invalid coordinates
    const valid = [];
    const skipped = [];
    for (const p of points) {
      const n = parseFloat(p.n);
      const e = parseFloat(p.e);
      const h = parseFloat(p.h);
      if (isNaN(n) || isNaN(e) || isNaN(h)) {
        skipped.push(p.pointName);
        continue;
      }
      valid.push({ pt: p.pointName ?? '', code: p.code ?? '', n, e, h });
    }

    if (!valid.length) {
      alert('No valid points to export (all points missing coordinates)');
      _rtkLog('WARN', `[Export] projectId=${projectId} — all points invalid, skipped=${skipped.join(',')}`);
      return;
    }

    // Build CSV — column order is exactly: pt,code,N,E,Z
    const rows = ['pt,code,N,E,Z'];
    for (const p of valid) {
      const pt   = `"${String(p.pt).replace(/"/g, '""')}"`;
      const code = `"${String(p.code).replace(/"/g, '""')}"`;
      rows.push(`${pt},${code},${p.n},${p.e},${p.h}`);
    }
    const csvText = rows.join('\r\n');

    // File name
    const fileName = (projectId && projectId !== 'default')
      ? `${projectId}_points.csv`
      : 'points_export.csv';

    // Trigger download
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href     = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    _rtkLog('INFO', `[Export] projectId=${projectId} exported=${valid.length} skipped=${skipped.length} file=${fileName} columns=pt,code,N,E,Z`);
    if (skipped.length) {
      _rtkLog('WARN', `[Export] skipped points (missing coords): ${skipped.join(', ')}`);
    }
  } catch (err) {
    alert('Failed to export points');
    _rtkLog('ERROR', `[Export] failed — ${err.message}`);
  }
});
