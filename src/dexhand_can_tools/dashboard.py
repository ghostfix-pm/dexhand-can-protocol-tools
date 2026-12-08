"""Self-contained zero-CDN HTML5 interactive dexterous hand testbench & CAN 2.0 frame monitor."""

from __future__ import annotations

import base64
import hashlib

DASHBOARD_SCRIPT = r"""
const FINGERS = ['thumb_flex', 'thumb_abduct', 'index', 'middle', 'ring', 'pinky'];
const canvas = document.getElementById('handCanvas');
const ctx = canvas.getContext('2d');
const slidersEl = document.getElementById('sliders');
const alertBanner = document.getElementById('estop-alert');
const alertMsg = document.getElementById('estop-alert-msg');
const chkClear = document.getElementById('chk-clear');
const lblEstopId = document.getElementById('lbl-estop-id');

let streamAbort = null;
let framesTimer = null;
let bearerToken = '';
let lastEstopId = 0;
let dismissedStopFailId = -1;
let userDragging = false;
const logs = [];

function addLog(msg) {
  logs.unshift(new Date().toISOString().slice(11, 23) + ' ' + msg);
  if (logs.length > 16) logs.pop();
  document.getElementById('log').textContent = logs.join('\n');
}

function showEstopAlert(text) {
  alertMsg.textContent = text;
  alertBanner.style.display = 'flex';
}

function clearEstopAlert() {
  dismissedStopFailId = lastEstopId;
  alertBanner.style.display = 'none';
}

function authHeaders(withJson) {
  const h = {};
  if (withJson) h['Content-Type'] = 'application/json';
  if (bearerToken) h['Authorization'] = 'Bearer ' + bearerToken;
  return h;
}

FINGERS.forEach((name, idx) => {
  const row = document.createElement('div');
  row.className = 'slider-row';
  const lbl = document.createElement('span');
  lbl.textContent = `${idx}: ${name}`;
  const inp = document.createElement('input');
  inp.type = 'range'; inp.min = '0'; inp.max = '90'; inp.step = '1'; inp.value = '0'; inp.id = 'f-' + idx;
  const val = document.createElement('span');
  val.id = 'fv-' + idx; val.textContent = '0° · 0mA';
  inp.addEventListener('pointerdown', () => { userDragging = true; });
  inp.addEventListener('pointerup', () => { userDragging = false; });
  inp.addEventListener('pointercancel', () => { userDragging = false; });
  inp.addEventListener('input', () => {
    val.textContent = `${inp.value}°`;
    sendSingleFinger(idx, +inp.value);
  });
  row.appendChild(lbl); row.appendChild(inp); row.appendChild(val);
  slidersEl.appendChild(row);
});

document.getElementById('cur-cap').addEventListener('input', e => {
  document.getElementById('cur-cap-v').textContent = e.target.value + ' mA';
});

document.getElementById('btn-download').addEventListener('click', downloadCandump);
document.getElementById('btn-connect').addEventListener('click', applyToken);
document.getElementById('btn-estop').addEventListener('click', triggerEstop);
document.getElementById('btn-clear').addEventListener('click', sendClear);
document.getElementById('btn-dismiss-alert').addEventListener('click', clearEstopAlert);
document.querySelectorAll('button[data-preset]').forEach(btn => {
  btn.addEventListener('click', () => sendPreset(btn.dataset.preset));
});

function drawHand(st) {
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const fingers = st.fingers || [];
  ctx.fillStyle = st.estop_latched ? '#450a0a' : '#1e293b';
  ctx.strokeStyle = st.estop_latched ? '#ef4444' : '#38bdf8';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(195, 175, 220, 92, 16);
  ctx.fill(); ctx.stroke();

  const bases = [
    {x: 195, y: 225, len: 74, baseAng: -2.4},
    {x: 230, y: 175, len: 92, baseAng: -1.65},
    {x: 285, y: 175, len: 102, baseAng: -1.57},
    {x: 340, y: 175, len: 95, baseAng: -1.50},
    {x: 392, y: 175, len: 80, baseAng: -1.40},
  ];
  const mapIdx = [0, 2, 3, 4, 5];
  const thumbAbd = (fingers[1] ? fingers[1].angle_deg : 0) * Math.PI / 180.0;

  mapIdx.forEach((fIdx, pos) => {
    const f = fingers[fIdx] || {angle_deg: 0, current_ma: 0, name: FINGERS[fIdx]};
    const b = bases[pos];
    const curl = (f.angle_deg / 90.0);
    const seg1 = b.len * 0.55;
    const seg2 = b.len * 0.45 * (1.0 - 0.55 * curl);
    const a1 = b.baseAng + (fIdx === 0 ? thumbAbd * 0.55 : 0);
    const x1 = b.x + Math.cos(a1) * seg1;
    const y1 = b.y + Math.sin(a1) * seg1;
    const x2 = x1 + Math.cos(a1 + curl * 0.55) * seg2;
    const y2 = y1 + Math.sin(a1 + curl * 0.55) * seg2;

    ctx.strokeStyle = f.current_ma > 2000 ? '#f59e0b' : (st.estop_latched ? '#ef4444' : '#38bdf8');
    ctx.lineWidth = 10; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(b.x, b.y); ctx.lineTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();

    ctx.fillStyle = '#e5e7eb'; ctx.font = '11px ui-monospace, monospace';
    ctx.fillText(`${Math.round(f.angle_deg)}°`, x2 - 12, y2 - 12);
  });
}

function renderState(st) {
  if (!st || !st.fingers) return;
  if (typeof st.estop_event_id === 'number' && st.estop_event_id !== lastEstopId) {
    lastEstopId = st.estop_event_id;
    chkClear.checked = false;
  }
  if (st.estop_latched && st.last_stop_tx_ok === false && dismissedStopFailId !== lastEstopId) {
    showEstopAlert(`E-STOP #${lastEstopId} SAFE-OPEN TX FAILED (${st.last_tx_error || 'CAN TX ERROR'}) — CUT HARDWARE POWER MANUALLY!`);
  }
  lblEstopId.textContent = String(lastEstopId);
  document.getElementById('pill-bus').textContent = `${st.backend} · ${st.iface} · node ${st.node_id}`;
  const mp = document.getElementById('pill-mode');
  mp.textContent = `mode: ${st.mode}${st.estop_latched ? ' (LATCHED #' + lastEstopId + ')' : ' · ' + st.active_preset}`;
  mp.className = 'pill ' + (st.estop_latched ? 'err' : 'ok');
  const bs = st.bus_stats || {tx_frames: 0, rx_frames: 0, crc_errors: 0, dropped_frames: 0};
  document.getElementById('kpi-cnt').textContent = `${bs.tx_frames} / ${bs.rx_frames}`;
  document.getElementById('kpi-cur').textContent = `${st.peak_current_ma} mA`;
  document.getElementById('kpi-tmp').textContent = `${(+st.peak_temp_c).toFixed(1)} °C`;
  document.getElementById('kpi-err').textContent = `${bs.crc_errors} / ${bs.dropped_frames}`;

  st.fingers.forEach(f => {
    const el = document.getElementById('f-' + f.index);
    const vl = document.getElementById('fv-' + f.index);
    if (el && !userDragging) el.value = Math.round(f.target_deg);
    if (vl) vl.textContent = `${Math.round(f.angle_deg)}° · ${f.current_ma}mA`;
  });
  drawHand(st);
}

async function postCmd(path, body) {
  try {
    const r = await fetch(path, {method: 'POST', headers: authHeaders(true), body: JSON.stringify(body || {})});
    const d = await r.json();
    addLog(`POST ${path} -> ${r.status} ${d.status || ''}`);
    if (path.endsWith('/estop')) {
      if (r.ok && d.accepted) {
        clearEstopAlert();
      } else {
        showEstopAlert(`E-STOP FAILED (${r.status}: ${d.status || 'UNKNOWN'}) — CUT HARDWARE POWER MANUALLY!`);
      }
    }
    if (path.endsWith('/clear_estop') && r.ok && d.accepted) {
      chkClear.checked = false;
    }
  } catch (e) {
    addLog(`ERR ${path}: ${e}`);
    if (path.endsWith('/estop')) {
      showEstopAlert(`E-STOP UNREACHABLE (${e}) — CUT HARDWARE POWER MANUALLY!`);
    }
  }
}

function sendSingleFinger(idx, deg) {
  postCmd('/api/v1/cmd/fingers', {finger_index: idx, angle_deg: deg, max_current_ma: +document.getElementById('cur-cap').value});
}
function sendPreset(name) {
  postCmd('/api/v1/cmd/preset', {preset: name, max_current_ma: +document.getElementById('cur-cap').value});
}
function triggerEstop() {
  userDragging = false;
  postCmd('/api/v1/cmd/estop', {});
}
function sendClear() {
  if (!chkClear.checked) {
    addLog('Clear E-Stop blocked: tick the explicit confirmation checkbox for event #' + lastEstopId + ' first.');
    return;
  }
  postCmd('/api/v1/cmd/clear_estop', {operator_confirmed: true, fault_cleared: true, estop_event_id: lastEstopId});
}

async function pollFrames() {
  try {
    const r = await fetch('/api/v1/frames?limit=14', {headers: authHeaders(false)});
    if (!r.ok) return;
    const d = await r.json();
    document.getElementById('frames').textContent = (d.frames || []).slice().reverse().map(
      f => `${f.dir.padEnd(2)} ${f.id_hex} [${f.dlc}] ${f.data_hex.padEnd(16)} ${f.crc_ok ? 'CRC:OK ' : 'CRC:ERR'} ${f.summary}`
    ).join('\n');
  } catch (_) {}
}

async function downloadCandump() {
  const r = await fetch('/api/v1/frames?format=candump&limit=200', {headers: authHeaders(false)});
  if (!r.ok) return;
  const txt = await r.text();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([txt], {type: 'text/plain'}));
  a.download = 'dexhand_capture.log';
  a.click();
}

async function connectStream() {
  if (streamAbort) { try { streamAbort.abort(); } catch (_) {} }
  streamAbort = new AbortController();
  const lp = document.getElementById('pill-link');
  lp.textContent = 'connecting...'; lp.className = 'pill warn';
  if (!framesTimer) framesTimer = setInterval(pollFrames, 500);
  try {
    const r = await fetch('/api/v1/events', {headers: authHeaders(false), signal: streamAbort.signal});
    if (!r.ok || !r.body) {
      lp.textContent = r.status === 401 ? 'auth failed' : 'disconnected';
      lp.className = 'pill err';
      return;
    }
    lp.textContent = 'SSE live'; lp.className = 'pill ok';
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    while (true) {
      const {value, done} = await reader.read();
      if (done) break;
      buf += decoder.decode(value, {stream: true});
      const parts = buf.split('\n\n');
      buf = parts.pop() || '';
      for (const chunk of parts) {
        for (const line of chunk.split('\n')) {
          if (line.startsWith('data: ')) {
            try { renderState(JSON.parse(line.slice(6))); } catch (_) {}
          }
        }
      }
    }
    lp.textContent = 'disconnected'; lp.className = 'pill err';
  } catch (e) {
    if (e && e.name === 'AbortError') return;
    lp.textContent = 'disconnected'; lp.className = 'pill err';
  }
}

function applyToken() {
  bearerToken = (document.getElementById('tok-input').value || '').trim();
  connectStream();
}

async function boot() {
  try {
    const r = await fetch('/api/v1/health');
    const h = await r.json();
    if (h.auth_required) {
      document.getElementById('auth-wrap').style.display = 'flex';
      addLog('Bearer token required — paste session token above.');
      return;
    }
  } catch (_) {}
  connectStream();
}

window.addEventListener('blur', () => { userDragging = false; });
window.addEventListener('keydown', e => {
  const t = e.target;
  if (t && (t.tagName === 'TEXTAREA' || (t.tagName === 'INPUT' && (t.type === 'password' || t.type === 'text')))) {
    return;
  }
  if (e.code === 'Space') { e.preventDefault(); triggerEstop(); }
});
boot();
"""

DASHBOARD_SCRIPT_SHA256 = base64.b64encode(hashlib.sha256(DASHBOARD_SCRIPT.encode("utf-8")).digest()).decode("ascii")

_DASHBOARD_HEAD_BODY = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DexHand CAN 2.0 Testbench &amp; SocketCAN Monitor</title>
<style>
  :root {
    --bg: #0b1120; --panel: #111827; --border: #1f2937;
    --text: #e5e7eb; --muted: #9ca3af; --accent: #38bdf8;
    --green: #22c55e; --amber: #f59e0b; --red: #ef4444;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }
  header { display: flex; justify-content: space-between; align-items: center; padding: 14px 20px; border-bottom: 1px solid var(--border); background: #0f172a; flex-wrap: wrap; gap: 10px; }
  header h1 { margin: 0; font-size: 18px; }
  .pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; background: #1e293b; border: 1px solid var(--border); }
  .pill.ok { color: var(--green); border-color: #166534; }
  .pill.warn { color: var(--amber); border-color: #92400e; }
  .pill.err { color: var(--red); border-color: #991b1b; }
  .alert-banner { display: none; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 20px; background: #7f1d1d; color: #fff; font-weight: 700; border-bottom: 2px solid #ef4444; }
  main { display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px; padding: 16px 20px; max-width: 1320px; margin: 0 auto; }
  @media (max-width: 920px) { main { grid-template-columns: 1fr; } }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
  .card h2 { margin: 0 0 10px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 0.8px; color: var(--muted); }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 12px; }
  .kpi { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }
  .kpi .label { font-size: 11px; color: var(--muted); }
  .kpi .val { font-size: 18px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
  canvas { width: 100%; height: 290px; background: #020617; border: 1px solid var(--border); border-radius: 8px; display: block; }
  .presets { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
  .clear-confirm { display: flex; align-items: center; gap: 8px; margin: 6px 0 10px 0; font-size: 12px; color: #fca5a5; }
  button { cursor: pointer; border: 1px solid var(--border); border-radius: 8px; padding: 9px 12px; font-size: 13px; font-weight: 600; background: #1e293b; color: var(--text); }
  button:hover { background: #334155; }
  button.primary { background: #0369a1; border-color: #0284c7; }
  button.estop { background: #b91c1c; border-color: #ef4444; color: #fff; width: 100%; padding: 13px; font-size: 15px; }
  button.estop:hover { background: #dc2626; }
  .sliders { display: grid; gap: 8px; margin-top: 10px; font-size: 12.5px; }
  .slider-row { display: grid; grid-template-columns: 112px 1fr 118px; gap: 8px; align-items: center; }
  .auth-bar { display: flex; gap: 6px; margin-bottom: 10px; }
  .auth-bar input { flex: 1; background: #020617; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px; font-size: 12px; }
  pre { margin: 8px 0 0 0; background: #020617; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-size: 11px; max-height: 220px; overflow: auto; color: #93c5fd; }
</style>
</head>
<body>
<div id="estop-alert" class="alert-banner">
  <span id="estop-alert-msg">E-STOP ALERT</span>
  <button id="btn-dismiss-alert" type="button">Dismiss</button>
</div>
<header>
  <h1>🦾 DexHand CAN 2.0 Testbench <span style="color:#38bdf8;font-weight:500;">v2.0</span></h1>
  <div style="display:flex;gap:8px;align-items:center;">
    <span id="pill-bus" class="pill">bus: ...</span>
    <span id="pill-link" class="pill warn">connecting...</span>
    <span id="pill-mode" class="pill">mode: ...</span>
  </div>
</header>
<main>
  <section class="card">
    <h2>Live 6-DOF Dexterous Hand &amp; CAN Bus Monitor</h2>
    <div class="kpis">
      <div class="kpi"><div class="label">TX / RX Frames</div><div id="kpi-cnt" class="val">0 / 0</div></div>
      <div class="kpi"><div class="label">Peak Current</div><div id="kpi-cur" class="val">0 mA</div></div>
      <div class="kpi"><div class="label">Peak Temp</div><div id="kpi-tmp" class="val">-- °C</div></div>
      <div class="kpi"><div class="label">CRC / Drops</div><div id="kpi-err" class="val">0 / 0</div></div>
    </div>
    <canvas id="handCanvas" width="620" height="290"></canvas>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;">
      <h2 style="margin:0;">Raw CAN 2.0 Frames (CRC-8 Verified)</h2>
      <button id="btn-download" type="button">Download candump.log</button>
    </div>
    <pre id="frames">Waiting for CAN frames...</pre>
  </section>

  <section class="card">
    <h2>Grasp Presets &amp; Finger Sliders</h2>
    <div id="auth-wrap" class="auth-bar" style="display:none;">
      <input id="tok-input" type="password" placeholder="Paste Bearer token (required for SocketCAN)">
      <button id="btn-connect" type="button">Connect</button>
    </div>
    <button id="btn-estop" class="estop" type="button">⛔ EMERGENCY STOP / SAFE OPEN (Space)</button>
    <div class="presets">
      <button class="primary" type="button" data-preset="open">Open</button>
      <button class="primary" type="button" data-preset="pinch">Pinch</button>
      <button class="primary" type="button" data-preset="power_grasp">Power Grasp</button>
      <button class="primary" type="button" data-preset="point">Point</button>
      <button class="primary" type="button" data-preset="tripod">Tripod</button>
      <button id="btn-clear" type="button">Clear E-Stop</button>
    </div>
    <label class="clear-confirm">
      <input id="chk-clear" type="checkbox">
      <span>Confirm workspace clear &amp; fault resolved for E-Stop #<span id="lbl-estop-id">0</span></span>
    </label>

    <div class="sliders" id="sliders"></div>
    <div class="slider-row" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);font-size:12.5px;">
      <span>Current Cap</span>
      <input id="cur-cap" type="range" min="300" max="2700" step="50" value="1800">
      <span id="cur-cap-v">1800 mA</span>
    </div>
    <pre id="log" style="max-height:110px;">Ready.</pre>
  </section>
</main>
"""

DASHBOARD_HTML = _DASHBOARD_HEAD_BODY + "<script>" + DASHBOARD_SCRIPT + "</script>\n</body>\n</html>\n"
