import json
import os
import socket
import subprocess
import threading
import time
from core.state import CONFIG, STATE, save_config

MPV_IPC = "/tmp/mpv_carhub.sock"

# Строго Яндекс Навигатор
S8_PACKAGES = {
    "navi": ["ru.yandex.yandexnavi"],
    "ymusic": ["ru.yandex.music"],
    "strelka": ["air.StrelkaSDFREE", "air.Strelkas", "air.strelkas"],
    "vk_s8": ["com.vk.vkvideo", "com.vkontakte.android"],
    "movix_s8": ["ru.ertelecom.tv", "ru.domru.tv"],
    "yt_s8": ["com.google.android.youtube"]
}

def mpv_cmd(command_list):
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        sock.connect(MPV_IPC)
        sock.sendall((json.dumps({"command": command_list}) + "\n").encode("utf-8"))
        sock.close()
    except Exception:
        pass

def stop_all_active_apps():
    os.system("pkill -f scrcpy >/dev/null 2>&1 || true")
    os.system("pkill -f mpv >/dev/null 2>&1 || true")
    os.system("pkill -f uxplay >/dev/null 2>&1 || true")
    os.system("pkill -f autoapp >/dev/null 2>&1 || true")

def _get_s8_adb_target():
    ip = STATE.get("s8_ip") or CONFIG.get("aa_wifi_ip")
    out = subprocess.run(["adb", "devices"], capture_output=True, text=True).stdout
    lines = [l.split()[0] for l in out.splitlines()[1:] if "\tdevice" in l]
    if ip:
        for dev in lines:
            if dev.startswith(ip):
                return f"-s {dev}"
        if lines:
            subprocess.run(["adb", "-s", lines[0], "tcpip", "5555"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["adb", "connect", f"{ip}:5555"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out2 = subprocess.run(["adb", "devices"], capture_output=True, text=True).stdout
        lines2 = [l.split()[0] for l in out2.splitlines()[1:] if "\tdevice" in l]
        for dev in lines2:
            if dev.startswith(ip):
                return f"-s {dev}"
    return f"-s {lines[0]}" if lines else ""

def _ensure_s8_adb():
    _get_s8_adb_target()

def s8_touch_event(action, x=640, y=360, x2=640, y2=360):
    target = _get_s8_adb_target()
    src_w = 800.0 if float(x) <= 800 and float(x2) <= 800 and CONFIG.get("touch_legacy_800") else 1280.0
    src_h = 480.0 if src_w == 800.0 else 720.0
    sx = int(float(x) * 1480.0 / src_w)
    sy = int(float(y) * 720.0 / src_h)
    sx2 = int(float(x2) * 1480.0 / src_w)
    sy2 = int(float(y2) * 720.0 / src_h)
    if action in ("tap", "click"):
        os.system(f"adb {target} shell input tap {sx} {sy} >/dev/null 2>&1 &")
    elif action == "swipe":
        os.system(f"adb {target} shell input swipe {sx} {sy} {sx2} {sy2} 200 >/dev/null 2>&1 &")
    elif action == "zoom_in":
        os.system(f"adb {target} shell input keyevent 168 >/dev/null 2>&1 &")
    elif action == "zoom_out":
        os.system(f"adb {target} shell input keyevent 169 >/dev/null 2>&1 &")
    elif action == "back":
        os.system(f"adb {target} shell input keyevent 4 >/dev/null 2>&1 &")
    elif action == "home":
        os.system(f"adb {target} shell input keyevent 3 >/dev/null 2>&1 &")
    elif action in ("up", "down", "left", "right", "ok", "enter"):
        kmap = {"up": 19, "down": 20, "left": 21, "right": 22, "ok": 23, "enter": 23}
        os.system(f"adb {target} shell input keyevent {kmap[action]} >/dev/null 2>&1 &")

def _pin_window_to_dock_area():
    for _ in range(12):
        time.sleep(0.35)
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -b remove,maximized_vert,maximized_horz >/dev/null 2>&1 || true")
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -b add,above >/dev/null 2>&1 || true")
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -e 0,16,68,780,580 >/dev/null 2>&1 || true")

def toggle_fullscreen_dock():
    is_fs = STATE.get("s8_fullscreen", False)
    STATE["s8_fullscreen"] = not is_fs
    if STATE["s8_fullscreen"]:
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -b add,above >/dev/null 2>&1 || true")
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -e 0,0,0,1280,720 >/dev/null 2>&1 &")
    else:
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -b add,above >/dev/null 2>&1 || true")
        os.system("DISPLAY=:0 wmctrl -r 'CarLinkS8' -e 0,16,68,780,580 >/dev/null 2>&1 &")

def _launch_android_pkg(target, pkg):
    res = subprocess.run(
        f"adb {target} shell cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {pkg}",
        shell=True, capture_output=True, text=True
    ).stdout.strip().splitlines()
    if res and "/" in res[-1]:
        comp = res[-1].strip()
        os.system(f"adb {target} shell am start -n {comp} >/dev/null 2>&1 &")
        return True
    os.system(f"adb {target} shell monkey -p {pkg} -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 &")
    return True

def launch_s8_app_stream(app_key, mode_name="s8_stream"):
    stop_all_active_apps()
    STATE["mode"] = mode_name
    STATE["s8_fullscreen"] = False
    target = _get_s8_adb_target()

    if not target:
        STATE["adb_status"] = "Ошибка: S8 не найден в ADB (подключите USB или Wi-Fi :5555)"
        return

    os.system(f"adb {target} shell input keyevent 224 >/dev/null 2>&1 || true")
    # Принудительный ландшафтный (горизонтальный) режим на Galaxy S8
    os.system(f"adb {target} shell settings put system accelerometer_rotation 0 >/dev/null 2>&1 || true")
    os.system(f"adb {target} shell settings put system user_rotation 1 >/dev/null 2>&1 || true")

    launched = False
    for pkg in S8_PACKAGES.get(app_key, []):
        res = subprocess.run(f"adb {target} shell pm path {pkg}", shell=True, capture_output=True, text=True)
        if "package:" in res.stdout:
            _launch_android_pkg(target, pkg)
            launched = True
            break

    if app_key == "navi" and not launched:
        STATE["adb_status"] = "Ошибка: Яндекс Навигатор (ru.yandex.yandexnavi) не установлен на S8"
        return

    STATE["adb_status"] = f"Трансляция S8 ({target.replace('-s ', '')})"
    fps = CONFIG.get("video_fps", 30)
    cmd = (
        f"DISPLAY=:0 scrcpy {target} --window-title='CarLinkS8' --window-borderless --always-on-top "
        f"--window-x=16 --window-y=68 --window-width=780 --window-height=580 "
        f"--turn-screen-off --stay-awake --lock-video-orientation=1 --max-size=1280 --video-bit-rate=6M --max-fps={fps} "
        f">/tmp/scrcpy_carhub.log 2>&1 &"
    )
    os.system(cmd)
    threading.Thread(target=_pin_window_to_dock_area, daemon=True).start()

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

    cmd = (
        f"DISPLAY=:0 mpv --no-border --ontop --geometry=780x580+16+68 "
        f"--ytdl-format='bestvideo[height<=720]+bestaudio/best[height<=720]/best' "
        f"--input-ipc-server={MPV_IPC} --cache=yes --demuxer-max-bytes=32M "
        f"'{url}' >/tmp/mpv_carhub.log 2>&1 &"
    )
    os.system(cmd)

def _overtake_hud_updater():
    while STATE.get("mode") == "overtake_cam":
        obd = STATE.get("obd", {})
        spd = obd.get("speed_kmh", 0)
        soc = round(obd.get("hv_soc", 64))
        curr = obd.get("hv_current", 0.0)
        sign = "+" if curr > 0 else ""
        ice = obd.get("ice_temp", 82)
        inv = obd.get("inv_temp", 39)
        volt = obd.get("aux_volt", 14.1)
        hud = f"ОБГОН · {spd} км/ч  |  ВВБ: {soc}% ({sign}{curr:.1f}A)  |  ДВС/ИНВ: {ice}°/{inv}°C  |  {volt}V"
        mpv_cmd(["show-text", hud, 1200])
        time.sleep(0.6)

def _launch_camera_stream(dev, flip=False, is_front=False):
    if os.path.exists(MPV_IPC):
        try:
            os.remove(MPV_IPC)
        except Exception:
            pass
    vf_filters = []
    if flip:
        vf_filters.append("hflip")
    if is_front and CONFIG.get("front_cam_lines", True):
        vf_filters.append(
            "drawbox=x=240:y=560:w=800:h=5:color=red@0.85:t=fill,"
            "drawbox=x=300:y=430:w=680:h=4:color=yellow@0.8:t=fill,"
            "drawbox=x=360:y=310:w=560:h=4:color=green@0.75:t=fill"
        )
    vf_arg = f"--vf='{','.join(vf_filters)}'" if vf_filters else ""
    osd_title = "ПЕРЕДНИЙ БАМПЕР · КОНТРОЛЬ БОРДЮРА" if is_front else "КАМЕРА ОБГОНА · ЗАГРУЗКА ТЕЛЕМЕТРИИ..."
    cmd = (
        f"DISPLAY=:0 mpv --fs --ontop --no-border --profile=low-latency --untimed "
        f"--input-ipc-server={MPV_IPC} "
        f"--osd-level=1 --osd-msg1='{osd_title}' --osd-font-size=30 --osd-color='#F59E0B' "
        f"{vf_arg} av://v4l2:{dev} >/dev/null 2>&1 &"
    )
    os.system(cmd)
    if not is_front:
        threading.Thread(target=_overtake_hud_updater, daemon=True).start()


def s8_close_app(app_key):
    target = _get_s8_adb_target()
    if not target:
        return
    for pkg in S8_PACKAGES.get(app_key, [app_key]):
        subprocess.run(f"adb {target} shell am force-stop {pkg}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if app_key in ("navi", "vk_s8", "movix_s8"):
        stop_all_active_apps()
        STATE["mode"] = "dash"

def switch_mode(new_mode, sub_opt=None):
    if new_mode == "overtake_cam":
        if STATE["mode"] == "overtake_cam":
            switch_mode(STATE.get("prev_mode", "dash"))
            return
        STATE["prev_mode"] = STATE["mode"]
        stop_all_active_apps()
        STATE["mode"] = "overtake_cam"
        _launch_camera_stream(CONFIG.get("overtake_cam_dev", "/dev/video0"), CONFIG.get("overtake_cam_flip", False), False)
        return

    if new_mode == "front_cam":
        if STATE["mode"] == "front_cam":
            switch_mode(STATE.get("prev_mode", "dash"))
            return
        STATE["prev_mode"] = STATE["mode"]
        stop_all_active_apps()
        STATE["mode"] = "front_cam"
        _launch_camera_stream(CONFIG.get("front_cam_dev", "/dev/video1"), CONFIG.get("front_cam_flip", False), True)
        return

    if new_mode == "dash":
        stop_all_active_apps()
        STATE["mode"] = "dash"
        return

    if new_mode == "navi":
        launch_s8_app_stream("navi", "navi")
    elif new_mode in ("vk_native", "vk_s8"):
        launch_s8_app_stream("vk_s8", "s8_stream")
    elif new_mode in ("movix_native", "movix_s8"):
        if CONFIG.get("iptv_playlist_url"):
            play_native_video(CONFIG["iptv_playlist_url"], "Movix / IPTV Поток")
        else:
            launch_s8_app_stream("movix_s8", "s8_stream")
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
