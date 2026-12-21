import re
import subprocess
import threading
import time
from core.state import CONFIG, STATE

def refresh_usb_devices():
    devs = []
    try:
        out = subprocess.check_output(["adb", "devices", "-l"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines()[1:]:
            parts = line.strip().split()
            if not parts:
                continue
            serial, status = parts[0], (parts[1] if len(parts) > 1 else "unknown")
            model = next((p.split(":", 1)[1].replace("_", " ") for p in parts[2:] if p.startswith("model:")), "Android Device")
            devs.append({"serial": serial, "status": status, "model": model, "type": "Wi-Fi" if ":" in serial else "USB"})
    except Exception:
        pass
    STATE["usb_devices"] = devs

def enable_usb_tcpip_async():
    def _enable():
        subprocess.run(["adb", "tcpip", "5555"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        ip = STATE.get("s8_ip") or CONFIG.get("aa_wifi_ip")
        if ip:
            res = subprocess.run(["adb", "connect", f"{ip}:5555"], capture_output=True, text=True)
            STATE["adb_status"] = res.stdout.strip() or "Подключено"
        refresh_usb_devices()
    threading.Thread(target=_enable, daemon=True).start()

def refresh_bt_devices():
    try:
        out = subprocess.check_output(["bluetoothctl", "devices"], text=True, stderr=subprocess.DEVNULL)
        paired_out = subprocess.check_output(["bluetoothctl", "devices", "Paired"], text=True, stderr=subprocess.DEVNULL)
        paired_macs = set(re.findall(r"([0-9A-Fa-f:]{17})", paired_out))
        devs = []
        for line in out.splitlines():
            m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
            if m:
                mac, name = m.group(1), m.group(2)
                info = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True).stdout
                devs.append({"mac": mac, "name": name, "paired": mac in paired_macs, "connected": "Connected: yes" in info})
        STATE["bt_devices"] = devs
    except Exception:
        pass

def scan_bt_async():
    if STATE["bt_scanning"]:
        return
    STATE["bt_scanning"] = True
    def _run():
        try:
            subprocess.run(["bluetoothctl", "--timeout", "8", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            refresh_bt_devices()
        finally:
            STATE["bt_scanning"] = False
    threading.Thread(target=_run, daemon=True).start()

def pair_bt_async(mac):
    def _pair():
        for c in ("pair", "trust", "connect"):
            subprocess.run(["bluetoothctl", c, mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        refresh_bt_devices()
    threading.Thread(target=_pair, daemon=True).start()

def disconnect_bt(mac):
    subprocess.run(["bluetoothctl", "disconnect", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    refresh_bt_devices()

def remove_bt(mac):
    subprocess.run(["bluetoothctl", "remove", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    refresh_bt_devices()

def refresh_wifi_async():
    def _run():
        try:
            active_ssid, nets, seen = "Не подключено", [], set()
            res = subprocess.check_output(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"], text=True, stderr=subprocess.DEVNULL)
            for line in res.splitlines():
                parts = line.split(":")
                if len(parts) >= 3 and parts[1] and parts[1] not in seen:
                    seen.add(parts[1])
                    in_use = parts[0] == "*"
                    if in_use:
                        active_ssid = parts[1]
                    nets.append({"ssid": parts[1], "signal": parts[2], "active": in_use})
            STATE["wifi_current"] = active_ssid
            STATE["wifi_list"] = nets[:8]
        except Exception:
            STATE["wifi_current"] = "Отладка / ПК"
    threading.Thread(target=_run, daemon=True).start()

def connect_wifi_async(ssid, pwd=""):
    def _conn():
        cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", pwd] if pwd else [])
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        refresh_wifi_async()
    threading.Thread(target=_conn, daemon=True).start()
