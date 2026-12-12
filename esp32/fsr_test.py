from machine import ADC, Pin
from time import sleep_ms, ticks_diff, ticks_ms

# ESP32-S3：GPIO4 對應 ADC1_CH3。以板上標示的 IO4 為準。
ADC_GPIO = 4
SAMPLE_MS = 75
# 初始門檻，請根據實際鬆開及輕按的讀值調整。
PRESS_THRESHOLD = 12000
RELEASE_THRESHOLD = 8000
STABLE_SAMPLES = 3


def main():
    if not 0 <= RELEASE_THRESHOLD < PRESS_THRESHOLD <= 65535:
        raise ValueError("Expected 0 <= release < press <= 65535")

    adc = ADC(Pin(ADC_GPIO), atten=ADC.ATTN_11DB)
    print("FSR_CONFIG,{},{}".format(PRESS_THRESHOLD, RELEASE_THRESHOLD))
    started = ticks_ms()
    pressed = False
    consecutive = 0

    try:
        while True:
            raw = adc.read_u16()
            event = "-"
            changed = raw <= RELEASE_THRESHOLD if pressed else raw >= PRESS_THRESHOLD
            # 保持踩住時只輸出狀態。跨過另一門檻三次才產生新事件。
            consecutive = consecutive + 1 if changed else 0
            if consecutive >= STABLE_SAMPLES:
                pressed = not pressed
                consecutive = 0
                event = "PRESS" if pressed else "RELEASE"

            print("FSR,{},{},{},{}".format(
                ticks_diff(ticks_ms(), started), raw, int(pressed), event
            ))
            sleep_ms(SAMPLE_MS)
    except KeyboardInterrupt:
        pass


main()
