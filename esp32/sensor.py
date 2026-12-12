from machine import ADC, Pin


class Sensor:
    """滑動平均、遲滯，以及連續三筆的按下／放開確認。"""

    def __init__(self, gpio, press, release):
        if not 0 <= release < press <= 65535:
            raise ValueError("Invalid sensor thresholds")
        self.adc = ADC(Pin(gpio), atten=ADC.ATTN_11DB)
        self.press = press
        self.release = release
        self.values = []
        self.pressed = False
        self.confirmed = 0

    def read(self):
        raw = self.adc.read_u16()
        self.values.append(raw)
        if len(self.values) > 4:
            self.values.pop(0)
        filtered = sum(self.values) // len(self.values)
        crossing = filtered <= self.release if self.pressed else filtered >= self.press
        self.confirmed = self.confirmed + 1 if crossing else 0
        event = "-"
        if self.confirmed >= 3:
            self.confirmed = 0
            self.pressed = not self.pressed
            event = "PRESS" if self.pressed else "RELEASE"
        return raw, filtered, self.pressed, event
