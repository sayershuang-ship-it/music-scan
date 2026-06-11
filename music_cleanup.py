#!/usr/bin/env python3
"""Phase 1: Clean up garbage files from music directory."""

import os
import sys
import shutil
import argparse

MUSIC_ROOT = "/Volumes/Elements Music/MyMusic/Media/Music"
LOG_FILE = os.path.join(os.path.dirname(__file__), "cleanup_log.txt")


def find_all(base):
    """Walk entire music tree and return categorized paths."""
    results = {
        "thumbs": [],       # .@__thumb dirs
        "movpkg": [],       # .movpkg dirs
        "ds_store": [],     # .DS_Store files
        "uppercase_mp3": [],# .MP3 files
        "other_ext": [],    # Non-music, non-image files
    }
    for root, dirs, files in os.walk(base, topdown=False):
        for d in dirs:
            full = os.path.join(root, d)
            if d == ".@__thumb":
                results["thumbs"].append(full)
            elif d.endswith(".movpkg"):
                results["movpkg"].append(full)
        for f in files:
            full = os.path.join(root, f)
            if f == ".DS_Store":
                results["ds_store"].append(full)
            elif f.endswith(".MP3"):
                results["uppercase_mp3"].append(full)
    return results


def dry_run(results):
    """Print what would be done."""
    print("=" * 60)
    print("DRY RUN — 只展示將執行的操作，不作實際修改")
    print("=" * 60)

    for cat, label, action in [
        ("thumbs", ".@__thumb 目錄", "刪除"),
        ("movpkg", ".movpkg 目錄", "刪除"),
        ("ds_store", ".DS_Store 檔案", "刪除"),
        ("uppercase_mp3", ".MP3 → .mp3", "重新命名"),
    ]:
        items = results[cat]
        if not items:
            print(f"\n✅ 沒有需要處理的 {label}")
            continue
        print(f"\n📋 {label}: {len(items)} 個")
        for p in items[:10]:
            print(f"   {action}: {p}")
        if len(items) > 10:
            print(f"   ... 及其他 {len(items)-10} 個")


def execute(results, log_fp):
    """Perform actual cleanup."""
    stats = {k: 0 for k in results}

    for p in results["thumbs"]:
        try:
            shutil.rmtree(p)
            log_fp.write(f"[OK] rmdir: {p}\n")
            stats["thumbs"] += 1
        except Exception as e:
            log_fp.write(f"[ERR] rmdir {p}: {e}\n")

    for p in results["movpkg"]:
        try:
            shutil.rmtree(p)
            log_fp.write(f"[OK] rmdir: {p}\n")
            stats["movpkg"] += 1
        except Exception as e:
            log_fp.write(f"[ERR] rmdir {p}: {e}\n")

    for p in results["ds_store"]:
        try:
            os.remove(p)
            log_fp.write(f"[OK] rm: {p}\n")
            stats["ds_store"] += 1
        except Exception as e:
            log_fp.write(f"[ERR] rm {p}: {e}\n")

    for p in results["uppercase_mp3"]:
        new = p[:-4] + ".mp3"
        try:
            os.rename(p, new)
            log_fp.write(f"[OK] rename: {p}\n       -> {new}\n")
            stats["uppercase_mp3"] += 1
        except Exception as e:
            log_fp.write(f"[ERR] rename {p}: {e}\n")

    return stats


def main():
    parser = argparse.ArgumentParser(description="清理音樂庫垃圾檔案")
    parser.add_argument("--dry", action="store_true", default=True,
                        help="dry-run 模式 (預設)")
    parser.add_argument("--go", action="store_true",
                        help="實際執行清理")
    args = parser.parse_args()

    if not os.path.isdir(MUSIC_ROOT):
        print(f"❌ 找不到音樂目錄: {MUSIC_ROOT}")
        sys.exit(1)

    print(f"🔍 掃描中: {MUSIC_ROOT}")
    results = find_all(MUSIC_ROOT)

    if args.go:
        print("⚠️  開始實際清理...")
        with open(LOG_FILE, "w", encoding="utf-8") as log:
            stats = execute(results, log)
        print(f"\n✅ 清理完成!")
        print(f"   移除 .@__thumb: {stats['thumbs']}")
        print(f"   移除 .movpkg:   {stats['movpkg']}")
        print(f"   移除 .DS_Store: {stats['ds_store']}")
        print(f"   重新命名 .MP3:  {stats['uppercase_mp3']}")
        print(f"   日誌: {LOG_FILE}")
    else:
        dry_run(results)
        print(f"\n💡 確認無誤後，執行: python3 {__file__} --go")


if __name__ == "__main__":
    main()
