from core.version import get_version_info
import json
import os

CONFIG_PATH = os.path.expanduser("~/car_hub/config.json")

DEFAULT_CONFIG = {
    "ui_theme": "amber",
    "wled_sync_theme": True,
    "video_res": "1280x720",
    "video_fps": 30,
    "aa_mode": "usb",
    "aa_wifi_ip": "192.168.43.1",
    "master_volume": 85,
    "ducking_volume": 30,
    "airplay_name": "Toyota Noah",
    "wled_ip": "192.168.43.50",
    "wled_on": True,
    "wled_bri_day": 200,
    "wled_bri_night": 55,
    "wled_color": "#f5b82e",
    "wled_preset": 1,
    "auto_night_mode": True,
    "night_start": "20:00",
    "night_end": "07:00",
    "acc_shutdown_delay": 10,
    "iptv_playlist_url": "",
    "last_video_url": "",
    "overtake_cam_dev": "/dev/video0",
    "overtake_cam_flip": False,
    "front_cam_dev": "/dev/video1",
    "front_cam_flip": False,
    "front_cam_lines": True,
    "obd_port": "/dev/rfcomm0"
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
    "prev_mode": "dash",
    "cursor_idx": 0,
    "is_night": False,
    "cpu_temp": 45,
    "s8_connected": False,
    "s8_ip": "",
    "bt_remote": False,
    "last_key": "Нажмите кнопку на пульте...",
    "media": {"title": "Нет активного трека", "artist": "Откройте Яндекс Музыку", "isPlaying": False},
    "telemetry": {"batteryPercent": 0, "batteryTempC": 0.0, "volumePercent": 0},
    "obd": {
        "connected": False,
        "speed_kmh": 0,
        "hv_soc": 64.0,
        "hv_volt": 205.2,
        "hv_current": -4.5,
        "hv_temp": 26.0,
        "ice_temp": 82,
        "inv_temp": 39,
        "mg2_rpm": 0,
        "aux_volt": 14.1
    },
    "bt_devices": [],
    "bt_scanning": False,
    "usb_devices": [],
    "adb_status": "Ожидание",
    "wifi_list": [],
    "wifi_current": "Проверка...",
    "wled_status": "Ожидание",
    "player_title": "Нет активного видео",
    "video_history": [],
    "version": get_version_info(),
    "git_update": {"status": "idle", "message": "Готово к обновлению"},
    "config": CONFIG
}
