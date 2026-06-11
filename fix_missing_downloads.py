#!/usr/bin/env python3
"""
fix_missing_downloads.py

修復 Music.app 中「找不到原始檔」的歌曲，批次從 iCloud 重新下載。

原理：
  Music.app 中有些歌曲的 location 指向已不存在的檔案（檔案被刪、外接硬碟
  變更等），播放時出現「找不到原始檔」。若該歌曲為 iCloud 曲目（iTunes Match
  比對成功/已購買/已上傳），可透過 AppleScript download 指令批次重載。

雲端狀態 cloudStatus:
  matched   — iTunes Match / Apple Music 雲端匹配（可下載）
  purchased — iTunes Store 已購買（可下載）
  uploaded  — 由本機上傳至 iCloud 音樂庫（可下載）
  waiting   — 等待上傳/下載中
  error     — 雲端錯誤
  ineligible— 不符合雲端條件（無法下載）
  none      — 純本機檔案（無法從雲端下載）
  removed   — 已從雲端移除

用法：
  python3 fix_missing_downloads.py --scan           掃描遺失檔案軌道
  python3 fix_missing_downloads.py --scan --dry       預覽掃描結果
  python3 fix_missing_downloads.py --fix            修復（預設 dry run）
  python3 fix_missing_downloads.py --fix --go       實際下載
  python3 fix_missing_downloads.py --fix --go --limit 50  只處理 50 首

前置條件：
  - iTunes Match 或 Apple Music 訂閱中
  - Music.app 已開啟，library 載入完成
  - 網路連線正常
"""

import json
import os
import sys
import subprocess
import argparse
import tempfile
import time
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCAN_RESULT_DEFAULT = os.path.join(SCRIPT_DIR, "missing_tracks_scan.json")

DOWNLOADABLE = frozenset({"matched", "purchased", "uploaded", "subscription"})
AS_SCAN_TIMEOUT  = 14400   # 4 hours for full 81K scan
AS_FIX_TIMEOUT   = 600     # 10 min per chunk
FIX_CHUNK_SIZE   = 500     # tracks per AppleScript download call
FIX_BATCH_DELAY  = 5       # seconds between batches


# ═══════════════════════════════════════════════════════════════════
# Music.app readiness check
# ═══════════════════════════════════════════════════════════════════

def check_music_ready():
    """確認 Music.app 是否可用（reuse Phase 7 的檢查邏輯）"""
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


# ═══════════════════════════════════════════════════════════════════
# Phase 1: 掃描遺失檔案軌道 (JXA)
# ═══════════════════════════════════════════════════════════════════

# Per-track iteration + ObjC NSFileManager 檢查檔案是否存在
# console.log() → stderr（進度）, JSON.stringify() → stdout（結果）
_SCAN_JXA = r'''
ObjC.import('Foundation');
var Music = Application('Music');
var allTracks = Music.libraryPlaylists[0].tracks();
var total = allTracks.length;
var missing = [];
var fm = $.NSFileManager.defaultManager;
var limit = {MAX_SCAN};  // -1 means scan all

if (total === 0) {
    JSON.stringify({total: 0, missing: 0, tracks: []});
} else {
    var end = (limit > 0) ? Math.min(limit, total) : total;
    for (var i = 0; i < end; i++) {
        var t = allTracks[i];
        try {
            var loc = t.location();
            var path = null;
            var hasLoc = false;
            try {
                if (loc) {
                    var s = loc.toString();
                    if (s && s !== 'missing value' && s !== 'null' && s !== 'undefined') {
                        path = s;
                        hasLoc = true;
                    }
                }
            } catch(eloc) { /* location 讀取失敗 */ }

            var fileMissing = false;
            if (hasLoc) {
                // 用 ObjC NSFileManager 檢查檔案是否存在（比 AppleScript 可靠）
                fileMissing = !fm.fileExistsAtPath(path);
            }

            if (!hasLoc || fileMissing) {
                var entry = {
                    persistentID: String(t.persistentID()),
                    databaseID:  String(t.databaseID()),
                    name:        String(t.name()),
                    artist:      String(t.artist()),
                    album:       String(t.album()),
                };

                // 嘗試取得雲端狀態
                var cloudStatus = 'unknown';
                try {
                    var cs = t.cloudStatus();
                    if (cs) cloudStatus = String(cs);
                } catch(ec) {
                    try { cloudStatus = String(t.cloudStatus); } catch(ec2) {}
                }
                entry.cloudStatus = cloudStatus;

                if (!hasLoc) {
                    entry.location = null;
                    entry.reason = 'no_location';
                } else {
                    entry.location = path;
                    entry.reason = 'file_missing';
                }

                missing.push(entry);
            }
        } catch(e) {
            // track 本身讀取失敗（損壞 metadata 等）
            try {
                missing.push({
                    persistentID: String(t.persistentID()),
                    databaseID:  String(t.databaseID()),
                    name:        String(t.name()),
                    artist:      String(t.artist()),
                    album:       String(t.album()),
                    location:    null,
                    cloudStatus: 'error',
                    reason:      'track_read_error',
                    error:       String(e)
                });
            } catch(ee) {
                missing.push({
                    persistentID: 'unknown',
                    databaseID:  'unknown',
                    name:        'unknown',
                    artist:      'unknown',
                    album:       'unknown',
                    location:    null,
                    cloudStatus: 'error',
                    reason:      'fatal_error',
                    error:       String(e) + ' / ' + String(ee)
                });
            }
        }

        // 每 1000 首輸出進度到 stderr
        if ((i + 1) % 1000 === 0) {
            console.log("SCAN_PROGRESS:" + (i+1) + "/" + end + " missing:" + missing.length);
        }
    }

    JSON.stringify({total: total, missing: missing.length, tracks: missing});
}
'''


def scan_missing_tracks(dry=False, output_file=None, max_scan=0):
    """
    掃描 Music.app 所有 track，找出 location 指向不存在檔案的 tracks。
    將結果寫入 output_file JSON。
    max_scan: 只掃描前 N 首（0 = 全部，用於測試）
    Returns (result_dict, error_string_or_None)
    """
    if output_file is None:
        output_file = SCAN_RESULT_DEFAULT

    limit_val = max_scan if max_scan > 0 else -1

    if limit_val > 0:
        print(f"📋 掃描 Music.app 前 {limit_val:,} 首曲目（--max-scan 限制）...")
    else:
        print("📋 掃描 Music.app 中所有曲目（per-track 迴圈 + 檔案存在性檢查）...")
        print("   (~0.1s/track，81K 首約需 2-2.5 小時)", flush=True)

    script = _SCAN_JXA.replace("{MAX_SCAN}", str(limit_val))

    r = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", script],
        capture_output=True, text=True, timeout=AS_SCAN_TIMEOUT,
    )

    if r.returncode != 0:
        err = (r.stderr.strip() or r.stdout.strip()).split('\n')[0][:300]
        return None, err

    # stdout 是 JSON；stderr 是 console.log 進度
    stdout = r.stdout.strip()
    # 找最後一個 JSON 物件（跳過可能的進度輸出混入）
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        # 嘗試從最後一個 { 開始解析
        brace_idx = stdout.rfind('{')
        if brace_idx >= 0:
            try:
                result = json.loads(stdout[brace_idx:])
            except json.JSONDecodeError:
                return None, f"無法解析 JXA 輸出: {stdout[:500]}"
        else:
            return None, f"無法解析 JXA 輸出: {stdout[:500]}"

    total   = result.get("total", 0)
    missing = result.get("missing", 0)
    tracks  = result.get("tracks", [])

    # 依雲端狀態分類
    categories = {}
    for t in tracks:
        cs = t.get("cloudStatus", "unknown")
        categories[cs] = categories.get(cs, 0) + 1

    downloadable_count = sum(
        n for cs, n in categories.items()
        if cs in DOWNLOADABLE
    )
    non_downloadable = sum(
        n for cs, n in categories.items()
        if cs not in DOWNLOADABLE
    )

    print(f"\n📊 掃描結果：")
    print(f"   總曲目數:      {total:>6,}")
    print(f"   檔案遺失:      {missing:>6,}")
    print(f"   可從雲端下載:  {downloadable_count:>6,}  (matched/purchased/uploaded)")
    print(f"   不可雲端下載:  {non_downloadable:>6,}")
    print(f"\n   雲端狀態分布：")
    for cs in sorted(categories, key=categories.get, reverse=True):
        marker = " ✅ 可下載" if cs in DOWNLOADABLE else ""
        print(f"     {cs:>12}: {categories[cs]:>6,}{marker}")

    if not dry and output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n💾 掃描結果已寫入: {output_file}")

    if dry:
        # 預覽前 20 首遺失曲目
        print(f"\n🔍 DRY RUN — 前 20 首遺失曲目：\n")
        for t in tracks[:20]:
            name   = t.get("name", "?")
            artist = t.get("artist", "?")
            album  = t.get("album", "?")
            cs     = t.get("cloudStatus", "?")
            reason = t.get("reason", "?")
            print(f"  [{cs:>12}] {artist} — {name}")
            if reason == "no_location":
                print(f"            📁 無 location（純雲端曲目，尚未下載過）")
            elif reason == "file_missing":
                loc = t.get("location", "?")
                print(f"            📁 {loc}")
        if len(tracks) > 20:
            print(f"\n  ... 及其他 {len(tracks)-20:,} 首")
        print(f"\n💡 確認後執行：")
        print(f"   python3 {os.path.basename(__file__)} --scan  （不加 --dry 寫入結果檔）")

    return result, None


# ═══════════════════════════════════════════════════════════════════
# Phase 2: 從 iCloud 下載 (AppleScript)
# ═══════════════════════════════════════════════════════════════════

# 寫入一組 database ID 到暫存檔，AppleScript 讀取後逐一下載
# download 會在背景排隊，所以這只是「觸發」下載，不等完成
_DOWNLOAD_AS = r'''
with timeout of 600 seconds
tell application "Music"
    set fRef to (open for access POSIX file "{IDSFILE}")
    set fileContent to (read fRef as «class utf8»)
    close access fRef

    set AppleScript's text item delimiters to "\n"
    set allLines to text items of fileContent
    set AppleScript's text item delimiters to ""

    set triggered to 0
    set skipped to 0
    set failed  to 0

    repeat with oneLine in allLines
        if oneLine is not "" then
            try
                set t to file track id (oneLine as integer) of library playlist 1
                -- 再次確認雲端狀態
                try
                    set cs to cloud status of t
                on error
                    set cs to "unknown"
                end try
                if cs is in {"matched", "purchased", "uploaded", "subscription", "waiting"} then
                    download t
                    set triggered to triggered + 1
                else
                    set skipped to skipped + 1
                end if
            on error errMsg
                set failed to failed + 1
            end try
        end if
    end repeat

    return (triggered as text) & "|||" & (skipped as text) & "|||" & (failed as text)
end tell
end timeout
'''


def fix_downloads(scan_file=None, limit=None, dry=True,
                  chunk_size=FIX_CHUNK_SIZE, batch_delay=FIX_BATCH_DELAY):
    """
    從掃描結果中取出可下載的曲目，批次觸發 iCloud 下載。
    """
    if scan_file is None:
        scan_file = SCAN_RESULT_DEFAULT

    if not os.path.exists(scan_file):
        print(f"❌ 找不到掃描結果檔: {scan_file}")
        print(f"   請先執行: python3 {os.path.basename(__file__)} --scan")
        return None

    with open(scan_file, encoding="utf-8") as f:
        scan = json.load(f)

    all_tracks = scan.get("tracks", [])
    downloadable = [
        t for t in all_tracks
        if t.get("cloudStatus") in DOWNLOADABLE
    ]

    if not downloadable:
        print("✅ 沒有可從雲端下載的遺失曲目")
        # 列出不可下載的
        not_downloadable = [
            t for t in all_tracks
            if t.get("cloudStatus") not in DOWNLOADABLE
        ]
        if not_downloadable:
            print(f"\n⚠️  {len(not_downloadable):,} 首無法從雲端下載（cloud status 非 matched/purchased/uploaded）")
            print(f"   這些可能是純本機檔案，需要重新匯入：")
            for t in not_downloadable[:10]:
                print(f"     [{t.get('cloudStatus','?')}] {t.get('artist','?')} — {t.get('name','?')}")
            if len(not_downloadable) > 10:
                print(f"     ... 及其他 {len(not_downloadable)-10:,} 首")
        return {"triggered": 0, "skipped": 0, "failed": 0}

    if limit:
        downloadable = downloadable[:limit]

    print(f"☁️  可從 iCloud 下載的遺失曲目: {len(downloadable):,} 首")
    if limit:
        print(f"   (限制處理前 {limit} 首)")

    if dry:
        print(f"\n🔍 DRY RUN — 將下載的前 20 首：\n")
        for t in downloadable[:20]:
            print(f"  [{t.get('cloudStatus','?')}] {t.get('artist','?')} — {t.get('name','?')}")
            print(f"            📁 {t.get('location','?')}")
        if len(downloadable) > 20:
            print(f"\n  ... 及其他 {len(downloadable)-20:,} 首")
        print(f"\n💡 確認後執行：")
        print(f"   python3 {os.path.basename(__file__)} --fix --go")
        if limit:
            print(f"   python3 {os.path.basename(__file__)} --fix --go --limit {limit}")
        return None

    # ══ 實際執行 ══
    total_triggered = 0
    total_skipped   = 0
    total_failed    = 0
    chunks = [downloadable[i:i+chunk_size]
              for i in range(0, len(downloadable), chunk_size)]
    n_chunks = len(chunks)
    ids_tmp  = tempfile.mktemp(suffix=".txt", prefix="fix_dl_ids_")

    print(f"  分 {n_chunks} 批（每批 {chunk_size} 首），共 {len(downloadable):,} 首待下載")
    print(f"  Music.app 會在背景排隊下載，實際下載時間取決於網路速度", flush=True)

    start = time.time()
    for idx, chunk in enumerate(chunks, 1):
        # 寫入這批的 database ID
        with open(ids_tmp, "w", encoding="utf-8") as f:
            for t in chunk:
                f.write(t["databaseID"] + "\n")

        script = _DOWNLOAD_AS.replace("{IDSFILE}", ids_tmp)

        try:
            r = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=AS_FIX_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print(f"\n  ⏰ 批次 {idx}/{n_chunks} 超時（>{AS_FIX_TIMEOUT}s），停止")
            break

        if r.returncode != 0:
            err = (r.stderr.strip() or r.stdout.strip()).split('\n')[0][:200]
            print(f"\n  ❌ 批次 {idx}/{n_chunks} AppleScript 錯誤: {err}")
            break

        parts = r.stdout.strip().split("|||")
        if len(parts) != 3:
            print(f"\n  ❌ 批次 {idx}/{n_chunks} 意外輸出: {r.stdout.strip()[:200]}")
            break

        trig, skip, fail = int(parts[0]), int(parts[1]), int(parts[2])
        total_triggered += trig
        total_skipped   += skip
        total_failed    += fail

        elapsed = time.time() - start
        rate    = total_triggered / elapsed if elapsed > 0 else 0
        eta_s   = (n_chunks - idx) * (chunk_size / rate + batch_delay) if rate > 0 else 0

        print(
            f"  批次 {idx:>4}/{n_chunks}  "
            f"觸發 {total_triggered:>6,}  "
            f"跳過 {total_skipped:>5,}  "
            f"失敗 {total_failed:>4,}  "
            f"速率 {rate:.1f}/s  "
            f"預估剩餘 {eta_s/60:.0f} 分",
            flush=True,
        )

        if idx < n_chunks and batch_delay > 0:
            time.sleep(batch_delay)

    # cleanup
    try:
        os.remove(ids_tmp)
    except OSError:
        pass

    elapsed = time.time() - start
    print(f"\n{'✅ 觸發完成！' if total_failed == 0 else '⚠️  部分完成'}")
    print(f"   觸發下載: {total_triggered:,}")
    print(f"   跳過:     {total_skipped:,}  (雲端狀態不符)")
    print(f"   失敗:     {total_failed:,}")
    print(f"   耗時:     {elapsed/60:.1f} 分鐘")
    print(f"\n💡 Music.app 正在背景下載中，可在 Music.app 視窗底部查看下載進度。")

    if total_failed > 0:
        print(f"   部分失敗的曲目可能需要手動處理：")
        print(f"   1. 在 Music.app 中尋找該曲目")
        print(f"   2. 右鍵 →「移除下載項目」→ 再點雲端圖示下載")

    return {
        "triggered": total_triggered,
        "skipped":   total_skipped,
        "failed":    total_failed,
    }


# ═══════════════════════════════════════════════════════════════════
# main
# ═══════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="修復 Music.app 檔案遺失的歌曲 — 從 iCloud 重新下載",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    cmd = parser.add_mutually_exclusive_group(required=True)
    cmd.add_argument("--scan", action="store_true",
                     help="掃描 Music.app 找出所有檔案遺失的曲目")
    cmd.add_argument("--fix", action="store_true",
                     help="從 iCloud 下載遺失曲目（需先 --scan）")

    parser.add_argument("--go", action="store_true",
                        help="實際執行（預設為 dry run 預覽模式）")
    parser.add_argument("--scan-file", metavar="FILE", default=SCAN_RESULT_DEFAULT,
                        help=f"掃描結果 JSON 路徑（預設: {SCAN_RESULT_DEFAULT}）")
    parser.add_argument("--limit", type=int, default=0, metavar="N",
                        help="只處理前 N 首（用於測試或分批）")
    parser.add_argument("--max-scan", type=int, default=0, metavar="N",
                        help="只掃描前 N 首（0 = 全部，用於快速測試）")
    parser.add_argument("--chunk-size", type=int, default=FIX_CHUNK_SIZE, metavar="N",
                        help=f"每批下載筆數（預設 {FIX_CHUNK_SIZE}）")
    parser.add_argument("--batch-delay", type=int, default=FIX_BATCH_DELAY, metavar="SEC",
                        help=f"批次間等待秒數（預設 {FIX_BATCH_DELAY}）")
    args = parser.parse_args()

    # 確認 Music.app 就緒
    print("🎵 檢查 Music.app 狀態...")
    try:
        ready, val = check_music_ready()
    except subprocess.TimeoutExpired:
        ready, val = False, "35 秒內無回應"

    if not ready:
        print(f"⚠️  Music.app 忙碌或無回應: {val}")
        print("   請確認 Music.app 已開啟且 library 載入完成（Activity Monitor 中 Music CPU 降低）")
        ans = input("\n   仍要繼續？[y/N] ").strip().lower()
        if ans != "y":
            sys.exit(0)
    else:
        print(f"   ✅ Music.app 就緒（第一首: {val}）")

    dry = not args.go
    limit = args.limit if args.limit > 0 else None

    if args.scan:
        scan_missing_tracks(dry=dry, output_file=args.scan_file,
                           max_scan=args.max_scan)
    elif args.fix:
        fix_downloads(
            scan_file=args.scan_file,
            limit=limit,
            dry=dry,
            chunk_size=args.chunk_size,
            batch_delay=args.batch_delay,
        )


if __name__ == "__main__":
    main()
