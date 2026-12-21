let inSettings = false, curCfg = {}, inputsInitialized = false;
const THEMES = ['amber', 'lexus', 'tesla', 'hybrid', 'bmw', 'synth'];
const BADGES = { amber: 'NOAH ZWR80', lexus: 'LEXUS F-SPORT', tesla: 'TESLA CYBER OS', hybrid: 'HYBRID SYNERGY', bmw: 'BMW M-SPORT', synth: 'CYBER NEON' };
setInterval(() => { document.getElementById('clock').innerText = new Date().toLocaleTimeString('ru-RU', {hour:'2-digit', minute:'2-digit'}); }, 1000);
function applyThemeLocal(t) {
  if (!THEMES.includes(t)) t = 'amber';
  document.body.setAttribute('data-theme', t);
  document.getElementById('brand-badge').innerText = BADGES[t] || 'NOAH ZWR80';
  THEMES.forEach(k => {
    const btn = document.getElementById('thm-' + k);
    if (btn) btn.classList.toggle('amber', k === t);
  });
}
function setTheme(t) { applyThemeLocal(t); saveCfg({ui_theme: t}); }
function cycleTheme() {
  const cur = document.body.getAttribute('data-theme') || 'amber';
  setTheme(THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length]);
}
function toggleSettings() {
  inSettings = !inSettings;
  document.getElementById('view-home').style.display = inSettings ? 'none' : 'flex';
  document.getElementById('view-settings').style.display = inSettings ? 'flex' : 'none';
  document.getElementById('btn-settings').classList.toggle('active', inSettings);
  document.getElementById('btn-settings').innerText = inSettings ? '◀ Назад' : '⚙ Настройки';
  if (inSettings) { refreshUsb(); scanWifi(); }
}
function openSubView(tabIdx) { if (!inSettings) toggleSettings(); setTab(tabIdx); }
function setTab(idx) {
  for (let i = 0; i < 5; i++) {
    document.getElementById('stab-' + i).classList.toggle('active', i === idx);
    document.getElementById('scont-' + i).style.display = (i === idx) ? 'flex' : 'none';
  }
  if (idx === 0) refreshUsb();
}
function setDevSub(sub) {
  ['usb', 'wifi', 'bt'].forEach(k => {
    document.getElementById('dev-pane-' + k).style.display = (k === sub) ? 'flex' : 'none';
    document.getElementById('dev-sub-' + k).classList.toggle('amber', k === sub);
  });
  if (sub === 'usb') refreshUsb();
  if (sub === 'wifi') scanWifi();
  if (sub === 'bt') scanBt();
}
function runTile(idx) {
  if (idx === 0) fetch('/api/mode/navi', {method:'POST'});
  else if (idx === 1) fetch('/api/mode/aa?sub=usb', {method:'POST'});
  else if (idx === 2) fetch('/api/mode/airplay', {method:'POST'});
  else if (idx === 3) fetch('/api/mode/vk_native', {method:'POST'});
  else if (idx === 4) fetch('/api/mode/movix_native', {method:'POST'});
  else if (idx === 5) fetch('/api/mode/overtake_cam', {method:'POST'});
}
function playUrl(url, title) { fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title})}); }
function playCustomUrl() { const url = document.getElementById('inp-vid-url').value.trim(); if (url) playUrl(url, 'Видео по ссылке'); }
function playerCmd(cmd) { fetch('/api/player/' + cmd, {method:'POST'}); }
function mediaCmd(c) { fetch('/api/media/' + c, {method:'POST'}); }
function sysCmd(c) { fetch('/api/system/' + c, {method:'POST'}); }
function saveCfg(patch) { fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(patch)}); }
function changeVol(delta) { saveCfg({master_volume: Math.max(0, Math.min(100, (curCfg.master_volume || 85) + delta))}); }
function unlockExpert() { if (document.getElementById('inp-exp-code').value === '1001') { document.getElementById('expert-lock').style.display = 'none'; document.getElementById('expert-panel').style.display = 'flex'; } }
function refreshUsb() { fetch('/api/usb/refresh', {method:'POST'}); }
function usbToWifi() { fetch('/api/usb/tcpip', {method:'POST'}); }
function scanBt() { fetch('/api/bt/scan', {method:'POST'}); }
function pairBt(mac) { fetch('/api/bt/pair', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function disconnectBt(mac) { fetch('/api/bt/disconnect', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function removeBt(mac) { fetch('/api/bt/remove', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function scanWifi() { fetch('/api/wifi/scan', {method:'POST'}); }
function connectWifi(ssid) { fetch('/api/wifi/connect', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ssid, password: document.getElementById('inp-wifi-pwd').value})}); }
async function poll() {
  try {
    const r = await fetch('/api/state');
    const d = await r.json();
    curCfg = d.config || {};
    if (curCfg.ui_theme) applyThemeLocal(curCfg.ui_theme);
    if (!inputsInitialized && curCfg.wled_ip) {
      document.getElementById('inp-wled-ip').value = curCfg.wled_ip || '';
      document.getElementById('inp-aa-ip').value = curCfg.aa_wifi_ip || '';
      document.getElementById('inp-iptv-url').value = curCfg.iptv_playlist_url || '';
      inputsInitialized = true;
    }
    document.getElementById('m-title').innerText = d.media.title || 'Нет активного трека';
    document.getElementById('m-artist').innerText = d.media.artist || 'Яндекс Музыка';
    document.getElementById('lbl-player-title').innerText = d.player_title || 'Нет активного видео';
    document.getElementById('st-cpu').innerText = `CPU: ${d.cpu_temp}°C`;
      if (d.version) {
        const vEl = document.getElementById('st-ver');
        if (vEl) vEl.innerText = d.version.version || 'v2.4';
        const expVer = document.getElementById('exp-ver');
        if (expVer) expVer.innerText = d.version.full || 'v2.4';
      }
      if (d.git_update) {
        const msgEl = document.getElementById('git-upd-msg');
        const btnEl = document.getElementById('btn-git-upd');
        if (msgEl) msgEl.innerText = d.git_update.message || '';
        if (btnEl) {
          btnEl.innerText = d.git_update.status === 'running' ? '⏳ Загрузка...' : '⬇ Git Update';
          btnEl.classList.toggle('on', d.git_update.status === 'done');
          btnEl.classList.toggle('red', d.git_update.status === 'error');
        }
      }

    if (d.obd) {
      document.getElementById('obd-lbl').innerText = d.obd.connected ? 'TOYOTA ZWR80 (OBD2: ОНЛАЙН)' : 'TOYOTA ZWR80 (OBD2: ДЕМО)';
      document.getElementById('obd-soc').innerText = d.obd.hv_soc + '%';
      document.getElementById('obd-curr').innerText = (d.obd.hv_current > 0 ? '+' : '') + d.obd.hv_current + 'A';
      document.getElementById('obd-temp').innerText = `${d.obd.ice_temp}°/${d.obd.inv_temp}°`;
      document.getElementById('obd-volt').innerText = d.obd.aux_volt + 'V';
    }
    const s8 = document.getElementById('st-s8'); s8.innerText = d.s8_connected ? 'S8: ОК' : 'S8'; s8.classList.toggle('ok', d.s8_connected);
    const wl = document.getElementById('st-wled'); wl.innerText = 'WLED: ' + (d.wled_status || '--'); wl.classList.toggle('ok', d.wled_status === 'Онлайн');
    document.getElementById('s8-bat').innerText = `S8: ${d.telemetry.batteryPercent}% (${d.telemetry.batteryTempC}°C)`;
    document.getElementById('lbl-last-key').innerText = d.last_key;
    document.getElementById('lbl-vol').innerText = (curCfg.master_volume || 85) + '%';
    document.getElementById('wifi-cur').innerText = d.wifi_current || '--';
    document.getElementById('adb-stat').innerText = 'Статус: ' + (d.adb_status || 'Ожидание');
    document.getElementById('bt-scan-lbl').innerText = d.bt_scanning ? 'Сканирование эфира (8 сек)...' : 'Переведите устройство в режим поиска';
    for (let i = 0; i < 6; i++) document.getElementById('tile-' + i).classList.toggle('selected', d.cursor_idx === i);
    document.getElementById('btn-wled-on').classList.toggle('on', curCfg.wled_on === true);
    document.getElementById('btn-wled-off').classList.toggle('on', curCfg.wled_on === false);
    document.getElementById('cfg-night-on').classList.toggle('on', curCfg.auto_night_mode === true);
    document.getElementById('acc-5').classList.toggle('on', curCfg.acc_shutdown_delay === 5);
    document.getElementById('acc-10').classList.toggle('on', curCfg.acc_shutdown_delay === 10);
    document.getElementById('acc-30').classList.toggle('on', curCfg.acc_shutdown_delay === 30);
    document.getElementById('duck-20').classList.toggle('on', curCfg.ducking_volume === 20);
    document.getElementById('duck-30').classList.toggle('on', curCfg.ducking_volume === 30);
    document.getElementById('duck-50').classList.toggle('on', curCfg.ducking_volume === 50);
    document.getElementById('ov-0').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video0');
    document.getElementById('ov-1').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video1');
    document.getElementById('ov-flip').classList.toggle('on', curCfg.overtake_cam_flip === true);
    document.getElementById('pk-0').classList.toggle('on', curCfg.park_cam_dev === '/dev/video0');
    document.getElementById('pk-1').classList.toggle('on', curCfg.park_cam_dev === '/dev/video1');
    document.getElementById('pk-flip').classList.toggle('on', curCfg.park_cam_flip === true);
    document.getElementById('pk-lines').classList.toggle('on', curCfg.park_cam_lines === true);
    document.getElementById('obd-rf').classList.toggle('on', curCfg.obd_port === '/dev/rfcomm0');
    document.getElementById('obd-usb').classList.toggle('on', curCfg.obd_port === '/dev/ttyUSB0');
    if (d.usb_devices && d.usb_devices.length > 0) {
      document.getElementById('usb-list').innerHTML = d.usb_devices.map(u => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${u.model} (${u.type})</div><div style="font-size:10px;color:var(--muted);">${u.serial} · ${u.status}</div></div><span class="chip ${u.status==='device'?'on':'amber'}">${u.status}</span></div>`
      ).join('');
    }
    if (d.bt_devices && d.bt_devices.length > 0) {
      document.getElementById('bt-list').innerHTML = d.bt_devices.map(dev => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${dev.name}</div><div style="font-size:10px;color:var(--muted);">${dev.mac}</div></div><div style="display:flex;gap:6px;">${dev.connected?'<button class="chip red" onclick="disconnectBt(\''+dev.mac+'\')">Откл</button>':'<button class="chip amber" onclick="pairBt(\''+dev.mac+'\')">Подкл</button>'}${dev.paired?'<button class="chip red" onclick="removeBt(\''+dev.mac+'\')">✕</button>':''}</div></div>`
      ).join('');
    }
    if (d.wifi_list && d.wifi_list.length > 0) {
      document.getElementById('wifi-list').innerHTML = d.wifi_list.map(net => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${net.ssid}</div><div style="font-size:10px;color:var(--muted);">Сигнал: ${net.signal}%</div></div><button class="chip ${net.active?'on':'amber'}" onclick="connectWifi('${net.ssid}')">${net.active?'Активна':'Подкл'}</button></div>`
      ).join('');
    }
    if (d.video_history && d.video_history.length > 0) {
      document.getElementById('vid-history').innerHTML = d.video_history.map(v => 
        `<div class="list-item" onclick="playUrl('${v.url}', '${v.title.replace(/'/g, "\\'")}')"><div style="max-width:520px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px;">${v.title}</div><button class="chip amber">▶</button></div>`
      ).join('');
    }
  } catch(e) {}
}
setInterval(poll, 800);
