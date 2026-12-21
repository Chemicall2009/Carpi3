let curCfg = {};
const THEMES = ['obsidian', 'nordic', 'emerald', 'amber', 'violet', 'titanium'];
setInterval(() => { document.getElementById('clock').innerText = new Date().toLocaleTimeString('ru-RU', {hour:'2-digit', minute:'2-digit'}); }, 1000);

function setTheme(t) {
  if (!THEMES.includes(t)) t = 'obsidian';
  document.body.setAttribute('data-theme', t);
  THEMES.forEach(k => {
    const el = document.getElementById('thm-' + k);
    if (el) el.classList.toggle('active', k === t);
  });
  fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ui_theme: t})});
}

function setWidgetTab(idx) {
  for (let i = 0; i < 4; i++) {
    document.getElementById('wtab-' + i).classList.toggle('active', i === idx);
    document.getElementById('wbody-' + i).classList.toggle('active', i === idx);
    const dBtn = document.getElementById('dnav-' + i);
    if (dBtn) dBtn.classList.toggle('active', i === idx);
  }
}

function mediaCmd(c) { fetch('/api/media/' + c, {method:'POST'}); }
function playerCmd(c) { fetch('/api/player/' + c, {method:'POST'}); }
function sysCmd(c) { fetch('/api/system/' + c, {method:'POST'}); }

function changeVol(d) {
  const nv = Math.max(0, Math.min(100, (curCfg.master_volume || 85) + d));
  fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({master_volume: nv})});
}

function playCustomUrl() {
  const url = document.getElementById('inp-vid-url').value.trim();
  if (url) fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title:'Поток MPV'})});
}

async function poll() {
  try {
    const r = await fetch('/api/state');
    const d = await r.json();
    curCfg = d.config || {};
    
    if (curCfg.ui_theme && THEMES.includes(curCfg.ui_theme)) {
      // Не меняем тему если пользователь не выбрал её явно, но обновляем состояние
      // document.body.setAttribute('data-theme', curCfg.ui_theme); 
    }
    
    document.getElementById('m-title').innerText = d.media.title || 'Нет активного трека';
    document.getElementById('m-artist').innerText = d.media.artist || 'Яндекс Музыка · Galaxy S8';
    document.getElementById('st-cpu').innerText = `CPU ${d.cpu_temp}°C`;
    document.getElementById('lbl-vol').innerText = (curCfg.master_volume || 85) + '%';
    
    const s8 = document.getElementById('st-s8');
    s8.innerText = d.s8_connected ? 'S8 · 5G' : 'S8 · Ожидание';
    s8.classList.toggle('ok', d.s8_connected);
    
    document.getElementById('s8-bat').innerText = `Galaxy S8: ${d.telemetry.batteryPercent}% (${d.telemetry.batteryTempC}°C)`;
    document.getElementById('st-wled').innerText = 'WLED: ' + (d.wled_status || '--');
    
    if (d.obd) {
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
  } catch(e) {}
}
setInterval(poll, 800);
