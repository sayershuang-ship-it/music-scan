# 音樂庫整理 Pipeline

整理 `/Volumes/Elements Music/MyMusic/Media/Music` 下的音樂檔案，並同步至 Apple Music 資料庫。

## 快速開始

```bash
# 列出所有階段
python3 pipeline.py --list

# 預覽（不修改任何檔案）
python3 pipeline.py --dry

# 實際執行全部階段
python3 pipeline.py --go

# 只執行特定階段
python3 pipeline.py --go --phases 1,3

# 從某階段開始
python3 pipeline.py --go --from 3
```

## 階段說明

| #   | 腳本                     | 功能                                                        | 模式     |
| --- | ---------------------- | --------------------------------------------------------- | ------ |
| 1   | `music_cleanup.py`     | 刪除 `.DS_Store` / `.@__thumb` / `.movpkg`，修正 `.MP3`→`.mp3` | dry/go |
| 2   | `music_scan.py`        | 掃描所有 `.mp3`/`.m4a`，讀取 ID3/MP4 標籤，產生 `scan_report.json`    | 直接執行   |
| 3   | `music_reorganize.py`  | 依 `Artist/Album/NN - Title.ext` 重組目錄結構                    | dry/go |
| 4   | `music_dedup.py`       | 去重，保留高音質版，低音質版移至「待確認」                                     | dry/go |
| 5   | `fingerprint_batch.py` | AcoustID 聲紋識別，補全缺失標籤                                      | dry/go |
| 6   | `sync_beets.py`        | 同步 beets SQLite 資料庫的檔案路徑                                  | 直接執行   |
| 7   | `sync_apple_music.py`  | 同步 Apple Music 資料庫 location（需 Music.app 執行中）              | dry/go |

## 目錄結構

重組後的目標路徑格式：

```
/Volumes/Elements Music/MyMusic/Media/Music/
  {Artist}/
    {Album}/
      {track:02d} - {Title}.mp3
      {track:02d} - {Title}.m4a
```

特殊字元轉換：`/`→`／`、`:`→`∶`（確保 macOS 相容）

## Phase 7 — Apple Music 同步

Phase 3 搬移大量檔案後，Apple Music 內的 location 路徑會失效，需執行 Phase 7 修復。

```bash
# 確認 Music.app 是否就緒（建議在 Activity Monitor 中確認 Music CPU 已降低）
python3 sync_apple_music.py --check

# 預覽（讀取 81K 首約需 1.8 小時，暫存至 /tmp/music_read_*.txt）
python3 sync_apple_music.py --dry

# 若已有暫存檔，跳過讀取直接更新
python3 sync_apple_music.py --go --skip-read /tmp/music_read_xxx.txt
```

### 效能預期

| 操作                        | 時間       |
| ------------------------- | -------- |
| 讀取 81K 首元數據（per-track 迴圈） | ~1.8 小時  |
| 更新 location（直接 ID 定位）     | 20–60 分鐘 |

> **為什麼這麼慢？** Apple Music AppleScript bridge 對外接硬碟每次 track 存取都會觸發 filesystem stat。批次屬性存取（bulk property get）在 plain list 上失效（-1728 錯誤），只能逐筆迴圈。

### 已知限制

- **編碼問題**：部分老舊曲目（Big5/GB2312 誤存為 UTF-8）在 Music.app 中顯示亂碼，導致路徑計算不符，這些曲目會跳過（出現在「無法對應」統計中）。
- **Music.app 重建期**：Phase 3 大量搬移後，Music.app 會進行 library 重建（CPU 高）。此期間 AppleScript 可能逾時，需等待 CPU 降低後再執行 Phase 7。
- **iCloud 音樂庫**：更新後若有啟用，需在 Music.app 手動執行：檔案 > 資料庫 > 更新 iCloud 音樂庫。

## 相依工具

- `fpcalc` — AcoustID 聲紋計算（Phase 5）：`brew install chromaprint`
- `beets` — 音樂庫管理器（Phase 6）：`pip install beets`
- `mutagen` — 標籤讀寫：`pip install mutagen`
- `requests` — API 呼叫：`pip install requests`

## 輸出檔案

| 檔案                               | 用途                       |
| -------------------------------- | ------------------------ |
| `scan_report.json`               | Phase 2 產生，Phase 3/6 讀取  |
| `apple_music_sync_unmatched.txt` | Phase 7 無法對應的曲目（保留供手動查看） |
| `fingerprints.jsonl`             | Phase 5 聲紋識別結果快取         |
| `cleanup_log.txt`                | Phase 1 清理記錄             |
