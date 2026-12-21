import asyncio
import json
import os
import socket
import subprocess
import threading
import time
from flask import Flask, jsonify, render_template, request
import websockets
from remote_bt import SmartTvRemoteHandler

try:
    from gpiozero import RotaryEncoder, Button
    HAS_GPIO = True
except Exception:
    HAS_GPIO = False

app = Flask(__name__)

STATE = {
    "mode": "dash",        # dash | aa | vid | airplay
    "cursor_idx": 0,
    "s8_connected": False,
    "s8_ip": "",
    "bt_remote": False,
    "media": {"title": "Нет активного трека", "artist": "Откройте Яндекс Музыку", "isPlaying": False},
    "telemetry": {"batteryPercent": 0, "batteryTempC": 0.0, "volumePercent": 0}
}

s8_ws = None
s8_loop = None

VIDEO_APPS = {
    "vk": ["com.vk.vkvideo", "com.vkontakte.android"],
    "movix": ["ru.ertelecom.tv", "ru.domru.tv"],
    "youtube": ["com.google.android.youtube"]
}

def switch_mode(new_mode):
    if STATE["mode"] == new_mode and new_mode != "vid":
        return
    print(f"[MODE] Switching to: {new_mode}")
    STATE["mode"] = new_mode
    modes = ["dash", "aa", "vid", "airplay"]
    if new_mode in modes:
        STATE["cursor_idx"] = modes.index(new_mode)

    # Останавливаем конфликтующие процессы
    if new_mode != "vid":
        os.system("pkill -f scrcpy >/dev/null 2>&1 || true")
    if new_mode != "airplay":
        os.system("pkill -f uxplay >/dev/null 2>&1 || true")
    if new_mode != "aa":
        os.system("pkill -f autoapp >/dev/null 2>&1 || true")

    if new_mode == "aa":
        os.system("DISPLAY=:0 autoapp >/dev/null 2>&1 &")
    elif new_mode == "vid":
        os.system("DISPLAY=:0 scrcpy --fullscreen --turn-screen-off --stay-awake --max-size=800 --video-bit-rate=4M --max-fps=30 >/dev/null 2>&1 &")
    elif new_mode == "airplay":
        os.system("DISPLAY=:0 uxplay -n 'Toyota Noah' -fs -fps 30 >/dev/null 2>&1 &")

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

# UDP-маячок самой Pi3 (порт 8767)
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

# Поиск Galaxy S8 Slave (порт 8766)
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
                if STATE["s8_ip"] != addr[0]:
                    print(f"[UDP] Found S8 at {addr[0]}")
                    STATE["s8_ip"] = addr[0]
        except socket.timeout:
            continue
        except Exception as e:
            print(f"[UDP] Error: {e}")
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
                print(f"[WS] Connected to S8")
                async for raw in ws:
                    try:
                        data = json.loads(raw)
                        if data.get("type") == "media_state":
                            STATE["media"] = data
                        elif data.get("type") == "telemetry":
                            STATE["telemetry"] = data
                    except json.JSONDecodeError:
                        pass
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
                STATE["cursor_idx"] = (STATE["cursor_idx"] + (1 if steps > 0 else -1)) % 4

        def on_click():
            if STATE["mode"] == "aa":
                os.system("DISPLAY=:0 xdotool key Return >/dev/null 2>&1 &")
            elif STATE["mode"] == "dash":
                modes = ["dash", "aa", "vid", "airplay"]
                switch_mode(modes[STATE["cursor_idx"]])

        def on_hold():
            modes = ["dash", "aa", "vid", "airplay"]
            switch_mode(modes[(modes.index(STATE["mode"]) + 1) % len(modes)])

        def on_acc_off():
            time.sleep(10)
            if not acc.is_pressed:
                os.system("sudo shutdown -h now")

        rotor.when_rotated = on_rotate
        btn.when_released = on_click
        btn.when_held = on_hold
        acc.when_released = on_acc_off
        print("[GPIO] Initialized")
        
        while True:
            time.sleep(1)
    except Exception as e:
        print(f"[GPIO] Init failed: {e}")

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/state")
def api_state():
    return jsonify(STATE)

@app.route("/api/mode/<mode_name>", methods=["POST", "GET"])
def api_mode(mode_name):
    if mode_name in ("dash", "aa", "vid", "airplay"):
        switch_mode(mode_name)
        return jsonify({"ok": True, "mode": mode_name})
    return jsonify({"ok": False}), 400

@app.route("/api/video/<app_key>", methods=["POST", "GET"])
def api_video(app_key):
    if app_key in VIDEO_APPS:
        launch_video_on_s8(app_key)
        return jsonify({"ok": True, "app": app_key})
    return jsonify({"ok": False}), 400

@app.route("/api/update", methods=["POST", "GET"])
def api_update():
    os.system("bash /home/pi/car_hub/scripts/update_from_git.sh >/tmp/carhub_update.log 2>&1 &")
    return jsonify({"ok": True, "status": "updating"})

if __name__ == "__main__":
    threading.Thread(target=pi_beacon_worker, daemon=True).start()
    threading.Thread(target=udp_discovery_worker, daemon=True).start()
    threading.Thread(target=start_async_loop, daemon=True).start()
    threading.Thread(target=gpio_worker, daemon=True).start()
    
    bt_handler = SmartTvRemoteHandler(STATE, switch_mode, send_to_s8)
    bt_handler.start()
    
    app.run(host="0.0.0.0", port=5000, debug=False)
