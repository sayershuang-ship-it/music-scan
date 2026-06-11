#!/usr/bin/env python3
"""Phase 2: Scan music files, read tags, preview reorganization."""

import os
import sys
import re
import json
from collections import defaultdict

MUSIC_ROOT = "/Volumes/Elements Music/MyMusic/Media/Music"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
REPORT_FILE = os.path.join(OUT_DIR, "scan_report.json")
DETAIL_FILE = os.path.join(OUT_DIR, "scan_detail.txt")

# macOS-illegal filename chars
ILLEGAL = str.maketrans({
    '/': '／',
    ':': '∶',
})


def clean_name(s):
    """Sanitize a name for use in filesystem paths."""
    if not s:
        return "Unknown"
    s = s.strip()
    s = s.translate(ILLEGAL)
    # Remove leading/trailing dots (macOS hidden file issue)
    s = s.strip('.')
    s = s.strip()
    return s if s else "Unknown"


def read_mp3_tags(fpath):
    """Read ID3 tags from MP3 file."""
    from mutagen.mp3 import MP3
    audio = MP3(fpath)
    tags = {}
    # TPE1 = Artist
    if 'TPE1' in audio:
        tags['artist'] = str(audio['TPE1'])
    # TALB = Album
    if 'TALB' in audio:
        tags['album'] = str(audio['TALB'])
    # TRCK = Track number (may be "1/13" format)
    if 'TRCK' in audio:
        raw = str(audio['TRCK'])
        tags['track'] = raw.split('/')[0]
    # TIT2 = Title
    if 'TIT2' in audio:
        tags['title'] = str(audio['TIT2'])
    # TPOS = Disc number
    if 'TPOS' in audio:
        raw = str(audio['TPOS'])
        tags['disc'] = raw.split('/')[0]
    return tags


def read_m4a_tags(fpath):
    """Read MP4 tags from M4A file."""
    from mutagen.mp4 import MP4
    audio = MP4(fpath)
    tags = {}
    if '\xa9ART' in audio:
        tags['artist'] = str(audio['\xa9ART'][0])
    if '\xa9alb' in audio:
        tags['album'] = str(audio['\xa9alb'][0])
    if 'trkn' in audio:
        trk = audio['trkn'][0]
        if isinstance(trk, tuple):
            tags['track'] = str(trk[0])
        else:
            tags['track'] = str(trk)
    if '\xa9nam' in audio:
        tags['title'] = str(audio['\xa9nam'][0])
    if 'disk' in audio:
        disk = audio['disk'][0]
        if isinstance(disk, tuple):
            tags['disc'] = str(disk[0])
        else:
            tags['disc'] = str(disk)
    # Some M4A use ©ART, others use aART
    if 'artist' not in tags and 'aART' in audio:
        tags['artist'] = str(audio['aART'][0])
    return tags


def read_tags(fpath):
    """Read tags from any music file."""
    ext = os.path.splitext(fpath)[1].lower()
    try:
        if ext == '.mp3':
            return read_mp3_tags(fpath)
        elif ext == '.m4a':
            return read_m4a_tags(fpath)
    except Exception as e:
        return {'_error': str(e)}
    return {}


def build_target_path(tags, ext):
    """Build target relative path from tags."""
    artist = clean_name(tags.get('artist', 'Unknown Artist'))
    album = clean_name(tags.get('album', 'Unknown Album'))
    title = clean_name(tags.get('title', 'Unknown Title'))

    track = tags.get('track', '00')
    try:
        tn = int(track)
    except (ValueError, TypeError):
        tn = 0

    filename = f"{tn:02d} - {title}{ext}"
    return os.path.join(artist, album, filename)


def scan():
    """Walk music tree and collect analysis data."""
    stats = {
        "total": 0,
        "ok": 0,              # already correct
        "rename": 0,          # need rename only (same artist/album dir)
        "move": 0,            # need move to different dir
        "no_tags": 0,         # missing essential tags
        "error": 0,           # read error
        "extensions": defaultdict(int),
        "missing_artist": 0,
        "missing_album": 0,
        "missing_track": 0,
        "missing_title": 0,
    }
    # key: (artist, album, track, title) -> list of current paths (for dedup detection)
    duplicates = defaultdict(list)

    details = []  # list of (status, cur_path, target_path, reason)

    mp3_count = 0
    m4a_count = 0

    for root, dirs, files in os.walk(MUSIC_ROOT):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in ('.mp3', '.m4a'):
                continue

            full = os.path.join(root, f)
            stats["total"] += 1
            stats["extensions"][ext] += 1

            rel = os.path.relpath(full, MUSIC_ROOT)

            tags = read_tags(full)
            if '_error' in tags:
                stats["error"] += 1
                details.append(("ERROR", rel, "", tags['_error']))
                continue

            if not tags.get('artist'):
                stats["missing_artist"] += 1
            if not tags.get('album'):
                stats["missing_album"] += 1
            if not tags.get('title'):
                stats["missing_title"] += 1
            if not tags.get('track'):
                stats["missing_track"] += 1

            if not tags.get('artist') and not tags.get('title'):
                stats["no_tags"] += 1
                details.append(("NO_TAGS", rel, "", "No extractable tags"))
                continue

            target = build_target_path(tags, ext)
            target_full = os.path.join(MUSIC_ROOT, target)

            # Check for duplicate content
            dup_key = (
                clean_name(tags.get('artist', '')),
                clean_name(tags.get('album', '')),
                clean_name(tags.get('title', '')),
            )
            duplicates[dup_key].append(rel)

            if target_full == full:
                stats["ok"] += 1
            else:
                # Check if it's just a rename in same dir or a full move
                cur_dir = os.path.dirname(rel)
                target_dir = os.path.dirname(target)
                if cur_dir == target_dir:
                    stats["rename"] += 1
                    details.append(("RENAME", rel, target, "Same dir, rename only"))
                else:
                    stats["move"] += 1
                    details.append(("MOVE", rel, target, "Move to different dir"))

    # Filter to only actual duplicates (more than 1)
    real_dups = {k: v for k, v in duplicates.items() if len(v) > 1}

    return stats, details, real_dups


def print_report(stats, dups):
    """Print summary to console."""
    t = stats["total"]
    print("=" * 60)
    print("📊 掃描報告")
    print("=" * 60)
    print(f"  總音樂檔案: {t:,}")
    print(f"  .mp3: {stats['extensions']['.mp3']:,}")
    print(f"  .m4a: {stats['extensions']['.m4a']:,}")
    print()
    print(f"  ✅ 已符合格式:   {stats['ok']:,} ({stats['ok']/t*100:.1f}%)")
    print(f"  📝 僅需重命名:   {stats['rename']:,} ({stats['rename']/t*100:.1f}%)")
    print(f"  📦 需搬移目錄:   {stats['move']:,} ({stats['move']/t*100:.1f}%)")
    print(f"  ⚠️  缺少標籤:    {stats['no_tags']:,}")
    print(f"  ❌ 讀取錯誤:    {stats['error']:,}")
    print()
    print(f"  缺少 Artist:  {stats['missing_artist']:,}")
    print(f"  缺少 Album:   {stats['missing_album']:,}")
    print(f"  缺少 Track:   {stats['missing_track']:,}")
    print(f"  缺少 Title:   {stats['missing_title']:,}")
    print()
    dup_count = len(dups)
    dup_files = sum(len(v) for v in dups.values())
    print(f"  🔁 潛在重複: {dup_count} 組 ({dup_files:,} 個檔案)")
    print()
    print(f"  詳細報告: {DETAIL_FILE}")
    print(f"  JSON 報告: {REPORT_FILE}")


def save_detail(stats, details, dups):
    """Save detailed report to file."""
    with open(DETAIL_FILE, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("掃描詳細報告\n")
        f.write("=" * 60 + "\n\n")

        # Section: files to rename
        renames = [d for d in details if d[0] == "RENAME"]
        if renames:
            f.write(f"\n## 僅需重命名 ({len(renames)} 個)\n\n")
            for status, cur, target, reason in renames[:500]:
                f.write(f"  {cur}\n  → {os.path.basename(target)}\n\n")
            if len(renames) > 500:
                f.write(f"  ... 及其他 {len(renames)-500} 個 (完整列表見 JSON)\n")

        # Section: files to move
        moves = [d for d in details if d[0] == "MOVE"]
        if moves:
            f.write(f"\n## 需搬移目錄 ({len(moves)} 個)\n\n")
            for status, cur, target, reason in moves[:500]:
                f.write(f"  {cur}\n  → {target}\n\n")
            if len(moves) > 500:
                f.write(f"  ... 及其他 {len(moves)-500} 個 (完整列表見 JSON)\n")

        # Section: errors / no tags
        bad = [d for d in details if d[0] in ("NO_TAGS", "ERROR")]
        if bad:
            f.write(f"\n## 無法處理 ({len(bad)} 個)\n\n")
            for status, cur, target, reason in bad:
                f.write(f"  [{status}] {cur}\n")
                if reason:
                    f.write(f"          原因: {reason}\n")
                f.write("\n")

        # Section: duplicates
        if dups:
            f.write(f"\n## 潛在重複 ({len(dups)} 組)\n\n")
            for key, paths in list(dups.items())[:200]:
                f.write(f"  {key[0]} - {key[1]} - {key[2]}:\n")
                for p in paths:
                    f.write(f"    {p}\n")
                f.write("\n")
            if len(dups) > 200:
                f.write(f"  ... 及其他 {len(dups)-200} 組\n")


def main():
    if not os.path.isdir(MUSIC_ROOT):
        print(f"❌ 找不到音樂目錄: {MUSIC_ROOT}")
        sys.exit(1)

    print(f"🔍 掃描中: {MUSIC_ROOT}")
    print(f"   這可能需要幾分鐘...")
    stats, details, dups = scan()

    print_report(stats, dups)
    save_detail(stats, details, dups)

    # Save JSON for next phase
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "stats": {k: v if not isinstance(v, defaultdict) else dict(v) for k, v in stats.items()},
            "details": details,
            "duplicates": {f"{k[0]}|||{k[1]}|||{k[2]}": v for k, v in dups.items()},
        }, f, ensure_ascii=False, indent=2)

    print("\n✅ 掃描完成！")


if __name__ == "__main__":
    main()
