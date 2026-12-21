import os
import threading
import time
from core.state import STATE
from core.media_manager import mpv_cmd, switch_mode

try:
    import evdev
    from evdev import ecodes
    HAS_EVDEV = True
except ImportError:
    HAS_EVDEV = False

class SmartTvRemoteHandler:
    def __init__(self, send_s8_cb, vol_cb, activate_tile_cb):
        self.send_s8 = send_s8_cb
        self.vol_cb = vol_cb
        self.activate_tile = activate_tile_cb

    def start(self):
        if not HAS_EVDEV:
            return
        threading.Thread(target=self._device_scanner, daemon=True).start()

    def _device_scanner(self):
        monitored = set()
        while True:
            try:
                devices = [evdev.InputDevice(path) for path in evdev.list_devices()]
                active_any = False
                for dev in devices:
                    caps = dev.capabilities()
                    if ecodes.EV_KEY in caps:
                        keys = caps[ecodes.EV_KEY]
                        if ecodes.KEY_UP in keys or ecodes.KEY_ENTER in keys or ecodes.KEY_VOLUMEUP in keys:
                            active_any = True
                            if dev.path not in monitored:
                                monitored.add(dev.path)
                                threading.Thread(target=self._listen_device, args=(dev,), daemon=True).start()
                STATE["bt_remote"] = active_any
            except Exception:
                pass
            time.sleep(3)

    def _listen_device(self, dev):
        try:
            for event in dev.read_loop():
                if event.type == ecodes.EV_KEY and event.value == 1:
                    key_name = ecodes.KEY.get(event.code, f"KEY_{event.code}")
                    if isinstance(key_name, list):
                        key_name = key_name[0]
                    STATE["last_key"] = f"{key_name} (code={event.code})"
                    self._handle_key(event.code)
        except Exception:
            pass

    def _xdo(self, key):
        os.system(f"DISPLAY=:0 xdotool key {key} >/dev/null 2>&1 &")

    def _handle_key(self, code):
        mode = STATE["mode"]
        if code in (ecodes.KEY_HOMEPAGE, ecodes.KEY_MENU):
            switch_mode("dash")
            return
        if code == ecodes.KEY_VOLUMEUP:
            self.vol_cb(5)
            return
        if code == ecodes.KEY_VOLUMEDOWN:
            self.vol_cb(-5)
            return
        if mode in ("overtake_cam", "front_cam"):
            if code in (ecodes.KEY_BACK, ecodes.KEY_ESC, ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                switch_mode(STATE.get("prev_mode", "dash"))
            return

        if mode in ("navi", "s8_stream"):
            adb_map = {
                ecodes.KEY_UP: 19, ecodes.KEY_DOWN: 20,
                ecodes.KEY_LEFT: 21, ecodes.KEY_RIGHT: 22,
                ecodes.KEY_ENTER: 66, ecodes.KEY_OK: 66, ecodes.KEY_SELECT: 66,
                ecodes.KEY_BACK: 4, ecodes.KEY_ESC: 4
            }
            if code in adb_map:
                os.system(f"adb shell input keyevent {adb_map[code]} >/dev/null 2>&1 &")
            return

        if mode == "player":
            if code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT, ecodes.KEY_PLAYPAUSE):
                mpv_cmd(["cycle", "pause"])
            elif code == ecodes.KEY_RIGHT:
                mpv_cmd(["seek", 15])
            elif code == ecodes.KEY_LEFT:
                mpv_cmd(["seek", -15])
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC, ecodes.KEY_STOPCD):
                switch_mode("dash")
            return
        if code == ecodes.KEY_PLAYPAUSE:
            self.send_s8({"type": "command", "action": "PLAY_PAUSE"})
            return
        if code == ecodes.KEY_NEXTSONG:
            self.send_s8({"type": "command", "action": "NEXT"})
            return
        if code == ecodes.KEY_PREVIOUSSONG:
            self.send_s8({"type": "command", "action": "PREVIOUS"})
            return
        if mode == "dash":
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                STATE["cursor_idx"] = (STATE["cursor_idx"] + 1) % 6
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                STATE["cursor_idx"] = (STATE["cursor_idx"] - 1) % 6
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self.activate_tile(STATE["cursor_idx"])
        elif mode == "aa":
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                self._xdo("2")
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                self._xdo("1")
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self._xdo("Return")
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC):
                self._xdo("Escape")
