# Smart Step Mat｜Phase 1

目前測試一片 FSR406。開發板已回報 **ESP32-S3、MicroPython 1.29.0、Octal-SPIRAM 韌體**，USB 序列埠為 **COM3（CH340）**。

## 1. 接線

先拔掉 ESP32 的 USB。將 FSR406、10 kΩ 電阻和 ESP32 依照[接線圖](docs/wiring.md)連接，確認 GPIO4 接在分壓接點後，再插回 USB。

## 2. 終端機或即時曲線

在 VS Code 開啟本資料夾，從終端機擇一執行。兩個程式共用 COM3，一次只開一個。

```powershell
# 終端機看讀值、按下與放開事件，Ctrl+C 停止
.\.venv\Scripts\python.exe .\tools\serial_monitor.py --port COM3

# 開啟即時曲線視窗，關閉視窗即可停用
.\.venv\Scripts\python.exe .\tools\pressure_plot.py --port COM3
```

兩個程式都從電腦傳送 `esp32/fsr_test.py` 到板上 RAM 執行，約每 75 ms 取得一筆 0–65535 的 ADC 原始值。ADC 值用來比較按壓變化，無法直接換算成公斤。

### 在瀏覽器看即時資料

關閉終端機監控和 Matplotlib 視窗以釋放 COM3，然後執行：

```powershell
.\.venv\Scripts\python.exe .\tools\dashboard.py --port COM3
```

用瀏覽器開啟 [本機監控頁](http://127.0.0.1:8000/)。A 區顯示 USB 實測值、按壓狀態與最近 20 秒曲線。B、C、D 待四區整合。在終端機按 Ctrl+C 可停止伺服器並釋放 COM3。頁面可離線使用。

雙擊 `start.bat` 後開啟 [首頁](http://localhost:8000)。選擇歡樂水果園、動物回家、生活小幫手、色彩迷宮或森林記憶之旅，再選難度、固定時間、固定題數或不限時間練習。模擬模式以滑鼠、觸控或 Q／E／Z／C 作答。USB 實體模式使用已接好的 A 區；要體驗完整的四選一挑戰，先用模擬模式。結束後自動儲存到 `data/training.sqlite3`，並可從歷史頁依條件匯出 CSV。

硬體監控改由 [硬體管理](http://localhost:8000/monitor.html) 進入。可在另一個分頁打開監控的模擬來源，觀察遊戲模擬的四區按壓。兩個分頁須使用完全相同的網址來源，例如都用 `localhost:8000`。

需要同一個私用區網中的平板或電腦開啟畫面時，用 `start.bat lan`，從另一台裝置開啟啟動視窗印出的 Windows IPv4 位址與連接埠 8000。若 Windows 防火牆阻擋，僅允許 Python 或 TCP 8000 在「私人」網路的入站連線，公開網路保持關閉。現有地墊資料來源依然是 Windows 主機的 USB。

請參閱[遊戲規則](docs/game_rules.md)、[API 與測試方式](docs/api_documentation.md)、[Wi-Fi 接入](docs/wifi.md)及[開發與驗收紀錄](DEVELOPMENT_PROGRESS.md)。

## 3. 驗收

1. 放開約 3 秒並記下讀值範圍。輕按、重按各 3 秒，確認讀值可辨識地上升。再放開，確認回到原先範圍。
2. 若狀態未切換，在 `esp32/fsr_test.py` 調整門檻後重開監控。門檻應滿足「未按壓的最高值 < 放開門檻 < 按下門檻 < 輕按的最低值」。初始值是放開 8000、按下 12000。
3. 重複按下、保持、放開 10 次。每次應各出現一個「按下」與「放開」事件，持續按住時應只有「按壓中」狀態。約三筆連續樣本跨越門檻才切換。
4. 切換到曲線視窗，確認線條隨按壓上升、放開下降。記錄實測次數與誤觸發次數。

## 目前測試紀錄

| 項目 | 結果 |
| --- | --- |
| ESP32-S3、MicroPython、COM3 | 已確認，GPIO4 可由板上 ADC 讀取 |
| 終端機串流 | 實板連續收到 12 筆，樣本時間間隔 75–76 ms |
| Matplotlib 即時繪圖 | Tk 視窗在約 2 秒內畫出 27 筆實板 ADC 資料 |
| 按下、長按、放開邏輯 | 以模擬 ADC 序列驗證，只產生一筆按下與一筆放開事件 |
| FSR406 實體按壓 | COM3 共收 400 筆，ADC 範圍 0–42138。錄到 5 組完整按下／放開，取樣結束前另有 1 筆按下。5 筆放開事件的 ADC 皆為 0，完整按壓期間未重複觸發。 |
| 量化驗收 | 尚未以人工記錄的按壓次數及外部計時量測辨識率、誤觸發次數或傳輸延遲。 |

重新安裝工具或日後重灌韌體時，參考[環境設定](docs/setup.md)。
