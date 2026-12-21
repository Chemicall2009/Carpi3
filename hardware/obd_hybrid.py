import os
import re
import threading
import time
from core.state import CONFIG, STATE

try:
    import serial
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False

def _send_at(ser, cmd, wait=0.25):
    ser.reset_input_buffer()
    ser.write((cmd + "\r").encode("ascii"))
    time.sleep(wait)
    return ser.read(ser.in_waiting or 128).decode("ascii", errors="ignore").replace("\r", " ").replace("\n", " ")

def _parse_hex_bytes(resp, prefix):
    clean = resp.replace(" ", "").upper()
    idx = clean.find(prefix)
    if idx == -1:
        return []
    hex_str = clean[idx + len(prefix):]
    return [int(hex_str[i:i+2], 16) for i in range(0, len(hex_str) - 1, 2) if re.match(r"^[0-9A-F]{2}$", hex_str[i:i+2])]

def _obd_loop():
    if not HAS_SERIAL:
        return
    while True:
        port = CONFIG.get("obd_port", "/dev/rfcomm0")
        if not os.path.exists(port):
            STATE["obd"]["connected"] = False
            time.sleep(5)
            continue
        try:
            with serial.Serial(port, 38400, timeout=1.5) as ser:
                _send_at(ser, "ATZ", 0.6)
                _send_at(ser, "ATE0", 0.2)
                _send_at(ser, "ATL0", 0.2)
                _send_at(ser, "ATSP6", 0.2)  # ISO 15765-4 CAN 11-bit 500k (Toyota ZWR80)
                STATE["obd"]["connected"] = True

                while True:
                    # 1. Напряжение бортсети 12В
                    rv = _send_at(ser, "ATRV", 0.2)
                    m_v = re.search(r"(\d+\.\d+)V", rv)
                    if m_v:
                        STATE["obd"]["aux_volt"] = float(m_v.group(1))

                    # 2. Стандартный OBD2 ДВС (7DF): Температура ОЖ (0105)
                    _send_at(ser, "ATSH 7DF", 0.15)
                    t_ice = _parse_hex_bytes(_send_at(ser, "0105", 0.25), "4105")
                    if t_ice:
                        STATE["obd"]["ice_temp"] = t_ice[0] - 40

                    # Скорость автомобиля (PID 010D)
                    spd_b = _parse_hex_bytes(_send_at(ser, "010D", 0.2), "410D")
                    if spd_b:
                        STATE["obd"]["speed_kmh"] = spd_b[0]

                    # 3. Гибридный ЭБУ Toyota ZWR80 (7E2)
                    _send_at(ser, "ATSH 7E2", 0.15)
                    
                    # PID 2101: HV Battery Data
                    hv_data = _parse_hex_bytes(_send_at(ser, "2101", 0.3), "6101")
                    if len(hv_data) >= 12:
                        # SOC (байт C в ответе 61 01)
                        STATE["obd"]["hv_soc"] = round(hv_data[2] * 100.0 / 255.0, 1)
                        # Напряжение ВВБ (байты D, E)
                        STATE["obd"]["hv_volt"] = round((hv_data[3] * 256 + hv_data[4]) / 10.0, 1)
                        # Ток ВВБ в Амперах (байты A, B со смещением)
                        raw_curr = (hv_data[0] * 256 + hv_data[1])
                        STATE["obd"]["hv_current"] = round((raw_curr - 32768) / 100.0, 1)

                    # PID 2174: Температура инвертора / конвертера
                    inv_data = _parse_hex_bytes(_send_at(ser, "2174", 0.3), "6174")
                    if len(inv_data) >= 2:
                        STATE["obd"]["inv_temp"] = inv_data[0] - 40
                    
                    # PID 2187: Температура ВВБ (датчики батареи)
                    bat_t = _parse_hex_bytes(_send_at(ser, "2187", 0.3), "6187")
                    if len(bat_t) >= 3:
                        STATE["obd"]["hv_temp"] = round((bat_t[1] * 256 + bat_t[2]) / 100.0 - 40.0, 1)

                    time.sleep(2.5)
        except Exception:
            STATE["obd"]["connected"] = False
            time.sleep(5)

def start_obd_worker():
    threading.Thread(target=_obd_loop, daemon=True).start()
