import asyncio
import json
import os
import socket
import threading
import time
import websockets
from core.state import CONFIG, STATE, save_config

_s8_ws = None
_s8_loop = None

def send_to_s8(payload_dict):
    global _s8_ws, _s8_loop
    if _s8_ws and _s8_loop:
        asyncio.run_coroutine_threadsafe(_s8_ws.send(json.dumps(payload_dict)), _s8_loop)

def adjust_volume(delta):
    CONFIG["master_volume"] = max(0, min(100, CONFIG.get("master_volume", 85) + delta))
    os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {CONFIG['master_volume']}% >/dev/null 2>&1 &")
    send_to_s8({"type": "command", "action": "VOLUME_UP" if delta > 0 else "VOLUME_DOWN"})
    save_config(CONFIG)

def trigger_alice_with_ducking():
    orig_vol = CONFIG.get("master_volume", 85)
    duck_vol = CONFIG.get("ducking_volume", 30)
    def _duck():
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {duck_vol}% >/dev/null 2>&1 &")
        send_to_s8({"type": "command", "action": "TRIGGER_ALICE"})
        time.sleep(7)
        os.system(f"pactl set-sink-volume @DEFAULT_SINK@ {orig_vol}% >/dev/null 2>&1 &")
    threading.Thread(target=_duck, daemon=True).start()

def _pi_beacon_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    payload = json.dumps({"app": "CarLinkRemote", "role": "pi3_hub", "host": socket.gethostname(), "port": 5000}).encode("utf-8")
    while True:
        try:
            sock.sendto(payload, ("255.255.255.255", 8767))
        except Exception:
            pass
        time.sleep(2.5)

def _udp_discovery_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", 8766))
    sock.settimeout(2.0)
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            msg = json.loads(data.decode("utf-8", errors="ignore"))
            if msg.get("app") == "CarLinkRemote" and msg.get("role") == "slave":
                STATE["s8_ip"] = addr[0]
        except socket.timeout:
            continue
        except Exception:
            time.sleep(1)

async def _s8_client_loop():
    global _s8_ws
    while True:
        ip = STATE["s8_ip"]
        if not ip:
            await asyncio.sleep(2)
            continue
        try:
            async with websockets.connect(f"ws://{ip}:8765", ping_interval=10, ping_timeout=5) as ws:
                _s8_ws = ws
                STATE["s8_connected"] = True
                async for raw in ws:
                    data = json.loads(raw)
                    if data.get("type") == "media_state":
                        STATE["media"] = data
                    elif data.get("type") == "telemetry":
                        STATE["telemetry"] = data
        except Exception:
            STATE["s8_connected"] = False
            _s8_ws = None
            await asyncio.sleep(3)

def start_s8_bridge():
    threading.Thread(target=_pi_beacon_worker, daemon=True).start()
    threading.Thread(target=_udp_discovery_worker, daemon=True).start()
    def _run_loop():
        global _s8_loop
        _s8_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_s8_loop)
        _s8_loop.run_until_complete(_s8_client_loop())
    threading.Thread(target=_run_loop, daemon=True).start()
