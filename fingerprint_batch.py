#!/usr/bin/env python3
"""
批次 AcoustID 聲紋比對

Phase 1: 平行 fpcalc 產生指紋（CPU-bound，4 worker）
Phase 2: 序列 AcoustID + MusicBrainz API（rate-limited）
Phase 3: 寫入標籤 + 更新 beets DB
"""

import os, sys, time, json, sqlite3, argparse, subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
import requests

MUSIC_ROOT  = "/Volumes/Elements Music/MyMusic/Media/Music"
BEETS_DB    = os.path.expanduser("~/.config/beets/musiclibrary.db")
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
FP_FILE     = os.path.join(SCRIPT_DIR, "fingerprints.jsonl")
CP_FILE     = os.path.join(SCRIPT_DIR, "phase2_checkpoint.txt")
LOG_FILE    = os.path.join(SCRIPT_DIR, "fingerprint_{}.log".format(time.strftime("%Y%m%d_%H%M%S")))
ACOUSTID_KEY = "ADwVIUb90x"
MAX_WORKERS = 4

log_fp = None
def log(msg):
    print(msg, flush=True)
    if log_fp: log_fp.write(msg + "\n"); log_fp.flush()

# ── utilities ──────────────────────────────────

def beets_paths():
    conn = sqlite3.connect(BEETS_DB)
    c = conn.cursor()
    c.execute("SELECT path FROM items")
    paths = set()
    for row in c.fetchall():
        try: p = row[0].decode("utf-8", errors="replace"); paths.add(os.path.normpath(p))
        except: pass
    conn.close()
    return paths

def music_files():
    files = []
    for root, dirs, fnames in os.walk(MUSIC_ROOT):
        for f in fnames:
            if os.path.splitext(f)[1].lower() in (".mp3", ".m4a"):
                files.append(os.path.join(root, f))
    return files

# ── Phase 1: fpcalc ────────────────────────────

def fpcalc_one(fpath):
    try:
        r = subprocess.run(["fpcalc", fpath], capture_output=True, text=True, timeout=60)
        if r.returncode != 0: return fpath, None, None, r.stderr.strip()[:120]
        fp, dur = None, None
        for line in r.stdout.strip().split("\n"):
            if line.startswith("FINGERPRINT="): fp = line[12:]
            elif line.startswith("DURATION="): dur = int(line[9:])
        return fpath, fp, dur, None if fp else "no fp"
    except Exception as e: return fpath, None, None, str(e)[:120]

def phase1(files, workers):
    log(f"\n🔬 Phase 1: fpcalc ({len(files):,} files, {workers} workers)")
    total, done, ok, err, start = len(files), 0, 0, 0, time.time()
    with open(FP_FILE, "w") as fout:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(fpcalc_one, fp): fp for fp in files}
            for future in as_completed(futures):
                fpath, fp, dur, error = future.result()
                done += 1
                rec = {"p": fpath, "fp": fp, "d": dur}
                if not fp: rec["e"] = error
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if fp: ok += 1
                else: err += 1
                if done % 2000 == 0:
                    el = time.time()-start
                    log(f"   {done:,}/{total:,} ok={ok} err={err} {done/el:.0f}/s {el/60:.0f}m")
    el = time.time()-start
    log(f"   ✅ Phase 1: {done:,} files, {el/60:.1f}min (ok={ok}, err={err})")
    return ok, err

# ── Phase 2: AcoustID + MusicBrainz ────────────

def acoustid_lookup(fp, dur):
    data = {"client": ACOUSTID_KEY, "fingerprint": fp, "duration": dur, "format": "json", "meta": "recordings"}
    try:
        r = requests.post("https://api.acoustid.org/v2/lookup", data=data, timeout=(10, 15))
        r.raise_for_status()
        data = r.json()
        if data.get("status") != "ok": return None, f"status:{data.get('status')}"
        best, bs = None, 0
        for rec in data.get("results", []):
            s = rec.get("score", 0)
            if s > bs: bs, best = s, rec
        if not best or bs < 0.5: return None, f"low({bs:.2f})"
        recs = best.get("recordings", [])
        return recs[0].get("id") if recs else None, None
    except Exception as e: return None, str(e)[:120]

def mbrainz_fetch(rid):
    url = f"https://musicbrainz.org/ws/2/recording/{rid}"
    params = {"inc": "artists+releases+artist-credits", "fmt": "json"}
    try:
        r = requests.get(url, params=params, timeout=(10, 15))
        r.raise_for_status()
        rec = r.json().get("recording", {})
        title = rec.get("title", "")
        artist = ""
        for c in rec.get("artist-credit", []):
            if isinstance(c, dict) and "artist" in c:
                artist += ("; " if artist else "") + c["artist"].get("name", "")
        album, track = "", "0"
        rels = rec.get("release-list", [])
        if rels:
            album = rels[0].get("title", "")
            ml = rels[0].get("medium-list", [])
            if ml and ml[0].get("track-list"):
                track = str(ml[0]["track-list"][0].get("number", "0"))
        return {"t": title, "a": artist, "al": album, "tr": track, "id": rid}, None
    except Exception as e: return None, str(e)[:120]

def write_tags(fpath, m):
    try:
        ext = os.path.splitext(fpath)[1].lower()
        if ext == ".mp3":
            from mutagen.id3 import ID3, TIT2, TPE1, TALB, TRCK, UFID
            t = ID3(fpath)
            t["TIT2"] = TIT2(encoding=3, text=m["t"])
            t["TPE1"] = TPE1(encoding=3, text=m["a"])
            t["TALB"] = TALB(encoding=3, text=m["al"])
            t["TRCK"] = TRCK(encoding=3, text=m["tr"])
            t["UFID:http://musicbrainz.org"] = UFID(owner="http://musicbrainz.org", data=m["id"].encode())
            t.save()
        elif ext == ".m4a":
            from mutagen.mp4 import MP4
            t = MP4(fpath)
            t["\xa9nam"] = [m["t"]]; t["\xa9ART"] = [m["a"]]; t["\xa9alb"] = [m["al"]]
            try: t["trkn"] = [(int(m["tr"]), 0)]
            except: t["trkn"] = [(0, 0)]
            t.save()
        return True
    except: return False

def beets_sync(batch):
    if not os.path.exists(BEETS_DB): return
    conn = sqlite3.connect(BEETS_DB); c = conn.cursor()
    n = 0
    for m in batch:
        pb = m["_p"].encode("utf-8")
        try: tn = int(m["tr"])
        except: tn = 0
        c.execute("SELECT id FROM items WHERE path=?", (pb,))
        row = c.fetchone()
        if row:
            c.execute("UPDATE items SET title=?,artist=?,album=?,track=?,mb_trackid=? WHERE id=?", (m["t"], m["a"], m["al"], tn, m["id"], row[0]))
        else:
            c.execute("INSERT INTO items(path,title,artist,album,track,mb_trackid,albumartist) VALUES(?,?,?,?,?,?,?)", (pb, m["t"], m["a"], m["al"], tn, m["id"], m["a"]))
        n += 1
    conn.commit(); conn.close()
    return n

def phase2(resume=False):
    log(f"\n🔬 Phase 2: AcoustID + MusicBrainz (serial)")
    if resume and os.path.exists(CP_FILE):
        skip = int(open(CP_FILE).read().strip())
        log(f"   Resuming from checkpoint: {skip:,} lines")
    else:
        skip = 0

    total = 0
    done = matched = failed = 0
    start = time.time()
    batch, total_beets = [], 0
    last_checkpoint = 0

    with open(FP_FILE) as f:
        # Count total lines for progress
        for _ in f: total += 1
        f.seek(0)

        # Skip already-processed lines
        for _ in range(skip):
            next(f)
            done += 1
        last_checkpoint = done

        for line in f:
            rec = json.loads(line)
            fp = rec.get("fp"); dur = rec.get("d")
            if not fp: done += 1; failed += 1; continue

            rid, err = acoustid_lookup(fp, dur)
            if not rid: done += 1; failed += 1; time.sleep(1.0); continue
            time.sleep(0.8)

            meta, err = mbrainz_fetch(rid)
            if not meta: done += 1; failed += 1; time.sleep(1.0); continue
            time.sleep(1.0)

            fpath = rec["p"]
            meta["_p"] = fpath
            if write_tags(fpath, meta): matched += 1; batch.append(meta)

            done += 1

            if done % 100 == 0 or done == total:
                el = time.time()-start
                rate = done/el if el > 0 else 0
                pct = done*100/total
                eta = (total-done)/rate if rate > 0 else 0
                log(f"   {done:,}/{total:,} ({pct:.0f}%) matched={matched} failed={failed} {rate:.2f}/s eta={eta/60:.0f}m")

            if done - last_checkpoint >= 500:
                with open(CP_FILE, "w") as cf: cf.write(str(done) + "\n")
                last_checkpoint = done

            if len(batch) >= 500:
                n = beets_sync(batch); total_beets += n; batch = []
                log(f"   -> beets DB: {total_beets:,} updated")

            time.sleep(1.5)

    if batch: total_beets += beets_sync(batch)
    if os.path.exists(CP_FILE): os.remove(CP_FILE)

    el = time.time()-start
    log(f"\n   ✅ Phase 2: {el/60:.1f}min matched={matched} failed={failed}")
    if total_beets: log(f"   beets DB updated: {total_beets}")
    return matched, failed

# ── main ───────────────────────────────────────

def main():
    global log_fp
    p = argparse.ArgumentParser()
    p.add_argument("--dry", action="store_true", default=False)
    p.add_argument("--go", action="store_true")
    p.add_argument("--workers", type=int, default=MAX_WORKERS)
    p.add_argument("--skip-fp", action="store_true")
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    if not args.go: args.dry = True

    log_fp = open(LOG_FILE, "w", encoding="utf-8")
    log(f"🔍 Batch AcoustID v2")

    # Filesystem vs beets DB
    log("📋 Scanning filesystem...")
    all_files = set(music_files())
    log(f"   Filesystem: {len(all_files):,}")

    log("📋 Checking beets DB...")
    in_beets = beets_paths()
    log(f"   In beets DB: {len(in_beets):,}")

    need_fp = sorted(all_files - in_beets)
    log(f"   Need fingerprinting: {len(need_fp):,}")

    if args.dry:
        log(f"\n🔍 DRY RUN — {len(need_fp):,} files to process")
        log(f"   Run: python3 fingerprint_batch.py --go")
        return

    # Phase 1
    if not args.skip_fp:
        ok, err = phase1(need_fp, args.workers)
        if ok == 0: log("❌ All fpcalc failed"); return
    else:
        log("⏩ Skipping Phase 1 (--skip-fp)")

    # Phase 2
    matched, failed = phase2(resume=args.resume)

    log(f"\n{'='*50}")
    log(f"✅ DONE! matched={matched} failed={failed}")
    log(f"   Log: {LOG_FILE}")
    log_fp.close()

if __name__ == "__main__":
    main()
