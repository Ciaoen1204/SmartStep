# 開發環境與韌體

本電腦已完成安裝。需要在另一台 Windows 電腦重建環境時，在專案根目錄執行以下指令。VS Code 可用「Python: Select Interpreter」選擇 `.venv\Scripts\python.exe`。

```powershell
code --install-extension ms-python.python
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\mpremote.exe connect list
.\.venv\Scripts\mpremote.exe connect COM3 resume exec "import sys; print(sys.implementation)"
```

## 日後需要重灌時

目前 MicroPython 可正常執行。以下只供日後需要重灌時使用。燒錄可能覆寫既有內容，操作前先備份板上的檔案或完整快閃。下方 `read-flash` 會將完整快閃讀到本機，既有同名備份請另存。

原板目前回報 `ESP32_GENERIC_S3-SPIRAM_OCT`。到 [MicroPython 官方 ESP32-S3 韌體頁](https://micropython.org/download/ESP32_GENERIC_S3/#firmware-support-for-octal-spiram) 選 Octal-SPIRAM 區的穩定版 `.bin`，另存成 `firmware.bin`。完整 ESP32-S3 韌體寫入位址為 `0x0`。先確認 COM 埠與板型，並關閉監控視窗。

```powershell
.\.venv\Scripts\python.exe -m esptool --chip esp32s3 --port COM3 read-flash 0 ALL esp32s3-backup.bin
# 確認備份讀取成功後，才在確有首次安裝或需要清除資料時執行下一行。
# .\.venv\Scripts\python.exe -m esptool --chip esp32s3 --port COM3 erase-flash
.\.venv\Scripts\python.exe -m esptool --chip esp32s3 --port COM3 write-flash 0x0 firmware.bin
```

若工具停在 `Connecting...`，依板上按鈕標示按住 BOOT、短按 RESET/EN，進入下載模式後重試。燒錄完成後重新啟動，再用 `mpremote` 查詢版本。
