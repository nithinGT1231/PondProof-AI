"""Optional USB-Serial -> HTTP Bridge for ESP32 5-Knob Rig.

Use this if venue Wi-Fi blocks local HTTP traffic: plug the ESP32 into USB,
and this script forwards each JSON line printed by Serial.println() to
http://127.0.0.1:8000/api/telemetry.
"""

from __future__ import annotations

import argparse
import json
import time

import httpx
import serial
from serial.tools import list_ports


def _resolve_port(preferred_port: str) -> str:
    """Return preferred_port if present, else auto-detect an ESP32 USB-UART port."""
    ports = list(list_ports.comports())
    for p in ports:
        if p.device.upper() == preferred_port.upper():
            return p.device
    for p in ports:
        desc = f"{p.description or ''} {p.manufacturer or ''}".upper()
        if any(tok in desc for tok in ("CP210", "CH340", "FTDI", "USB-SERIAL", "UART")):
            return p.device
    return preferred_port


def _changed(prev: dict | None, curr: dict) -> bool:
    if prev is None:
        return True
    thresholds = {
        "do_mg_l": 0.03,
        "temp_c": 0.05,
        "ph": 0.02,
        "tds_ppt": 0.05,
        "turbidity_ntu": 0.5,
    }
    for key, tol in thresholds.items():
        if abs(float(curr.get(key, 0.0)) - float(prev.get(key, 0.0))) >= tol:
            return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Forward ESP32 serial JSON telemetry to PONDPROOF AI.")
    parser.add_argument("--port", required=True, help="Serial COM port (e.g. COM5)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/telemetry")
    args = parser.parse_args()

    print(f"Auto-reconnect bridge watching {args.port} @ {args.baud} -> {args.url}")
    waiting_logged = False

    with httpx.Client(timeout=3.0) as client:
        while True:
            active_port = _resolve_port(args.port)
            try:
                with serial.Serial(active_port, args.baud, timeout=1) as ser:
                    print(f"Connected to {active_port} @ {args.baud}")
                    waiting_logged = False
                    last_sent_payload: dict | None = None
                    last_post_time = 0.0

                    while True:
                        raw = ser.readline().decode("utf-8", errors="ignore").strip()
                        # Drain any backlog so we always forward the latest reading without queue lag.
                        while ser.in_waiting > 0:
                            newer = ser.readline().decode("utf-8", errors="ignore").strip()
                            if newer.startswith("{"):
                                raw = newer
                        if not raw.startswith("{"):
                            continue
                        try:
                            payload = json.loads(raw)
                            now = time.monotonic()
                            elapsed = now - last_post_time
                            if elapsed < 0.20:
                                continue
                            if not _changed(last_sent_payload, payload) and elapsed < 0.5:
                                continue
                            payload["compact"] = True
                            res = client.post(args.url, json=payload)
                            last_post_time = time.monotonic()
                            if res.status_code == 200:
                                last_sent_payload = payload
                                resp_data = res.json()
                                leds = resp_data.get("led_states", {})
                                led_cmd = {
                                    "led_states": leds,
                                    "safe_min": resp_data.get("safe_min"),
                                    "safe_max": resp_data.get("safe_max"),
                                }
                                try:
                                    ser.write((json.dumps(led_cmd) + "\n").encode("utf-8"))
                                except serial.SerialException:
                                    pass
                                print(f"OK | Nature LEDs: {leds}")
                        except (ValueError, httpx.HTTPError) as exc:
                            print(f"Forward error: {exc}")
            except (serial.SerialException, OSError) as exc:
                if not waiting_logged:
                    print(f"Disconnected ({exc}). Searching for {args.port}...")
                    waiting_logged = True
                time.sleep(1.0)


if __name__ == "__main__":
    main()
