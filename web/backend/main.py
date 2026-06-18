import os
import json
import re
from pathlib import Path
from typing import Optional, List, Dict, Any
from collections import defaultdict

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import mutagen
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from mutagen.id3 import ID3, ID3NoHeaderError, TIT2, TPE1, TPE2, TALB, TRCK, TPOS

app = FastAPI(title="Music Scan Web UI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = Path(__file__).parent.parent.parent
MUSIC_ROOT = os.environ.get(
    "MUSIC_ROOT", "/Volumes/Elements Music/MyMusic/Media/Music"
)
SCAN_REPORT = os.environ.get("SCAN_REPORT", str(ROOT_DIR / "scan_report.json"))


# ---------------------------------------------------------------------------
# In-memory data store
# ---------------------------------------------------------------------------

class DataStore:
    def __init__(self):
        self.tracks: List[Dict] = []
        self.track_by_path: Dict[str, Dict] = {}
        self.artists: Dict[str, Dict] = {}
        self.stats: Dict = {}
        self.duplicates: Dict = {}
        self.loaded = False

    def load(self):
        with open(SCAN_REPORT, "r", encoding="utf-8") as f:
            report = json.load(f)

        self.stats = report.get("stats", {})
        self.duplicates = report.get("duplicates", {})

        self.tracks = []
        self.track_by_path = {}
        self.artists = defaultdict(lambda: {"albums": defaultdict(list), "count": 0})

        for detail in report.get("details", []):
            if len(detail) < 3:
                continue
            status = detail[0]
            current_path = detail[1]
            target_path = detail[2]
            reason = detail[3] if len(detail) > 3 else ""

            track = self._parse_track(status, current_path, target_path, reason)
            self.tracks.append(track)
            self.track_by_path[current_path] = track

            if track["artist"]:
                d = self.artists[track["artist"]]
                d["count"] += 1
                if track["album"]:
                    d["albums"][track["album"]].append(current_path)

        self.loaded = True

    def _parse_track(self, status, current_path, target_path, reason) -> Dict:
        artist, album, track_num, title, ext = "", "", "", "", ""

        try:
            rel = target_path
            if target_path.startswith(MUSIC_ROOT):
                rel = target_path[len(MUSIC_ROOT):].lstrip("/")

            parts = rel.split("/")
            if len(parts) >= 1:
                artist = parts[0]
            if len(parts) >= 2:
                album = parts[1]
            if len(parts) >= 3:
                filename = parts[2]
                ext = os.path.splitext(filename)[1].lower()
                name = os.path.splitext(filename)[0]
                m = re.match(r"^(\d+)\s*[-–]\s*(.+)$", name)
                if m:
                    track_num = m.group(1)
                    title = m.group(2)
                else:
                    title = name
        except Exception:
            pass

        issues = []
        if status == "NO_TAGS":
            issues.append("no_tags")
        if status == "ERROR":
            issues.append("error")
        if not artist:
            issues.append("missing_artist")
        if not album:
            issues.append("missing_album")
        if not title:
            issues.append("missing_title")
        if not track_num:
            issues.append("missing_track")

        return {
            "path": current_path,
            "target_path": target_path,
            "status": status,
            "artist": artist,
            "album": album,
            "title": title,
            "track_num": track_num,
            "ext": ext,
            "reason": reason,
            "issues": issues,
        }


db = DataStore()


@app.on_event("startup")
async def startup():
    try:
        db.load()
        print(f"Loaded {len(db.tracks)} tracks from {SCAN_REPORT}")
    except Exception as e:
        print(f"Warning: Could not load scan report: {e}")


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.get("/api/stats")
async def get_stats():
    if not db.loaded:
        raise HTTPException(503, "Data not loaded")
    return {
        **db.stats,
        "artists_count": len(db.artists),
        "albums_count": sum(len(d["albums"]) for d in db.artists.values()),
        "duplicates_count": len(db.duplicates),
    }


@app.get("/api/tracks")
async def list_tracks(
    q: Optional[str] = None,
    status: Optional[str] = None,
    artist: Optional[str] = None,
    album: Optional[str] = None,
    issue: Optional[str] = None,
    page: int = 1,
    limit: int = 50,
    sort_by: str = "artist",
    sort_dir: str = "asc",
):
    tracks = db.tracks

    if q:
        ql = q.lower()
        tracks = [
            t for t in tracks
            if ql in t["title"].lower()
            or ql in t["artist"].lower()
            or ql in t["album"].lower()
            or ql in t["path"].lower()
        ]

    if status:
        statuses = [s.strip() for s in status.split(",")]
        tracks = [t for t in tracks if t["status"] in statuses]

    if artist:
        tracks = [t for t in tracks if t["artist"].lower() == artist.lower()]

    if album:
        tracks = [t for t in tracks if t["album"].lower() == album.lower()]

    if issue:
        tracks = [t for t in tracks if issue in t["issues"]]

    reverse = sort_dir == "desc"
    key_field = sort_by if sort_by in ("artist", "album", "title", "status", "track_num") else "artist"
    tracks = sorted(
        tracks,
        key=lambda t: (t.get(key_field) or "").lower(),
        reverse=reverse,
    )

    total = len(tracks)
    start = (page - 1) * limit
    return {
        "tracks": tracks[start : start + limit],
        "total": total,
        "page": page,
        "pages": max(1, (total + limit - 1) // limit),
    }


@app.get("/api/artists")
async def list_artists(
    q: Optional[str] = None,
    page: int = 1,
    limit: int = 50,
    sort_by: str = "name",
    sort_dir: str = "asc",
):
    artists = [
        {
            "name": name,
            "track_count": d["count"],
            "album_count": len(d["albums"]),
        }
        for name, d in db.artists.items()
    ]

    if q:
        ql = q.lower()
        artists = [a for a in artists if ql in a["name"].lower()]

    reverse = sort_dir == "desc"
    if sort_by == "track_count":
        artists.sort(key=lambda a: a["track_count"], reverse=reverse)
    elif sort_by == "album_count":
        artists.sort(key=lambda a: a["album_count"], reverse=reverse)
    else:
        artists.sort(key=lambda a: a["name"].lower(), reverse=reverse)

    total = len(artists)
    start = (page - 1) * limit
    return {
        "artists": artists[start : start + limit],
        "total": total,
        "page": page,
        "pages": max(1, (total + limit - 1) // limit),
    }


@app.get("/api/artists/{name:path}")
async def get_artist(name: str):
    data = db.artists.get(name)
    if not data:
        raise HTTPException(404, "Artist not found")

    albums = []
    for album_name, paths in data["albums"].items():
        tracks = sorted(
            [db.track_by_path[p] for p in paths if p in db.track_by_path],
            key=lambda t: t.get("track_num") or "",
        )
        albums.append({"album": album_name, "track_count": len(tracks), "tracks": tracks})

    albums.sort(key=lambda a: a["album"].lower())

    return {
        "artist": name,
        "track_count": data["count"],
        "album_count": len(albums),
        "albums": albums,
    }


@app.get("/api/albums")
async def list_albums(
    q: Optional[str] = None,
    artist: Optional[str] = None,
    page: int = 1,
    limit: int = 50,
    sort_by: str = "album",
    sort_dir: str = "asc",
):
    albums = []
    for artist_name, d in db.artists.items():
        if artist and artist_name.lower() != artist.lower():
            continue
        for album_name, paths in d["albums"].items():
            albums.append(
                {"artist": artist_name, "album": album_name, "track_count": len(paths)}
            )

    if q:
        ql = q.lower()
        albums = [a for a in albums if ql in a["album"].lower() or ql in a["artist"].lower()]

    reverse = sort_dir == "desc"
    if sort_by == "track_count":
        albums.sort(key=lambda a: a["track_count"], reverse=reverse)
    elif sort_by == "artist":
        albums.sort(key=lambda a: a["artist"].lower(), reverse=reverse)
    else:
        albums.sort(key=lambda a: a["album"].lower(), reverse=reverse)

    total = len(albums)
    start = (page - 1) * limit
    return {
        "albums": albums[start : start + limit],
        "total": total,
        "page": page,
        "pages": max(1, (total + limit - 1) // limit),
    }


@app.get("/api/duplicates")
async def list_duplicates(page: int = 1, limit: int = 20):
    groups = []
    for key, paths in db.duplicates.items():
        parts = key.split("|||")
        artist = parts[0] if len(parts) > 0 else ""
        album = parts[1] if len(parts) > 1 else ""
        title = parts[2] if len(parts) > 2 else ""
        tracks = [db.track_by_path.get(p, {"path": p, "status": "UNKNOWN"}) for p in paths]
        groups.append({"key": key, "artist": artist, "album": album, "title": title, "tracks": tracks})

    groups.sort(key=lambda g: g["artist"].lower())

    total = len(groups)
    start = (page - 1) * limit
    return {
        "groups": groups[start : start + limit],
        "total": total,
        "page": page,
        "pages": max(1, (total + limit - 1) // limit),
    }


@app.get("/api/issues")
async def list_issues():
    result: Dict[str, List] = {
        "no_tags": [],
        "errors": [],
        "missing_artist": [],
        "missing_album": [],
        "missing_title": [],
        "missing_track": [],
    }
    for t in db.tracks:
        if "no_tags" in t["issues"]:
            result["no_tags"].append(t)
        if "error" in t["issues"]:
            result["errors"].append(t)
        if "missing_artist" in t["issues"] and t["status"] != "NO_TAGS":
            result["missing_artist"].append(t)
        if "missing_album" in t["issues"] and t["status"] != "NO_TAGS":
            result["missing_album"].append(t)
        if "missing_title" in t["issues"] and t["status"] != "NO_TAGS":
            result["missing_title"].append(t)
        if "missing_track" in t["issues"] and t["status"] not in ("NO_TAGS", "ERROR"):
            result["missing_track"].append(t)

    return {k: {"count": len(v), "tracks": v[:100]} for k, v in result.items()}


@app.get("/api/tracks/tags")
async def get_track_tags(path: str):
    if not os.path.exists(path):
        raise HTTPException(404, f"File not found: {path}")
    try:
        return _read_tags(path)
    except Exception as e:
        raise HTTPException(500, str(e))


class TagUpdate(BaseModel):
    title: Optional[str] = None
    artist: Optional[str] = None
    albumartist: Optional[str] = None
    album: Optional[str] = None
    track_number: Optional[str] = None
    disc_number: Optional[str] = None


@app.patch("/api/tracks/tags")
async def update_track_tags(path: str, update: TagUpdate):
    if not os.path.exists(path):
        raise HTTPException(404, f"File not found: {path}")
    try:
        _write_tags(path, update)
        # Update in-memory cache
        if path in db.track_by_path:
            t = db.track_by_path[path]
            if update.artist is not None:
                t["artist"] = update.artist
            if update.album is not None:
                t["album"] = update.album
            if update.title is not None:
                t["title"] = update.title
            if update.track_number is not None:
                t["track_num"] = update.track_number
            t["issues"] = [i for i in t["issues"] if i not in
                           ("missing_artist", "missing_album", "missing_title", "missing_track")]
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/reload")
async def reload_data():
    try:
        db.load()
        return {"success": True, "total": len(db.tracks)}
    except Exception as e:
        raise HTTPException(500, str(e))


# ---------------------------------------------------------------------------
# Tag helpers
# ---------------------------------------------------------------------------

def _read_tags(path: str) -> Dict[str, Any]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        try:
            audio = ID3(path)
        except ID3NoHeaderError:
            return {}
        def gs(tag):
            v = audio.get(tag)
            return str(v) if v else ""
        return {
            "title": gs("TIT2"),
            "artist": gs("TPE1"),
            "albumartist": gs("TPE2"),
            "album": gs("TALB"),
            "track_number": gs("TRCK"),
            "disc_number": gs("TPOS"),
        }
    elif ext == ".m4a":
        audio = MP4(path)
        tags = audio.tags or {}
        def gm(key):
            v = tags.get(key)
            if not v:
                return ""
            val = v[0]
            if isinstance(val, tuple):
                return str(val[0])
            return str(val)
        return {
            "title": gm("©nam"),
            "artist": gm("©ART"),
            "albumartist": gm("aART"),
            "album": gm("©alb"),
            "track_number": gm("trkn"),
            "disc_number": gm("disk"),
        }
    return {}


def _write_tags(path: str, update: TagUpdate):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        try:
            audio = ID3(path)
        except ID3NoHeaderError:
            audio = ID3()

        if update.title is not None:
            audio["TIT2"] = TIT2(encoding=3, text=update.title)
        if update.artist is not None:
            audio["TPE1"] = TPE1(encoding=3, text=update.artist)
        if update.albumartist is not None:
            audio["TPE2"] = TPE2(encoding=3, text=update.albumartist)
        if update.album is not None:
            audio["TALB"] = TALB(encoding=3, text=update.album)
        if update.track_number is not None:
            audio["TRCK"] = TRCK(encoding=3, text=update.track_number)
        if update.disc_number is not None:
            audio["TPOS"] = TPOS(encoding=3, text=update.disc_number)
        audio.save(path)

    elif ext == ".m4a":
        audio = MP4(path)
        if audio.tags is None:
            audio.add_tags()
        tags = audio.tags
        if update.title is not None:
            tags["©nam"] = [update.title]
        if update.artist is not None:
            tags["©ART"] = [update.artist]
        if update.albumartist is not None:
            tags["aART"] = [update.albumartist]
        if update.album is not None:
            tags["©alb"] = [update.album]
        if update.track_number is not None:
            try:
                parts = update.track_number.split("/")
                num = int(parts[0])
                total = int(parts[1]) if len(parts) > 1 else 0
                tags["trkn"] = [(num, total)]
            except Exception:
                pass
        if update.disc_number is not None:
            try:
                parts = update.disc_number.split("/")
                num = int(parts[0])
                total = int(parts[1]) if len(parts) > 1 else 0
                tags["disk"] = [(num, total)]
            except Exception:
                pass
        audio.save()


# ---------------------------------------------------------------------------
# Serve built frontend
# ---------------------------------------------------------------------------

static_dir = Path(__file__).parent.parent / "frontend" / "dist"
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
