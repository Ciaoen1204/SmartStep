# 複製為 config.py 後填入可信任私用網路的資料。
SSID = "your-wifi"
PASSWORD = "your-password"
SERVER = "http://192.168.1.10:8000"
DEVICE_ID = "step-mat-01"
# 每區參數為 (GPIO, 觸發門檻, 解除門檻)，接線完成後再啟用 B～D。
ZONES = {"A": (4, 12000, 8000)}
# ZONES = {"A": (4, 12000, 8000), "B": (5, 12000, 8000),
#          "C": (6, 12000, 8000), "D": (7, 12000, 8000)}
