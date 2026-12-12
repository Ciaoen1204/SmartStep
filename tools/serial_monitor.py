"""從電腦透過 USB 在 ESP32 RAM 執行測試並讀取資料。"""

import argparse
from contextlib import contextmanager, suppress
from pathlib import Path
import re
from time import monotonic, sleep

from mpremote.transport import TransportError
from mpremote.transport_serial import SerialTransport
from serial import SerialException

SCRIPT = Path(__file__).resolve().parents[1] / "esp32" / "fsr_test.py"
SERIAL_ERRORS = (OSError, SerialException, TransportError)
STATUS = {"-": "", "PRESS": "  ← 按下", "RELEASE": "  ← 放開"}


class SensorStream:
    def __init__(self, serial_port):
        self.port = serial_port
        self.pending = b""
        self.last_sample = monotonic()
        self.thresholds = None

    def poll(self):
        """讀取目前已收到的完整行，將半行留給下一次輪詢。"""
        self.pending += self.port.read(self.port.in_waiting or 1)
        if b"\x04" in self.pending:
            raise TransportError("ESP32 測試程式已停止：" + self.pending.decode(errors="replace"))
        lines = self.pending.split(b"\n")
        self.pending = lines.pop()

        samples = []
        for line in lines:
            fields = line.decode(errors="replace").strip().split(",")
            if len(fields) == 3 and fields[0] == "FSR_CONFIG" and all(s.isdecimal() for s in fields[1:]):
                self.thresholds = tuple(int(s) for s in fields[1:])
                continue
            if len(fields) != 5 or fields[0] != "FSR":
                continue
            _, time_ms, raw, pressed, event = fields
            try:
                time_ms, raw = int(time_ms), int(raw)
            except ValueError:
                continue
            if time_ms >= 0 and 0 <= raw <= 65535 and pressed in ("0", "1") and event in STATUS:
                samples.append((time_ms, raw, pressed == "1", event))

        if samples:
            self.last_sample = monotonic()
        elif monotonic() - self.last_sample > 3:
            raise TransportError("超過 3 秒未收到感測資料，請確認 USB 連線及 COM 埠。")
        return samples


@contextmanager
def sensor_stream(port, thresholds=None):
    transport = SerialTransport(port, timeout=0.05)
    try:
        transport.enter_raw_repl(soft_reset=False, timeout_overall=5)
        script = SCRIPT.read_bytes()
        if thresholds is not None:
            press, release = thresholds
            script = re.sub(rb"(?m)^PRESS_THRESHOLD = \d+", f"PRESS_THRESHOLD = {press}".encode(), script, count=1)
            script = re.sub(rb"(?m)^RELEASE_THRESHOLD = \d+", f"RELEASE_THRESHOLD = {release}".encode(), script, count=1)
        transport.exec_raw_no_follow(script)
        yield SensorStream(transport.serial)
    finally:
        try:
            if transport.in_raw_repl:
                # 先中斷 RAM 裡的測試程式，再回到一般 REPL。
                with suppress(*SERIAL_ERRORS):
                    transport.serial.write(b"\x03")
                    transport.follow(timeout=2)
                with suppress(*SERIAL_ERRORS):
                    transport.exit_raw_repl()
        finally:
            transport.close()


def main():
    parser = argparse.ArgumentParser(description="即時顯示 FSR406 ADC 值，Ctrl+C 停止。")
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--samples", type=int, default=0, help="讀取指定筆數後停止，0 為持續讀取")
    args = parser.parse_args()
    if args.samples < 0:
        parser.error("--samples 不能小於 0")

    count = 0
    try:
        with sensor_stream(args.port) as stream:
            while True:
                for time_ms, raw, pressed, event in stream.poll():
                    state = "按壓中" if pressed else "已放開"
                    print(f"{time_ms:7d} ms  ADC {raw:5d}  {state}{STATUS[event]}", flush=True)
                    count += 1
                    if count == args.samples:
                        return 0
                sleep(0.01)
    except KeyboardInterrupt:
        return 0
    except SERIAL_ERRORS as error:
        print(f"讀取失敗（{args.port}）：{error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
