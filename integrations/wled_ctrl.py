import datetime
import json
import threading
import time
import urllib.request
from core.state import CONFIG, STATE, save_config

THEME_COLORS = {
    "amber": "#f5b82e",
    "lexus": "#f43f5e",
    "tesla": "#38bdf8",
    "hybrid": "#10b981",
    "bmw": "#3b82f6",
    "synth": "#e879f9",
    "mbux": "#a855f7",
    "porsche": "#a3e635"
}

def push_wled_state():
    ip = CONFIG.get("wled_ip", "").strip()
    if not ip:
        return
    hex_c = CONFIG.get("wled_color", "#f5b82e").lstrip("#")
    try:
        r, g, b = int(hex_c[0:2], 16), int(hex_c[2:4], 16), int(hex_c[4:6], 16)
    except Exception:
        r, g, b = 245, 184, 46
    bri = CONFIG.get("wled_bri_night", 55) if STATE["is_night"] else CONFIG.get("wled_bri_day", 200)
    payload = {"on": bool(CONFIG.get("wled_on", True)), "bri": int(bri), "seg": [{"col": [[r, g, b]]}]}
    def _send():
        try:
            req = urllib.request.Request(
                f"http://{ip}/json/state",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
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
            req = urllib.request.Request(
                f"http://{ip}/json/state",
                data=json.dumps({"on": True, "ps": int(ps)}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            urllib.request.urlopen(req, timeout=1.5)
            STATE["wled_status"] = f"Пресет #{ps}"
        except Exception:
            STATE["wled_status"] = "Нет связи"
    threading.Thread(target=_send, daemon=True).start()

def sync_wled_with_theme(theme_name):
    if CONFIG.get("wled_sync_theme", True) and theme_name in THEME_COLORS:
        CONFIG["wled_color"] = THEME_COLORS[theme_name]
        save_config(CONFIG)
        push_wled_state()

def _environment_loop():
    last_night = None
    while True:
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
                STATE["cpu_temp"] = round(int(f.read().strip()) / 1000.0)
        except Exception:
            pass
        if CONFIG.get("auto_night_mode", True):
            try:
                now_t = datetime.datetime.now().strftime("%H:%M")
                ns, ne = CONFIG.get("night_start", "20:00"), CONFIG.get("night_end", "07:00")
                is_n = (now_t >= ns or now_t < ne) if ns > ne else (ns <= now_t < ne)
                STATE["is_night"] = is_n
                if last_night is not None and last_night != is_n:
                    push_wled_state()
                last_night = is_n
            except Exception:
                pass
        time.sleep(10)

def start_environment_worker():
    threading.Thread(target=_environment_loop, daemon=True).start()
