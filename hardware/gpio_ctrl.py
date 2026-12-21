import os
import time
from core.state import CONFIG, STATE
from core.media_manager import mpv_cmd, switch_mode

try:
    from gpiozero import RotaryEncoder, Button
    HAS_GPIO = True
except Exception:
    HAS_GPIO = False

def start_gpio_worker(activate_tile_cb):
    if not HAS_GPIO:
        return
    rotor = RotaryEncoder(17, 18, max_steps=0)
    btn = Button(27, pull_up=True, bounce_time=0.05, hold_time=1.2)
    acc = Button(26, pull_up=True, bounce_time=0.2)
    overtake_btn = Button(22, pull_up=True, bounce_time=0.1)   # Физическая кнопка 1: Камера обгона
    front_cam_btn = Button(23, pull_up=True, bounce_time=0.1)  # Физическая кнопка 2: Камера переднего бампера

    def on_rotate():
        steps = rotor.steps
        rotor.steps = 0
        if STATE["mode"] == "aa":
            os.system(f"DISPLAY=:0 xdotool key {'2' if steps > 0 else '1'} >/dev/null 2>&1 &")
        elif STATE["mode"] == "player":
            mpv_cmd(["seek", 15 if steps > 0 else -15])
        elif STATE["mode"] == "dash":
            STATE["cursor_idx"] = (STATE["cursor_idx"] + (1 if steps > 0 else -1)) % 6

    def on_click():
        if STATE["mode"] in ("overtake_cam", "front_cam"):
            switch_mode(STATE.get("prev_mode", "dash"))
        elif STATE["mode"] == "aa":
            os.system("DISPLAY=:0 xdotool key Return >/dev/null 2>&1 &")
        elif STATE["mode"] == "player":
            mpv_cmd(["cycle", "pause"])
        elif STATE["mode"] == "dash":
            activate_tile_cb(STATE["cursor_idx"])

    def on_acc_off():
        time.sleep(int(CONFIG.get("acc_shutdown_delay", 10)))
        if not acc.is_pressed:
            os.system("sudo shutdown -h now")

    rotor.when_rotated = on_rotate
    btn.when_released = on_click
    btn.when_held = lambda: switch_mode("dash")
    acc.when_released = on_acc_off

    # Обе камеры работают как тумблер по нажатию кнопки (вкл / выкл поверх текущего окна)
    overtake_btn.when_pressed = lambda: switch_mode("overtake_cam")
    front_cam_btn.when_pressed = lambda: switch_mode("front_cam")
