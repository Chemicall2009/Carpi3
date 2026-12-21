import os
from flask import Blueprint, jsonify, render_template, request
from core.state import CONFIG, DEFAULT_CONFIG, STATE, save_config
from core.media_manager import mpv_cmd, play_native_video, switch_mode
from hardware.devices_mgr import (
    connect_wifi_async, disconnect_bt, enable_usb_tcpip_async,
    pair_bt_async, refresh_usb_devices, refresh_wifi_async,
    remove_bt, scan_bt_async
)
from integrations.s8_bridge import send_to_s8, trigger_alice_with_ducking
from integrations.wled_ctrl import push_wled_preset, push_wled_state, sync_wled_with_theme

api_bp = Blueprint("api", __name__)

@api_bp.route("/")
def index():
    return render_template("index.html")

@api_bp.route("/api/state")
def api_state():
    return jsonify(STATE)

@api_bp.route("/api/mode/<mode_name>", methods=["POST", "GET"])
def api_mode(mode_name):
    if mode_name in ("dash", "aa", "navi", "vk_native", "movix_native", "player", "airplay", "rear_cam"):
        switch_mode(mode_name, request.args.get("sub"))
        return jsonify({"ok": True, "mode": mode_name})
    return jsonify({"ok": False}), 400

@api_bp.route("/api/play", methods=["POST", "GET"])
def api_play():
    data = request.get_json(silent=True) or {}
    url = data.get("url") or request.args.get("url", "")
    title = data.get("title") or request.args.get("title", "Видеопоток")
    if url:
        play_native_video(url, title, pause_s8_cb=lambda: send_to_s8({"type": "command", "action": "PAUSE"}))
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 400

@api_bp.route("/api/player/<cmd>", methods=["POST"])
def api_player_ctrl(cmd):
    if cmd == "pause": mpv_cmd(["cycle", "pause"])
    elif cmd == "fwd": mpv_cmd(["seek", 15])
    elif cmd == "back": mpv_cmd(["seek", -15])
    elif cmd == "stop": switch_mode("dash")
    return jsonify({"ok": True})

@api_bp.route("/api/media/<cmd>", methods=["POST", "GET"])
def api_media(cmd):
    if cmd == "alice":
        trigger_alice_with_ducking()
        return jsonify({"ok": True})
    mapping = {"playpause": "PLAY_PAUSE", "next": "NEXT", "prev": "PREVIOUS", "like": "LIKE"}
    if cmd in mapping:
        send_to_s8({"type": "command", "action": mapping[cmd]})
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 400

@api_bp.route("/api/config", methods=["POST"])
def api_config():
    data = request.get_json(silent=True) or {}
    CONFIG.update(data)
    STATE["config"] = CONFIG
    save_config(CONFIG)
    if "master_volume" in data:
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {CONFIG['master_volume']}% >/dev/null 2>&1 &")
    if "ui_theme" in data:
        sync_wled_with_theme(data["ui_theme"])
    if any(k.startswith("wled_") for k in data):
        push_wled_state()
    return jsonify({"ok": True})

@api_bp.route("/api/config/reset", methods=["POST"])
def api_config_reset():
    CONFIG.clear()
    CONFIG.update(DEFAULT_CONFIG)
    STATE["config"] = CONFIG
    save_config(CONFIG)
    return jsonify({"ok": True})

@api_bp.route("/api/wled/preset/<int:ps>", methods=["POST"])
def api_wled_preset(ps):
    push_wled_preset(ps)
    return jsonify({"ok": True})

@api_bp.route("/api/usb/refresh", methods=["POST"])
def api_usb_refresh():
    refresh_usb_devices()
    return jsonify({"ok": True})

@api_bp.route("/api/usb/tcpip", methods=["POST"])
def api_usb_tcpip():
    enable_usb_tcpip_async()
    return jsonify({"ok": True})

@api_bp.route("/api/bt/scan", methods=["POST"])
def api_bt_scan():
    scan_bt_async()
    return jsonify({"ok": True})

@api_bp.route("/api/bt/pair", methods=["POST"])
def api_bt_pair():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac: pair_bt_async(mac)
    return jsonify({"ok": True})

@api_bp.route("/api/bt/disconnect", methods=["POST"])
def api_bt_disconnect():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac: disconnect_bt(mac)
    return jsonify({"ok": True})

@api_bp.route("/api/bt/remove", methods=["POST"])
def api_bt_remove():
    mac = (request.get_json(silent=True) or {}).get("mac", "")
    if mac: remove_bt(mac)
    return jsonify({"ok": True})

@api_bp.route("/api/wifi/scan", methods=["POST"])
def api_wifi_scan():
    refresh_wifi_async()
    return jsonify({"ok": True})

@api_bp.route("/api/wifi/connect", methods=["POST"])
def api_wifi_connect():
    data = request.get_json(silent=True) or {}
    ssid = data.get("ssid", "")
    if ssid: connect_wifi_async(ssid, data.get("password", ""))
    return jsonify({"ok": True})

@api_bp.route("/api/system/<cmd>", methods=["POST", "GET"])
def api_system(cmd):
    if cmd == "update":
        os.system("bash /home/pi/car_hub/scripts/update_from_git.sh >/tmp/carhub_update.log 2>&1 &")
    elif cmd == "reboot":
        os.system("sudo reboot &")
    elif cmd == "shutdown":
        os.system("sudo shutdown -h now &")
    return jsonify({"ok": True})
