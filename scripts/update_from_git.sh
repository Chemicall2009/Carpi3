#!/bin/bash
cd /home/pi/car_hub
git fetch --all
git reset --hard origin/main || git reset --hard origin/master
pkill -f "python3 /home/pi/car_hub/hub.py" || true
sleep 1
DISPLAY=:0 python3 /home/pi/car_hub/hub.py &
