#!/usr/bin/env python3
"""
同步 beets 資料庫到檔案重組後的新路徑。

策略：
1. 讀取 beets 資料庫中的所有舊路徑
2. 對照 scan_report.json 找出對應的新路徑
3. 更新 beets 資料庫中的 items.path 欄位
"""

import os
import sys
import json
import sqlite3
import shutil

BEETS_DB = os.path.expanduser("~/.config/beets/musiclibrary.db")
BEETS_DB_BAK = BEETS_DB + ".backup"
SCAN_REPORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scan_report.json")


def main():
    if not os.path.exists(BEETS_DB):
        print(f"❌ 找不到 beets 資料庫: {BEETS_DB}")
        sys.exit(1)
    if not os.path.exists(SCAN_REPORT):
        print(f"❌ 找不到掃描報告: {SCAN_REPORT}")
        sys.exit(1)

    # Load scan report
    print("📖 載入掃描報告...")
    with open(SCAN_REPORT, encoding="utf-8") as f:
        scan = json.load(f)

    # Build old_path -> new_path mapping (relative to MUSIC_ROOT)
    path_map = {}
    details = scan["details"]
    for item in details:
        status, cur_rel, target_rel, reason = item
        if status in ("ERROR", "NO_TAGS"):
            continue
        path_map[cur_rel] = target_rel

    print(f"   掃描報告中有 {len(path_map):,} 筆路徑對應")

    # Connect to beets DB
    conn = sqlite3.connect(BEETS_DB)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Get all items (tracks)
    c.execute("SELECT id, path, title, artist, album FROM items")
    rows = c.fetchall()
    print(f"   beets 資料庫中有 {len(rows):,} 首曲目")

    # For each item, check if path still exists
    updated = 0
    skipped = 0
    not_found = 0
    not_in_scan = 0
    errors = 0

    for row in rows:
        item_id = row["id"]
        old_path_bytes = row["path"]

        # Beets stores path as bytes (absolute path in filesystem encoding)
        old_path = old_path_bytes.decode("utf-8", errors="replace") if isinstance(old_path_bytes, bytes) else old_path_bytes

        if os.path.exists(old_path):
            skipped += 1
            continue

        # Path doesn't exist anymore - find it in the mapping
        # Extract relative path from MUSIC_ROOT
        music_root = "/Volumes/Elements Music/MyMusic/Media/Music"
        if old_path.startswith(music_root):
            rel = old_path[len(music_root):].lstrip("/")
        else:
            not_in_scan += 1
            continue

        new_rel = path_map.get(rel)
        if not new_rel:
            not_in_scan += 1
            continue

        new_path = os.path.join(music_root, new_rel)

        if not os.path.exists(new_path):
            not_found += 1
            continue

        # Update the path in beets DB
        new_path_bytes = new_path.encode("utf-8")
        try:
            c.execute("UPDATE items SET path = ? WHERE id = ?", (new_path_bytes, item_id))
            updated += 1
        except Exception as e:
            errors += 1

    conn.commit()
    conn.close()

    print(f"\n📊 結果:")
    print(f"   路徑已存在 (無需更新): {skipped:,}")
    print(f"   已更新路徑:           {updated:,}")
    print(f"   掃描報告中無對應:     {not_in_scan:,}")
    print(f"   新路徑仍不存在:       {not_found:,}")
    print(f"   錯誤:                 {errors:,}")
    print(f"\n✅ beets 資料庫同步完成!")


if __name__ == "__main__":
    main()
