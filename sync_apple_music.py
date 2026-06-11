#!/usr/bin/env python3
"""
Phase 7: 同步 Apple Music 資料庫

讀取策略：
  per-track 迴圈（~0.08s/track，81K筆≈1.8小時），取 database ID +
  name / artist / album / trackNum，寫入暫存檔。
  不讀 location（避免 Music.app 對外接碟做 81K 次 stat）。

更新策略：
  分批（預設 300 首/批），每批 osascript 約 2 分鐘。
  `file track id X of library playlist 1` — O(1) 直接定位。
  checkpoint 記錄已完成的 dbid，中斷後可用 --resume 繼續。

斷點續傳：
  --skip-read FILE  跳過讀取，直接用已有的暫存檔。
  --resume FILE     從 checkpoint 繼續（自動跳過已完成 id）。
  --chunk-size N    每批筆數（預設 300）。

用法：
  python3 sync_apple_music.py --check
  python3 sync_apple_music.py --dry
  python3 sync_apple_music.py --go
  python3 sync_apple_music.py --go --skip-read /tmp/music_read_xxx.txt
  python3 sync_apple_music.py --go --skip-read /tmp/music_read_xxx.txt --resume /tmp/music_ckpt_xxx.txt
"""

import os
import sys
import subprocess
import argparse
import tempfile
import time

MUSIC_ROOT    = "/Volumes/Elements Music/MyMusic/Media/Music"
SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
UNMATCHED_LOG = os.path.join(SCRIPT_DIR, "apple_music_sync_unmatched.txt")

ILLEGAL       = str.maketrans({'/': '／', ':': '∶'})
AS_READ_TIMEOUT   = 10800  # 3 hours for full 81K read
AS_CHUNK_TIMEOUT  = 300    # 5 min cap per update chunk
CHUNK_SIZE        = 100    # tracks per AppleScript call
BATCH_DELAY       = 20     # seconds to sleep between batches (let Music.app settle)


# ── path helpers (same logic as music_scan.py) ────────────────

def clean_name(s):
    if not s:
        return "Unknown"
    s = s.strip().translate(ILLEGAL).strip('.').strip()
    return s or "Unknown"


def expected_paths(artist, album, title, track_num):
    a  = clean_name(artist)
    al = clean_name(album)
    ti = clean_name(title)
    try:
        tn = int(str(track_num).split('/')[0])
    except (ValueError, TypeError):
        tn = 0
    stem = f"{tn:02d} - {ti}"
    base = os.path.join(MUSIC_ROOT, a, al)
    return (
        os.path.join(base, stem + ".mp3"),
        os.path.join(base, stem + ".m4a"),
    )


# ── Music.app readiness check ─────────────────────────────────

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


# ── Phase A: dump all track metadata via per-track loop ───────

# Bulk property get on sub-lists doesn't work (AppleScript -1728).
# Per-track loop at ~0.08s/track is the only viable path.
# We get the integer database ID (usable for direct O(1) update)
# plus name/artist/album/trackNum for path computation.
_AS_READ = r"""
with timeout of 10800 seconds
tell application "Music"
    set allTracks to every file track of library playlist 1
    set n to count of allTracks
    if n = 0 then return "0"

    set fRef to (open for access (POSIX file "{TMPFILE}") with write permission)
    set eof of fRef to 0

    repeat with i from 1 to n
        set t to item i of allTracks
        set dbid to id of t as text
        set nm   to name   of t as text
        set art  to artist of t as text
        set alb  to album  of t as text
        try
            set trk to track number of t as integer as text
        on error
            set trk to "0"
        end try
        write dbid & "|||" & nm & "|||" & art & "|||" & alb & "|||" & trk & "\n" to fRef
    end repeat

    close access fRef
    return n as text
end tell
end timeout
"""


def fetch_all_tracks(tmp):
    script = _AS_READ.replace("{TMPFILE}", tmp)
    print("  (~0.08s/track，81K筆約需 1.8 小時，可用 --skip-read 跳過下次讀取)", flush=True)
    r = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=AS_READ_TIMEOUT,
    )
    if r.returncode != 0:
        return None, (r.stderr.strip() or r.stdout.strip()).split('\n')[0][:200]
    if r.stdout.strip() == "0":
        return [], None
    if not os.path.exists(tmp):
        return None, "暫存檔未產生"

    return _parse_tmp(tmp), None


def _parse_tmp(path):
    tracks = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\n").split("|||")
            if len(parts) == 5:
                dbid, name, art, alb, trk = parts
                tracks.append({"dbid": dbid, "name": name,
                                "art": art, "alb": alb, "trk": trk})
    return tracks


# ── Phase B: Python path matching ────────────────────────────

def build_updates(all_tracks):
    updates  = []   # (dbid, new_abs_path)
    no_file  = 0
    for t in all_tracks:
        found = None
        for p in expected_paths(t["art"], t["alb"], t["name"], t["trk"]):
            if os.path.isfile(p):
                found = p
                break
        if found:
            updates.append((t["dbid"], found))
        else:
            no_file += 1
    return updates, no_file


# ── Phase C: update via direct database-ID access ────────────

# `file track id X of library playlist 1` is O(1) — no scan.
# We pass (dbid, path) pairs via a temp file to avoid massive
# inline AppleScript strings.
_AS_UPDATE = r"""
with timeout of 10800 seconds
tell application "Music"
    set fRef to (open for access POSIX file "{UPDATEFILE}")
    set fileContent to (read fRef as «class utf8»)
    close access fRef

    set AppleScript's text item delimiters to "\n"
    set allLines to text items of fileContent
    set AppleScript's text item delimiters to ""

    set updated to 0
    set failed  to 0

    repeat with oneLine in allLines
        if oneLine is not "" then
            set AppleScript's text item delimiters to "|||"
            set parts to text items of oneLine
            set AppleScript's text item delimiters to ""
            if (count of parts) ≥ 2 then
                set dbid    to (item 1 of parts) as integer
                set newPath to item 2 of parts
                try
                    set t to file track id dbid of library playlist 1
                    set location of t to POSIX file newPath
                    set updated to updated + 1
                on error
                    set failed to failed + 1
                end try
            end if
        end if
    end repeat

    return (updated as text) & "|||" & (failed as text)
end tell
end timeout
"""


def _run_chunk(chunk, update_tmp):
    """Write one chunk to tmp file and call osascript. Returns (updated, failed) or raises."""
    with open(update_tmp, "w", encoding="utf-8") as f:
        for dbid, path in chunk:
            f.write(f"{dbid}|||{path}\n")
    script = _AS_UPDATE.replace("{UPDATEFILE}", update_tmp)
    r = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=AS_CHUNK_TIMEOUT,
    )
    if r.returncode != 0:
        raise RuntimeError((r.stderr.strip() or r.stdout.strip()).split('\n')[0][:200])
    parts = r.stdout.strip().split("|||")
    if len(parts) != 2:
        raise RuntimeError(f"意外輸出: {r.stdout.strip()[:200]}")
    return int(parts[0]), int(parts[1])


def apply_updates_chunked(updates, chunk_size=CHUNK_SIZE, checkpoint_file=None, batch_delay=BATCH_DELAY):
    """
    Split updates into chunks, run each as a separate osascript call.
    checkpoint_file: path to record completed dbids — enables resume on failure.
    Returns {"updated": N, "failed": N, "timeout_at": idx_or_None}
    """
    # Load already-done IDs
    done_ids: set[str] = set()
    if checkpoint_file and os.path.exists(checkpoint_file):
        with open(checkpoint_file, encoding="utf-8") as f:
            done_ids = {ln.strip() for ln in f if ln.strip()}
        print(f"  ♻️  從 checkpoint 繼續，已完成 {len(done_ids):,} 首", flush=True)

    remaining = [(dbid, path) for dbid, path in updates if dbid not in done_ids]
    total     = len(remaining)
    total_updated = len(done_ids)
    total_failed  = 0

    if not remaining:
        print("  ✅ 所有曲目已在 checkpoint 中完成", flush=True)
        return {"updated": total_updated, "failed": 0, "timeout_at": None}

    chunks = [remaining[i:i+chunk_size] for i in range(0, len(remaining), chunk_size)]
    n_chunks = len(chunks)
    update_tmp = tempfile.mktemp(suffix=".txt", prefix="music_upd_chunk_")

    ckpt_handle = None
    if checkpoint_file:
        ckpt_handle = open(checkpoint_file, "a", encoding="utf-8")

    print(f"  分 {n_chunks} 批（每批 {chunk_size} 首），共 {total:,} 首待更新", flush=True)
    batch_start = time.time()

    try:
        for idx, chunk in enumerate(chunks, 1):
            try:
                upd, fail = _run_chunk(chunk, update_tmp)
            except subprocess.TimeoutExpired:
                print(f"\n  ⏰ 批次 {idx}/{n_chunks} 超時（>{AS_CHUNK_TIMEOUT}s），停止", flush=True)
                return {"updated": total_updated, "failed": total_failed, "timeout_at": idx}
            except RuntimeError as e:
                print(f"\n  ❌ 批次 {idx}/{n_chunks} 錯誤: {e}", flush=True)
                return {"updated": total_updated, "failed": total_failed, "timeout_at": idx}

            total_updated += upd
            total_failed  += fail

            # Write successful IDs to checkpoint
            if ckpt_handle and upd > 0:
                for dbid, _ in chunk[:upd]:   # approximation: first `upd` items succeeded
                    ckpt_handle.write(dbid + "\n")
                ckpt_handle.flush()

            elapsed = time.time() - batch_start
            rate    = total_updated / elapsed if elapsed > 0 else 0
            remain_batches = n_chunks - idx
            eta_s   = (remain_batches * (chunk_size / rate + batch_delay)) if rate > 0 else 0
            print(
                f"  批次 {idx:>4}/{n_chunks}  "
                f"完成 {total_updated:>6,}  "
                f"失敗 {total_failed:>4,}  "
                f"速率 {rate:.1f}/s  "
                f"預估剩餘 {eta_s/60:.0f} 分",
                flush=True,
            )
            if idx < n_chunks and batch_delay > 0:
                time.sleep(batch_delay)
    finally:
        if ckpt_handle:
            ckpt_handle.close()
        try:
            os.remove(update_tmp)
        except OSError:
            pass

    return {"updated": total_updated, "failed": total_failed, "timeout_at": None}


# ── main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="同步 Apple Music 資料庫",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry",   action="store_true", default=False, help="預覽")
    mode.add_argument("--go",    action="store_true",                help="實際更新")
    mode.add_argument("--check", action="store_true",                help="確認 Music.app 是否就緒")

    parser.add_argument("--skip-read", metavar="FILE",
                        help="跳過讀取，直接用已有暫存檔")
    parser.add_argument("--resume", metavar="FILE",
                        help="從 checkpoint 檔繼續（自動跳過已完成 id）")
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE, metavar="N",
                        help=f"每批更新筆數（預設 {CHUNK_SIZE}）")
    parser.add_argument("--batch-delay", type=int, default=BATCH_DELAY, metavar="SEC",
                        help=f"批次間等待秒數，讓 Music.app 消化更新（預設 {BATCH_DELAY}）")
    args = parser.parse_args()
    if not args.go and not args.check:
        args.dry = True

    # Readiness check
    print("🎵 檢查 Music.app 狀態...")
    try:
        ready, val = check_music_ready()
    except subprocess.TimeoutExpired:
        ready, val = False, "35 秒內無回應"

    if not ready:
        print(f"⚠️  Music.app 忙碌或無回應: {val}")
        print("   Phase 3 搬移大量檔案後，Music.app 會進入長時間的 library 重建。")
        print("   建議等 Activity Monitor 中 Music 進程 CPU 降低後再執行。")
        if args.check:
            sys.exit(1)
        ans = input("\n   仍要繼續？[y/N] ").strip().lower()
        if ans != "y":
            sys.exit(0)
    else:
        print(f"   ✅ Music.app 就緒（第一首: {val}）")
        if args.check:
            return

    if not os.path.isdir(MUSIC_ROOT):
        print(f"❌ 找不到音樂目錄: {MUSIC_ROOT}")
        sys.exit(1)

    # Step 1: read track metadata
    if args.skip_read:
        print(f"⏩ 跳過讀取，使用: {args.skip_read}")
        all_tracks = _parse_tmp(args.skip_read)
        read_tmp   = args.skip_read
        print(f"   載入 {len(all_tracks):,} 首")
    else:
        read_tmp = tempfile.mktemp(suffix=".txt", prefix="music_read_")
        print(f"📋 讀取 Music.app 曲目（per-track 迴圈）→ {read_tmp}")
        try:
            all_tracks, err = fetch_all_tracks(read_tmp)
        except subprocess.TimeoutExpired:
            print(f"❌ osascript 超時（>{AS_READ_TIMEOUT}s）")
            sys.exit(1)
        if err:
            print(f"❌ AppleScript 錯誤: {err}")
            sys.exit(1)
        if all_tracks is None:
            print("❌ 無法取得曲目資料")
            sys.exit(1)
        print(f"   共 {len(all_tracks):,} 首")
        print(f"   暫存檔: {read_tmp}")
        print(f"   （下次可加 --skip-read {read_tmp} 跳過此步）")

    # Step 2: compute expected paths
    print("🗺️  計算期望路徑並比對磁碟...")
    updates, no_file = build_updates(all_tracks)
    print(f"   磁碟上找到對應檔案: {len(updates):,}")
    print(f"   磁碟上無對應檔案:   {no_file:,}  (已刪除、未重組、或標籤特殊)")

    # Step 3: preview or execute
    if args.dry:
        print(f"\n🔍 DRY RUN — 可更新的前 10 筆\n")
        for dbid, path in updates[:10]:
            print(f"  id={dbid} → {os.path.relpath(path, MUSIC_ROOT)}")
        if len(updates) > 10:
            print(f"  ... 及其他 {len(updates)-10:,} 首")
        print(f"\n💡 確認後執行:")
        print(f"   python3 {os.path.basename(__file__)} --go --skip-read {read_tmp}")
        return

    if not updates:
        print("\n✅ 沒有需要更新的曲目。")
        return

    # checkpoint file: reuse --resume path or create new one alongside read_tmp
    if args.resume:
        ckpt_file = args.resume
    else:
        ckpt_file = read_tmp.replace("music_read_", "music_ckpt_").rstrip(".txt") + "_ckpt.txt"

    print(f"\n⚙️  更新 Apple Music 資料庫（{len(updates):,} 首，每批 {args.chunk_size} 筆）...")
    print(f"   checkpoint: {ckpt_file}")
    print(f"   中斷後可用 --resume {ckpt_file} 繼續", flush=True)
    start = time.time()

    result = apply_updates_chunked(updates, chunk_size=args.chunk_size,
                                   checkpoint_file=ckpt_file, batch_delay=args.batch_delay)
    elapsed = time.time() - start

    print(f"\n{'✅ 同步完成！' if result['timeout_at'] is None else '⚠️  部分完成（中途停止）'}")
    print(f"   成功更新: {result['updated']:,}")
    print(f"   失敗:     {result['failed']:,}")
    print(f"   無法對應: {no_file:,}")
    print(f"   耗時:     {elapsed/60:.1f} 分鐘")

    if result["timeout_at"] is not None:
        print(f"\n💡 繼續執行:")
        print(f"   python3 {os.path.basename(__file__)} --go --skip-read {read_tmp} --resume {ckpt_file}")
    elif result["updated"] > 0:
        print(f"\n💡 若有使用 iCloud 音樂庫，請在 Music.app 執行：")
        print(f"   檔案 > 資料庫 > 更新 iCloud 音樂庫")


if __name__ == "__main__":
    main()
