#!/usr/bin/env python3
"""
build_icloud_playlist.py

把 scan 結果中「no_location」+ 雲端可下載的曲目，全部加到一個新的播放清單，
方便在 Music.app 中手動批次下載。

用法：
  python3 build_icloud_playlist.py --dry      預覽（不建立播放清單）
  python3 build_icloud_playlist.py --go       實際建立並加入曲目
  python3 build_icloud_playlist.py --go --name "iCloud 雲端待下載"  自訂名稱
"""

import json
import os
import sys
import subprocess
import argparse
import tempfile
import time

SCRIPT_DIR         = os.path.dirname(os.path.abspath(__file__))
SCAN_RESULT_DEFAULT = os.path.join(SCRIPT_DIR, "missing_tracks_scan.json")
DEFAULT_PLAYLIST    = "iCloud 雲端待下載"

AS_BATCH_TIMEOUT   = 600    # 10 min per batch
ADD_CHUNK_SIZE     = 300    # tracks per AppleScript call
ADD_BATCH_DELAY    = 3      # seconds between batches


def check_music_ready():
    r1 = subprocess.run(
        ["osascript", "-e", 'tell application "Music" to return count of playlists'],
        capture_output=True, text=True, timeout=10,
    )
    if r1.returncode != 0:
        return False, "Music.app 沒有回應"
    r2 = subprocess.run(
        ["osascript", "-e",
         'tell application "Music" to return name of (first track of library playlist 1)'],
        capture_output=True, text=True, timeout=35,
    )
    if r2.returncode == 0:
        return True, r2.stdout.strip()[:40]
    return False, (r2.stderr.strip() or "track DB 超時").split('\n')[0]


# 用 persistent ID 取得 track，再加入目標 playlist
# 一個 AppleScript 呼叫處理一批（讀 temp file → 重複 add）
_ADD_AS = r'''
with timeout of 600 seconds
tell application "Music"
    -- 取得或建立目標 playlist
    set pname to "{PLAYLIST}"
    set targetP to missing value
    repeat with pl in user playlists
        if name of pl is pname then
            set targetP to pl
            exit repeat
        end if
    end repeat
    if targetP is missing value then
        set targetP to (make new user playlist with properties {name:pname})
    end if

    -- 讀取 persistent ID 列表
    set fRef to (open for access POSIX file "{IDSFILE}")
    set fileContent to (read fRef as «class utf8»)
    close access fRef

    set AppleScript's text item delimiters to "\n"
    set allLines to text items of fileContent
    set AppleScript's text item delimiters to ""

    set added to 0
    set skipped to 0
    set failed to 0

    repeat with oneLine in allLines
        if oneLine is not "" then
            try
                set t to (first track of library playlist 1 whose persistent ID is oneLine)
                set tl to (count of tracks of targetP)
                -- 注意：必須用 duplicate 而非 add
                -- 對「純雲端 no_location」曲目，add 會失敗
                -- duplicate 會建立曲目的另一個引用（不複製音樂檔案）
                duplicate t to targetP
                set added to added + 1
            on error errMsg
                set failed to failed + 1
            end try
        end if
    end repeat

    return (added as text) & "|||" & (failed as text)
end tell
end timeout
'''


def build_playlist(scan_file=None, playlist_name=DEFAULT_PLAYLIST,
                   dry=True, chunk_size=ADD_CHUNK_SIZE, batch_delay=ADD_BATCH_DELAY):
    if scan_file is None:
        scan_file = SCAN_RESULT_DEFAULT

    if not os.path.exists(scan_file):
        print(f"❌ 找不到掃描結果檔: {scan_file}")
        print(f"   請先執行: python3 fix_missing_downloads.py --scan --go")
        return None

    with open(scan_file, encoding="utf-8") as f:
        scan = json.load(f)

    all_tracks = scan.get("tracks", [])
    # 只取純雲端且可下載的（no_location + matched/purchased/uploaded/subscription）
    downloadable_states = {"matched", "purchased", "uploaded", "subscription"}
    targets = [
        t for t in all_tracks
        if t.get("reason") == "no_location"
        and t.get("cloudStatus") in downloadable_states
    ]

    if not targets:
        print("✅ 沒有需要加入播放清單的曲目")
        return None

    print(f"📋 將加入「{playlist_name}」的曲目數: {len(targets):,}")
    by_status = {}
    for t in targets:
        cs = t["cloudStatus"]
        by_status[cs] = by_status.get(cs, 0) + 1
    print(f"   雲端狀態分布：")
    for cs, n in sorted(by_status.items(), key=lambda x: -x[1]):
        print(f"     {cs:>12}: {n:,}")

    if dry:
        print(f"\n🔍 DRY RUN — 前 20 首：")
        for t in targets[:20]:
            print(f"  [{t['cloudStatus']:>12}] {t['artist']} — {t['name']}")
        if len(targets) > 20:
            print(f"  ... 及其他 {len(targets)-20:,} 首")
        print(f"\n💡 確認後執行：")
        print(f"   python3 {os.path.basename(__file__)} --go")
        return None

    # ══ 實際執行 ══
    chunks = [targets[i:i+chunk_size] for i in range(0, len(targets), chunk_size)]
    n_chunks = len(chunks)
    ids_tmp = tempfile.mktemp(suffix=".txt", prefix="playlist_add_")

    print(f"  分 {n_chunks} 批（每批 {chunk_size} 首）加入播放清單「{playlist_name}」")
    start = time.time()
    total_added = 0
    total_failed = 0

    for idx, chunk in enumerate(chunks, 1):
        with open(ids_tmp, "w", encoding="utf-8") as f:
            for t in chunk:
                f.write(t["persistentID"] + "\n")

        script = (_ADD_AS
                  .replace("{IDSFILE}", ids_tmp)
                  .replace("{PLAYLIST}", playlist_name))

        try:
            r = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=AS_BATCH_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print(f"\n  ⏰ 批次 {idx}/{n_chunks} 超時，停止")
            break

        if r.returncode != 0:
            err = (r.stderr.strip() or r.stdout.strip()).split('\n')[0][:200]
            print(f"\n  ❌ 批次 {idx}/{n_chunks} 錯誤: {err}")
            break

        parts = r.stdout.strip().split("|||")
        if len(parts) != 2:
            print(f"\n  ❌ 批次 {idx}/{n_chunks} 意外輸出: {r.stdout.strip()[:200]}")
            break

        added, failed = int(parts[0]), int(parts[1])
        total_added += added
        total_failed += failed

        elapsed = time.time() - start
        rate = total_added / elapsed if elapsed > 0 else 0
        eta_s = (n_chunks - idx) * (chunk_size / rate + batch_delay) if rate > 0 else 0

        print(
            f"  批次 {idx:>4}/{n_chunks}  "
            f"已加入 {total_added:>6,}  "
            f"失敗 {total_failed:>5,}  "
            f"速率 {rate:.1f}/s  "
            f"預估剩餘 {eta_s/60:.0f} 分",
            flush=True,
        )

        if idx < n_chunks and batch_delay > 0:
            time.sleep(batch_delay)

    try:
        os.remove(ids_tmp)
    except OSError:
        pass

    elapsed = time.time() - start
    print(f"\n{'✅ 完成！' if total_failed == 0 else '⚠️  部分完成'}")
    print(f"   加入播放清單: {total_added:,}")
    print(f"   失敗:         {total_failed:,}")
    print(f"   耗時:         {elapsed/60:.1f} 分鐘")
    print(f"\n💡 下一步：")
    print(f"   1. 在 Music.app 側邊欄找到播放清單「{playlist_name}」")
    print(f"   2. 開啟它，按 Cmd+A 全選所有曲目")
    print(f"   3. 右鍵 →「下載」（或點雲端下載圖示）")
    print(f"   4. 等待 Music.app 在背景下載完成（可關閉視窗，會繼續下載）")
    print(f"   5. 完成後可刪除這個播放清單（曲目本身仍會保留在資料庫中）")

    return {"added": total_added, "failed": total_failed}


def main():
    parser = argparse.ArgumentParser(
        description="把雲端可下載的遺失曲目加入新播放清單，方便手動批次下載",
    )
    parser.add_argument("--go", action="store_true",
                        help="實際建立（預設為 dry run）")
    parser.add_argument("--scan-file", metavar="FILE", default=SCAN_RESULT_DEFAULT,
                        help=f"掃描結果 JSON 路徑")
    parser.add_argument("--name", default=DEFAULT_PLAYLIST,
                        help=f"播放清單名稱（預設: {DEFAULT_PLAYLIST}）")
    parser.add_argument("--chunk-size", type=int, default=ADD_CHUNK_SIZE, metavar="N",
                        help=f"每批加入筆數（預設 {ADD_CHUNK_SIZE}）")
    parser.add_argument("--batch-delay", type=int, default=ADD_BATCH_DELAY, metavar="SEC",
                        help=f"批次間等待秒數（預設 {ADD_BATCH_DELAY}）")
    args = parser.parse_args()

    print("🎵 檢查 Music.app 狀態...")
    try:
        ready, val = check_music_ready()
    except subprocess.TimeoutExpired:
        ready, val = False, "35 秒內無回應"

    if not ready:
        print(f"⚠️  Music.app 忙碌或無回應: {val}")
        ans = input("   仍要繼續？[y/N] ").strip().lower()
        if ans != "y":
            sys.exit(0)
    else:
        print(f"   ✅ Music.app 就緒（第一首: {val}）")

    dry = not args.go
    build_playlist(
        scan_file=args.scan_file,
        playlist_name=args.name,
        dry=dry,
        chunk_size=args.chunk_size,
        batch_delay=args.batch_delay,
    )


if __name__ == "__main__":
    main()
