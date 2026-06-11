#!/usr/bin/env python3
"""
Phase 4: 去重 — 找出重複歌曲，保留高音質，其餘移至「待確認」資料夾

策略:
- 分組: (Artist, Album, Title) 完全相同
- 品質比較:
  1. Bitrate 高的優先
  2. 同 Bitrate 時 M4A > MP3
  3. 同格式+同 Bitrate 時檔案大的優先
- 保留最佳，其餘移至 待確認/{原始相對路徑}
"""

import os
import sys
import shutil
import time
from collections import defaultdict
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4

MUSIC_ROOT = "/Volumes/Elements Music/MyMusic/Media/Music"
PENDING_ROOT = os.path.join(os.path.dirname(MUSIC_ROOT), "待確認")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(SCRIPT_DIR, "reorg_logs")
os.makedirs(LOG_DIR, exist_ok=True)

MUSIC_EXTS = {".mp3", ".m4a"}


def clean(s):
    if not s: return ""
    return s.strip().lower()


def read_tags_and_quality(fpath):
    """Read (artist, album, title, track) and quality info."""
    ext = os.path.splitext(fpath)[1].lower()
    try:
        if ext == ".mp3":
            a = MP3(fpath)
            artist = clean(str(a.get("TPE1", "")))
            album = clean(str(a.get("TALB", "")))
            title = clean(str(a.get("TIT2", "")))
            track = str(a.get("TRCK", "0")).split("/")[0]
            bitrate = a.info.bitrate  # bits/sec
            size = os.path.getsize(fpath)
            return artist, album, title, track, bitrate, "mp3", size
        elif ext == ".m4a":
            a = MP4(fpath)
            artist = clean(str(a.get("\xa9ART", [""])[0]))
            if not artist:
                artist = clean(str(a.get("aART", [""])[0]))
            album = clean(str(a.get("\xa9alb", [""])[0]))
            title = clean(str(a.get("\xa9nam", [""])[0]))
            trk = a.get("trkn", [(0,)])[0]
            track = str(trk[0] if isinstance(trk, tuple) else trk)
            bitrate = a.info.bitrate
            size = os.path.getsize(fpath)
            return artist, album, title, track, bitrate, "m4a", size
    except Exception:
        pass
    return None


def quality_score(bitrate, fmt, size):
    """Higher = better. Prioritize bitrate, then m4a > mp3, then size."""
    # Normalize: AAC ~= MP3 * 1.1 (AAC is more efficient)
    adjusted = bitrate * 1.1 if fmt == "m4a" else bitrate
    return (adjusted, bitrate, 1 if fmt == "m4a" else 0, size)


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--dry", action="store_true", default=False)
    p.add_argument("--go", action="store_true")
    args = p.parse_args()
    if not args.go:
        args.dry = True

    if not os.path.isdir(MUSIC_ROOT):
        print(f"❌ 找不到: {MUSIC_ROOT}")
        sys.exit(1)

    print("🔍 掃描重複歌曲...")
    groups = defaultdict(list)  # (artist, album, title) -> [(path, track, bitrate, fmt, size)]

    count = 0
    for root, dirs, files in os.walk(MUSIC_ROOT):
        # Skip pending dir if it overlaps
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in MUSIC_EXTS:
                continue
            full = os.path.join(root, f)
            info = read_tags_and_quality(full)
            if not info:
                continue
            artist, album, title, track, bitrate, fmt, size = info
            if not artist or not title:
                continue
            key = (artist, album, title)
            groups[key].append((full, track, bitrate, fmt, size))
            count += 1
            if count % 5000 == 0:
                print(f"  已掃描: {count:,}...")

    # Filter to only groups with >1 entry
    dups = {k: v for k, v in groups.items() if len(v) > 1}
    total_dup_files = sum(len(v) for v in dups.values())

    print(f"\n📊 重複分析:")
    print(f"  總掃描檔案: {count:,}")
    print(f"  重複群組:   {len(dups):,}")
    print(f"  重複檔案:   {total_dup_files:,}")

    if not dups:
        print("✅ 沒有發現重複！")
        return

    # Decide which to keep
    to_move = []  # (src_path, rel_path_for_pending)
    keep_stats = {"mp3": 0, "m4a": 0}

    for key, entries in dups.items():
        artist, album, title = key
        # Sort by quality (best first)
        entries.sort(key=lambda x: quality_score(x[2], x[3], x[4]), reverse=True)
        best = entries[0]
        keep_stats[best[3]] += 1

        for entry in entries[1:]:
            src = entry[0]
            rel = os.path.relpath(src, MUSIC_ROOT)
            to_move.append((src, rel))

    print(f"  保留最佳:   {len(dups):,} (mp3: {keep_stats['mp3']}, m4a: {keep_stats['m4a']})")
    print(f"  待確認:     {len(to_move):,}")

    if args.dry:
        print(f"\n🔍 DRY RUN — 預覽前 30 筆\n")
        for src, rel in to_move[:30]:
            print(f"  ✂️  待確認/{rel}")
            # Show what was kept
            artist, album, title = clean(os.path.basename(os.path.dirname(os.path.dirname(src)))), \
                                   clean(os.path.basename(os.path.dirname(src))), \
                                   clean(os.path.splitext(os.path.basename(src))[0])
            print(f"      (保留高音質版本)")
        if len(to_move) > 30:
            print(f"  ... 及其他 {len(to_move)-30} 個")
        print(f"\n💡 確認無誤後執行: python3 {__file__} --go")
        return

    # === EXECUTION ===
    print(f"\n⚠️  移動重複檔案到「待確認」...")
    moved = 0
    err = 0
    log = open(os.path.join(LOG_DIR, f"dedup_{time.strftime('%Y%m%d_%H%M%S')}.log"), "w", encoding="utf-8")

    for src, rel in to_move:
        dst = os.path.join(PENDING_ROOT, rel)
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            log.write(f"{rel}\n -> 待確認/{rel}\n")
            moved += 1
        except Exception as e:
            log.write(f"[ERR] {rel}: {e}\n")
            err += 1

    log.close()

    # Clean empty dirs again
    print("🧹 清理空目錄...")
    cleaned = 0
    for root, dirs, files in os.walk(MUSIC_ROOT, topdown=False):
        for d in dirs:
            dp = os.path.join(root, d)
            try:
                if not os.listdir(dp):
                    os.rmdir(dp)
                    cleaned += 1
            except OSError:
                pass

    print(f"\n✅ 去重完成！")
    print(f"   移至待確認: {moved:,}")
    print(f"   錯誤:       {err}")
    print(f"   清理空目錄: {cleaned}")


if __name__ == "__main__":
    main()
