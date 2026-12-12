"""本機監控網頁，以 USB 讀取已接好的 A 區。"""

import argparse
import asyncio
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from threading import Event, Lock, Thread

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import uvicorn

from serial_monitor import SERIAL_ERRORS, sensor_stream
from training_store import database, now, prepare, register_training
from wifi_sensors import WiFiSensors
from analysis_service import register_analysis


class Calibration(BaseModel):
    baseline: int = Field(ge=0, le=65535)
    press: int = Field(ge=1, le=65535)
    release: int = Field(ge=0, le=65534)


def create_app(port, source="usb"):
    samples = deque(maxlen=270)
    lock = Lock()
    stop = Event()
    state = {"connected": False, "detail": "正在連接 ESP32", "updated": None}
    calibration = {"baseline": 0, "press": 12000, "release": 8000}
    calibration_requested = Event()
    acknowledged = False
    count = 0
    events = deque(maxlen=16)
    wifi = WiFiSensors()

    def read_board():
        nonlocal acknowledged, count
        while not stop.is_set():
            try:
                with lock:
                    desired = calibration.copy()
                    calibration_requested.clear()
                    samples.clear()
                    state["connected"] = False
                with sensor_stream(port, (desired["press"], desired["release"])) as stream:
                    while not stop.is_set() and not calibration_requested.is_set():
                        batch = stream.poll()
                        if batch:
                            with lock:
                                samples.extend(batch)
                                acknowledged = (not calibration_requested.is_set()
                                                and stream.thresholds == (desired["press"], desired["release"]))
                                state.update(connected=True, detail=f"USB · {port}",
                                             updated=datetime.now().astimezone().isoformat())
                                for _, adc, _, event in batch:
                                    if event != "-":
                                        count += event == "PRESS"
                                        events.appendleft({"event": event, "raw": adc, "at": state["updated"]})
            except SERIAL_ERRORS:
                with lock:
                    state.update(connected=False, detail=f"等待 {port}，請確認 USB 或關閉其他監控程式")
                stop.wait(2)

    @asynccontextmanager
    async def lifespan(app):
        prepare()
        with database() as db:
            db.execute("INSERT OR IGNORE INTO devices (id,device_name,firmware_version,created_at) VALUES ('usb-local','ESP32-S3','MicroPython 1.29.0',?)", (now(),))
            row = db.execute("SELECT * FROM sensor_calibrations WHERE device_id='usb-local' AND zone='A'").fetchone()
            if row is not None:
                calibration.update(baseline=row["baseline"], press=row["press_threshold"], release=row["release_threshold"])
        worker = Thread(target=read_board, daemon=True) if source == "usb" else None
        if worker:
            worker.start()
        try:
            yield
        finally:
            stop.set()
            if worker:
                await asyncio.to_thread(worker.join, 8)

    app = FastAPI(lifespan=lifespan)

    @app.websocket("/ws")
    async def readings(socket: WebSocket):
        await socket.accept()
        try:
            while True:
                if source == "wifi":
                    snapshot = wifi.snapshot()
                else:
                    with lock:
                        snapshot = {**state, "type": "sensor_update", "source": "usb", "samples": list(samples),
                                    "press_count": count, "events": list(events),
                                    "calibration": {**calibration, "applied": acknowledged and state["connected"]}}
                await socket.send_json(snapshot)
                try:
                    message = await asyncio.wait_for(socket.receive(), timeout=0.2)
                    if message["type"] == "websocket.disconnect":
                        return
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, OSError):
            pass

    @app.get("/api/devices/status")
    @app.get("/api/devices")
    def device_status():
        if source == "wifi":
            snapshot = wifi.snapshot()
            return {key: snapshot[key] for key in ("connected", "name", "ip_address", "updated")}
        with lock:
            return {**state, "name": "ESP32-S3", "ip_address": None, "port": port}

    @app.get("/api/sensors/latest")
    def latest():
        if source == "wifi":
            return wifi.snapshot()
        with lock:
            return {"connected": state["connected"], "samples": list(samples)}

    @app.get("/api/sensors/calibration")
    def get_calibration():
        with lock:
            return {**calibration, "zone": "A", "gpio": 4, "applied": acknowledged and state["connected"]}

    @app.post("/api/sensors/calibration")
    def set_calibration(body: Calibration):
        nonlocal acknowledged
        if not body.baseline <= body.release < body.press:
            raise HTTPException(422, "門檻須符合 基準 ≤ 解除 < 觸發")
        with lock:
            if not state["connected"]:
                raise HTTPException(409, "ESP32 尚未連線")
            with database() as db:
                db.execute("""INSERT OR REPLACE INTO sensor_calibrations
                              VALUES ('usb-local','A',4,?,?,?,?)""",
                           (body.baseline, body.press, body.release, now()))
            calibration.update(body.model_dump())
            acknowledged = False
            calibration_requested.set()
            state["connected"] = False
        return {"saved": True, "applied": False}

    if source == "wifi":
        wifi.register_routes(app)
    register_training(app)
    register_analysis(app)
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True))
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM3", help="ESP32 序列埠")
    parser.add_argument("--http-port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--source", choices=("usb", "wifi"), default="usb")
    args = parser.parse_args()
    uvicorn.run(create_app(args.port, args.source), host=args.host, port=args.http_port)
