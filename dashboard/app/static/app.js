'use strict';
/* Dashboard giam sat AGV — JS thuan + Chart.js (offline). Realtime qua WebSocket /ws/live, tu ket noi lai. */
if (location.search.includes('shot')) { const im = new Image(); im.style.display = 'none'; im.src = '/_shot_delay?ms=4500'; document.body.appendChild(im); }   // chup man hinh tu dong
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const fmtTs = t => t ? new Date(t * 1000).toLocaleString('vi-VN') : '-';
const fmtT = t => t ? new Date(t * 1000).toLocaleTimeString('vi-VN') : '-';
const num = (v, d = 2, u = '') => (v === null || v === undefined || Number.isNaN(v)) ? 'chưa đo' : (+v).toFixed(d) + (u ? ' ' + u : '');
async function api(url, opt = {}) {
  const r = await fetch(url, Object.assign({credentials: 'same-origin'}, opt));
  let body = null; try { body = await r.json(); } catch (e) { /* CSV/khong JSON */ }
  if (!r.ok) throw Object.assign(new Error((body && body.detail) || r.statusText), {status: r.status, body});
  return body;
}
const post = (url, data) => api(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data || {})});

/* ---------------- trang thai chung ---------------- */
let USER = null, STATUS = {}, LAST_RX = 0, STALE_MS = 2000, STATIONS = null, PAGE = 'tong-quan', UNSEEN = 0;
const LASTWARN = [];

/* ---------------- dieu huong ---------------- */
function show(page) {
  PAGE = page || 'tong-quan';
  document.querySelectorAll('.page').forEach(p => p.classList.toggle('on', p.id === 'p-' + PAGE));
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.dataset.p === PAGE));
  if (PAGE === 'su-kien') { UNSEEN = 0; $('evbadge').hidden = true; loadEvents(); }
  if (PAGE === 'don-hang') loadOrders();
  if (PAGE === 'danh-gia') loadEval();
  if (PAGE === 'cai-dat') loadSettings();
  if (PAGE === 'dieu-khien') loadCmds();
  if (PAGE === 'sa-ban') drawMap();
}
window.addEventListener('hashchange', () => show(location.hash.slice(1)));

/* ---------------- dang nhap ---------------- */
const login = $('login');
function openLogin() { $('lg-msg').textContent = ''; login.showModal(); $('lg-user').focus(); }
$('loginbtn').onclick = () => USER ? logout() : openLogin();
$('loginform').addEventListener('submit', async e => {
  e.preventDefault();
  try { USER = await post('/api/login', {username: $('lg-user').value, password: $('lg-pw').value}); login.close(); $('lg-pw').value = ''; renderUser(); }
  catch (err) { $('lg-msg').textContent = err.message; }
});
async function logout() { await post('/api/logout'); USER = null; renderUser(); }
async function whoami() { try { USER = await api('/api/me'); } catch (e) { USER = null; } renderUser(); }
function renderUser() {
  $('who').textContent = USER ? USER.username + ' (' + USER.role + ')' : 'chưa đăng nhập';
  $('loginbtn').textContent = USER ? 'Đăng xuất' : 'Đăng nhập';
  $('need-login').hidden = !!USER; $('ctl').hidden = !USER; $('users-card').hidden = !(USER && USER.role === 'admin');
  if (USER && PAGE === 'dieu-khien') loadCmds();
}

/* ---------------- toast + thong bao ---------------- */
function toast(ev) {
  const d = document.createElement('div');
  d.className = 'toast ' + ev.severity;
  d.innerHTML = '<b>' + esc(ev.severity) + ' · ' + esc(ev.type) + '</b><br>' + esc(ev.message);
  $('toasts').appendChild(d); setTimeout(() => d.remove(), 7000);
  if (window.Notification && Notification.permission === 'granted' && document.hidden) new Notification('AGV: ' + ev.type, {body: ev.message});
}
$('notify-btn').onclick = () => window.Notification && Notification.requestPermission();

/* ---------------- realtime: WebSocket ---------------- */
let ws = null, wsTimer = null;
function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/live');
  ws.onopen = () => { clearInterval(wsTimer); wsTimer = setInterval(() => ws.readyState === 1 && ws.send('ping'), 20000); };
  ws.onmessage = m => {
    const msg = JSON.parse(m.data);
    if (msg.kind === 'hello') { STALE_MS = (msg.data.stale_s || 2) * 1000; onStatus(msg.data.status, true); }
    else if (msg.kind === 'status') onStatus(msg.data);
    else if (msg.kind === 'event') onEvent(msg.data);
    else if (msg.kind === 'order' && PAGE === 'don-hang') loadOrders();
    else if (msg.kind === 'command' && PAGE === 'dieu-khien') loadCmds();
  };
  ws.onclose = () => { clearInterval(wsTimer); setTimeout(connect, 1500); };
  ws.onerror = () => ws.close();
}
function onStatus(st, initial) {
  if (!st) return;
  if (initial) { LAST_RX = st.online ? Date.now() - (st.age_s || 0) * 1000 : 0; }
  else LAST_RX = Date.now();
  STATUS = st.data || {};
  $('rid').textContent = st.robot_id || '';
  renderOverview();
  if (!initial) pushCharts(STATUS);
  if (PAGE === 'sa-ban') drawMap();
}
function onEvent(ev) {
  if (['WARNING', 'ERROR', 'CRITICAL'].includes(ev.severity)) {
    toast(ev); LASTWARN.unshift(ev); LASTWARN.length = Math.min(LASTWARN.length, 8); renderLastWarn();
    if (PAGE !== 'su-kien') { UNSEEN++; $('evbadge').hidden = false; $('evbadge').textContent = UNSEEN; }
  }
  if (PAGE === 'su-kien') loadEvents();
}
function stale() { return !LAST_RX || Date.now() - LAST_RX > STALE_MS; }

/* ---------------- TONG QUAN ---------------- */
const STATE_VI = {IDLE: 'RẢNH', FOLLOW: 'BÁM LINE', FOLLOW_LINE: 'BÁM LINE', READ_QR: 'ĐỌC QR', LIFT_UP: 'ĐANG NÂNG', LIFT_DOWN: 'ĐANG HẠ',
  OBSTACLE_STOP: 'DỪNG – VẬT CẢN', VAT_CAN: 'DỪNG – VẬT CẢN', DETOUR: 'ĐANG NÉ', NE_THEO_QD: 'ĐANG NÉ', PAUSED: 'TẠM DỪNG', ESTOP: 'E-STOP',
  STATION: 'TỚI TRẠM', ARRIVED: 'TỚI ĐÍCH', NHIN_QUANH: 'TÌM LINE', SEARCH: 'TÌM LINE'};
function stateColor(s) {
  if (stale()) return 'gray';
  if (s.estop || /ESTOP|ERROR|FAIL|LOST/.test(s.state || '') || (s.stm32_faults || []).length) return 'red';
  if (/OBSTACLE|VAT_CAN|PAUSE|BLOCK|DETOUR|NE_|SEARCH|NHIN/.test(s.state || '') || (s.battery_v && s.battery_v < 11.5)) return 'yellow';
  return 'green';
}
function kv(el, rows) { el.innerHTML = rows.map(([k, v]) => '<dt>' + k + '</dt><dd>' + esc(v) + '</dd>').join(''); }
function renderOverview() {
  const s = STATUS, dead = stale(), bs = $('bigstate');
  bs.className = 'bigstate ' + stateColor(s);
  $('bs-state').textContent = dead ? 'MẤT KẾT NỐI' : (s.estop ? 'E-STOP' : (STATE_VI[s.state] || s.state || '-'));
  $('bs-sub').textContent = dead ? ('Không nhận dữ liệu > ' + STALE_MS / 1000 + ' s — số liệu dưới đây là CŨ') :
    [s.station && 'Tại ' + s.station, s.target_station && '→ ' + s.target_station, s.loaded ? 'đang chở hàng' : null].filter(Boolean).join(' · ') || '-';
  $('conn').className = 'pill ' + (dead ? (LAST_RX ? 'lost' : 'off') : 'on');
  $('conn').textContent = dead ? (LAST_RX ? 'MẤT KẾT NỐI' : 'CHƯA CÓ DỮ LIỆU') : 'TRỰC TUYẾN';
  const V = v => dead ? '—' : v;
  kv($('kv-mission'), [['Đơn hiện tại', V(s.order_id || '-')], ['Nhiệm vụ', V(s.mission || '-')], ['Trạm hiện tại', V(s.station || '-')],
    ['Trạm đích', V(s.target_station || '-')], ['Chở hàng', V(s.loaded ? 'CÓ' : 'không')], ['Loại hàng', V(s.cargo_type || '-')]]);
  kv($('kv-motion'), [['vx / vy', V(num(s.vx, 2) + ' / ' + num(s.vy, 2) + ' m/s')], ['wz', V(num(s.wz, 2, 'rad/s'))],
    ['Lệch line', V(num(s.lateral_error_cm, 1, 'cm'))], ['Thấy line', V(s.line_found ? 'có' : 'không')],
    ['Vật cản gần nhất', V(num(s.obstacle_min_m, 2, 'm') + (s.obstacle_zone ? ' (' + s.obstacle_zone + ')' : ''))], ['Hướng', V(num(s.heading_deg, 1, '°'))]]);
  kv($('kv-lift'), [['Trạng thái', V(s.lift_state || '-')], ['Vị trí (bước)', V(s.lift_pos ?? '-')]]);
  kv($('kv-sys'), [['CPU', V(num(s.cpu_pct, 0, '%'))], ['RAM', V(num(s.ram_pct, 0, '%'))], ['Nhiệt CPU', V(num(s.cpu_temp, 1, '°C'))],
    ['Pin', V(num(s.battery_v, 2, 'V'))], ['Phiên bản xe', V(s.version || '-')]]);
  const H = [];
  const hc = (name, ok, txt) => H.push('<div class="hc ' + (dead ? 'na' : ok === null ? 'na' : ok ? 'ok' : 'bad') + '"><b>' + name + '</b>' + esc(dead ? '—' : txt) + '</div>');
  hc('STM32', s.stm32_link === undefined ? null : !!s.stm32_link && !(s.stm32_faults || []).length, s.stm32_link === undefined ? 'chưa đo' : s.stm32_link ? ((s.stm32_faults || []).join(', ') || 'OK ' + (s.stm32_mode || '')) : 'MẤT LIÊN KẾT');
  hc('Camera line', s.fps_line == null ? null : s.fps_line > 10, s.fps_line == null ? 'chưa đo' : s.fps_line + ' fps');
  hc('Camera hàng', s.fps_cargo == null ? null : s.fps_cargo > 3, s.fps_cargo == null ? 'chưa đo' : s.fps_cargo + ' fps');
  hc('LiDAR', s.obstacle_min_m == null ? null : true, s.obstacle_min_m == null ? 'chưa đo' : 'OK');
  hc('Siêu âm', s.ultrasonic_mm ? true : null, s.ultrasonic_mm ? s.ultrasonic_mm.join(' / ') + ' mm' : 'không lắp');
  hc('E-STOP', s.estop === undefined ? null : !s.estop, s.estop ? 'ĐANG NHẤN' : 'thả');
  $('health').innerHTML = H.join('');
}
function renderLastWarn() {
  $('lastwarn').innerHTML = LASTWARN.map(e => '<div><span class="sev-' + e.severity + '">' + e.severity + '</span> ' + fmtT(e.ts) + ' · <b>' + esc(e.type) + '</b> ' + esc(e.message) + '</div>').join('') || '<span class="muted">Chưa có cảnh báo.</span>';
}
setInterval(renderOverview, 500);                         // tu chuyen sang MAT KET NOI khi khong co du lieu moi

/* ---------------- REALTIME: bieu do 60 s ---------------- */
const CH = {}, WIN = 60;
function mkChart(id, series, opt = {}) {
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  CH[id] = new Chart($(id), {type: 'line', data: {datasets: series.map(s => ({label: s.label, data: [], borderColor: s.color, borderWidth: 2, pointRadius: 0, tension: .2}))},
    options: {animation: false, responsive: true, maintainAspectRatio: false, parsing: false, spanGaps: false,
      scales: {x: {type: 'linear', min: -WIN, max: 0, ticks: {callback: v => v + 's', color: css('--muted')}, grid: {color: css('--line')}},
        y: Object.assign({ticks: {color: css('--muted')}, grid: {color: css('--line')}}, opt.y || {})},
      plugins: {legend: {labels: {color: css('--muted'), boxWidth: 12}}}}});
}
mkChart('c-lat', [{label: 'lệch line (cm)', color: '#16a34a'}], {y: {suggestedMin: -5, suggestedMax: 5}});
mkChart('c-vel', [{label: 'vx', color: '#2563eb'}, {label: 'vy', color: '#7c3aed'}, {label: 'wz (rad/s)', color: '#ea580c'}]);
mkChart('c-rpm', [{label: 'FL', color: '#2563eb'}, {label: 'FR', color: '#16a34a'}, {label: 'RL', color: '#ea580c'}, {label: 'RR', color: '#db2777'}]);
mkChart('c-obs', [{label: 'vật cản (m)', color: '#d97706'}], {y: {min: 0, suggestedMax: 2}});
mkChart('c-tmp', [{label: 'CPU °C', color: '#dc2626'}], {y: {suggestedMin: 40, suggestedMax: 80}});
mkChart('c-fps', [{label: 'camera line', color: '#2563eb'}, {label: 'camera hàng', color: '#16a34a'}], {y: {min: 0, suggestedMax: 30}});
const BUF = [];
function pushCharts(s) {
  BUF.push({t: Date.now() / 1000, s});
  const cut = Date.now() / 1000 - WIN; while (BUF.length && BUF[0].t < cut) BUF.shift();
  if (PAGE === 'realtime') drawCharts();
}
function drawCharts() {
  const now = Date.now() / 1000;
  const set = (id, fns) => { const c = CH[id]; fns.forEach((f, i) => c.data.datasets[i].data = BUF.map(b => ({x: b.t - now, y: f(b.s)})).filter(p => p.y !== null && p.y !== undefined)); c.update('none'); };
  set('c-lat', [s => s.lateral_error_cm]);
  set('c-vel', [s => s.vx, s => s.vy, s => s.wz]);
  set('c-rpm', [0, 1, 2, 3].map(i => s => (s.rpm || [])[i]));
  set('c-obs', [s => s.obstacle_min_m]);
  set('c-tmp', [s => s.cpu_temp]);
  set('c-fps', [s => s.fps_line, s => s.fps_cargo]);
}
setInterval(() => { if (PAGE === 'realtime' && !stale()) drawCharts(); }, 1000);
async function savePng(id) {
  if (!USER) { openLogin(); return; }
  const r = await post('/api/report/png', {name: id, data_url: CH[id].toBase64Image('image/png', 1)});
  toast({severity: 'INFO', type: 'Đã lưu', message: r.file});
}
document.querySelectorAll('[data-png]').forEach(b => b.onclick = () => savePng(b.dataset.png));
async function saveAllCharts() { for (const id of Object.keys(CH)) await savePng(id); $('ex-msg').textContent = 'Đã lưu PNG ' + Object.keys(CH).length + ' biểu đồ vào report_assets/charts/'; }

/* ---------------- SA BAN ---------------- */
async function loadStations() {
  STATIONS = await api('/api/stations');
  $('sm-station').innerHTML = (STATIONS.stations || []).map(s => '<option>' + esc(s.name) + '</option>').join('');
  $('routing').innerHTML = Object.entries(STATIONS.cargo_routing || {}).map(([k, v]) => '<div>Loại <b>' + esc(k) + '</b> → ' + esc(v) + '</div>').join('') || '<span class="muted">Không có cargo_routing.</span>';
}
function drawMap() {
  if (!STATIONS) return;
  const L = STATIONS.layout || {}, N = L.nodes || {}, svg = $('map'), s = STATUS, dead = stale();
  const names = new Set((STATIONS.stations || []).map(x => x.name));
  let g = '';
  (L.edges || []).forEach(([a, b]) => { if (N[a] && N[b]) g += '<line x1="' + N[a].x + '" y1="' + N[a].y + '" x2="' + N[b].x + '" y2="' + N[b].y + '" stroke="#1d4ed8" stroke-width="1.6" stroke-linecap="round" opacity=".55"/>'; });
  Object.entries(N).forEach(([name, p]) => {
    const cur = !dead && s.station === name, tgt = !dead && s.target_station === name;
    const fill = cur ? '#2563eb' : tgt ? '#ea580c' : p.junction ? '#cbd5e1' : '#64748b';
    g += '<circle cx="' + p.x + '" cy="' + p.y + '" r="' + (p.junction ? 1.6 : 3) + '" fill="' + fill + '" stroke="#fff" stroke-width=".5"' + (cur || tgt ? ' style="filter:drop-shadow(0 0 1.5px ' + fill + ')"' : '') + '/>';
    g += '<text x="' + p.x + '" y="' + (p.y - 4.5) + '" font-size="3.4" text-anchor="middle" fill="currentColor" font-weight="' + (names.has(name) ? 700 : 400) + '">' + esc(name) + '</text>';
  });
  if (!dead && s.station && N[s.station]) g += '<text x="' + N[s.station].x + '" y="' + (N[s.station].y + 7) + '" font-size="3" text-anchor="middle" fill="#2563eb">🚚 AGV</text>';
  svg.innerHTML = g;
}

/* ---------------- DON HANG ---------------- */
async function loadOrders() {
  const q = new URLSearchParams({status: $('of-status').value, zone: $('of-zone').value});
  const rows = await api('/api/orders?' + q);
  $('orders').innerHTML = '<tr><th>Mã đơn</th><th>QR</th><th>Loại</th><th>Khu</th><th>Trạng thái</th><th>Tạo</th><th>Thời gian VC</th></tr>' +
    rows.map(o => '<tr class="click" onclick="openOrder(\'' + esc(o.order_id) + '\')"><td>' + esc(o.order_id) + '</td><td>' + esc(o.qr_code || '-') + '</td><td>' + (o.cargo_type ?? '-') +
      '</td><td>' + esc(o.zone || '-') + '</td><td class="st st-' + o.status + '">' + o.status + '</td><td>' + fmtTs(o.created_ts) + '</td><td>' + (o.duration_s ? o.duration_s.toFixed(1) + ' s' : '-') + '</td></tr>').join('') ||
    '<tr><td class="muted">Chưa có đơn.</td></tr>';
}
['of-status', 'of-zone'].forEach(i => $(i).onchange = loadOrders);
async function openOrder(id) {
  const d = await api('/api/orders/' + encodeURIComponent(id)), o = d.order;
  $('order-detail').hidden = false; $('od-title').textContent = 'Đơn ' + o.order_id;
  $('od-info').innerHTML = '<dl class="kv">' + [['Trạng thái', o.status], ['QR', o.qr_code || '-'], ['Loại hàng', o.cargo_type ?? '-'], ['Khu đích', o.zone || '-'],
    ['Tạo', fmtTs(o.created_ts)], ['Lấy hàng', fmtTs(o.picked_ts)], ['Giao xong', fmtTs(o.delivered_ts)], ['Thời gian vận chuyển', o.duration_s ? o.duration_s + ' s' : '-'],
    ['Chuyến', o.trip_id ?? '-']].map(([k, v]) => '<dt>' + k + '</dt><dd>' + esc(v) + '</dd>').join('') + '</dl>';
  $('od-photo').innerHTML = o.photo_path ? '<img src="/photos/' + encodeURIComponent(o.photo_path.split('/').pop()) + '" alt="ảnh thùng">' : '<span class="muted">Không có ảnh thùng.</span>';
  const t0 = o.created_ts;
  const items = d.steps.map(x => ({ts: x.ts, h: '<b>' + esc(x.step) + '</b> ' + esc(x.detail)})).concat(d.events.map(e => ({ts: e.ts, h: '<span class="sev-' + e.severity + '">' + esc(e.type) + '</span> ' + esc(e.message)})))
    .sort((a, b) => a.ts - b.ts);
  $('od-tl').innerHTML = items.map(i => '<div>+' + (i.ts - t0).toFixed(1) + ' s · ' + i.h + '</div>').join('');
  $('order-detail').scrollIntoView({behavior: 'smooth'});
}

/* ---------------- SU KIEN ---------------- */
async function loadEvents() {
  const sev = $('ef-sev').value, rows = await api('/api/events?limit=500' + (sev ? '&min_severity=' + sev : ''));
  $('events').innerHTML = '<tr><th>Thời gian</th><th>Mức</th><th>Loại</th><th>Nội dung</th><th>Đơn</th></tr>' +
    rows.map(e => '<tr><td>' + fmtTs(e.ts) + '</td><td><span class="sev-' + e.severity + '">' + e.severity + '</span></td><td>' + esc(e.type) + '</td><td>' + esc(e.message) + '</td><td>' + esc(e.order_id || '') + '</td></tr>').join('');
}
$('ef-sev').onchange = loadEvents;

/* ---------------- DIEU KHIEN ---------------- */
const CMD_VI = {START: 'BẮT ĐẦU nhiệm vụ', PAUSE: 'TẠM DỪNG', RESUME: 'CHẠY TIẾP', STOP: 'DỪNG và hủy nhiệm vụ', GO_HOME: 'VỀ HOME', LIFT_UP: 'NÂNG càng', LIFT_DOWN: 'HẠ càng', LIFT_HOME: 'VỀ GỐC càng', RESET_ERROR: 'XÓA LỖI'};
function confirmBox(title, text) {
  return new Promise(res => { const d = $('confirm'); $('cf-title').textContent = title; $('cf-text').textContent = text; d.returnValue = ''; d.showModal(); d.onclose = () => res(d.returnValue === 'ok'); });
}
document.querySelectorAll('[data-cmd]').forEach(b => b.onclick = async () => {
  const cmd = b.dataset.cmd, params = {};
  if (cmd === 'START') { const v = $('ct-cargo').value; if (v === 'qr') params.read_qr = true; else params.cargo_type = +v; if ($('ct-nolift').checked) params.no_lift = true; }
  const ok = await confirmBox('Gửi lệnh ' + CMD_VI[cmd] + '?', (stale() ? '⚠ ĐANG MẤT KẾT NỐI VỚI XE. ' : '') + 'Xe sẽ tự kiểm tra an toàn và có thể từ chối. ' +
    (cmd === 'START' ? 'Kiểm tra đường đi trống, hàng sẵn sàng.' : '') + (cmd === 'STOP' ? ' Nút này KHÔNG thay thế E-STOP phần cứng.' : ''));
  if (!ok) return;
  try { await post('/api/commands', {command: cmd, params}); loadCmds(); } catch (e) { if (e.status === 401) openLogin(); else alert(e.message); }
});
async function loadCmds() {
  if (!USER) return;
  const rows = await api('/api/commands?limit=50');
  $('cmds').innerHTML = '<tr><th>Gửi lúc</th><th>Người</th><th>Lệnh</th><th>Kết quả</th><th>Phản hồi từ xe</th><th>Trễ</th></tr>' +
    rows.map(c => '<tr><td>' + fmtT(c.ts) + '</td><td>' + esc(c.username) + '</td><td>' + esc(c.command) + ' <span class="muted small">' + esc(c.params_json !== '{}' ? c.params_json : '') +
      '</span></td><td class="st st-' + c.status + '">' + c.status + '</td><td>' + esc(c.result_msg) + '</td><td>' + (c.ack_ts ? Math.round((c.ack_ts - c.ts) * 1000) + ' ms' : '-') + '</td></tr>').join('');
}

/* ---------------- DANH GIA ---------------- */
async function addStop() {
  if (!USER) { openLogin(); return; }
  const v = parseFloat($('sm-err').value);
  if (Number.isNaN(v)) { $('sm-msg').textContent = 'Nhập sai số (mm)'; return; }
  try { await post('/api/measurements/stop', {station: $('sm-station').value, error_mm: v, note: $('sm-note').value}); $('sm-err').value = ''; $('sm-note').value = ''; $('sm-msg').textContent = 'Đã lưu.'; loadEval(); }
  catch (e) { $('sm-msg').textContent = e.message; }
}
async function loadEval() {
  const [m, ev, stops] = await Promise.all([api('/api/metrics/summary'), api('/api/metrics/evaluation'), api('/api/measurements/stop?limit=100')]);
  const S = (o, k, u, d = 2) => o ? num(o[k], d, u) : 'chưa đo';
  kv($('kv-metrics'), [
    ['Sai số dừng TB / max', m.stop_error_mm ? S(m.stop_error_mm, 'mean', 'mm', 1) + ' / ' + S(m.stop_error_mm, 'max', 'mm', 1) + ' (n=' + m.stop_error_mm.n + ')' : 'chưa đo'],
    ['Độ trễ dừng vật cản', m.obstacle_stop_latency_ms ? S(m.obstacle_stop_latency_ms, 'mean', 'ms', 0) + ' (max ' + S(m.obstacle_stop_latency_ms, 'max', 'ms', 0) + ')' : 'chưa đo'],
    ['Lệch line TB ± σ', m.line_error_cm ? S(m.line_error_cm, 'mean', '', 2) + ' ± ' + S(m.line_error_cm, 'std', 'cm', 2) : 'chưa đo'],
    ['Lệch line max / % < 3 cm', m.line_error_cm ? S(m.line_error_cm, 'max', 'cm', 1) + ' / ' + m.line_error_cm.pct_under_3cm + ' %' : 'chưa đo'],
    ['FPS camera line', S(m.fps_line, 'mean', 'fps', 1)], ['FPS camera hàng', S(m.fps_cargo, 'mean', 'fps', 1)],
    ['Đọc QR thành công', m.qr_success_pct ? m.qr_success_pct.pct + ' % (n=' + m.qr_success_pct.n + ')' : 'chưa đo'],
    ['Trễ lệnh web → xe', m.command_latency_ms ? S(m.command_latency_ms, 'mean', 'ms', 0) + ' (n=' + m.command_latency_ms.n + ')' : 'chưa đo'],
    ['Nhiệt CPU TB / max', m.cpu_temp_c ? S(m.cpu_temp_c, 'mean', '°C', 1) + ' / ' + S(m.cpu_temp_c, 'max', '°C', 1) : 'chưa đo'],
    ['Đơn hàng', m.orders ? m.orders.done + '/' + m.orders.total + ' xong (' + (m.orders.success_pct ?? '-') + ' %)' : 'chưa đo'],
    ['Nâng hạ', m.lift ? m.lift.ok + '/' + m.lift.n + ' đạt' : 'chưa đo'], ['YOLO (độ trễ suy luận)', 'chưa đo (xe chưa dùng YOLO)']]);
  $('evaltbl').innerHTML = '<tr><th>Mã</th><th>Tiêu chí</th><th>Mục tiêu</th><th>Đo được</th><th>Kết luận</th></tr>' +
    ev.map(r => '<tr><td>' + esc(r.code) + '</td><td>' + esc(r.name) + '</td><td>' + (r.target == null ? '<span class="muted">chưa đặt</span>' : esc(r.compare + ' ' + r.target + ' ' + r.unit)) +
      '</td><td>' + (r.value == null ? '<span class="muted">chưa đo</span>' : esc((+r.value).toFixed(2) + ' ' + r.unit)) + '</td><td class="st ' + (r.verdict === 'DAT' ? 'st-DONE' : r.verdict === 'CHUA DAT' ? 'st-FAILED' : 'st-PENDING') + '">' +
      ({DAT: 'ĐẠT', 'CHUA DAT': 'CHƯA ĐẠT', 'chua do': 'chưa đo', 'chua dat muc tieu': 'chưa đặt mục tiêu'}[r.verdict] || r.verdict) + '</td></tr>').join('');
  $('stops').innerHTML = '<tr><th>Lúc</th><th>Trạm</th><th>Sai số</th><th>Ghi chú</th></tr>' + stops.map(x => '<tr><td>' + fmtT(x.ts) + '</td><td>' + esc(x.station) + '</td><td>' + x.error_mm + ' mm</td><td>' + esc(x.note) + '</td></tr>').join('');
}
async function exportAll() {
  if (!USER) { openLogin(); return; }
  const r = await post('/api/report/export_all'); $('ex-msg').textContent = 'Đã ghi: ' + r.files.join(', ');
}

/* ---------------- CAI DAT ---------------- */
async function loadSettings() {
  const s = await api('/api/system');
  kv($('kv-system'), [['Phiên bản', s.version], ['Robot', s.robot_id], ['Backend CPU / RAM', s.backend.cpu_pct + ' % / ' + s.backend.rss_mb + ' MB'],
    ['Máy chủ CPU / nhiệt', s.backend.host_cpu_pct + ' % / ' + (s.backend.host_temp_c ?? '-') + ' °C'], ['CSDL', s.db_path + ' (' + s.db_size_mb + ' MB)'],
    ['Ghi CSDL / bỏ', s.store.written + ' / ' + s.store.dropped], ['Trình duyệt đang xem', s.ws_clients], ['Giữ telemetry', s.retention_days + ' ngày']]);
  const f = s.firebase;
  kv($('kv-fb'), [['Trạng thái', f.state], ['Đã gửi', f.sent], ['Hàng đợi', f.queue + ' / ' + f.queue_max], ['Bỏ (đầy hàng)', f.dropped], ['Lỗi', f.errors],
    ['Lần OK cuối', fmtTs(f.last_ok)], ['Lỗi gần nhất', f.last_error || '-'], ['Database URL', f.db_url || '-']]);
  if (USER && USER.role === 'admin') {
    const us = await api('/api/users');
    $('users').innerHTML = '<tr><th>Tên</th><th>Vai trò</th><th></th></tr>' + us.map(u => '<tr><td>' + esc(u.username) + '</td><td>' + u.role + '</td><td>' +
      (u.username !== USER.username ? '<button class="mini" onclick="delUser(\'' + esc(u.username) + '\')">Xóa</button>' : '') + '</td></tr>').join('');
  }
}
async function changePw() {
  try { await post('/api/me/password', {old_password: $('pw-old').value, new_password: $('pw-new').value}); $('pw-msg').textContent = 'Đã đổi mật khẩu.'; }
  catch (e) { $('pw-msg').textContent = e.status === 401 ? 'Cần đăng nhập' : e.message; }
}
async function addUser() {
  try { await post('/api/users', {username: $('u-name').value, password: $('u-pw').value, role: $('u-role').value}); $('u-msg').textContent = 'Đã thêm.'; loadSettings(); }
  catch (e) { $('u-msg').textContent = e.message; }
}
async function delUser(u) { if (await confirmBox('Xóa tài khoản ' + u + '?', '')) { await api('/api/users/' + encodeURIComponent(u), {method: 'DELETE'}); loadSettings(); } }

/* ---------------- khoi dong ---------------- */
(async () => {
  await whoami(); await loadStations().catch(() => {});
  try { const ev = await api('/api/events?min_severity=WARNING&limit=8'); LASTWARN.push(...ev); renderLastWarn(); } catch (e) { /* bo qua */ }
  show(location.hash.slice(1) || 'tong-quan');
})();
show(location.hash.slice(1) || 'tong-quan'); connect();
