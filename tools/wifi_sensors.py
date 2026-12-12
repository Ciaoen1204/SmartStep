"""區網裝置註冊、心跳與四區資料接收。"""

from collections import deque
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from training_store import database, now


class Device(BaseModel):
    device_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    device_name: str = Field(min_length=1, max_length=60)
    firmware_version: str = Field(min_length=1, max_length=40)
    boot_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    zones: list[Literal["A", "B", "C", "D"]] = Field(min_length=1, max_length=4)


class Sample(BaseModel):
    zone: Literal["A", "B", "C", "D"]
    raw_value: int = Field(ge=0, le=65535)
    filtered_value: int = Field(ge=0, le=65535)
    pressed: bool
    event: Literal["PRESS", "RELEASE", "-"] = "-"
    timestamp_ms: int = Field(ge=0)
    sequence: int = Field(ge=1)


class Batch(BaseModel):
    device_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    boot_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    samples: list[Sample] = Field(default_factory=list, max_length=80)


class WiFiSensors:
    def __init__(self):
        self.lock = Lock()
        self.devices = {}
        self.last_seen = {}
        self.device_sequences = {}
        self.updated = None
        self.recent = {}
        self.sequence = 0
        self.events = deque(maxlen=16)
        self.count = 0
        self.filtered = {}

    def snapshot(self):
        with self.lock:
            current = monotonic()
            active = [device for key, device in sorted(self.devices.items())
                      if current - self.last_seen[key] < 4]
            device = active[0] if active else {}
            zones = {zone: self.recent[zone] for entry in active for zone in entry["zones"]}
            connected = bool(active) and len(active) == len(self.devices)
            return {
                "type": "sensor_update", "source": "wifi", "connected": connected,
                "detail": "Wi-Fi 已連線" if connected else "等待 ESP32 的 Wi-Fi 資料",
                "updated": self.updated, "ip_address": device.get("ip"),
                "name": device.get("device_name", "ESP32-S3"),
                "boot_id": "|".join(entry["device_id"] + ":" + entry["boot_id"] for entry in active),
                "samples": list(zones.get("A", [])),
                "zone_samples": {zone: list(samples) for zone, samples in zones.items()},
                "filtered": self.filtered.copy(), "events": list(self.events), "press_count": self.count,
            }

    def register_routes(self, app):
        @app.post("/api/devices/register")
        def register_device(body: Device, request: Request):
            with self.lock:
                key = body.device_id
                existing = self.devices.get(key)
                if len(set(body.zones)) != len(body.zones):
                    raise HTTPException(422, "同一開發板的區域不可重複")
                if any(set(entry["zones"]).intersection(body.zones)
                       for other, entry in self.devices.items() if other != key):
                    raise HTTPException(409, "已有其他開發板負責這個區域")
                if not existing or existing["boot_id"] != body.boot_id:
                    for zone in (existing or {}).get("zones", []):
                        self.recent.pop(zone, None)
                        self.filtered.pop(zone, None)
                    for zone in body.zones:
                        self.recent[zone] = deque(maxlen=270)
                    self.device_sequences[key] = 0
                elif set(body.zones) != set(existing["zones"]):
                    raise HTTPException(409, "更換區域設定須重新啟動裝置")
                self.devices[key] = {**body.model_dump(), "ip": request.client.host if request.client else None}
                self.updated = now()
                self.last_seen[key] = monotonic()
                with database() as db:
                    db.execute("""INSERT INTO devices VALUES (?,?,?,?,?,?)
                                  ON CONFLICT(id) DO UPDATE SET device_name=excluded.device_name,
                                  ip_address=excluded.ip_address, firmware_version=excluded.firmware_version,
                                  last_seen=excluded.last_seen""",
                               (body.device_id, body.device_name, self.devices[key]["ip"], body.firmware_version,
                                self.updated, self.updated))
            return {"registered": True}

        @app.post("/api/devices/heartbeat")
        @app.post("/api/sensors/data")
        @app.post("/api/sensors/events")
        def receive(body: Batch):
            with self.lock:
                key = body.device_id
                device = self.devices.get(key)
                if not device or body.boot_id != device["boot_id"]:
                    raise HTTPException(404, "請先註冊裝置")
                sequences = [sample.sequence for sample in body.samples]
                if sequences != sorted(set(sequences)):
                    raise HTTPException(422, "序號須唯一且遞增")
                for sample in body.samples:
                    if sample.zone not in device["zones"] or (sample.event != "-" and sample.pressed != (sample.event == "PRESS")):
                        raise HTTPException(422, "區域或踩踏狀態不一致")
                self.updated = now()
                self.last_seen[key] = monotonic()
                for sample in body.samples:
                    if sample.sequence <= self.device_sequences[key]:
                        continue
                    self.device_sequences[key] = sample.sequence
                    self.sequence += 1
                    self.recent[sample.zone].append((sample.timestamp_ms, sample.raw_value,
                                                     sample.pressed, sample.event, self.sequence))
                    self.filtered[sample.zone] = sample.filtered_value
                    if sample.event != "-":
                        self.count += sample.event == "PRESS"
                        self.events.appendleft({"zone": sample.zone, "event": sample.event,
                                                "raw": sample.raw_value, "at": self.updated})
                return {"sequence": self.device_sequences[key]}
