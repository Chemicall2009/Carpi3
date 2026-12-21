let curCfg = {}, inSettings = false, inputsInit = false;
const THEMES = ['obsidian', 'nordic', 'emerald', 'amber', 'violet', 'titanium'];
setInterval(() => { document.getElementById('clock').innerText = new Date().toTimeString().slice(0,5); }, 1000);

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
    // Logic for widget tabs if needed, currently simplified to direct actions
}

function toggleSettings() {
    inSettings = !inSettings;
    document.getElementById('view-main').style.display = inSettings ? 'none' : 'grid';
    document.getElementById('view-settings').style.display = inSettings ? 'flex' : 'none';
    const sBtn = document.getElementById('dnav-set');
    sBtn.classList.toggle('active', inSettings);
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
function unlockExpert() { if (document.getElementById('inp-exp-code').value === '1001') { document.getElementById('expert-lock').style.display = 'none'; document.getElementById('expert-panel').style.display = 'flex'; } }
function playFromSettings() {
    const url = document.getElementById('inp-vid-url-set').value.trim();
    if (url) { toggleSettings(); fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title:'Поток MPV'})}); }
}

async function poll() {
    try {
        const r = await fetch('/api/state');
        const d = await r.json();
        curCfg = d.config || {};
        
        // Theme Init
        if (curCfg.ui_theme && THEMES.includes(curCfg.ui_theme)) {
            document.body.setAttribute('data-theme', curCfg.ui_theme);
            THEMES.forEach(k => {
                const el = document.getElementById('thm-' + k);
                if (el) el.classList.toggle('active', k === curCfg.ui_theme);
            });
        }

        // Inputs Init
        if (!inputsInit && curCfg.wled_ip) {
            document.getElementById('inp-wled-ip').value = curCfg.wled_ip || '';
            document.getElementById('inp-aa-ip').value = curCfg.aa_wifi_ip || '';
            document.getElementById('inp-iptv-url').value = curCfg.iptv_playlist_url || '';
            inputsInit = true;
        }

        // UI Updates
        document.getElementById('m-title').innerText = d.media.title || 'Нет активного трека';
        document.getElementById('m-artist').innerText = d.media.artist || 'Яндекс Музыка · Galaxy S8';
        document.getElementById('st-cpu').innerText = 'CPU: ' + d.cpu_temp + '°C';
        document.getElementById('lbl-vol-set').innerText = (curCfg.master_volume || 85) + '%';
        document.getElementById('lbl-player-title').innerText = d.player_title || 'Готов к работе';
        
        const s8 = document.getElementById('st-s8');
        s8.innerText = d.s8_connected ? 'S8 · 5G' : 'S8 · Ожидание';
        s8.classList.toggle('ok', d.s8_connected);
        
        document.getElementById('s8-bat').innerText = 'Galaxy S8: ' + d.telemetry.batteryPercent + '%';
        document.getElementById('st-wled').innerText = 'WLED: ' + (d.wled_status || '--');
        document.getElementById('adb-stat').innerText = 'Статус: ' + (d.adb_status || 'Ожидание');

        // Hybrid Graphics
        if (d.obd) {
            document.getElementById('obd-lbl').innerText = d.obd.connected ? 'Гибрид · OBD-II Онлайн' : 'Гибрид · EV / Демо';
            const soc = Number(d.obd.hv_soc || 64);
            document.getElementById('obd-soc').innerText = Math.round(soc) + '%';
            const activeSegs = Math.max(1, Math.min(8, Math.round((soc / 85) * 8)));
            const segEls = document.querySelectorAll('#soc-segs .soc-seg');
            segEls.forEach((el, idx) => {
                el.classList.toggle('on', idx < activeSegs && soc >= 38);
                el.classList.toggle('low', idx < activeSegs && soc < 38);
            });
            const curr = Number(d.obd.hv_current || 0);
            const fill = document.getElementById('flow-fill');
            if (fill) {
                const pct = Math.min(50, (Math.abs(curr) / 60) * 50);
                if (curr < 0) {
                    fill.style.left = (50 - pct) + '%';
                    fill.style.width = pct + '%';
                    fill.style.background = '#10b981';
                } else {
                    fill.style.left = '50%';
                    fill.style.width = pct + '%';
                    fill.style.background = '#f43f5e';
                }
            }
            document.getElementById('obd-hv-volt').innerText = Math.round(d.obd.hv_volt || 205) + 'V';
            document.getElementById('obd-hv-temp').innerText = Math.round(d.obd.hv_temp || 26) + '°C';
            document.getElementById('obd-temp').innerText = d.obd.ice_temp + '°/' + d.obd.inv_temp + '°';
            document.getElementById('obd-volt').innerText = d.obd.aux_volt + 'V';
        }

        // Toggles
        document.getElementById('btn-wled-on').classList.toggle('on', curCfg.wled_on === true);
        document.getElementById('btn-wled-off').classList.toggle('on', curCfg.wled_on === false);
        document.getElementById('cfg-night-on').classList.toggle('on', curCfg.auto_night_mode === true);
        document.getElementById('ov-0').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video0');
        document.getElementById('ov-1').classList.toggle('on', curCfg.overtake_cam_dev === '/dev/video1');
        document.getElementById('ov-flip').classList.toggle('on', curCfg.overtake_cam_flip === true);
        document.getElementById('pk-0').classList.toggle('on', curCfg.front_cam_dev === '/dev/video0');
        document.getElementById('pk-1').classList.toggle('on', curCfg.front_cam_dev === '/dev/video1');
        document.getElementById('pk-lines').classList.toggle('on', curCfg.front_cam_lines === true);
        document.getElementById('obd-rf').classList.toggle('on', curCfg.obd_port === '/dev/rfcomm0');
        document.getElementById('obd-usb').classList.toggle('on', curCfg.obd_port === '/dev/ttyUSB0');

    } catch(e) {}
}
setInterval(poll, 800);
