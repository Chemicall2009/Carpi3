let inSettings = false, curCfg = {}, inputsInitialized = false;
setInterval(() => { document.getElementById('clock').innerText = new Date().toTimeString().slice(0,5); }, 1000);

function goHome() {
    inSettings = false;
    document.getElementById('view-home').style.display = 'flex';
    document.getElementById('view-settings').style.display = 'none';
    document.getElementById('btn-settings').classList.remove('active');
    document.getElementById('btn-settings').innerText = '⚙ ОПЦИИ';
    updateDockActive('dock-home');
}

function toggleSettings() {
    inSettings = !inSettings;
    document.getElementById('view-home').style.display = inSettings ? 'none' : 'flex';
    document.getElementById('view-settings').style.display = inSettings ? 'flex' : 'none';
    document.getElementById('btn-settings').classList.toggle('active', inSettings);
    document.getElementById('btn-settings').innerText = inSettings ? '◀ НАЗАД' : '⚙ ОПЦИИ';
    if (inSettings) { refreshUsb(); scanWifi(); }
    updateDockActive(inSettings ? null : 'dock-home');
}

function openSubView(tabIdx) {
    if (!inSettings) toggleSettings();
    setTab(tabIdx);
    const ids = ['dock-devices', 'dock-video', 'dock-car', 'dock-sound', 'dock-expert'];
    updateDockActive(ids[tabIdx]);
}

function updateDockActive(id) {
    ['dock-home', 'dock-devices', 'dock-video', 'dock-car', 'dock-sound', 'dock-expert'].forEach(d => {
        document.getElementById(d).classList.toggle('active', d === id);
    });
}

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
    else if (idx === 5) fetch('/api/mode/rear_cam', {method:'POST'});
    
    // Визуальный отклик
    for (let i = 0; i < 6; i++) document.getElementById('tile-' + i).classList.toggle('selected', i === idx);
}

function playUrl(url, title) { fetch('/api/play', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url, title})}); }
function playCustomUrl() { const url = document.getElementById('inp-vid-url').value.trim(); if (url) playUrl(url, 'Видео по ссылке'); }
function playerCmd(cmd) { fetch('/api/player/' + cmd, {method:'POST'}); }
function mediaCmd(c) { fetch('/api/media/' + c, {method:'POST'}); }
function sysCmd(c) { fetch('/api/system/' + c, {method:'POST'}); }
function wledPreset(ps) { fetch('/api/wled/preset/' + ps, {method:'POST'}); }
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
        if (!inputsInitialized && curCfg.wled_ip) {
            document.getElementById('inp-wled-ip').value = curCfg.wled_ip || '';
            document.getElementById('inp-aa-ip').value = curCfg.aa_wifi_ip || '';
            document.getElementById('inp-iptv-url').value = curCfg.iptv_playlist_url || '';
            inputsInitialized = true;
        }
        
        // Media & EQ
        document.getElementById('m-title').innerText = d.media.title || 'Нет активного трека';
        document.getElementById('m-artist').innerText = d.media.artist || 'Яндекс Музыка · Galaxy S8';
        const eq = document.getElementById('eq-bars'); 
        if (eq) eq.classList.toggle('playing', !!d.media.isPlaying);
        
        document.getElementById('lbl-player-title').innerText = d.player_title || 'Готов';
        document.getElementById('st-cpu').innerText = 'CPU: ' + d.cpu_temp + '°C';
        
        // Hybrid Graphics
        if (d.obd) {
            document.getElementById('obd-lbl').innerText = d.obd.connected ? '⚡ HYBRID ZWR80 (OBD2: ОНЛАЙН)' : '⚡ HYBRID ZWR80 (ДЕМО)';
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
                    fill.style.background = '#10b981'; // CHG Green
                } else {
                    fill.style.left = '50%';
                    fill.style.width = pct + '%';
                    fill.style.background = '#f43f5e'; // PWR Red
                }
            }
            const hvVolt = document.getElementById('obd-hv-volt');
            if (hvVolt) hvVolt.innerText = Math.round(d.obd.hv_volt || 205) + 'V';
            const hvTemp = document.getElementById('obd-hv-temp');
            if (hvTemp) hvTemp.innerText = Math.round(d.obd.hv_temp || 26) + '°C';
            document.getElementById('obd-temp').innerText = d.obd.ice_temp + '°/' + d.obd.inv_temp + '°';
            document.getElementById('obd-volt').innerText = d.obd.aux_volt + 'V';
        }

        // Status Pills
        const s8 = document.getElementById('st-s8'); s8.innerText = d.s8_connected ? 'S8' : 'S8'; s8.classList.toggle('ok', d.s8_connected);
        const bt = document.getElementById('st-bt'); bt.innerText = d.bt_remote ? 'BT' : 'BT'; bt.classList.toggle('ok', d.bt_remote);
        const wl = document.getElementById('st-wled'); wl.innerText = 'WLED'; wl.classList.toggle('ok', d.wled_status === 'Онлайн' || (d.wled_status || '').startsWith('Пресет'));
        
        // WLED Door Glow Simulation
        const glowColor = curCfg.wled_on ? (curCfg.wled_color || '#f5b82e') : 'transparent';
        document.getElementById('glow-left').style.background = glowColor;
        document.getElementById('glow-right').style.background = glowColor;
        document.getElementById('glow-left').style.boxShadow = `0 0 10px ${glowColor}`;
        document.getElementById('glow-right').style.boxShadow = `0 0 10px ${glowColor}`;

        document.getElementById('s8-bat').innerText = 'S8: ' + d.telemetry.batteryPercent + '%';
        document.getElementById('lbl-last-key').innerText = d.last_key;
        document.getElementById('lbl-vol').innerText = (curCfg.master_volume || 85) + '%';
        document.getElementById('wifi-cur').innerText = d.wifi_current || '--';
        document.getElementById('adb-stat').innerText = 'Статус: ' + (d.adb_status || 'Ожидание');
        document.getElementById('bt-scan-lbl').innerText = d.bt_scanning ? 'Сканирование...' : 'Переведите в режим поиска';
        
        // Settings Toggles
        document.getElementById('btn-wled-on').classList.toggle('on', curCfg.wled_on === true);
        document.getElementById('btn-wled-off').classList.toggle('on', curCfg.wled_on === false);
        document.getElementById('cfg-night-on').classList.toggle('on', curCfg.auto_night_mode === true);
        document.getElementById('acc-5').classList.toggle('on', curCfg.acc_shutdown_delay === 5);
        document.getElementById('acc-10').classList.toggle('on', curCfg.acc_shutdown_delay === 10);
        document.getElementById('acc-30').classList.toggle('on', curCfg.acc_shutdown_delay === 30);
        document.getElementById('cam-0').classList.toggle('on', curCfg.camera_dev === '/dev/video0');
        document.getElementById('obd-rf').classList.toggle('on', curCfg.obd_port === '/dev/rfcomm0');

        // Lists
        if (d.usb_devices && d.usb_devices.length > 0) {
            document.getElementById('usb-list').innerHTML = d.usb_devices.map(u => '<div class="list-item"><div><div style="font-size:12px;font-weight:700;">' + u.model + '</div><div style="font-size:9px;color:var(--muted);">' + u.serial + ' · ' + u.status + '</div></div><span class="chip ' + (u.status==='device'?'on':'amber') + '">' + u.status + '</span></div>').join('');
        }
        if (d.bt_devices && d.bt_devices.length > 0) {
            document.getElementById('bt-list').innerHTML = d.bt_devices.map(dev => '<div class="list-item"><div><div style="font-size:12px;font-weight:700;">' + dev.name + '</div><div style="font-size:9px;color:var(--muted);">' + dev.mac + '</div></div><div style="display:flex;gap:4px;">' + (dev.connected?'<button class="chip red" onclick="disconnectBt(\'' + dev.mac + '\')">Откл</button>':'<button class="chip amber" onclick="pairBt(\'' + dev.mac + '\')">Подкл</button>') + '</div></div>').join('');
        }
        if (d.wifi_list && d.wifi_list.length > 0) {
            document.getElementById('wifi-list').innerHTML = d.wifi_list.map(net => '<div class="list-item"><div><div style="font-size:12px;font-weight:700;">' + net.ssid + '</div><div style="font-size:9px;color:var(--muted);">' + net.signal + '%</div></div><button class="chip ' + (net.active?'on':'amber') + '" onclick="connectWifi(\'' + net.ssid + '\')">' + (net.active?'Активна':'Подкл') + '</button></div>').join('');
        }
    } catch(e) {}
}
setInterval(poll, 800);
