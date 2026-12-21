import asyncio
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.request
from flask import Flask, jsonify, render_template, request
import websockets
from remote_bt import SmartTvRemoteHandler, send_mpv_cmd

try:
    from gpiozero import RotaryEncoder, Button
    HAS_GPIO = True
except Exception:
    HAS_GPIO = False

app = Flask(__name__)
CONFIG_PATH = os.path.expanduser("~/car_hub/config.json")
MPV_SOCK = "/tmp/mpv-socket"

DEFAULT_CONFIG = {
    "video_res": "800x480",
    "video_fps": 30,
    "video_bitrate": "4M",
    "turn_screen_off": True,
    "aa_mode": "usb",
    "aa_wifi_ip": "192.168.43.1",
    "master_volume": 85,
    "airplay_name": "Toyota Noah",
    "auto_launch_aa": False,
    "wled_ip": "192.168.43.50",
    "wled_on": True,
    "wled_bri": 180,
    "wled_color": "#f5b82e",
    "wled_preset": 1,
    "acc_shutdown_delay": 10,
    "iptv_m3u_url": "",
    "video_history": [
        {"title": "Lo-Fi Chill Radio 24/7 (YouTube)", "url": "https://www.youtube.com/watch?v=jfKfPfyJRdk"},
        {"title": "4K Автопутешествие по Японии", "url": "https://www.youtube.com/watch?v=V1plL8DQhXY"}
    ]
}

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **json.load(f)}
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)

def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

CONFIG = load_config()

STATE = {
    "mode": "dash",
    "cursor_idx": 0,
    "s8_connected": False,
    "s8_ip": "",
    "bt_remote": False,
    "last_key": "Нажмите кнопку на пульте...",
    "media": {"title": "Нет активного трека", "artist": "Откройте Яндекс Музыку", "isPlaying": False},
    "telemetry": {"batteryPercent": 0, "batteryTempC": 0.0, "volumePercent": 0},
    "obd": {"hv_soc": 64, "hv_volt": 205.2, "ice_temp": 82, "inv_temp": 39, "aux_volt": 14.1},
    "bt_devices": [],
    "bt_scanning": False,
    "usb_devices": [],
    "adb_status": "Ожидание",
    "wifi_list": [],
    "wifi_current": "Проверка...",
    "wled_status": "Ожидание",
    "video_now": "",
    "video_status": "Готов к запуску",
    "iptv_channels": [],
    "config": CONFIG
}

s8_ws = None
s8_loop = None

def stop_all_media_processes():
    os.system("pkill -f mpv >/dev/null 2>&1 || true")
    os.system("pkill -f scrcpy >/dev/null 2>&1 || true")
    os.system("pkill -f uxplay >/dev/null 2>&1 || true")
    os.system("pkill -f autoapp >/dev/null 2>&1 || true")

def play_native_video(url_or_query, title=""):
    url_or_query = url_or_query.strip()
    if not url_or_query:
        return
    
    # Если передан поисковый запрос вместо ссылки — ищем через yt-dlp ytsearch1:
    target = url_or_query if url_or_query.startswith("http") else f"ytsearch1:{url_or_query}"
    display_title = title or url_or_query[:45]

    STATE["mode"] = "mpv"
    STATE["video_now"] = display_title
    STATE["video_status"] = "Загрузка потока..."
    stop_all_media_processes()

    # Сохраняем в историю
    hist = CONFIG.get("video_history", [])
    # Удаляем дубликаты
    hist = [h for h in hist if h.get("url") != url_or_query]
    hist.insert(0, {"title": display_title, "url": url_or_query})
    CONFIG["video_history"] = hist[:10]
    save_config(CONFIG)

    # Ограничиваем качество до 480p/720p для плавного декодирования на Pi 3
    max_h = "480" if CONFIG.get("video_res") == "800x480" else "720"
    ytdl_fmt = f"bestvideo[height<={max_h}]+bestaudio/best[height<={max_h}]/best"

    cmd = (
        f"DISPLAY=:0 mpv --fs --no-border --ontop "
        f"--input-ipc-server={MPV_SOCK} "
        f"--ytdl-format='{ytdl_fmt}' "
        f"--cache=yes --demuxer-max-bytes=30M "
        f"--osd-level=1 --osd-font-size=28 "
        f"'{target}' >/tmp/mpv.log 2>&1 &"
    )
    os.system(cmd)
    STATE["video_status"] = "Воспроизведение"

def parse_m3u_playlist():
    m3u_url = CONFIG.get("iptv_m3u_url", "").strip()
    if not m3u_url:
        return
    def _fetch():
        try:
            req = urllib.request.Request(m3u_url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=5).read().decode("utf-8", errors="ignore")
            channels = []
            cur_name = "Канал"
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("#EXTINF:"):
                    parts = line.split(",", 1)
                    if len(parts) == 2:
                        cur_name = parts[1].strip()
                elif line.startswith("http"):
                    channels.append({"title": cur_name, "url": line})
            STATE["iptv_channels"] = channels[:40]
        except Exception:
            pass
    threading.Thread(target=_fetch, daemon=True).start()

def switch_mode(new_mode, sub_opt=None):
    STATE["mode"] = new_mode
    stop_all_media_processes()
    
    if new_mode == "aa":
        aa_type = sub_opt or CONFIG.get("aa_mode", "usb")
        if aa_type == "wifi":
            ip = CONFIG.get("aa_wifi_ip") or STATE["s8_ip"] or "192.168.43.1"
            os.system(f"DISPLAY=:0 autoapp --wifi {ip} >/dev/null 2>&1 &")
        else:
            os.system("DISPLAY=:0 autoapp >/dev/null 2>&1 &")
    elif new_mode == "navi_s8":
        os.system("adb shell monkey -p ru.yandex.yandexnavi -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 &")
        os.system("DISPLAY=:0 scrcpy --fullscreen --turn-screen-off --stay-awake --max-size=800 --video-bit-rate=4M --max-fps=30 >/dev/null 2>&1 &")
    elif new_mode == "airplay":
        name = CONFIG.get("airplay_name", "Toyota Noah")
        fps = CONFIG.get("video_fps", 30)
        os.system(f"DISPLAY=:0 uxplay -n '{name}' -fs -fps {fps} >/dev/null 2>&1 &")

def push_wled_state():
    ip = CONFIG.get("wled_ip", "").strip()
    if not ip:
        return
    hex_c = CONFIG.get("wled_color", "#f5b82e").lstrip("#")
    try:
        r, g, b = int(hex_c[0:2], 16), int(hex_c[2:4], 16), int(hex_c[4:6], 16)
    except Exception:
        r, g, b = 245, 184, 46
    payload = {"on": bool(CONFIG.get("wled_on", True)), "bri": int(CONFIG.get("wled_bri", 180)), "seg": [{"col": [[r, g, b]]}]}
    def _send():
        try:
            req = urllib.request.Request(f"http://{ip}/json/state", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                STATE["wled_status"] = "Онлайн" if resp.status == 200 else f"HTTP {resp.status}"
        except Exception:
            STATE["wled_status"] = "Нет связи"
    threading.Thread(target=_send, daemon=True).start()

def push_wled_preset(ps):
    ip = CONFIG.get("wled_ip", "").strip()
    if not ip:
        return
    CONFIG["wled_preset"] = ps
    save_config(CONFIG)
    def _send():
        try:
            req = urllib.request.Request(f"http://{ip}/json/state", data=json.dumps({"on": True, "ps": int(ps)}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=1.5)
            STATE["wled_status"] = f"Пресет #{ps}"
        except Exception:
            STATE["wled_status"] = "Нет связи"
    threading.Thread(target=_send, daemon=True).start()

def send_to_s8(payload_dict):
    global s8_ws, s8_loop
    if s8_ws and s8_loop:
        asyncio.run_coroutine_threadsafe(s8_ws.send(json.dumps(payload_dict)), s8_loop)

def handle_system_action(act):
    if act == "vol_up":
        CONFIG["master_volume"] = min(100, CONFIG["master_volume"] + 5)
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {CONFIG['master_volume']}% >/dev/null 2>&1 &")
        send_to_s8({"type": "command", "action": "VOLUME_UP"})
        save_config(CONFIG)
    elif act == "vol_down":
        CONFIG["master_volume"] = max(0, CONFIG["master_volume"] - 5)
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {CONFIG['master_volume']}% >/dev/null 2>&1 &")
        send_to_s8({"type": "command", "action": "VOLUME_DOWN"})
        save_config(CONFIG)
    elif act.startswith("activate_tile_"):
        idx = int(act.split("_")[-1])
        if idx == 0: switch_mode("navi_s8")
        elif idx == 1: switch_mode("aa")
        elif idx == 2: switch_mode("airplay")
        elif idx == 3: 
             # Плитка "Видео и Поиск" открывает интерфейс видео, но не запускает плеер сразу
             STATE["mode"] = "dash" # Остаемся на дашборде, но JS переключит вид
        elif idx == 4: 
             # Плитка IPTV
             STATE["mode"] = "dash"

# --- USB / Wi-Fi / BT менеджеры ---
def refresh_usb_devices():
    devs = []
    try:
        out = subprocess.check_output(["adb", "devices", "-l"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line: continue
            parts = line.split()
            serial = parts[0]
            status = parts[1] if len(parts) > 1 else "unknown"
            model = next((p.split(":", 1)[1].replace("_", " ") for p in parts[2:] if p.startswith("model:")), "Android Device")
            devs.append({"serial": serial, "status": status, "model": model, "type": "Wi-Fi" if ":" in serial else "USB"})
    except Exception:
        pass
    STATE["usb_devices"] = devs

def refresh_bt_devices():
    try:
        out = subprocess.check_output(["bluetoothctl", "devices"], text=True, stderr=subprocess.DEVNULL)
        paired_out = subprocess.check_output(["bluetoothctl", "devices", "Paired"], text=True, stderr=subprocess.DEVNULL)
        paired_macs = set(re.findall(r"([0-9A-Fa-f:]{17})", paired_out))
        devs = []
        for line in out.splitlines():
            m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
            if m:
                mac, name = m.group(1), m.group(2)
                info = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True).stdout
                devs.append({"mac": mac, "name": name, "paired": mac in paired_macs, "connected": "Connected: yes" in info})
        STATE["bt_devices"] = devs
    except Exception:
        pass

def scan_bt_async():
    if STATE["bt_scanning"]: return
    STATE["bt_scanning"] = True
    def _run():
        try:
            subprocess.run(["bluetoothctl", "--timeout", "8", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            refresh_bt_devices()
        finally:
            STATE["bt_scanning"] = False
    threading.Thread(target=_run, daemon=True).start()

def refresh_wifi_async():
    def _run():
        try:
            active_ssid = "Не подключено"
            nets, seen = [], set()
            res = subprocess.check_output(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL", "dev", "wifi", "list"], text=True, stderr=subprocess.DEVNULL)
            for line in res.splitlines():
                parts = line.split(":")
                if len(parts) >= 3 and parts[1] and parts[1] not in seen:
                    seen.add(parts[1])
                    in_use = parts[0] == "*"
                    if in_use: active_ssid = parts[1]
                    nets.append({"ssid": parts[1], "signal": parts[2], "active": in_use})
            STATE["wifi_current"] = active_ssid
            STATE["wifi_list"] = nets[:8]
        except Exception:
            STATE["wifi_current"] = "Отладка / Нет nmcli"
    threading.Thread(target=_run, daemon=True).start()

def pi_beacon_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    payload = json.dumps({"app": "CarLinkRemote", "role": "pi3_hub", "port": 5000}).encode("utf-8")
    while True:
        try: sock.sendto(payload, ("255.255.255.255", 8767))
        except Exception: pass
        time.sleep(2.5)

def udp_discovery_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", 8766))
    sock.settimeout(2.0)
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            msg = json.loads(data.decode("utf-8", errors="ignore"))
            if msg.get("app") == "CarLinkRemote" and msg.get("role") == "slave":
                STATE["s8_ip"] = addr[0]
        except socket.timeout:
            continue
        except Exception:
            time.sleep(1)

async def s8_client_loop():
    global s8_ws
    while True:
        ip = STATE["s8_ip"]
        if not ip:
            await asyncio.sleep(2)
            continue
        try:
            async with websockets.connect(f"ws://{ip}:8765", ping_interval=10, ping_timeout=5) as ws:
                s8_ws = ws
                STATE["s8_connected"] = True
                async for raw in ws:
                    data = json.loads(raw)
                    if data.get("type") == "media_state": STATE["media"] = data
                    elif data.get("type") == "telemetry": STATE["telemetry"] = data
        except Exception:
            STATE["s8_connected"] = False
            s8_ws = None
            await asyncio.sleep(3)

def start_async_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(s8_client_loop())

def gpio_worker():
    if not HAS_GPIO: return
    try:
        rotor = RotaryEncoder(17, 18, max_steps=0)
        btn = Button(27, pull_up=True, bounce_time=0.05, hold_time=1.2)
        acc = Button(26, pull_up=True, bounce_time=0.2)

        def on_rotate():
            steps = rotor.steps
            rotor.steps = 0
            if STATE["mode"] == "mpv":
                send_mpv_cmd(["seek", 15 if steps > 0 else -15])
            elif STATE["mode"] == "aa":
                os.system(f"DISPLAY=:0 xdotool key {'2' if steps > 0 else '1'} >/dev/null 2>&1 &")
            elif STATE["mode"] == "dash":
                STATE["cursor_idx"] = (STATE["cursor_idx"] + (1 if steps > 0 else -1)) % 6

        def on_click():
            if STATE["mode"] == "mpv":
                send_mpv_cmd(["cycle", "pause"])
            elif STATE["mode"] == "aa":
                os.system("DISPLAY=:0 xdotool key Return >/dev/null 2>&1 &")
            elif STATE["mode"] == "dash":
                handle_system_action(f"activate_tile_{STATE['cursor_idx']}")

        def on_hold():
            switch_mode("dash")

        def on_acc_off():
            time.sleep(int(CONFIG.get("acc_shutdown_delay", 10)))
            if not acc.is_pressed:
                os.system("sudo shutdown -h now")

        rotor.when_rotated = on_rotate
        btn.when_released = on_click
        btn.when_held = on_hold
        acc.when_released = on_acc_off
        
        while True: time.sleep(1)
    except Exception as e:
        print(f"[GPIO] Error: {e}")

@app.route("/")
def index(): return render_template("index.html")

@app.route("/api/state")
def api_state(): return jsonify(STATE)

@app.route("/api/mode/<mode_name>", methods=["POST", "GET"])
def api_mode(mode_name):
    switch_mode(mode_name, request.args.get("sub"))
    return jsonify({"ok": True, "mode": mode_name})

@app.route("/api/play_url", methods=["POST", "GET"])
def api_play_url():
    data = request.get_json(silent=True) or {}
    url = data.get("url") or request.args.get("url", "")
    title = data.get("title") or request.args.get("title", "")
    if url:
        play_native_video(url, title)
        return jsonify({"ok": True, "playing": url})
    return jsonify({"ok": False}), 400

@app.route("/api/mpv/<cmd>", methods=["POST"])
def api_mpv(cmd):
    if cmd == "pause": send_mpv_cmd(["cycle", "pause"])
    elif cmd == "fwd": send_mpv_cmd(["seek", 15])
    elif cmd == "rew": send_mpv_cmd(["seek", -15])
    elif cmd == "stop": switch_mode("dash")
    return jsonify({"ok": True})

@app.route("/api/media/<cmd>", methods=["POST", "GET"])
def api_media(cmd):
    mapping = {"playpause": "PLAY_PAUSE", "next": "NEXT", "prev": "PREVIOUS", "like": "LIKE", "alice": "TRIGGER_ALICE"}
    if cmd in mapping:
        send_to_s8({"type": "command", "action": mapping[cmd]})
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 400

@app.route("/api/config", methods=["POST"])
def api_config():
    data = request.get_json(silent=True) or {}
    CONFIG.update(data)
    STATE["config"] = CONFIG
    save_config(CONFIG)
    if "master_volume" in data:
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {CONFIG['master_volume']}% >/dev/null 2>&1 &")
    if any(k.startswith("wled_") for k in data):
        push_wled_state()
    if "iptv_m3u_url" in data:
        parse_m3u_playlist()
    return jsonify({"ok": True})

@app.route("/api/config/reset", methods=["POST"])
def api_config_reset():
    CONFIG.clear(); CONFIG.update(DEFAULT_CONFIG); STATE["config"] = CONFIG; save_config(CONFIG)
    return jsonify({"ok": True})

@app.route("/api/wled/preset/<int:ps>", methods=["POST"])
def api_wled_preset(ps):
    push_wled_preset(ps); return jsonify({"ok": True})

@app.route("/api/usb/refresh", methods=["POST"])
def api_usb_refresh():
    refresh_usb_devices(); return jsonify({"ok": True})

@app.route("/api/usb/tcpip", methods=["POST"])
def api_usb_tcpip():
    def _run():
        subprocess.run(["adb", "tcpip", "5555"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        ip = STATE.get("s8_ip") or CONFIG.get("aa_wifi_ip")
        if ip:
            res = subprocess.run(["adb", "connect", f"{ip}:5555"], capture_output=True, text=True)
            STATE["adb_status"] = res.stdout.strip() or "Подключено"
        refresh_usb_devices()
    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/adb/connect", methods=["POST"])
def api_adb_connect():
    ip = (request.get_json(silent=True) or {}).get("ip", "").strip()
    if ip:
        def _conn():
            res = subprocess.run(["adb", "connect", ip if ":" in ip else f"{ip}:5555"], capture_output=True, text=True)
            STATE["adb_status"] = res.stdout.strip() or ip
            refresh_usb_devices()
        threading.Thread(target=_conn, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/bt/scan", methods=["POST"])
def api_bt_scan(): scan_bt_async(); return jsonify({"ok": True})

@app.route("/api/bt/pair", methods=["POST"])
def api_bt_pair():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac:
        def _pair():
            for c in ["pair", "trust", "connect"]:
                subprocess.run(["bluetoothctl", c, mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            refresh_bt_devices()
        threading.Thread(target=_pair, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/bt/disconnect", methods=["POST"])
def api_bt_disconnect():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac:
        subprocess.run(["bluetoothctl", "disconnect", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        refresh_bt_devices()
    return jsonify({"ok": True})

@app.route("/api/bt/remove", methods=["POST"])
def api_bt_remove():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac:
        subprocess.run(["bluetoothctl", "remove", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        refresh_bt_devices()
    return jsonify({"ok": True})

@app.route("/api/wifi/scan", methods=["POST"])
def api_wifi_scan(): refresh_wifi_async(); return jsonify({"ok": True})

@app.route("/api/wifi/connect", methods=["POST"])
def api_wifi_connect():
    data = request.get_json(silent=True) or {}
    ssid, pwd = data.get("ssid", ""), data.get("password", "")
    if ssid:
        def _conn():
            cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", pwd] if pwd else [])
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            refresh_wifi_async()
        threading.Thread(target=_conn, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/system/<cmd>", methods=["POST", "GET"])
def api_system(cmd):
    if cmd == "update": os.system("bash /home/pi/car_hub/scripts/update_from_git.sh >/tmp/carhub_update.log 2>&1 &")
    elif cmd == "reboot": os.system("sudo reboot &")
    elif cmd == "shutdown": os.system("sudo shutdown -h now &")
    return jsonify({"ok": True})

if __name__ == "__main__":
    refresh_usb_devices()
    refresh_bt_devices()
    refresh_wifi_async()
    parse_m3u_playlist()
    threading.Thread(target=pi_beacon_worker, daemon=True).start()
    threading.Thread(target=udp_discovery_worker, daemon=True).start()
    threading.Thread(target=start_async_loop, daemon=True).start()
    threading.Thread(target=gpio_worker, daemon=True).start()
    
    bt_handler = SmartTvRemoteHandler(STATE, switch_mode, send_to_s8, handle_system_action)
    bt_handler.start()
    
    app.run(host="0.0.0.0", port=5000, debug=False)
