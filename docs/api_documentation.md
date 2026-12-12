# 本機 API

FastAPI 每次啟動會建立 SQLite 資料表。Server 執行時可開啟 [互動式 API 文件](http://localhost:8000/docs)，查看請求格式並試送。

| 路徑 | 資料 |
| --- | --- |
| GET `/api/devices/status` 或 `/api/devices` | USB 裝置名稱、COM 埠、連線與最後讀值時間 |
| GET `/api/sensors/latest` | 目前實板 ADC 批次 |
| GET／POST `/api/sensors/calibration` | A 區校正，POST 內容為整數 `baseline`、`release`、`press`，三值須排序 |
| POST `/api/training/start` | `id`（UUID）、`game_mode`、`difficulty`、`input_mode`、`limit` |
| POST `/api/training/session/{id}/event` | `task_id`、`target_zone`、`actual_zone`、`reaction_time`、`sequence_complete` |
| POST `/api/training/session/{id}/finish` | `duration`（秒）、`status`（completed 或 stopped） |
| GET `/api/training/session/{id}` | 單一場次及任務明細 |
| GET `/api/training/history`、`/api/training/export` | 接受 game_mode、input_mode、difficulty、date |
| GET `/api/training/statistics` | 已結束場次與各場統計 |
| WS `/ws` | 每 200 ms 傳送狀態、樣本及事件快照；樣本為 `[裝置相對毫秒, ADC, 按壓狀態, 事件]` |

在 Wi-Fi 來源下，`POST /api/devices/register` 送入 `device_id`、`device_name`、`boot_id`、`firmware_version` 與區域陣列 `zones`。`POST /api/devices/heartbeat` 送 `device_id` 和 `boot_id`。`POST /api/sensors/data` 和 `/api/sensors/events` 另傳 `samples`，每筆包含 `zone`、`raw_value`、`filtered_value`、`pressed`、`event`、`sequence`、`timestamp_ms`。WebSocket 多區資料使用 `zone_samples`，每筆多一欄裝置序號；逾四秒未收到裝置資料會標示斷線。

HTTP 422 表示格式或校正值錯誤，404 表示場次不存在，409 表示狀態衝突。重送同一場次與同一任務相同資料只會存一次。伺服器重新啟動時，未正常結束的場次會標為中斷。校正 POST 回報已儲存，監控收到 MicroPython 以新門檻執行後的讀值才顯示套用成功。
