import json
import os
import socket
import subprocess
from core.state import CONFIG, STATE, save_config

MPV_IPC = "/tmp/mpv_carhub.sock"

def mpv_cmd(command_list):
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        sock.connect(MPV_IPC)
        sock.sendall((json.dumps({"command": command_list}) + "\n").encode("utf-8"))
        sock.close()
    except Exception:
        pass

def get_chromium_bin():
    for b in ("chromium", "chromium-browser", "google-chrome-stable", "google-chrome"):
        if subprocess.run(["which", b], capture_output=True).returncode == 0:
            return b
    return "chromium"

def stop_all_active_apps():
    os.system("pkill -f mpv >/dev/null 2>&1 || true")
    os.system("pkill -f uxplay >/dev/null 2>&1 || true")
    os.system("pkill -f autoapp >/dev/null 2>&1 || true")
    os.system("pkill -f 'browser_profile' >/dev/null 2>&1 || true")

def open_native_web_app(url, mode_name):
    stop_all_active_apps()
    STATE["mode"] = mode_name
    browser = get_chromium_bin()
    profile_dir = os.path.expanduser("~/car_hub/browser_profile")
    os.makedirs(profile_dir, exist_ok=True)
    cmd = (
        f"DISPLAY=:0 {browser} --kiosk --app='{url}' "
        f"--user-data-dir='{profile_dir}' "
        f"--window-size=800,480 --window-position=0,0 "
        f"--noerrdialogs --disable-infobars --autoplay-policy=no-user-gesture-required "
        f">/dev/null 2>&1 &"
    )
    os.system(cmd)

def play_native_video(url, title="Видеопоток", pause_s8_cb=None):
    url = url.strip()
    if not url:
        return
    stop_all_active_apps()
    STATE["mode"] = "player"
    STATE["player_title"] = title
    CONFIG["last_video_url"] = url
    save_config(CONFIG)

    if not any(item["url"] == url for item in STATE["video_history"]):
        STATE["video_history"].insert(0, {"title": title, "url": url})
        STATE["video_history"] = STATE["video_history"][:10]

    if pause_s8_cb:
        pause_s8_cb()

    if os.path.exists(MPV_IPC):
        try:
            os.remove(MPV_IPC)
        except Exception:
            pass

    max_h = "480" if CONFIG.get("video_res") == "800x480" else "720"
    ytdl_fmt = f"bestvideo[height<={max_h}]+bestaudio/best[height<={max_h}]/best"
    cmd = (
        f"DISPLAY=:0 mpv --fs --ontop --no-border "
        f"--ytdl-format='{ytdl_fmt}' "
        f"--input-ipc-server={MPV_IPC} "
        f"--cache=yes --demuxer-max-bytes=32M "
        f"'{url}' >/tmp/mpv_carhub.log 2>&1 &"
    )
    os.system(cmd)

def _launch_camera_stream(dev, flip=False, is_parking=False):
    vf_filters = []
    if flip:
        vf_filters.append("hflip")
    if is_parking and CONFIG.get("front_cam_lines", True):
        # Парковочные габаритные линии поверх видеопотока
        vf_filters.append(
            "drawbox=x=140:y=360:w=520:h=4:color=red@0.85:t=fill,"
            "drawbox=x=180:y=280:w=440:h=3:color=yellow@0.8:t=fill,"
            "drawbox=x=220:y=200:w=360:h=3:color=green@0.75:t=fill,"
            "drawbox=x=140:y=200:w=4:h=160:color=yellow@0.8:t=fill,"
            "drawbox=x=656:y=200:w=4:h=160:color=yellow@0.8:t=fill"
        )
    vf_arg = f"--vf='{','.join(vf_filters)}'" if vf_filters else ""
    osd_title = "ПЕРЕДНИЙ БАМПЕР · КОНТРОЛЬ БОРДЮРА" if is_parking else "КАМЕРА ОБГОНА · ЛЕВЫЙ БОРТ"
    cmd = (
        f"DISPLAY=:0 mpv --fs --ontop --no-border --profile=low-latency --untimed "
        f"--osd-level=1 --osd-msg1='{osd_title}' --osd-font-size=24 --osd-color='#F5B82E' "
        f"{vf_arg} av://v4l2:{dev} >/dev/null 2>&1 &"
    )
    os.system(cmd)

def switch_mode(new_mode, sub_opt=None):
    if new_mode == "overtake_cam":
        if STATE["mode"] == "overtake_cam":
            switch_mode(STATE.get("prev_mode", "dash"))
            return
        STATE["prev_mode"] = STATE["mode"]
        stop_all_active_apps()
        STATE["mode"] = "overtake_cam"
        _launch_camera_stream(
            CONFIG.get("overtake_cam_dev", "/dev/video0"),
            flip=CONFIG.get("overtake_cam_flip", False),
            is_parking=False
        )
        return

    if new_mode in ("front_cam", "park_cam"):
        if STATE["mode"] in ("front_cam", "park_cam"):
            switch_mode(STATE.get("prev_mode", "dash"))
            return
        STATE["prev_mode"] = STATE["mode"]
        stop_all_active_apps()
        STATE["mode"] = "front_cam"
        _launch_camera_stream(
            CONFIG.get("front_cam_dev", "/dev/video1"),
            flip=CONFIG.get("front_cam_flip", False),
            is_parking=True
        )
        return

    if new_mode == "dash":
        stop_all_active_apps()
        STATE["mode"] = "dash"
        return

    if new_mode == "navi":
        open_native_web_app("https://yandex.ru/maps/?mode=navigator", "navi")
    elif new_mode == "vk_native":
        open_native_web_app("https://vk.com/video", "web_app")
    elif new_mode == "movix_native":
        if CONFIG.get("iptv_playlist_url"):
            play_native_video(CONFIG["iptv_playlist_url"], "Movix / IPTV Поток")
        else:
            open_native_web_app("https://movix.ru", "web_app")
    elif new_mode == "aa":
        stop_all_active_apps()
        STATE["mode"] = "aa"
        aa_type = sub_opt or CONFIG.get("aa_mode", "usb")
        if aa_type == "wifi":
            ip = CONFIG.get("aa_wifi_ip") or STATE["s8_ip"] or "192.168.43.1"
            os.system(f"DISPLAY=:0 autoapp --wifi {ip} >/dev/null 2>&1 &")
        else:
            os.system("DISPLAY=:0 autoapp >/dev/null 2>&1 &")
    elif new_mode == "airplay":
        stop_all_active_apps()
        STATE["mode"] = "airplay"
        name = CONFIG.get("airplay_name", "Toyota Noah")
        fps = CONFIG.get("video_fps", 30)
        os.system(f"DISPLAY=:0 uxplay -n '{name}' -fs -fps {fps} >/dev/null 2>&1 &")
