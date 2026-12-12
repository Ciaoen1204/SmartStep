const connection = document.querySelector("#connection");
const zone = document.querySelector("#zone-a");
const reading = document.querySelector("#reading");
const pressed = document.querySelector("#pressed");
const updated = document.querySelector("#updated");
const detail = document.querySelector("#detail");
const canvas = document.querySelector("#chart");
const ctx = canvas.getContext("2d");
let series = [];
let latestPacket, baseline, recommendation, awaitingCalibration = false;
const monitorMode = document.querySelector("#monitor-mode");
const simulated = new Map();
const simulatedSamples = new Map();
const channel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("step-mat-simulation") : null;
const calibrationTip = document.querySelector("#calibration-tip");
const clock = value => new Date(value).toLocaleTimeString("zh-TW");

function showPhysical(snapshot) {
  const wifi = snapshot.source === "wifi";
  showStatus(snapshot.connected, snapshot.connected ? (wifi ? "Wi-Fi 已連線" : "USB 已連線") : "等待 ESP32");
  byId("device-info").textContent = wifi ? `${snapshot.name} · Wi-Fi · ${snapshot.ip_address ?? "等待 IP"}` : "ESP32-S3 · USB · 無裝置 IP";
  detail.textContent = snapshot.detail;
  series = snapshot.samples;
  const latest = series.at(-1);
  const recent = series.slice(-5);
  const filtered = latest && Math.round(recent.reduce((sum,sample)=>sum+sample[1],0)/recent.length);
  reading.textContent = latest ? latest[1].toLocaleString() : "—";
  pressed.textContent = !snapshot.connected ? (latest ? "上次讀值" : "等待資料") : latest?.[2] ? "按壓中" : "已放開";
  zone.classList.toggle("active", Boolean(snapshot.connected && latest?.[2]));
  for (const tile of physicalTiles.slice(1)) {
    const id = tile.dataset.zone;
    const sample = snapshot.zone_samples?.[id]?.at(-1);
    tile.querySelector("strong").textContent = sample ? sample[1].toLocaleString() : "—";
    tile.querySelector("small").textContent = !sample ? "尚未整合" : !snapshot.connected ? "上次讀值"
      : `${sample[2] ? "按壓中" : "已放開"} · 平均 ${snapshot.filtered[id]}`;
    tile.classList.toggle("active", Boolean(snapshot.connected && sample?.[2]));
  }
  updated.textContent = snapshot.updated ? `最近心跳 ${clock(snapshot.updated)}` : "尚無更新";
  const cal = snapshot.calibration;
  document.querySelector("#calibration-status").textContent = cal
    ? `觸發 ${cal.press} · 解除 ${cal.release} · 滑動平均 ${filtered ?? "—"}`
    : wifi ? `Wi-Fi A 區滑動平均 ${snapshot.filtered?.A ?? "—"}，門檻由板上設定檔管理` : "等待裝置";
  for (const id of ["baseline","load","apply-calibration"]) byId(id).disabled = wifi;
  if (awaitingCalibration && cal?.applied && cal.press === recommendation?.press && cal.release === recommendation?.release) {
    awaitingCalibration = false;
    calibrationTip.textContent = "ESP32 已以新門檻回傳讀值。";
  }
  document.querySelector("#event-total").textContent = `本次連線累計按下 ${snapshot.press_count ?? 0} 次`;
  document.querySelector("#events").replaceChildren(...(snapshot.events ?? []).slice(0,8).map(e=>{
    const item = document.createElement("li");
    item.textContent = `${clock(e.at)} · ${e.zone ?? "A"} 區${e.event==="PRESS"?"按下":"放開"} · ADC ${e.raw}`;
    return item;
  }));
  const selected = byId("chart-zone").value;
  series = snapshot.zone_samples?.[selected] ?? (selected === "A" ? snapshot.samples : []);
  plot();
}

function byId(id) { return document.getElementById(id); }
byId("baseline").onclick = () => {
  if (monitorMode.value !== "hardware" || !latestPacket?.connected) { calibrationTip.textContent = "請切到實體來源並連接 ESP32。"; return; }
  const values = latestPacket.samples.slice(-8);
  if (values.length < 8 || values.some(([, , down])=>down)) { calibrationTip.textContent = "請先放開 A 區約 1 秒。"; return; }
  baseline = Math.max(...values.map(([,adc])=>adc));
  recommendation = null;
  calibrationTip.textContent = `基準值 ${baseline}，請正常按住 A 區約 1 秒後取樣。`;
};
byId("load").onclick = () => {
  if (monitorMode.value !== "hardware" || !latestPacket?.connected || baseline === undefined) { calibrationTip.textContent = "請先取得放開基準。"; return; }
  const values = latestPacket.samples.slice(-8);
  if (values.length < 8) return;
  const low = Math.min(...values.map(([,adc])=>adc));
  if (low - baseline < 1000) { calibrationTip.textContent = "讀值差異過小，請穩定按壓後重新取樣。"; return; }
  recommendation = {baseline, press:Math.round(baseline+(low-baseline)*.6), release:Math.round(baseline+(low-baseline)*.3)};
  calibrationTip.textContent = `建議觸發 ${recommendation.press} · 解除 ${recommendation.release}。放開後可套用。`;
};
byId("apply-calibration").onclick = async () => {
  if (monitorMode.value !== "hardware" || !recommendation || !latestPacket?.connected) { calibrationTip.textContent = "請先完成 A 區的兩次取樣。"; return; }
  try {
    const response = await fetch("/api/sensors/calibration",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(recommendation)});
    if (!response.ok) throw new Error(String(response.status));
    awaitingCalibration = true;
    calibrationTip.textContent = "設定已儲存，等待 ESP32 回傳讀值。";
  } catch { calibrationTip.textContent = "目前無法套用門檻，請確認 ESP32 已連線。"; }
};
const physicalTiles = [...document.querySelectorAll(".zone")];
physicalTiles.forEach((tile,i) => { tile.dataset.zone = "ABCD"[i]; });
function showSimulation() {
  showStatus(true,"模擬測試");
  detail.textContent = "在另一個分頁開啟遊戲，使用模擬模式作答。";
  for (const tile of physicalTiles) {
    const event = simulated.get(tile.dataset.zone);
    tile.querySelector("strong").textContent = event?.raw.toLocaleString() ?? "0";
    tile.querySelector("small").textContent = event?.down ? "模擬按壓" : "模擬待命";
    tile.classList.toggle("active",Boolean(event?.down));
  }
  series = simulatedSamples.get(byId("chart-zone").value) ?? [];
  updated.textContent = "模擬資料";
  byId("calibration-status").textContent = "校正適用於實體接線";
  byId("event-total").textContent = "模擬區域狀態";
  byId("events").replaceChildren();
  plot();
}
monitorMode.onchange = () => {
  if (monitorMode.value === "simulation") showSimulation();
  else {
    for (const tile of physicalTiles.slice(1)) {
      tile.querySelector("strong").textContent = "—";
      tile.querySelector("small").textContent = "尚未整合";
      tile.classList.remove("active");
    }
    if (latestPacket) showPhysical(latestPacket);
  }
};
byId("chart-zone").onchange = monitorMode.onchange;
if (channel) channel.onmessage = ({data}) => {
  simulated.set(data.zone,data);
  const buffer = simulatedSamples.get(data.zone) ?? [];
  buffer.push([performance.now(),data.raw]);
  simulatedSamples.set(data.zone,buffer.slice(-80));
  if (monitorMode.value==="simulation") showSimulation();
};

// 使用原生 Canvas，離線時也能繪製 USB 資料。
function plot() {
  const { width, height } = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  ctx.scale(ratio, ratio);
  const left = 50, right = width - 14, top = 12, bottom = height - 25;
  ctx.font = "12px system-ui";
  ctx.fillStyle = "#56645e";
  ctx.strokeStyle = "#dedfd4";
  for (let i = 0; i <= 4; i++) {
    const y = bottom - (bottom - top) * i / 4;
    ctx.fillText(Math.round(65535 * i / 4).toLocaleString(), 0, y + 4);
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(right, y);
    ctx.stroke();
  }
  ctx.fillText("20 秒前", left, height - 4);
  ctx.fillText("現在", right - 25, height - 4);
  if (series.length === 0) return;
  const last = series.at(-1)[0];
  ctx.beginPath();
  let first = true;
  for (const [ms, raw] of series) {
    const age = (last - ms) / 20000;
    if (age > 1) continue;
    const x = right - age * (right - left);
    const y = bottom - (raw / 65535) * (bottom - top);
    if (first) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
    first = false;
  }
  ctx.strokeStyle = "#246c53";
  ctx.lineWidth = 2;
  ctx.stroke();
}

function showStatus(online, label) {
  if (connection.textContent !== label) connection.textContent = label;
  connection.classList.toggle("online", online);
}

function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${protocol}//${location.host}/ws`);
  socket.onmessage = ({ data }) => {
    latestPacket = JSON.parse(data);
    if (monitorMode.value === "hardware") showPhysical(latestPacket);
  };
  socket.onclose = () => {
    if (monitorMode.value === "hardware") {
      showStatus(false, "監控已中斷");
      zone.classList.remove("active");
      pressed.textContent = "等待重新連線";
      detail.textContent = "正在重新連接本機監控程式";
    }
    window.setTimeout(connect, 1500);
  };
}

new ResizeObserver(plot).observe(canvas);
connect();
