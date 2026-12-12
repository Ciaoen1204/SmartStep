"""即時繪出單片 FSR406 的 ADC 讀值，保留最近 20 秒。"""

import argparse
from collections import deque

import matplotlib.pyplot as plt

from serial_monitor import SERIAL_ERRORS, sensor_stream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM3")
    args = parser.parse_args()

    # 英文圖表標籤可避免不同電腦缺少中文字型。
    fig, axis = plt.subplots()
    line, = axis.plot([], [], color="#2a6f64", linewidth=2)
    axis.set(xlabel="Time (s)", ylabel="Raw ADC (0–65535)", xlim=(0, 20), ylim=(0, 65535))
    axis.grid(alpha=0.25)
    points = deque(maxlen=400)
    errors = []

    def update():
        try:
            samples = stream.poll()
        except SERIAL_ERRORS as error:
            errors.append(error)
            timer.stop()
            axis.set_title("Serial connection stopped")
            fig.canvas.draw_idle()
            print(f"讀取失敗（{args.port}）：{error}", flush=True)
            return
        if samples:
            points.extend((ms / 1000, adc) for ms, adc, _, _ in samples)
            end = max(20, points[-1][0])
            while points[0][0] < end - 20:
                points.popleft()
            line.set_data(*zip(*points))
            axis.set_xlim(end - 20, end)
            _, adc, pressed, _ = samples[-1]
            state = "Pressed" if pressed else "Released"
            axis.set_title(f"FSR406 · {args.port} · {adc} · {state}")
            fig.canvas.draw_idle()

    try:
        with sensor_stream(args.port) as stream:
            axis.set_title(f"FSR406 · {args.port} · Waiting for samples")
            timer = fig.canvas.new_timer(interval=75)
            timer.add_callback(update)
            timer.start()
            try:
                plt.show()
            finally:
                timer.stop()
    except KeyboardInterrupt:
        return 0
    except SERIAL_ERRORS as error:
        print(f"連線失敗（{args.port}）：{error}")
        return 1
    finally:
        plt.close(fig)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
