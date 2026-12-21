#!/bin/bash
set -e
echo "=== Установка пакетов для Pro-функций (MPV, yt-dlp, AirPlay, OBD2, Camera, BT) ==="
sudo apt update
sudo apt install -y --no-install-recommends \
    chromium python3-websockets python3-flask python3-serial \
    python3-gpiozero python3-lgpio python3-evdev \
    xdotool wmctrl unclutter adb mpv yt-dlp v4l-utils \
    uxplay gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav

sudo usermod -aG input,bluetooth,video,audio,dialout pi

mkdir -p ~/.config/openbox
cat << 'AUTO' > ~/.config/openbox/autostart
xset s off
xset -dpms
xset s noblank
unclutter -idle 0.5 -root &
pulseaudio --start &
python3 /home/pi/car_hub/hub.py &
sleep 2
chromium --kiosk --noerrdialogs --disable-infobars --window-size=800,480 http://127.0.0.1:5000 &
AUTO

echo "=== Установка завершена! Перезагрузите Pi 3: sudo reboot ==="
