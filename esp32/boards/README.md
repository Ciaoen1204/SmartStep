# ESP32-S3 開發板設定

四塊板可共用 `esp32/wifi_main.py` 及 `esp32/sensor.py`，每塊板選一份不同的設定。

| 開發板 | 設定範本 | FSR 訊號腳 |
| --- | --- | --- |
| A 左前 | `A/config.py.example` | 本板 GPIO4 |
| B 右前 | `B/config.py.example` | 本板 GPIO4 |
| C 左後 | `C/config.py.example` | 本板 GPIO4 |
| D 右後 | `D/config.py.example` | 本板 GPIO4 |

如果使用一塊板接四片，選 `one-board.config.py.example`，A／B／C／D 分別接同一塊板的 GPIO4／5／6／7。每片仍需自己的 10 kΩ 電阻和分壓接點。請先拔電再接線。

每次設定一塊板。先確認是哪個 COM 埠，將對應範本複製為 `esp32/config.py`，填好 Wi-Fi 帳密和伺服器 IP。依[無線接入說明](../../docs/wifi.md)安裝 `requests` 並上傳。四塊板請保留各自的 `DEVICE_ID`。

使用 Wi-Fi 模式啟動後端。各板同時開機，依序用手按四片 FSR，在硬體監控頁確認只有對應區域變動。若要切換一板／四板配置，先重新啟動後端以清除區域註冊，再重新啟動開發板。
