let curCfg = {}, inSettings = false, inputsInit = false;
const THEMES = ['obsidian', 'nordic', 'emerald', 'amber', 'violet', 'titanium'];
setInterval(() => { document.getElementById('clock').innerText = new Date().toLocaleTimeString('ru-RU', {hour:'2-digit', minute:'2-digit'}); }, 1000);

function setTheme(t) {
  if (!THEMES.includes(t)) t = 'obsidian';
  document.body.setAttribute('data-theme', t);
  THEMES.forEach(k => {
    const el = document.getElementById('thm-' + k);
    if (el) el.classList.toggle('active', k === t);
  });
  saveCfg({ui_theme: t});
}

function goNav() {
  if (inSettings) toggleSettings();
  fetch('/api/mode/navi', {method:'POST'});
}

function openWidget(idx) {
  if (inSettings) toggleSettings();
  setWidgetTab(idx);
}

function setWidgetTab(idx) {
  for (let i = 0; i < 4; i++) {
    document.getElementById('wtab-' + i).classList.toggle('active', i === idx);
    document.getElementById('wbody-' + i).style.display = (i === idx) ? 'flex' : 'none';
    const dBtn = document.getElementById('dnav-' + i);
    if (dBtn) dBtn.classList.toggle('active', i === idx && !inSettings);
  }
}

function toggleSettings() {
  inSettings = !inSettings;
  document.getElementById('view-main').style.display = inSettings ? 'none' : 'grid';
  document.getElementById('view-settings').style.display = inSettings ? 'flex' : 'none';
  const sBtn = document.getElementById('dnav-set');
  sBtn.classList.toggle('active', inSettings);
  sBtn.innerText = inSettings ? '◀ Закрыть опции' : '⚙ Настройки';
  if (inSettings) {
    fetch('/api/usb/refresh', {method:'POST'});
    fetch('/api/wifi/scan', {method:'POST'});
  }
}

function setSettingsTab(idx) {
  for (let i = 0; i < 5; i++) {
    document.getElementById('stab-' + i).classList.toggle('active', i === idx);
    document.getElementById('spane-' + i).style.display = (i === idx) ? 'flex' : 'none';
  }
}

function setDevSub(sub) {
  ['usb', 'wifi', 'bt'].forEach(k => {
    document.getElementById('dpane-' + k).style.display = (k === sub) ? 'flex' : 'none';
    document.getElementById('dsub-' + k).classList.toggle('amber', k === sub);
  });
  if (sub === 'usb') fetch('/api/usb/refresh', {method:'POST'});
  if (sub === 'wifi') fetch('/api/wifi/scan', {method:'POST'});
  if (sub === 'bt') fetch('/api/bt/scan', {method:'POST'});
}

function saveCfg(patch) { fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(patch)}); }
function mediaCmd(c) { fetch('/api/media/' + c, {method:'POST'}); }
function playerCmd(c) { fetch('/api/player/' + c, {method:'POST'}); }
function sysCmd(c) { fetch('/api/system/' + c, {method:'POST'}); }

function changeVol(d) { saveCfg({master_volume: Math.max(0, Math.min(100, (curCfg.master_volume || 85) + d))}); }

function unlockExpert() { 
  if (document.getElementById('inp-exp-code').value === '1001') { 
    document.getElementById('expert-lock').style.display = 'none'; 
    document.getElementById('expert-panel').style.display = 'flex'; 
  } 
}

function playCustomUrl() {
  const url = document.getElementById('inp-vid-url').value.trim();
  if (url) fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title:'Поток MPV'})});
}

function playFromSettings() {
  const url = document.getElementById('inp-vid-url-set').value.trim();
  if (url) { toggleSettings(); fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title:'Поток MPV'})}); }
}

function pairBt(mac) { fetch('/api/bt/pair', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function disconnectBt(mac) { fetch('/api/bt/disconnect', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function removeBt(mac) { fetch('/api/bt/remove', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac})}); }
function connectWifi(ssid) { fetch('/api/wifi/connect', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ssid, password: document.getElementById('inp-wifi-pwd').value})}); }

async function poll() {
  try {
    const r = await fetch('/api/state');
    const d = await r.json();
    curCfg = d.config || {};
    
    if (curCfg.ui_theme && THEMES.includes(curCfg.ui_theme)) {
      document.body.setAttribute('data-theme', curCfg.ui_theme);
      THEMES.forEach(k => {
        const el = document.getElementById('thm-' + k);
        if (el) el.classList.toggle('active', k === curCfg.ui_theme);
      });
    }
    
    if (!inputsInit && curCfg.wled_ip) {
      document.getElementById('inp-wled-ip').value = curCfg.wled_ip || '';
      document.getElementById('inp-aa-ip').value = curCfg.aa_wifi_ip || '';
      document.getElementById('inp-iptv-url').value = curCfg.iptv_playlist_url || '';
      inputsInit = true;
    }
    
    document.getElementById('m-title').innerText = d.media.title || 'Нет активного трека';
    document.getElementById('m-artist').innerText = d.media.artist || 'Яндекс Музыка · Galaxy S8';
    document.getElementById('st-cpu').innerText = `CPU ${d.cpu_temp}°C`;
    document.getElementById('lbl-vol').innerText = (curCfg.master_volume || 85) + '%';
    document.getElementById('lbl-vol-set').innerText = (curCfg.master_volume || 85) + '%';
    document.getElementById('lbl-duck').innerText = (curCfg.ducking_volume || 30) + '%';
    document.getElementById('lbl-last-key').innerText = d.last_key || 'Ожидание...';
    document.getElementById('lbl-player-title').innerText = d.player_title || 'Готов к работе';
    
    const s8 = document.getElementById('st-s8');
    s8.innerText = d.s8_connected ? 'S8 · 5G' : 'S8 · Ожидание';
    s8.classList.toggle('ok', d.s8_connected);
    
    document.getElementById('s8-bat').innerText = `Galaxy S8: ${d.telemetry.batteryPercent}% (${d.telemetry.batteryTempC}°C)`;
    document.getElementById('st-wled').innerText = 'WLED: ' + (d.wled_status || '--');
    document.getElementById('adb-stat').innerText = 'Статус: ' + (d.adb_status || 'Ожидание');
    if (d.adb_status) document.getElementById('adb-banner-stat').innerText = d.adb_status;
    document.getElementById('wifi-cur').innerText = d.wifi_current || '--';
    
    if (d.obd) {
      document.getElementById('obd-lbl').innerText = d.obd.connected ? 'Гибрид · OBD-II Онлайн' : 'Гибрид · EV / Демо';
      document.getElementById('obd-soc').innerText = Math.round(d.obd.hv_soc || 64) + '% ВВБ';
      document.getElementById('obd-ice').innerText = (d.obd.ice_temp || 82) + '°C';
      document.getElementById('obd-inv').innerText = (d.obd.inv_temp || 39) + '°C';
      document.getElementById('obd-hv-volt').innerText = Math.round(d.obd.hv_volt || 205) + 'V';
      document.getElementById('obd-hv-temp').innerText = Math.round(d.obd.hv_temp || 26) + '°C';
      const curr = Number(d.obd.hv_current || 0);
      document.getElementById('obd-curr').innerText = (curr > 0 ? '+' : '') + curr.toFixed(1) + 'A';
      document.getElementById('obd-volt').innerText = (d.obd.aux_volt || 14.1) + ' В';
      document.getElementById('obd-temp').innerText = `${d.obd.ice_temp}° / ${d.obd.inv_temp}°`;
    }
    
    // Settings Buttons State
    document.getElementById('btn-wled-on').classList.toggle('on', curCfg.wled_on === true);
    document.getElementById('btn-wled-off').classList.toggle('on', curCfg.wled_on === false);
    document.getElementById('cfg-night-on').classList.toggle('on', curCfg.auto_night_mode === true);
    document.getElementById('acc-5').classList.toggle('on', curCfg.acc_shutdown_delay === 5);
    document.getElementById('acc-10').classList.toggle('on', curCfg.acc_shutdown_delay === 10);
    document.getElementById('acc-30').classList.toggle('on', curCfg.acc_shutdown_delay === 30);
    document.getElementById('duck-20').classList.toggle('on', curCfg.ducking_volume === 20);
    document.getElementById('duck-30').classList.toggle('on', curCfg.ducking_volume === 30);
    document.getElementById('ov-0').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video0');
    document.getElementById('ov-1').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video1');
    document.getElementById('ov-flip').classList.toggle('on', curCfg.overtake_cam_flip === true);
    document.getElementById('pk-0').classList.toggle('on', curCfg.front_cam_dev === '/dev/video0');
    document.getElementById('pk-1').classList.toggle('on', curCfg.front_cam_dev === '/dev/video1');
    document.getElementById('pk-flip').classList.toggle('on', curCfg.front_cam_flip === true);
    document.getElementById('pk-lines').classList.toggle('on', curCfg.front_cam_lines === true);
    document.getElementById('obd-rf').classList.toggle('on', curCfg.obd_port === '/dev/rfcomm0');
    document.getElementById('obd-usb').classList.toggle('on', curCfg.obd_port === '/dev/ttyUSB0');
    
    // Lists
    if (d.usb_devices && d.usb_devices.length > 0) {
      document.getElementById('usb-list').innerHTML = d.usb_devices.map(u => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${u.model} (${u.type})</div><div style="font-size:11px;color:var(--muted);">${u.serial} · ${u.status}</div></div><span class="chip ${u.status==='device'?'on':'amber'}">${u.status}</span></div>`
      ).join('');
    }
    if (d.bt_devices && d.bt_devices.length > 0) {
      document.getElementById('bt-list').innerHTML = d.bt_devices.map(dev => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${dev.name}</div><div style="font-size:11px;color:var(--muted);">${dev.mac}</div></div><div style="display:flex;gap:6px;">${dev.connected?'<button class="chip red" onclick="disconnectBt(\''+dev.mac+'\')">Откл</button>':'<button class="chip amber" onclick="pairBt(\''+dev.mac+'\')">Подкл</button>'}${dev.paired?'<button class="chip red" onclick="removeBt(\''+dev.mac+'\')">✕</button>':''}</div></div>`
      ).join('');
    }
    if (d.wifi_list && d.wifi_list.length > 0) {
      document.getElementById('wifi-list').innerHTML = d.wifi_list.map(net => 
        `<div class="list-item"><div><div style="font-size:13px;font-weight:700;">${net.ssid}</div><div style="font-size:11px;color:var(--muted);">Сигнал: ${net.signal}%</div></div><button class="chip ${net.active?'on':'amber'}" onclick="connectWifi('${net.ssid}')">${net.active?'Активна':'Подкл'}</button></div>`
      ).join('');
    }
  } catch(e) {}
}
setInterval(poll, 800);
