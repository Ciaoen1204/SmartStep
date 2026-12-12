# ESP32 Wi-Fi 接入

USB A 區已可使用。以下是四區 Wi-Fi 軟體的接入方式，需接上地墊並使用自己的私用網路實測。

若使用四塊 ESP32，各板接一片 FSR，請使用[四塊開發板的設定](../esp32/boards/README.md)。下列 GPIO4～7 的接法適用於一塊 ESP32 接四片。

1. 按照 [接線說明](wiring.md) 接 A／B／C／D 到 GPIO4／5／6／7，各有獨立 10 kΩ 分壓電阻。
2. 複製 `esp32/config.example.py` 成 `esp32/config.py`，填入私用 Wi-Fi、電腦 LAN IP 和已接的區域。此設定檔忽略於 Git。在無線模式，各區門檻由此設定管理。
3. 停止 USB 儀表板。以此指令先啟動 Wi-Fi 接收服務，只在可信任的本機網路使用。

```powershell
.\.venv\Scripts\python.exe tools/dashboard.py --source wifi --host 0.0.0.0
```

4. 使用 mpremote 傳送設定及感測模組給板子。需要 MicroPython 的 `requests` 套件時，可以在電腦具備網路的情況下執行 `mip install requests`。

```powershell
.\.venv\Scripts\mpremote.exe connect COM3 mip install requests
.\.venv\Scripts\mpremote.exe connect COM3 resume fs cp esp32/config.py :config.py
.\.venv\Scripts\mpremote.exe connect COM3 resume fs cp esp32/sensor.py :sensor.py
.\.venv\Scripts\mpremote.exe connect COM3 resume run esp32/wifi_main.py
```

5. 開啟硬體監控確認已收到區域資料，依序按壓及放開。按 Ctrl+C 停止 Wi-Fi 測試。原本的開機檔案無須覆寫。
