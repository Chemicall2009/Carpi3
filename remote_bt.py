import os
import threading
import time
import subprocess

try:
    import evdev
    from evdev import ecodes
    HAS_EVDEV = True
except ImportError:
    HAS_EVDEV = False

class SmartTvRemoteHandler:
    def __init__(self, state_ref, switch_mode_cb, send_s8_cb):
        self.state = state_ref
        self.switch_mode = switch_mode_cb
        self.send_s8 = send_s8_cb
        self.modes = ["dash", "aa", "vid", "airplay"]

    def start(self):
        if not HAS_EVDEV:
            print("[BT] evdev not found. Skipping remote handler.")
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
                                print(f"[BT] Listening to: {dev.name}")
                                threading.Thread(target=self._listen_device, args=(dev,), daemon=True).start()
                self.state["bt_remote"] = active_any
            except Exception as e:
                pass
            time.sleep(3)

    def _listen_device(self, dev):
        try:
            for event in dev.read_loop():
                if event.type == ecodes.EV_KEY and event.value == 1:  # Key Down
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
        if code == ecodes.KEY_HOMEPAGE or code == ecodes.KEY_MENU:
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
            os.system("pactl set-sink-volume @DEFAULT_SINK@ +5% >/dev/null 2>&1 &")
            self.send_s8({"type": "command", "action": "VOLUME_UP"})
            return
        if code == ecodes.KEY_VOLUMEDOWN:
            os.system("pactl set-sink-volume @DEFAULT_SINK@ -5% >/dev/null 2>&1 &")
            self.send_s8({"type": "command", "action": "VOLUME_DOWN"})
            return

        # Режим 1: Дашборд
        if mode == "dash":
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                self.state["cursor_idx"] = (self.state["cursor_idx"] + 1) % len(self.modes)
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                self.state["cursor_idx"] = (self.state["cursor_idx"] - 1) % len(self.modes)
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self.switch_mode(self.modes[self.state["cursor_idx"]])

        # Режим 2: Android Auto (OpenAuto)
        elif mode == "aa":
            if code in (ecodes.KEY_RIGHT, ecodes.KEY_DOWN):
                self._xdo("2")
            elif code in (ecodes.KEY_LEFT, ecodes.KEY_UP):
                self._xdo("1")
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self._xdo("Return")
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC):
                self._xdo("Escape")

        # Режим 3: Видео с Galaxy S8
        elif mode == "vid":
            if code == ecodes.KEY_UP:
                self._adb_key(19)   # DPAD_UP
            elif code == ecodes.KEY_DOWN:
                self._adb_key(20)   # DPAD_DOWN
            elif code == ecodes.KEY_LEFT:
                self._adb_key(21)   # DPAD_LEFT
            elif code == ecodes.KEY_RIGHT:
                self._adb_key(22)   # DPAD_RIGHT
            elif code in (ecodes.KEY_ENTER, ecodes.KEY_OK, ecodes.KEY_SELECT):
                self._adb_key(66)   # ENTER
            elif code in (ecodes.KEY_BACK, ecodes.KEY_ESC):
                self._adb_key(4)    # BACK
