#!/usr/bin/env python3
"""
parse_export.py - detect, parse, and analyze a PERSONAL data export you
downloaded about yourself from Instagram, TikTok, Google (YouTube history),
Spotify, or Netflix.

Runs 100% offline. There are no network calls anywhere in this file and no
data ever leaves your machine. Point it at the .zip you downloaded (or an
already-extracted folder, or a single .json/.csv inside it).

It writes two things into the output folder (default: ./export-explorer-output):
  - report.json  -> normalized analytics (used for follow-up Q&A)
  - a short text summary is printed to the terminal

To also get the nice visual page, run render_report.py on report.json.

Usage:
    python -I parse_export.py <path-to-export> [--out <dir>] [--year YYYY]

The -I flag is recommended: it isolates the interpreter so nothing from the
export's folder can be imported. Paths are passed as arguments only.
"""
import argparse
import csv
import io
import json
import os
import re
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT_DIR = Path.home() / ".export-explorer" / "snapshots"


# ==========================================================================
# Loading
# ==========================================================================

def _read_zip(path):
    files = {}
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            try:
                files[name] = zf.read(name)
            except Exception:
                continue
    return files


def _read_dir(path):
    files = {}
    for p in path.rglob("*"):
        if p.is_file():
            try:
                files[str(p.relative_to(path)).replace(os.sep, "/")] = p.read_bytes()
            except Exception:
                continue
    return files


def load_files(path: Path):
    """Return {relative_name: raw_bytes} for every file we can see."""
    if path.is_dir():
        return _read_dir(path)
    suffix = path.suffix.lower()
    if suffix == ".zip":
        return _read_zip(path)
    # single file
    return {path.name: path.read_bytes()}


def _text(raw):
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


def _json(raw):
    try:
        return json.loads(_text(raw))
    except Exception:
        return None


# ==========================================================================
# Date / number helpers
# ==========================================================================

_DT_FORMATS = [
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %I:%M:%S %p",   # Netflix
    "%Y-%m-%d %I:%M %p",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %I:%M:%S %p",
    "%Y-%m-%d",
]


def parse_dt(value):
    if value is None:
        return None
    # unix epoch (Instagram/TikTok sometimes)
    if isinstance(value, (int, float)):
        try:
            v = float(value)
            if v > 1e12:  # ms
                v /= 1000.0
            return datetime.fromtimestamp(v, tz=timezone.utc)
        except Exception:
            return None
    s = str(value).strip()
    if not s:
        return None
    if s.isdigit() and len(s) >= 9:
        return parse_dt(int(s))
    s2 = s.replace("Z", "").split("+")[0].strip()
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(s if "%z" in fmt else s2, fmt)
        except Exception:
            continue
    # last resort: leading YYYY-MM-DD
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    return None


def parse_hms(value):
    """'HH:MM:SS' or 'MM:SS' -> seconds."""
    if value is None:
        return 0
    parts = str(value).strip().split(":")
    try:
        parts = [int(p) for p in parts]
    except Exception:
        return 0
    s = 0
    for p in parts:
        s = s * 60 + p
    return s


def human_minutes(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} min"
    h = minutes // 60
    m = minutes % 60
    if h < 24:
        return f"{h}h {m}m"
    d = h // 24
    h = h % 24
    return f"{d}d {h}h"


def human_hours(minutes):
    return round(minutes / 60.0, 1)


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# ==========================================================================
# Generic event aggregation
# ==========================================================================

def aggregate(events, weight_is_minutes=False, top=50):
    """events: list of dicts with keys ts(datetime|None), group(str), weight(float).
    Returns reusable aggregates."""
    by_month = defaultdict(float)
    by_weekday = [0.0] * 7
    by_hour = [0.0] * 24
    by_group = defaultdict(float)
    group_count = defaultdict(int)
    total = 0.0
    dated = 0
    first = last = None
    for e in events:
        w = e.get("weight", 1) or 0
        total += w
        g = e.get("group")
        if g is not None:
            by_group[g] += w
            group_count[g] += 1
        ts = e.get("ts")
        if ts:
            dated += 1
            first = ts if first is None or ts < first else first
            last = ts if last is None or ts > last else last
            by_month[ts.strftime("%Y-%m")] += w
            by_weekday[ts.weekday()] += w
            by_hour[ts.hour] += w
    months = sorted(by_month.items())
    top_groups = sorted(by_group.items(), key=lambda kv: kv[1], reverse=True)[:top]
    return {
        "total": total,
        "count": len(events),
        "dated": dated,
        "first": first.isoformat() if first else None,
        "last": last.isoformat() if last else None,
        "by_month": months,
        "by_weekday": by_weekday,
        "by_hour": by_hour,
        "top_groups": [{"name": n, "weight": w, "count": group_count[n]} for n, w in top_groups],
        "weight_is_minutes": weight_is_minutes,
    }


def filter_year(events, year):
    if not year:
        return events
    return [e for e in events if e.get("ts") and e["ts"].year == year]


def months_section(agg, title="Activity by month", unit=None):
    return {
        "title": title, "type": "timeline", "unit": unit,
        "items": [{"label": m, "value": round(v, 1)} for m, v in agg["by_month"]],
    }


def hours_section(agg):
    return {
        "title": "By hour of day", "type": "bars",
        "items": [{"label": f"{h:02d}", "value": round(agg['by_hour'][h], 1)} for h in range(24)],
    }


def weekday_section(agg):
    return {
        "title": "By day of week", "type": "bars",
        "items": [{"label": WEEKDAYS[i], "value": round(agg['by_weekday'][i], 1)} for i in range(7)],
    }


# ==========================================================================
# Source detection
# ==========================================================================

def detect_source(files):
    names = " ".join(files.keys()).lower()

    def has(*subs):
        return any(s in names for s in subs)

    if has("viewingactivity", "netflixviewing"):
        return "netflix"
    if has("streaminghistory", "streaming_history_audio", "streaming_history_music"):
        return "spotify"
    if has("watch-history", "myactivity", "my activity", "takeout") and has("youtube"):
        return "google_youtube"
    if has("followers_1.json", "following.json", "followers_and_following", "connections/followers"):
        return "instagram"
    if has("user_data_tiktok", "user_data.json") and (has("tiktok") or _looks_tiktok(files)):
        return "tiktok"

    # content sniffing fallbacks
    for name, raw in files.items():
        low = name.lower()
        if low.endswith(".csv"):
            head = _text(raw)[:500].lower()
            if "start time" in head and "duration" in head and "title" in head:
                return "netflix"
        if low.endswith(".json"):
            obj = _json(raw)
            if obj is None:
                continue
            txt = json.dumps(obj)[:3000].lower()
            if "msplayed" in txt or "ms_played" in txt or "master_metadata_track_name" in txt:
                return "spotify"
            if "titleurl" in txt and "youtube" in txt:
                return "google_youtube"
            if "relationships_following" in txt or "string_list_data" in txt:
                return "instagram"
            if "video browsing history" in txt or '"like list"' in txt or "diary" in txt and "tiktok" in txt:
                return "tiktok"
    if _looks_tiktok(files):
        return "tiktok"
    return "unknown"


def _looks_tiktok(files):
    for name, raw in files.items():
        if name.lower().endswith(".json"):
            obj = _json(raw)
            if isinstance(obj, dict) and ("Activity" in obj or "Video" in obj) and \
               any("Tik Tok" in k or "TikTok" in k or k in ("Activity", "Comment") for k in obj.keys()):
                # deeper check
                act = obj.get("Activity") or {}
                if isinstance(act, dict) and any("Video Browsing History" in k or "Like List" in k for k in act):
                    return True
    return False


# ==========================================================================
# SPOTIFY
# ==========================================================================

def analyze_spotify(files, year=None):
    events = []
    track_meta = {}
    for name, raw in files.items():
        if not name.lower().endswith(".json"):
            continue
        obj = _json(raw)
        if not isinstance(obj, list):
            continue
        for row in obj:
            if not isinstance(row, dict):
                continue
            ms = row.get("ms_played", row.get("msPlayed"))
            if ms is None:
                continue
            artist = row.get("master_metadata_album_artist_name") or row.get("artistName")
            track = row.get("master_metadata_track_name") or row.get("trackName")
            ts = parse_dt(row.get("ts") or row.get("endTime"))
            minutes = (ms or 0) / 60000.0
            if artist or track:
                events.append({"ts": ts, "group": artist or "Unknown artist",
                               "weight": minutes, "track": track})
                if track:
                    key = (track, artist)
                    m = track_meta.setdefault(key, {"minutes": 0.0, "plays": 0})
                    m["minutes"] += minutes
                    m["plays"] += 1

    events_all = events
    events = filter_year(events, year)
    agg = aggregate(events, weight_is_minutes=True)
    total_min = agg["total"]
    plays = sum(1 for e in events if (e["weight"] * 60000) > 30000)  # counted plays >30s

    top_tracks = sorted(track_meta.items(), key=lambda kv: kv[1]["minutes"], reverse=True)
    if year:
        # recompute per-year track table from filtered events
        tm = defaultdict(lambda: {"minutes": 0.0, "plays": 0})
        for e in events:
            if e.get("track"):
                k = (e["track"], e["group"])
                tm[k]["minutes"] += e["weight"]
                tm[k]["plays"] += 1
        top_tracks = sorted(tm.items(), key=lambda kv: kv[1]["minutes"], reverse=True)

    period_label = str(year) if year else "all time"
    unique_tracks = len({(e.get("track"), e["group"]) for e in events if e.get("track")})
    unique_artists = len({e["group"] for e in events})
    headline = [
        {"label": "Total listening", "value": f"{human_hours(total_min)} hrs", "sub": human_minutes(total_min)},
        {"label": "Tracks played", "value": f"{len(events):,}", "sub": f"{unique_tracks:,} unique"},
        {"label": "Artists", "value": f"{unique_artists:,}", "sub": "distinct"},
    ]
    if agg["by_hour"]:
        peak_hour = max(range(24), key=lambda h: agg["by_hour"][h])
        headline.append({"label": "Peak hour", "value": f"{peak_hour:02d}:00", "sub": "most listening"})

    sections = [
        {"title": "Top artists", "type": "ranked_bars", "unit": "time",
         "items": [{"label": g["name"], "value": round(g["weight"], 1),
                    "display": human_minutes(g["weight"]), "sub": f"{g['count']} plays"}
                   for g in agg["top_groups"][:20]]},
        {"title": "Top tracks", "type": "table",
         "columns": ["Track", "Artist", "Plays", "Time"],
         "rows": [[t[0][0], t[0][1] or "-", t[1]["plays"], human_minutes(t[1]["minutes"])]
                  for t in top_tracks[:25]]},
        months_section(agg, "Listening by month", unit="min"),
        hours_section(agg),
        weekday_section(agg),
    ]
    return _finish("spotify", "Spotify", period_label, headline, sections, agg,
                   notes=[] if events_all else ["No streaming history rows found."])


# ==========================================================================
# NETFLIX
# ==========================================================================

def _netflix_series(title):
    # "Show: Season 1: Episode 3" -> "Show"
    return title.split(":")[0].strip() if ":" in title else title.strip()


def analyze_netflix(files, year=None):
    events = []
    profiles = Counter()
    devices = Counter()
    for name, raw in files.items():
        if not name.lower().endswith(".csv"):
            continue
        head = _text(raw)[:300].lower()
        if "start time" not in head or "duration" not in head:
            continue
        reader = csv.DictReader(io.StringIO(_text(raw)))
        for row in reader:
            row = {(k or "").strip(): v for k, v in row.items()}
            title = row.get("Title", "")
            if not title:
                continue
            sup = (row.get("Supplemental Video Type") or "").strip()
            if sup:  # skip trailers/hooks/previews
                continue
            dur = parse_hms(row.get("Duration"))
            ts = parse_dt(row.get("Start Time"))
            minutes = dur / 60.0
            series = _netflix_series(title)
            events.append({"ts": ts, "group": series, "weight": minutes, "title": title})
            if row.get("Profile Name"):
                profiles[row["Profile Name"]] += 1
            if row.get("Device Type"):
                devices[row["Device Type"]] += 1

    events_all = events
    events = filter_year(events, year)
    agg = aggregate(events, weight_is_minutes=True)
    total_min = agg["total"]

    # biggest single day
    day_min = defaultdict(float)
    for e in events:
        if e["ts"]:
            day_min[e["ts"].date().isoformat()] += e["weight"]
    biggest_day = max(day_min.items(), key=lambda kv: kv[1]) if day_min else None

    period_label = str(year) if year else "all time"
    headline = [
        {"label": "Total watched", "value": f"{human_hours(total_min)} hrs", "sub": human_minutes(total_min)},
        {"label": "Plays", "value": f"{len(events):,}", "sub": "episodes/films"},
        {"label": "Titles", "value": f"{len({e['group'] for e in events}):,}", "sub": "distinct shows"},
    ]
    if biggest_day:
        headline.append({"label": "Biggest binge", "value": human_minutes(biggest_day[1]), "sub": biggest_day[0]})

    sections = [
        {"title": "Most watched (by time)", "type": "ranked_bars", "unit": "time",
         "items": [{"label": g["name"], "value": round(g["weight"], 1),
                    "display": human_minutes(g["weight"]), "sub": f"{g['count']} plays"}
                   for g in agg["top_groups"][:20]]},
        months_section(agg, "Watch time by month", unit="min"),
        weekday_section(agg),
        hours_section(agg),
    ]
    if profiles:
        sections.append({"title": "Profiles", "type": "table", "columns": ["Profile", "Plays"],
                         "rows": [[p, c] for p, c in profiles.most_common()]})
    if devices:
        sections.append({"title": "Top devices", "type": "table", "columns": ["Device", "Plays"],
                         "rows": [[d, c] for d, c in devices.most_common(10)]})
    return _finish("netflix", "Netflix", period_label, headline, sections, agg,
                   notes=[] if events_all else ["No ViewingActivity rows found."])


# ==========================================================================
# GOOGLE / YOUTUBE
# ==========================================================================

def analyze_google_youtube(files, year=None):
    events = []
    searches = []
    for name, raw in files.items():
        low = name.lower()
        if not low.endswith(".json"):
            continue
        obj = _json(raw)
        if not isinstance(obj, list):
            continue
        for row in obj:
            if not isinstance(row, dict):
                continue
            title = row.get("title", "")
            ts = parse_dt(row.get("time"))
            header = row.get("header", "")
            if title.lower().startswith("searched for "):
                searches.append(title[len("Searched for "):])
                continue
            if title.lower().startswith("watched "):
                channel = None
                subs = row.get("subtitles") or []
                if subs and isinstance(subs, list):
                    channel = subs[0].get("name")
                events.append({"ts": ts, "group": channel or "Unknown channel",
                               "weight": 1, "title": title[len("Watched "):]})
            elif header == "YouTube":
                events.append({"ts": ts, "group": "Unknown channel", "weight": 1,
                               "title": title})

    events_all = events
    events = filter_year(events, year)
    agg = aggregate(events)
    search_counts = Counter(searches)

    period_label = str(year) if year else "all time"
    headline = [
        {"label": "Videos watched", "value": f"{len(events):,}", "sub": "from history"},
        {"label": "Channels", "value": f"{len({e['group'] for e in events}):,}", "sub": "distinct"},
    ]
    if agg["by_hour"]:
        peak = max(range(24), key=lambda h: agg["by_hour"][h])
        headline.append({"label": "Peak hour", "value": f"{peak:02d}:00", "sub": "most watching"})
    if searches:
        headline.append({"label": "Searches", "value": f"{len(searches):,}", "sub": f"{len(search_counts):,} unique"})

    sections = [
        {"title": "Top channels", "type": "ranked_bars", "unit": "count",
         "items": [{"label": g["name"], "value": g["count"], "display": f"{g['count']} videos"}
                   for g in agg["top_groups"][:20]]},
        months_section(agg, "Videos watched by month"),
        weekday_section(agg),
        hours_section(agg),
    ]
    if search_counts:
        sections.append({"title": "Top searches", "type": "table", "columns": ["Search", "Times"],
                         "rows": [[s, c] for s, c in search_counts.most_common(25)]})
    return _finish("google_youtube", "YouTube (Google Takeout)", period_label, headline, sections, agg,
                   notes=[] if events_all else ["No watch-history entries found. Export YouTube history as JSON in Takeout."])


# ==========================================================================
# INSTAGRAM
# ==========================================================================

def _ig_values(obj):
    """Extract [{'name':..,'ts':..}] from Instagram's string_list_data shapes."""
    out = []

    def walk(node):
        if isinstance(node, dict):
            if "string_list_data" in node:
                for e in node["string_list_data"]:
                    out.append({"name": e.get("value"), "ts": parse_dt(e.get("timestamp"))})
            else:
                for v in node.values():
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(obj)
    return out


def analyze_instagram(files, year=None):
    followers = {}
    following = {}
    recently_unfollowed = []
    pending = []
    close_friends = []
    blocked = []
    follow_events = []

    for name, raw in files.items():
        low = name.lower()
        if not low.endswith(".json"):
            continue
        base = low.rsplit("/", 1)[-1]  # match on filename, not the folder path
        obj = _json(raw)
        if obj is None:
            continue
        if "follower" in base and "following" not in base:
            for e in _ig_values(obj):
                if e["name"]:
                    followers[e["name"]] = e["ts"]
        elif "following" in base and "unfollow" not in base:
            for e in _ig_values(obj):
                if e["name"]:
                    following[e["name"]] = e["ts"]
                    if e["ts"]:
                        follow_events.append({"ts": e["ts"], "group": "follow", "weight": 1})
        elif "recently_unfollowed" in low:
            recently_unfollowed = [e["name"] for e in _ig_values(obj) if e["name"]]
        elif "pending_follow" in low:
            pending = [e["name"] for e in _ig_values(obj) if e["name"]]
        elif "close_friends" in low:
            close_friends = [e["name"] for e in _ig_values(obj) if e["name"]]
        elif "blocked" in low:
            blocked = [e["name"] for e in _ig_values(obj) if e["name"]]

    fset, gset = set(followers), set(following)
    dont_follow_back = sorted(gset - fset)   # you follow them, they don't follow you
    fans = sorted(fset - gset)               # they follow you, you don't follow back
    mutuals = fset & gset

    notes = []
    # Snapshot diff to answer "who unfollowed me"
    lost, gained, prev_date = _instagram_snapshot_diff(fset)
    if prev_date:
        notes.append(f"Compared your followers against a snapshot saved on {prev_date}.")
    else:
        notes.append("Saved a snapshot of your current followers. Run this again later "
                     "with a fresh export to see exactly who unfollowed you since today.")

    agg = aggregate(filter_year(follow_events, year))

    headline = [
        {"label": "Followers", "value": f"{len(fset):,}"},
        {"label": "Following", "value": f"{len(gset):,}"},
        {"label": "Mutual", "value": f"{len(mutuals):,}", "sub": f"{round(len(mutuals)/len(fset)*100) if fset else 0}% of followers"},
        {"label": "Don't follow back", "value": f"{len(dont_follow_back):,}", "sub": "you follow, they don't"},
    ]

    sections = []
    if lost is not None:
        sections.append({"title": "Unfollowed you since last snapshot", "type": "list",
                         "empty": "Nobody — or this is your first snapshot.",
                         "items": [{"label": "@" + n} for n in lost[:200]]})
        sections.append({"title": "New followers since last snapshot", "type": "list",
                         "empty": "None yet.",
                         "items": [{"label": "@" + n} for n in gained[:200]]})
    if recently_unfollowed:
        sections.append({"title": "Accounts you recently unfollowed", "type": "list",
                         "items": [{"label": "@" + n} for n in recently_unfollowed[:200]]})
    sections.append({"title": "They don't follow you back", "type": "list",
                     "items": [{"label": "@" + n} for n in dont_follow_back[:300]]})
    sections.append({"title": "Fans (follow you, you don't follow back)", "type": "list",
                     "items": [{"label": "@" + n} for n in fans[:300]]})
    if follow_events:
        sections.append(months_section(agg, "When you followed accounts"))
    extra = []
    if pending:
        extra.append(f"{len(pending)} pending follow request(s) you sent")
    if close_friends:
        extra.append(f"{len(close_friends)} close friends")
    if blocked:
        extra.append(f"{len(blocked)} blocked accounts")
    if extra:
        sections.append({"title": "Also in your export", "type": "callouts",
                         "items": [{"label": x} for x in extra]})

    report = _finish("instagram", "Instagram", str(year) if year else "all time",
                     headline, sections, agg, notes=notes)
    report["detail"] = {
        "dont_follow_back": dont_follow_back,
        "fans": fans,
        "mutual_count": len(mutuals),
        "unfollowed_since_snapshot": lost or [],
        "new_since_snapshot": gained or [],
        "recently_unfollowed": recently_unfollowed,
    }
    return report


def _instagram_snapshot_diff(current_followers):
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    snap = SNAPSHOT_DIR / "instagram_followers.json"
    prev_set, prev_date = None, None
    if snap.exists():
        try:
            data = json.loads(snap.read_text(encoding="utf-8"))
            prev_set = set(data.get("followers", []))
            prev_date = data.get("date")
        except Exception:
            prev_set = None
    lost = gained = None
    if prev_set is not None:
        lost = sorted(prev_set - current_followers)
        gained = sorted(current_followers - prev_set)
    snap.write_text(json.dumps({
        "date": datetime.now(timezone.utc).date().isoformat(),
        "followers": sorted(current_followers),
    }), encoding="utf-8")
    return lost, gained, prev_date


# ==========================================================================
# TIKTOK
# ==========================================================================

def analyze_tiktok(files, year=None):
    data = None
    for name, raw in files.items():
        if name.lower().endswith(".json"):
            obj = _json(raw)
            if isinstance(obj, dict) and "Activity" in obj:
                data = obj
                break
            if isinstance(obj, dict):
                data = data or obj
    activity = (data or {}).get("Activity", {}) if isinstance(data, dict) else {}

    def rows(section_key, list_key):
        node = activity.get(section_key, {})
        if isinstance(node, dict):
            return node.get(list_key, []) or []
        return []

    watch = rows("Video Browsing History", "VideoList")
    likes = rows("Like List", "ItemFavoriteList")
    favs = rows("Favorite Videos", "FavoriteVideoList")
    following = rows("Following List", "Following")
    followers = rows("Follower List", "FansList")
    shares = rows("Share History", "ShareHistoryList")

    def to_events(lst):
        ev = []
        for r in lst:
            if isinstance(r, dict):
                ev.append({"ts": parse_dt(r.get("Date") or r.get("date")), "weight": 1})
        return ev

    watch_ev = filter_year(to_events(watch), year)
    agg = aggregate(watch_ev)

    headline = [
        {"label": "Videos watched", "value": f"{len(watch):,}", "sub": "browsing history"},
        {"label": "Likes given", "value": f"{len(likes):,}"},
        {"label": "Following", "value": f"{len(following):,}"},
        {"label": "Followers", "value": f"{len(followers):,}"},
    ]
    if agg["by_hour"] and agg["dated"]:
        peak = max(range(24), key=lambda h: agg["by_hour"][h])
        headline.append({"label": "Peak hour", "value": f"{peak:02d}:00", "sub": "most scrolling"})

    sections = []
    if watch_ev:
        sections.append(months_section(agg, "Videos watched by month"))
        sections.append(hours_section(agg))
        sections.append(weekday_section(agg))
    sections.append({"title": "Activity totals", "type": "callouts", "items": [
        {"label": f"{len(watch):,} videos watched"},
        {"label": f"{len(likes):,} videos liked"},
        {"label": f"{len(favs):,} videos favorited"},
        {"label": f"{len(shares):,} shares"},
    ]})
    notes = [] if watch else ["Could not find a Video Browsing History section — check that "
                              "you exported TikTok data as JSON (not HTML)."]
    return _finish("tiktok", "TikTok", str(year) if year else "all time",
                   headline, sections, agg, notes=notes)


# ==========================================================================
# Finish / anomalies / save
# ==========================================================================

def _anomalies(agg):
    series = agg.get("by_month", [])
    vals = [v for _, v in series]
    if len(vals) < 3:
        return []
    mean = statistics.mean(vals)
    stdev = statistics.pstdev(vals) or 1.0
    out = []
    for m, v in series:
        if abs(v - mean) > 2 * stdev:
            out.append({"month": m, "value": round(v, 1),
                        "type": "spike" if v > mean else "drop"})
    return out


def _finish(source, label, period_label, headline, sections, agg, notes=None):
    return {
        "schema": 1,
        "source": source,
        "source_label": label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period": {"label": period_label, "start": agg.get("first"), "end": agg.get("last")},
        "headline": headline,
        "sections": sections,
        "anomalies": _anomalies(agg),
        "notes": notes or [],
    }


def save_report(report, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "report.json"
    path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return path


def print_summary(report):
    print(f"\n=== {report['source_label']} — {report['period']['label']} ===\n")
    for h in report["headline"]:
        sub = f"  ({h['sub']})" if h.get("sub") else ""
        print(f"  {h['label']}: {h['value']}{sub}")
    for s in report["sections"]:
        print(f"\n> {s['title']}")
        if s["type"] in ("ranked_bars",):
            for it in s["items"][:8]:
                print(f"    {it['label']}: {it.get('display', it['value'])}")
        elif s["type"] == "table":
            for row in s["rows"][:8]:
                print("    " + " | ".join(str(c) for c in row))
        elif s["type"] == "list":
            items = s["items"]
            if not items and s.get("empty"):
                print(f"    {s['empty']}")
            for it in items[:12]:
                print(f"    {it['label']}")
            if len(items) > 12:
                print(f"    ... and {len(items) - 12} more")
        elif s["type"] == "callouts":
            for it in s["items"]:
                print(f"    - {it['label']}")
        elif s["type"] in ("timeline", "bars"):
            items = [it for it in s["items"] if it["value"]]
            if items:
                peak = max(items, key=lambda it: it["value"])
                print(f"    {len(items)} points · peak {peak['label']} ({peak['value']:,})")
            else:
                print("    (no dated activity)")
    if report["notes"]:
        print("\nNotes:")
        for n in report["notes"]:
            print(f"  * {n}")
    print()


ANALYZERS = {
    "spotify": analyze_spotify,
    "netflix": analyze_netflix,
    "google_youtube": analyze_google_youtube,
    "instagram": analyze_instagram,
    "tiktok": analyze_tiktok,
}


def main():
    ap = argparse.ArgumentParser(description="Analyze a personal data export locally.")
    ap.add_argument("path", help="Path to the export .zip, extracted folder, or a .json/.csv")
    ap.add_argument("--out", default="export-explorer-output", help="Output folder for report.json")
    ap.add_argument("--year", type=int, default=None, help="Limit analysis to one year, e.g. 2024")
    args = ap.parse_args()

    path = Path(args.path).resolve()
    if not path.exists():
        print(f"File not found: {path}")
        sys.exit(1)

    files = load_files(path)
    source = detect_source(files)
    print(f"Detected source: {source}  ({len(files)} file(s) read)")

    if source not in ANALYZERS:
        print("Could not confidently detect the source. Supported: Instagram, TikTok, "
              "Google/YouTube (Takeout), Spotify, Netflix.")
        print("Files seen:", ", ".join(list(files)[:15]))
        sys.exit(2)

    report = ANALYZERS[source](files, year=args.year)
    print_summary(report)
    out = save_report(report, args.out)
    print(f"Saved analytics to {out}")
    print("For the visual page, run:  python render_report.py \"%s\"" % out)


if __name__ == "__main__":
    main()
