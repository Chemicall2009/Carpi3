import os
from flask import Flask
from core.media_manager import switch_mode
from hardware.bt_remote import SmartTvRemoteHandler
from hardware.devices_mgr import refresh_bt_devices, refresh_usb_devices, refresh_wifi_async
from hardware.gpio_ctrl import start_gpio_worker
from hardware.obd_hybrid import start_obd_worker
from integrations.s8_bridge import adjust_volume, send_to_s8, start_s8_bridge
from integrations.wled_ctrl import start_environment_worker
from web.routes import api_bp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def activate_tile(idx):
    if idx == 0: switch_mode("navi")
    elif idx == 1: switch_mode("aa", "usb")
    elif idx == 2: switch_mode("airplay")
    elif idx == 3: switch_mode("vk_native")
    elif idx == 4: switch_mode("movix_native")
    elif idx == 5: switch_mode("overtake_cam")

def create_app():
    app = Flask(
        __name__,
        template_folder=os.path.join(BASE_DIR, "web", "templates"),
        static_folder=os.path.join(BASE_DIR, "web", "static")
    )
    app.register_blueprint(api_bp)
    return app

def main():
    refresh_usb_devices()
    refresh_bt_devices()
    refresh_wifi_async()
    start_environment_worker()
    start_obd_worker()
    start_s8_bridge()
    start_gpio_worker(activate_tile)
    SmartTvRemoteHandler(send_to_s8, adjust_volume, activate_tile).start()
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=False)

if __name__ == "__main__":
    main()
