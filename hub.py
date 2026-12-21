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
from remote_bt import SmartTvRemoteHandler

try:
    from gpiozero import RotaryEncoder, Button
    HAS_GPIO = True
except Exception:
    HAS_GPIO = False

app = Flask(__name__)
CONFIG_PATH = os.path.expanduser("~/car_hub/config.json")

DEFAULT_CONFIG = {
    "video_res": "800x480",
    "video_fps": 30,
    "video_bitrate": "4M",
    "turn_screen_off": True,
    "aa_mode": "usb",
    "aa_wifi_ip": "192.168.43.1",
    "master_volume": 85,
    "audio_sink": "auto",
    "airplay_name": "Toyota Noah",
    "auto_launch_aa": False,
    "acc_delay_sec": 10,
    "obd_device": "/dev/rfcomm0",
    "wled_ip": "192.168.43.50",
    "wled_on": True,
    "wled_bri": 180,
    "wled_color": [245, 184, 46],
    "wled_fx": 0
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
    "last_key": "Ожидание нажатия...",
    "media": {"title": "Нет активного трека", "artist": "Откройте Яндекс Музыку", "isPlaying": False},
    "telemetry": {"batteryPercent": 0, "batteryTempC": 0.0, "volumePercent": 0},
    "obd": {"hv_soc": 64, "hv_volt": 205.2, "ice_temp": 82, "inv_temp": 39, "aux_volt": 14.1},
    "config": CONFIG
}

s8_ws = None
s8_loop = None

VIDEO_APPS = {
    "vk": ["com.vk.vkvideo", "com.vkontakte.android"],
    "movix": ["ru.ertelecom.tv", "ru.domru.tv"],
    "youtube": ["com.google.android.youtube"]
}

def push_wled_state():
    ip = CONFIG.get("wled_ip", "").strip()
    if not ip:
        return False
    payload = {
        "on": bool(CONFIG.get("wled_on", True)),
        "bri": int(CONFIG.get("wled_bri", 180)),
        "seg": [{
            "id": 0,
            "col": [CONFIG.get("wled_color", [245, 184, 46])],
            "fx": int(CONFIG.get("wled_fx", 0))
        }]
    }
    def _send():
        try:
            req = urllib.request.Request(
                f"http://{ip}/json/state",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            urllib.request.urlopen(req, timeout=1.5)
        except Exception:
            pass
    threading.Thread(target=_send, daemon=True).start()
    return True

def switch_mode(new_mode, sub_opt=None):
    STATE["mode"] = new_mode
    os.system("pkill -f scrcpy >/dev/null 2>&1 || true")
    os.system("pkill -f uxplay >/dev/null 2>&1 || true")
    if new_mode != "aa":
        os.system("pkill -f autoapp >/dev/null 2>&1 || true")

    if new_mode == "aa":
        aa_type = sub_opt or CONFIG.get("aa_mode", "usb")
        if aa_type == "wifi":
            ip = CONFIG.get("aa_wifi_ip") or STATE["s8_ip"] or "192.168.43.1"
            os.system(f"DISPLAY=:0 autoapp --wifi {ip} >/dev/null 2>&1 &")
        else:
            os.system("DISPLAY=:0 autoapp >/dev/null 2>&1 &")
    elif new_mode == "vid":
        max_sz = "800" if CONFIG.get("video_res") == "800x480" else "1280"
        fps = CONFIG.get("video_fps", 30)
        br = CONFIG.get("video_bitrate", "4M")
        scr_flag = "--turn-screen-off" if CONFIG.get("turn_screen_off", True) else ""
        os.system(f"DISPLAY=:0 scrcpy --fullscreen {scr_flag} --stay-awake --max-size={max_sz} --video-bit-rate={br} --max-fps={fps} >/dev/null 2>&1 &")
    elif new_mode == "airplay":
        name = CONFIG.get("airplay_name", "Toyota Noah")
        fps = CONFIG.get("video_fps", 30)
        os.system(f"DISPLAY=:0 uxplay -n '{name}' -fs -fps {fps} >/dev/null 2>&1 &")

def launch_video_on_s8(app_key):
    pkgs = VIDEO_APPS.get(app_key, [])
    for pkg in pkgs:
        res = subprocess.run(["adb", "shell", "pm", "path", pkg], capture_output=True, text=True)
        if "package:" in res.stdout:
            os.system(f"adb shell monkey -p {pkg} -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 &")
            break
    switch_mode("vid")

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
        mapping = ["aa_usb", "aa_wifi", "airplay", "vid_vk", "vid_movix", "vid_yt"]
        if 0 <= idx < len(mapping):
            target = mapping[idx]
            if target == "aa_usb": switch_mode("aa", "usb")
            elif target == "aa_wifi": switch_mode("aa", "wifi")
            elif target == "airplay": switch_mode("airplay")
            elif target == "vid_vk": launch_video_on_s8("vk")
            elif target == "vid_movix": launch_video_on_s8("movix")
            elif target == "vid_yt": launch_video_on_s8("youtube")

def pi_beacon_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    payload = json.dumps({"app": "CarLinkRemote", "role": "pi3_hub", "port": 5000}).encode("utf-8")
    while True:
        try:
            sock.sendto(payload, ("255.255.255.255", 8767))
        except Exception:
            pass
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
                    if data.get("type") == "media_state":
                        STATE["media"] = data
                    elif data.get("type") == "telemetry":
                        STATE["telemetry"] = data
        except Exception:
            STATE["s8_connected"] = False
            s8_ws = None
            await asyncio.sleep(3)

def start_async_loop():
    global s8_loop
    s8_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(s8_loop)
    s8_loop.run_until_complete(s8_client_loop())

def gpio_worker():
    if not HAS_GPIO:
        return
    try:
        rotor = RotaryEncoder(17, 18, max_steps=0)
        btn = Button(27, pull_up=True, bounce_time=0.05, hold_time=1.2)
        acc = Button(26, pull_up=True, bounce_time=0.2)

        def on_rotate():
            steps = rotor.steps
            rotor.steps = 0
            if STATE["mode"] == "aa":
                os.system(f"DISPLAY=:0 xdotool key {'2' if steps > 0 else '1'} >/dev/null 2>&1 &")
            elif STATE["mode"] == "dash":
                STATE["cursor_idx"] = (STATE["cursor_idx"] + (1 if steps > 0 else -1)) % 6

        def on_click():
            if STATE["mode"] == "aa":
                os.system("DISPLAY=:0 xdotool key Return >/dev/null 2>&1 &")
            elif STATE["mode"] == "dash":
                handle_system_action(f"activate_tile_{STATE['cursor_idx']}")

        def on_hold():
            switch_mode("dash")

        def on_acc_off():
            delay = int(CONFIG.get("acc_delay_sec", 10))
            time.sleep(delay)
            if not acc.is_pressed:
                os.system("sudo shutdown -h now")

        rotor.when_rotated = on_rotate
        btn.when_released = on_click
        btn.when_held = on_hold
        acc.when_released = on_acc_off
        
        while True:
            time.sleep(1)
    except Exception as e:
        print(f"[GPIO] Error: {e}")

# --- Основные API ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/state")
def api_state():
    return jsonify(STATE)

@app.route("/api/mode/<mode_name>", methods=["POST", "GET"])
def api_mode(mode_name):
    sub = request.args.get("sub")
    if mode_name in ("dash", "aa", "vid", "airplay"):
        switch_mode(mode_name, sub)
        return jsonify({"ok": True, "mode": mode_name})
    return jsonify({"ok": False}), 400

@app.route("/api/video/<app_key>", methods=["POST", "GET"])
def api_video(app_key):
    if app_key in VIDEO_APPS:
        launch_video_on_s8(app_key)
        return jsonify({"ok": True, "app": app_key})
    return jsonify({"ok": False}), 400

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
    if any(k.startswith("wled_") for k in data.keys()):
        push_wled_state()
    return jsonify({"ok": True, "config": CONFIG})

@app.route("/api/config/reset", methods=["POST"])
def api_config_reset():
    CONFIG.clear()
    CONFIG.update(DEFAULT_CONFIG)
    STATE["config"] = CONFIG
    save_config(CONFIG)
    return jsonify({"ok": True, "config": CONFIG})

# --- API управления Bluetooth (bluetoothctl) ---
@app.route("/api/bt/devices", methods=["GET"])
def api_bt_devices():
    devices = []
    try:
        out_all = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True, timeout=3).stdout
        out_paired = subprocess.run(["bluetoothctl", "devices", "Paired"], capture_output=True, text=True, timeout=3).stdout
        paired_macs = set(re.findall(r"Device\s+([0-9A-Fa-f:]{17})", out_paired))
        for line in out_all.splitlines():
            m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
            if m:
                mac, name = m.group(1), m.group(2)
                info = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=2).stdout
                connected = "Connected: yes" in info
                devices.append({"mac": mac, "name": name, "paired": mac in paired_macs, "connected": connected})
    except Exception:
        pass
    return jsonify({"devices": devices})

@app.route("/api/bt/scan", methods=["POST"])
def api_bt_scan():
    def _scan():
        os.system("bluetoothctl power on >/dev/null 2>&1")
        os.system("timeout 8 bluetoothctl scan on >/dev/null 2>&1 &")
    threading.Thread(target=_scan, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/bt/action", methods=["POST"])
def api_bt_action():
    data = request.get_json(silent=True) or {}
    mac = data.get("mac", "")
    act = data.get("action", "")
    if not re.match(r"^[0-9A-Fa-f:]{17}$", mac):
        return jsonify({"ok": False}), 400
    def _run():
        if act == "pair":
            os.system(f"bluetoothctl pair {mac} && bluetoothctl trust {mac} && bluetoothctl connect {mac}")
        elif act == "connect":
            os.system(f"bluetoothctl connect {mac}")
        elif act == "remove":
            os.system(f"bluetoothctl remove {mac}")
    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True})

# --- API управления Сетью Wi-Fi (nmcli) ---
@app.route("/api/wifi/status", methods=["GET"])
def api_wifi_status():
    ip = ""
    ssid = ""
    try:
        ip = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.strip().split(" ")[0]
        res = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"], capture_output=True, text=True, timeout=3).stdout
        for line in res.splitlines():
            if line.startswith("yes:"):
                ssid = line.split(":", 1)[1]
                break
    except Exception:
        pass
    return jsonify({"ip": ip, "ssid": ssid})

@app.route("/api/wifi/scan", methods=["GET"])
def api_wifi_scan():
    nets = []
    try:
        os.system("nmcli dev wifi rescan >/dev/null 2>&1 || true")
        res = subprocess.run(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list"], capture_output=True, text=True, timeout=5).stdout
        seen = set()
        for line in res.splitlines():
            parts = line.split(":")
            if len(parts) >= 2 and parts[0] and parts[0] not in seen:
                seen.add(parts[0])
                nets.append({"ssid": parts[0], "signal": parts[1], "sec": parts[2] if len(parts) > 2 else ""})
    except Exception:
        pass
    return jsonify({"networks": nets[:12]})

@app.route("/api/wifi/connect", methods=["POST"])
def api_wifi_connect():
    data = request.get_json(silent=True) or {}
    ssid = data.get("ssid", "").strip()
    pwd = data.get("password", "").strip()
    if not ssid:
        return jsonify({"ok": False}), 400
    def _conn():
        if pwd:
            subprocess.run(["nmcli", "dev", "wifi", "connect", ssid, "password", pwd])
        else:
            subprocess.run(["nmcli", "dev", "wifi", "connect", ssid])
    threading.Thread(target=_conn, daemon=True).start()
    return jsonify({"ok": True})

# --- API Аудиовыходов (PulseAudio) ---
@app.route("/api/audio/sinks", methods=["GET"])
def api_audio_sinks():
    sinks = []
    try:
        res = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, timeout=2).stdout
        for line in res.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                sinks.append({"id": parts[0], "name": parts[1]})
    except Exception:
        pass
    return jsonify({"sinks": sinks})

@app.route("/api/audio/sink", methods=["POST"])
def api_audio_set_sink():
    data = request.get_json(silent=True) or {}
    sink = data.get("name", "")
    if sink:
        os.system(f"pactl set-default-sink '{sink}' >/dev/null 2>&1 &")
        CONFIG["audio_sink"] = sink
        save_config(CONFIG)
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 400

@app.route("/api/system/<cmd>", methods=["POST", "GET"])
def api_system(cmd):
    if cmd == "update":
        os.system("bash /home/pi/car_hub/scripts/update_from_git.sh >/tmp/carhub_update.log 2>&1 &")
    elif cmd == "reboot":
        os.system("sudo reboot &")
    elif cmd == "shutdown":
        os.system("sudo shutdown -h now &")
    return jsonify({"ok": True, "cmd": cmd})

if __name__ == "__main__":
    push_wled_state()
    threading.Thread(target=pi_beacon_worker, daemon=True).start()
    threading.Thread(target=udp_discovery_worker, daemon=True).start()
    threading.Thread(target=start_async_loop, daemon=True).start()
    threading.Thread(target=gpio_worker, daemon=True).start()
    
    bt_handler = SmartTvRemoteHandler(STATE, switch_mode, send_to_s8, handle_system_action)
    bt_handler.start()
    
    app.run(host="0.0.0.0", port=5000, debug=False)
