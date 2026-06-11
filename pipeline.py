#!/usr/bin/env python3
"""
音樂庫整理 Pipeline
====================
將六個獨立腳本串成完整流程，統一控制 dry/go 模式與執行範圍。

用法:
  python3 pipeline.py --list              # 列出所有階段
  python3 pipeline.py --dry              # 預覽全部階段
  python3 pipeline.py --go               # 執行全部階段
  python3 pipeline.py --go --phases 1,3  # 只執行指定階段
  python3 pipeline.py --go --from 3      # 從第 3 階段開始
  python3 pipeline.py --go --phases 5 --workers 8  # fingerprint 用 8 worker

階段說明:
  1  music_cleanup.py      清理垃圾檔案 (.DS_Store / .@__thumb / .movpkg / .MP3)
  2  music_scan.py         掃描標籤，產生 scan_report.json（唯讀，永遠執行）
  3  music_reorganize.py   按 Artist/Album/NN-Title 重組目錄
  4  music_dedup.py        去重，低音質版移至「待確認」
  5  fingerprint_batch.py  AcoustID 聲紋識別，補全缺標籤檔案
  6  sync_beets.py         同步 beets 資料庫路徑（唯讀 DB 操作，永遠執行）
  7  sync_apple_music.py   同步 Apple Music 資料庫 location（需 Music.app 執行中）
"""

import os
import sys
import subprocess
import argparse
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable

# (phase_num, script_name, description, supports_dry_go)
PHASES = [
    (1, "music_cleanup.py",     "清理垃圾檔案 (.DS_Store / .@__thumb / .movpkg / .MP3)",  True),
    (2, "music_scan.py",        "掃描標籤，產生 scan_report.json",                         False),
    (3, "music_reorganize.py",  "按 Artist/Album/NN-Title 重組目錄",                       True),
    (4, "music_dedup.py",       "去重，低音質版移至「待確認」",                              True),
    (5, "fingerprint_batch.py", "AcoustID 聲紋識別，補全缺標籤檔案",                       True),
    (6, "sync_beets.py",        "同步 beets 資料庫路徑",                                    False),
    (7, "sync_apple_music.py",  "同步 Apple Music 資料庫 location（需 Music.app 執行中）", True),
]

SCAN_REPORT = os.path.join(SCRIPT_DIR, "scan_report.json")

BAR = "=" * 60


def banner(n, total, name, desc, dry):
    mode = "DRY RUN" if dry else "EXECUTE"
    print(f"\n{BAR}")
    print(f"  [{mode}] Phase {n}/{total}  {name}")
    print(f"  {desc}")
    print(BAR)
    sys.stdout.flush()


def run_phase(num, script, supports_dry_go, dry, workers=None):
    """Run a single phase script, return exit code."""
    path = os.path.join(SCRIPT_DIR, script)
    cmd = [PYTHON, path]

    if supports_dry_go:
        cmd.append("--dry" if dry else "--go")

    # fingerprint_batch specific options
    if script == "fingerprint_batch.py" and workers:
        cmd += ["--workers", str(workers)]

    start = time.time()
    result = subprocess.run(cmd)
    elapsed = time.time() - start

    status = "✅ 完成" if result.returncode == 0 else f"❌ 失敗 (exit {result.returncode})"
    print(f"\n  {status}  耗時 {elapsed:.1f}s")
    return result.returncode


def check_prerequisites(phases_to_run):
    """Warn if phase 3 runs without scan_report.json existing."""
    need_scan = any(n == 3 for n in phases_to_run)
    scan_exists = os.path.exists(SCAN_REPORT)
    if need_scan and not scan_exists and 2 not in phases_to_run:
        print("⚠️  Phase 3 需要 scan_report.json，但它不存在且 Phase 2 未排入執行。")
        print("   建議先執行 Phase 2，或加入 --phases 2,3")
        sys.exit(1)


def list_phases():
    print(BAR)
    print("  音樂庫整理 Pipeline — 階段列表")
    print(BAR)
    scan_ok = "✅" if os.path.exists(SCAN_REPORT) else "  "
    for num, script, desc, supports_dry_go in PHASES:
        flag = "(dry/go)" if supports_dry_go else "(直接執行)"
        marker = scan_ok if num == 2 else "  "
        print(f"  {marker} {num}. {script:<25} {flag}")
        print(f"        {desc}")
    print()
    if os.path.exists(SCAN_REPORT):
        mtime = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(SCAN_REPORT)))
        print(f"  scan_report.json: 存在（最後更新 {mtime}）")
    else:
        print("  scan_report.json: 不存在（需先執行 Phase 2）")
    print()


def main():
    p = argparse.ArgumentParser(
        description="音樂庫整理 Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="預覽模式（不修改任何檔案）")
    mode.add_argument("--go", action="store_true", help="實際執行")

    p.add_argument("--list", action="store_true", help="列出所有階段後退出")
    p.add_argument("--phases", metavar="N[,N]", help="只執行指定階段，例如: 1,3,4")
    p.add_argument("--from", dest="from_phase", type=int, metavar="N",
                   help="從第 N 階段開始執行到最後")
    p.add_argument("--workers", type=int, default=4,
                   help="fingerprint_batch.py 的 worker 數量（預設 4）")
    args = p.parse_args()

    if args.list:
        list_phases()
        return

    if not args.dry and not args.go:
        list_phases()
        print("請選擇模式：")
        print("  --dry   預覽（不修改任何檔案）")
        print("  --go    實際執行")
        sys.exit(0)

    # Determine which phases to run
    all_nums = [n for n, *_ in PHASES]
    if args.phases:
        try:
            selected = [int(x.strip()) for x in args.phases.split(",")]
        except ValueError:
            print("❌ --phases 格式錯誤，應為逗號分隔數字，例如: 1,3,4")
            sys.exit(1)
        invalid = [n for n in selected if n not in all_nums]
        if invalid:
            print(f"❌ 無效的階段編號: {invalid}，有效範圍 1–{len(PHASES)}")
            sys.exit(1)
    elif args.from_phase:
        if args.from_phase not in all_nums:
            print(f"❌ 無效的起始階段: {args.from_phase}")
            sys.exit(1)
        selected = [n for n in all_nums if n >= args.from_phase]
    else:
        selected = all_nums

    check_prerequisites(selected)

    dry = args.dry
    phases_to_run = [(num, script, desc, supports_dry_go)
                     for num, script, desc, supports_dry_go in PHASES
                     if num in selected]

    mode_label = "DRY RUN（預覽）" if dry else "EXECUTE（實際執行）"
    print(f"\n{BAR}")
    print(f"  音樂庫整理 Pipeline — {mode_label}")
    print(f"  執行階段: {', '.join(str(n) for n, *_ in phases_to_run)}")
    print(BAR)
    sys.stdout.flush()

    if not dry:
        print("\n⚠️  即將實際修改音樂庫檔案！按 Enter 繼續，Ctrl-C 取消...")
        try:
            input()
        except KeyboardInterrupt:
            print("\n已取消。")
            sys.exit(0)

    total = len(phases_to_run)
    pipeline_start = time.time()
    failed_phases = []

    for i, (num, script, desc, supports_dry_go) in enumerate(phases_to_run, 1):
        banner(i, total, script, desc, dry)
        rc = run_phase(num, script, supports_dry_go, dry, workers=args.workers)
        if rc != 0:
            failed_phases.append(num)
            print(f"\n  ⛔ Phase {num} 失敗，是否繼續後續階段？[y/N] ", end="", flush=True)
            try:
                ans = input().strip().lower()
            except (KeyboardInterrupt, EOFError):
                ans = "n"
            if ans != "y":
                break

    elapsed = time.time() - pipeline_start
    print(f"\n{BAR}")
    if not failed_phases:
        print(f"  ✅ Pipeline 完成！共耗時 {elapsed/60:.1f} 分鐘")
    else:
        print(f"  ⚠️  Pipeline 結束，失敗階段: {failed_phases}  耗時 {elapsed/60:.1f} 分鐘")
    print(BAR)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
