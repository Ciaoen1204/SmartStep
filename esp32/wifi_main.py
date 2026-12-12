"""選用的 Wi-Fi 測試程式。依安裝說明操作，保留目前 USB 測試入口。"""

import network
import os
import sys
from binascii import hexlify
from time import sleep_ms, ticks_diff, ticks_ms

import requests
import config
from sensor import Sensor


def post(path, payload):
    response = requests.post(config.SERVER.rstrip("/") + path, json=payload, timeout=2)
    try:
        if not 200 <= response.status_code < 300:
            raise OSError("Server status: {}".format(response.status_code))
    finally:
        response.close()


def main():
    radio = network.WLAN(network.STA_IF)
    radio.active(True)
    sensors = {zone: Sensor(*setting) for zone, setting in config.ZONES.items()}
    previous = ticks_ms()
    timestamp = 0
    sequence = 0
    registered = False
    while True:
        try:
            if not radio.isconnected():
                radio.disconnect()
                radio.connect(config.SSID, config.PASSWORD)
                until = ticks_ms()
                while not radio.isconnected() and ticks_diff(ticks_ms(), until) < 12000:
                    sleep_ms(200)
                if not radio.isconnected():
                    raise OSError("Wi-Fi connection timed out")
            if not registered:
                # 每次重新連線換一組識別碼，網頁不會把中斷期間的動作補算。
                boot_id = hexlify(os.urandom(8)).decode()
                post("/api/devices/register", {
                    "device_id": config.DEVICE_ID, "boot_id": boot_id,
                    "device_name": "ESP32-S3", "zones": list(sensors),
                    "firmware_version": ".".join(str(part) for part in sys.implementation.version[:3]),
                })
                registered = True
            samples = []
            for _ in range(3):
                current = ticks_ms()
                timestamp += ticks_diff(current, previous)
                previous = current
                for zone, sensor in sensors.items():
                    raw, filtered, pressed, event = sensor.read()
                    sequence += 1
                    samples.append({
                        "zone": zone, "raw_value": raw, "filtered_value": filtered,
                        "pressed": pressed, "event": event,
                        "sequence": sequence, "timestamp_ms": timestamp,
                    })
                sleep_ms(75)
            post("/api/sensors/data", {"device_id": config.DEVICE_ID, "boot_id": boot_id, "samples": samples})
        except OSError as exc:
            print("Wi-Fi retry:", exc)
            registered = False
            sleep_ms(1500)


main()
