#!/usr/bin/env python3
"""
Phase 3: 音樂庫重組 (基於 scan_report.json)
- 從掃描報告讀取所有搬移/重命名對應
- 執行搬移: {Artist}/{Album}/{Track:02d} - {Title}.{ext}
- 同步搬移 .jpg 封面圖片
- 清理空目錄
"""

import os, sys, shutil, json, time
from collections import defaultdict

MUSIC_ROOT = "/Volumes/Elements Music/MyMusic/Media/Music"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCAN_REPORT = os.path.join(SCRIPT_DIR, "scan_report.json")
LOG_DIR = os.path.join(SCRIPT_DIR, "reorg_logs")
os.makedirs(LOG_DIR, exist_ok=True)

TS = time.strftime("%Y%m%d_%H%M%S")
LOG_FILE = os.path.join(LOG_DIR, f"reorg_{TS}.log")

COVER_EXTS = {".jpg", ".jpeg", ".png"}


def resolve(p):
    if not os.path.exists(p):
        return p
    base, ext = os.path.splitext(p)
    i = 1
    while True:
        alt = f"{base} ({i}){ext}"
        if not os.path.exists(alt):
            return alt
        i += 1


def is_empty(d):
    if not os.path.isdir(d):
        return True
    for e in os.listdir(d):
        if e.startswith("."):
            continue
        return False
    # Only dot files remain
    for e in list(os.listdir(d)):
        p = os.path.join(d, e)
        try:
            if os.path.isfile(p): os.remove(p)
        except:
            pass
    return not os.listdir(d)


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--dry", action="store_true", default=False,
                   help="預覽模式")
    p.add_argument("--go", action="store_true",
                   help="實際執行重組")
    args = p.parse_args()
    if not args.go:
        args.dry = True

    if not os.path.isdir(MUSIC_ROOT):
        print(f"❌ 找不到: {MUSIC_ROOT}")
        sys.exit(1)

    # Load scan data
    print("📖 載入掃描報告...")
    with open(SCAN_REPORT, encoding="utf-8") as f:
        scan = json.load(f)

    # Build move list
    moves = []      # (src_full, dst_full)
    renames = []    # (src_full, dst_full) - same dir
    errors = []
    for item in scan["details"]:
        status, cur_rel, target_rel, reason = item
        if status in ("ERROR", "NO_TAGS"):
            errors.append((cur_rel, reason))
            continue
        src = os.path.join(MUSIC_ROOT, cur_rel)
        dst = os.path.join(MUSIC_ROOT, target_rel)
        if status == "MOVE":
            moves.append((src, dst))
        elif status == "RENAME":
            renames.append((src, dst))
        # "OK" status files are skipped (none in current data)

    print(f"  RENAME (同目錄): {len(renames):,}")
    print(f"  MOVE   (跨目錄): {len(moves):,}")
    print(f"  SKIP   (問題檔): {len(errors):,}")

    if args.dry:
        print(f"\n🔍 DRY RUN — 預覽前 20 筆\n")
        all_moves = renames + moves
        for i, (src, dst) in enumerate(all_moves[:20]):
            sr = os.path.relpath(src, MUSIC_ROOT)
            dr = os.path.relpath(dst, MUSIC_ROOT)
            print(f"  {sr}")
            print(f"  → {dr}\n")
        print(f"💡 確認無誤後執行: python3 {__file__} --go")
        return

    # === EXECUTION ===
    print(f"\n⚠️  開始重組 (RENAME + MOVE)...")
    log = open(LOG_FILE, "w", encoding="utf-8")
    dir_map = defaultdict(set)  # old_album_dir -> {new_album_dir}
    count = 0
    err_count = 0
    total = len(renames) + len(moves)

    for label, items in [("RENAME", renames), ("MOVE", moves)]:
        for src, dst in items:
            if not os.path.isfile(src):
                # File may have been moved already (e.g., by a previous run or step)
                continue

            dst = resolve(dst)

            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src, dst)
                log.write(f"[{label}] {os.path.relpath(src, MUSIC_ROOT)}\n -> {os.path.relpath(dst, MUSIC_ROOT)}\n\n")

                old_alb = os.path.dirname(src)
                new_alb = os.path.dirname(dst)
                if old_alb != new_alb:
                    dir_map[old_alb].add(new_alb)

                count += 1
            except Exception as e:
                err_count += 1
                log.write(f"[ERR] {os.path.relpath(src, MUSIC_ROOT)}: {e}\n")

            if count % 5000 == 0:
                print(f"  進度: {count:,} / {total:,} (errors: {err_count})")

    print(f"  音樂檔案: {count:,} 已搬移, {err_count} 錯誤")

    # === COVER IMAGES ===
    if dir_map:
        print(f"\n📷 移動封面圖片...")
        ccount = 0
        for old_dir, new_dirs in dir_map.items():
            if not os.path.isdir(old_dir):
                continue
            for entry in list(os.listdir(old_dir)):
                ext = os.path.splitext(entry)[1].lower()
                if ext not in COVER_EXTS:
                    continue
                src = os.path.join(old_dir, entry)
                for nd in new_dirs:
                    try:
                        dn = resolve(os.path.join(nd, entry))
                        os.makedirs(nd, exist_ok=True)
                        shutil.move(src, dn)
                        ccount += 1
                        break
                    except Exception:
                        continue
        print(f"   移動了 {ccount} 張封面")

    # === CLEAN EMPTY DIRS ===
    print(f"\n🧹 清理空目錄...")
    cleaned = 0
    for root, dirs, files in os.walk(MUSIC_ROOT, topdown=False):
        for d in dirs:
            dp = os.path.join(root, d)
            if is_empty(dp):
                try:
                    os.rmdir(dp)
                    cleaned += 1
                except OSError:
                    pass
    print(f"   清理了 {cleaned} 個空目錄")

    log.close()
    print(f"\n✅ 重組完成！")
    print(f"   搬移檔案: {count:,}")
    print(f"   錯誤:     {err_count}")
    print(f"   日誌:     {LOG_FILE}")


if __name__ == "__main__":
    main()
