import os
import threading
import time

try:
    import evdev
    from evdev import ecodes
    HAS_EVDEV = True
except ImportError:
    HAS_EVDEV = False

class SmartTvRemoteHandler:
    def __init__(self, state_ref, switch_mode_cb, send_s8_cb, action_cb):
        self.state = state_ref
        self.switch_mode = switch_mode_cb
        self.send_s8 = send_s8_cb
        self.action_cb = action_cb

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
                self.state["bt_remote"] = active_any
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
                    self.state["last_key"] = f"{key_name} (code={event.code})"
                    self._handle_key(event.code)
        except Exception:
            pass

    def _xdo(self, key):
        os.system(f"DISPLAY=:0 xdotool key {key} >/dev/null 2>&1 &")

    def _adb_key(self, keycode):
        os.system(f"adb shell input keyevent {keycode} >/dev/null 2>&1 &")

    def _handle_key(self, code):
        mode = self.state["mode"]

        # Глобальные кнопки пульта
        if code in (ecodes.KEY_HOMEPAGE, ecodes.KEY_MENU):
            self.switch_mode("dash")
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
        if code == ecodes.KEY_VOLUMEUP:
            self.action_cb("vol_up")
            return
        if code == ecodes.KEY_VOLUMEDOWN:
            self.action_cb("vol_down")
            return

        # Навигация по плиткам Дашборда
        if mode == "dash":
            tiles_count = 6
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                self.state["cursor_idx"] = (self.state["cursor_idx"] + 1) % tiles_count
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                self.state["cursor_idx"] = (self.state["cursor_idx"] - 1) % tiles_count
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self.action_cb(f"activate_tile_{self.state['cursor_idx']}")

        # Управление Android Auto (OpenAuto)
        elif mode == "aa":
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                self._xdo("2")
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                self._xdo("1")
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self._xdo("Return")
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC):
                self._xdo("Escape")

        # Управление Видео на Galaxy S8
        elif mode == "vid":
            if code == ecodes.KEY_UP:
                self._adb_key(19)
            elif code == ecodes.KEY_DOWN:
                self._adb_key(20)
            elif code == ecodes.KEY_LEFT:
                self._adb_key(21)
            elif code == ecodes.KEY_RIGHT:
                self._adb_key(22)
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self._adb_key(66)
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC):
                self._adb_key(4)
