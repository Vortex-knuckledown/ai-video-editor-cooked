#!/usr/bin/env python3
"""What people are watching on YouTube in a subject, from YouTube's own Data API with the user's free key.

    trends.py find "history explained" [--days 30] [--kind any|long|short] [--region US] [--json]
    trends.py popular [--region US] [--json]     # YouTube's own most-popular chart
    trends.py words VIDEO_ID_OR_LINK             # a video's captions as text, when YouTube gives them
    trends.py status                             # is a key saved (never prints it)
    trends.py demo                               # self-check against a pretend YouTube

An outlier is a video with far more views than its own channel usually gets: views divided by the median views of
that channel's other recent videos of the same kind. That ratio, not the raw count, says the idea worked.

The key is read from the YOUTUBE_API_KEY variable or the app's key file and sent only to googleapis.com, in a
header. Results are kept for a day so the same search costs nothing twice, and deleted after 30 days (YouTube's
rule for stored API data). Nothing here downloads a video or goes round a block: when YouTube refuses, it says so.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://www.googleapis.com/youtube/v3/"
FRESH = 24 * 3600          # a search is reused for a day
KEEP = 30 * 86400          # and deleted after 30 days
BASE_CHANNELS = 20         # channels whose usual views are looked up, a search
BASE_VIDEOS = 30           # a channel's newest uploads that make its usual
BASE_MIN = 4               # fewer other videos than this is no baseline
SHORT = 180                # seconds: a Short is at most 3 minutes
KINDS = ("any", "long", "short")
REGIONS = {"US": "United States", "GB": "United Kingdom", "IN": "India", "CA": "Canada", "AU": "Australia", "DE": "Germany",
           "FR": "France", "ES": "Spain", "BR": "Brazil", "MX": "Mexico", "JP": "Japan", "KR": "South Korea"}


class Refused(Exception):
    """YouTube said no, in words the user can act on."""


def home():
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    return Path(h) if h else Path.home() / ".ai-video-editor"


def key():
    """The user's YouTube Data API key, or None. Never printed."""
    v = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if v:
        return v
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    f = Path(h) / ".env" if h else Path.home() / ".config" / "creator-teardown" / ".env"
    try:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.startswith("YOUTUBE_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    except OSError:
        pass
    return None


def http(url, k):
    """(status, parsed body). The key goes in a header, never in the address."""
    req = urllib.request.Request(url, headers={"x-goog-api-key": k, "Accept": "application/json", "User-Agent": "framewise"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "replace") or "{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 0, {"error": {"message": str(e)}}


WHY = {"quotaExceeded": "Today's free YouTube allowance is used up. It starts again at midnight Pacific time.",
       "dailyLimitExceeded": "Today's free YouTube allowance is used up. It starts again at midnight Pacific time.",
       "rateLimitExceeded": "YouTube asked to slow down. Try again in a minute.",
       "accessNotConfigured": "The key is real, but YouTube Data API v3 is not turned on for its Google project. Turn it on in Google Cloud, then try again.",
       "keyInvalid": "YouTube did not accept the key. Paste it again in Settings.",
       "badRequest": "YouTube did not accept the key. Paste it again in Settings.",
       "forbidden": "YouTube refused this request for this key."}


def call(path, params, k, get=None, used=None):
    code, body = (get or http)(API + path + "?" + urllib.parse.urlencode({a: b for a, b in params.items() if b not in (None, "")}), k)
    if used is not None:
        used[0] += 100 if path == "search" else 1      # the older, dearer price of a search, so the count never flatters
    if code == 200:
        return body
    err = body.get("error") or {} if isinstance(body, dict) else {}
    reason = ((err.get("errors") or [{}])[0].get("reason") or "")
    if not reason and "SERVICE_DISABLED" in json.dumps(err):
        reason = "accessNotConfigured"
    if code == 0:
        raise Refused("No connection to YouTube. Check the internet and try again.")
    if code == 400 and "API key" in str(err.get("message")):
        reason = "keyInvalid"
    raise Refused(WHY.get(reason) or f"YouTube answered {code}: {str(err.get('message') or reason or 'no reason given')[:160]}")


def secs(iso):
    """PT1H2M3S -> 3723."""
    m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def when(stamp):
    try:
        return time.mktime(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except (ValueError, TypeError):
        return 0


def chunks(seq, n=50):
    seq = list(seq)
    return [seq[i:i + n] for i in range(0, len(seq), n)]


def videos(ids, k, get, used):
    """id -> {title, channel, channel_id, views, at, secs}, for videos that show their views."""
    out = {}
    for part in chunks(dict.fromkeys(ids)):
        for it in call("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(part), "maxResults": 50}, k, get, used).get("items", []):
            sn, st = it.get("snippet") or {}, it.get("statistics") or {}
            if "viewCount" not in st or sn.get("liveBroadcastContent") in ("live", "upcoming"):
                continue
            out[it["id"]] = {"id": it["id"], "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""), "channel_id": sn.get("channelId", ""),
                             "views": int(st["viewCount"]), "at": when(sn.get("publishedAt")), "secs": secs((it.get("contentDetails") or {}).get("duration"))}
    return out


def is_short(v):
    return 0 < v["secs"] <= SHORT


def score(rows, base, now):
    """Each row gets its channel's usual views (the median of that channel's other videos of the same kind) and how
    many times over it this video is. Best first; a video with no baseline comes after those with one."""
    for r in rows:
        others = [b["views"] for b in base.get(r["channel_id"], []) if b["id"] != r["id"] and is_short(b) == is_short(r)]
        if len(others) < BASE_MIN:
            others = [b["views"] for b in base.get(r["channel_id"], []) if b["id"] != r["id"]]
        r["usual"] = round(statistics.median(others)) if len(others) >= BASE_MIN else None
        r["times"] = round(r["views"] / max(r["usual"], 1), 1) if r["usual"] is not None else None
        r["days"] = max(1, round((now - r["at"]) / 86400)) if r["at"] else None
        r["per_day"] = round(r["views"] / r["days"]) if r["days"] else None
        r["per_sub"] = round(r["views"] / r["subs"], 2) if r.get("subs") else None
    return sorted(rows, key=lambda r: (r["times"] is not None, r["times"] or 0, r["per_sub"] or 0, r["views"]), reverse=True)


def cache_file(*parts):
    return home() / "trends" / (hashlib.sha1("|".join(str(p).lower().strip() for p in parts).encode("utf-8")).hexdigest()[:16] + ".json")


def cached(f, now=None):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if (now or time.time()) - d.get("at", 0) < FRESH else None
    except (OSError, ValueError):
        return None


def keep(f, d):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding="utf-8")
    for old in f.parent.glob("*.json"):       # YouTube's rule: nothing from its API is held past 30 days
        try:
            if time.time() - old.stat().st_mtime > KEEP:
                old.unlink()
        except OSError:
            pass
    return d


def find(q, days=30, kind="any", region="US", k=None, get=None, now=None, fresh=False, say=None):
    """The outliers in a subject: videos published in the last `days` that did far better than their channel's usual."""
    q = re.sub(r"\s+", " ", str(q or "")).strip()[:120]
    kind, region = kind if kind in KINDS else "any", region if region in REGIONS else "US"
    days = min(365, max(1, int(days or 30)))
    if len(q) < 2:
        raise Refused("Say what subject to look in first.")
    f = cache_file("find", q, days, kind, region)
    if not fresh and cached(f, now):
        return dict(cached(f, now), cached=True)
    k = k or key()
    if not k:
        raise Refused("Add your free YouTube key in Settings first.")
    now, used, say = now or time.time(), [0], say or (lambda t: None)
    after = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - days * 86400))
    say("Searching YouTube")
    ids = []
    for dur in {"any": ["any"], "short": ["short"], "long": ["medium", "long"]}[kind]:
        got = call("search", {"part": "id", "type": "video", "q": q, "order": "viewCount", "publishedAfter": after, "maxResults": 50,
                              "regionCode": region, "videoDuration": dur, "safeSearch": "moderate"}, k, get, used)
        ids += [(it.get("id") or {}).get("videoId") for it in got.get("items", [])]
    vids = videos([i for i in ids if i], k, get, used)
    rows = [v for v in vids.values() if (kind == "any") or (kind == "short") == is_short(v)]
    say("Reading each channel's usual views")
    top = sorted(rows, key=lambda v: v["views"], reverse=True)
    chans = list(dict.fromkeys(v["channel_id"] for v in top if v["channel_id"]))
    info = {}
    for part in chunks(chans):
        for it in call("channels", {"part": "statistics,contentDetails", "id": ",".join(part), "maxResults": 50}, k, get, used).get("items", []):
            st = it.get("statistics") or {}
            info[it["id"]] = {"subs": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount") or 0) or None,
                              "uploads": ((it.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")}
    base, want = {}, {}
    for c in chans[:BASE_CHANNELS]:
        up = (info.get(c) or {}).get("uploads")
        if not up:
            continue
        try:
            got = call("playlistItems", {"part": "contentDetails", "playlistId": up, "maxResults": BASE_VIDEOS}, k, get, used)
        except Refused as e:
            if "allowance" in str(e) or "connection" in str(e):
                raise
            continue                                  # a channel with no public uploads list
        want[c] = [(it.get("contentDetails") or {}).get("videoId") for it in got.get("items", [])]
    theirs = videos([i for v in want.values() for i in v if i], k, get, used)
    for c, vs in want.items():
        base[c] = [theirs[i] for i in vs if i in theirs]
    for r in rows:
        r["subs"] = (info.get(r["channel_id"]) or {}).get("subs")
    rows = score(rows, base, now)[:30]
    for r in rows:
        r.pop("channel_id", None)
    return keep(f, {"q": q, "days": days, "kind": kind, "region": region, "at": round(now), "units": used[0], "rows": rows})


def popular(region="US", k=None, get=None, now=None, fresh=False):
    """YouTube's own most-popular chart for a country, fastest first (views a day)."""
    region = region if region in REGIONS else "US"
    f = cache_file("popular", region)
    if not fresh and cached(f, now):
        return dict(cached(f, now), cached=True)
    k = k or key()
    if not k:
        raise Refused("Add your free YouTube key in Settings first.")
    now, used = now or time.time(), [0]
    got = call("videos", {"part": "snippet,statistics,contentDetails", "chart": "mostPopular", "regionCode": region, "maxResults": 50}, k, get, used)
    rows = []
    for it in got.get("items", []):
        sn, st = it.get("snippet") or {}, it.get("statistics") or {}
        if "viewCount" not in st:
            continue
        rows.append({"id": it["id"], "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""), "channel_id": "", "views": int(st["viewCount"]),
                     "at": when(sn.get("publishedAt")), "secs": secs((it.get("contentDetails") or {}).get("duration"))})
    rows = sorted(score(rows, {}, now), key=lambda r: r["per_day"] or 0, reverse=True)[:30]
    for r in rows:
        r.pop("channel_id", None)
    return keep(f, {"popular": True, "region": region, "at": round(now), "units": used[0], "rows": rows})


def n(v):
    """2400000 -> 2.4M."""
    for cut, s in ((10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "K")):
        if v >= cut:
            t = f"{v / cut:.1f}".rstrip("0").rstrip(".")
            return t + s
    return str(v)


def says(r):
    """One row as evidence a topic can carry: 'Fern: Why the Titanic's builder... (2.4M views, 8x its usual)'."""
    title = r["title"] if len(r["title"]) <= 70 else r["title"][:67].rsplit(" ", 1)[0] + "…"
    extra = f", {r['times']:g}x its usual" if r.get("times") and r["times"] >= 1.5 else ""
    return f"{r['channel']}: {title} ({n(r['views'])} views{extra})"


def video_id(text):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", text or "") or re.match(r"^([A-Za-z0-9_-]{11})$", (text or "").strip())
    return m.group(1) if m else None


def vtt_text(vtt):
    """A captions file as plain sentences: no timings, no tags, no line said twice (auto captions repeat as they roll)."""
    out = []
    for line in vtt.splitlines():
        line = re.sub(r"<[^>]+>", "", line).strip()
        if not line or "-->" in line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or line.isdigit():
            continue
        if not out or out[-1] != line:
            out.append(line)
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def words(video, run=None):
    """A video's captions as text. Asks once; a refusal is reported, never worked round."""
    vid = video_id(video)
    if not vid:
        raise Refused("That is not a YouTube video link.")
    exe = shutil.which("yt-dlp")
    if not exe and not run:
        raise Refused("yt-dlp is not installed, so captions cannot be read here.")
    with tempfile.TemporaryDirectory() as d:
        cmd = [exe or "yt-dlp", "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "en.*,en", "--sub-format", "vtt",
               "--no-playlist", "-o", str(Path(d) / "%(id)s"), "https://www.youtube.com/watch?v=" + vid]
        p = (run or (lambda c: subprocess.run(c, capture_output=True, text=True, timeout=120)))(cmd)
        files = sorted(Path(d).glob("*.vtt"))
        if not files:
            why = (getattr(p, "stderr", "") or "").strip().splitlines()[-1:] or ["no captions on this video"]
            raise Refused("YouTube did not give the captions: " + why[0][:160] + ". Do not retry or go round it; use the title and the page instead.")
        return vtt_text(files[0].read_text(encoding="utf-8", errors="replace"))


def show(d):
    head = f"Most popular in {REGIONS[d['region']]}" if d.get("popular") else f"“{d['q']}”, last {d['days']} days, {d['kind']} length, {REGIONS[d['region']]}"
    print(head + (" (kept from earlier today)" if d.get("cached") else f" (about {d['units']} of the day's 10,000 units)"))
    for i, r in enumerate(d["rows"], 1):
        usual = f"{r['times']:g}x its channel's usual {n(r['usual'])}" if r.get("times") is not None else "no usual to compare"
        print(f"{i:>2}. {says(r)}\n    {usual} · {n(r['per_day'] or 0)} a day · {r['secs'] // 60}:{r['secs'] % 60:02d} · https://youtu.be/{r['id']}")
    if not d["rows"]:
        print("Nothing found. Try a broader subject or a longer window.")


def demo():
    now = 1_800_000_000.0
    iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago * 86400))   # noqa: E731
    vid = lambda i, ch, views, ago=5, dur="PT8M": {"id": i, "snippet": {"title": "T " + i, "channelTitle": "Chan " + ch, "channelId": ch, "publishedAt": iso(ago)},   # noqa: E731
                                                   "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": dur}}
    lib = {"hit00000001": vid("hit00000001", "small", 900_000), "big00000001": vid("big00000001", "giant", 5_000_000),
           "shrt0000001": vid("shrt0000001", "small", 400_000, dur="PT45S"), "hid00000001": {"id": "hid00000001", "snippet": {"channelId": "x"}, "statistics": {}},
           "lone0000001": vid("lone0000001", "new", 50_000)}
    for j in range(8):
        lib[f"s{j:010d}"] = vid(f"s{j:010d}", "small", 20_000 + j * 1000, 20 + j)
        lib[f"g{j:010d}"] = vid(f"g{j:010d}", "giant", 4_000_000 + j * 100_000, 20 + j)
    for j in range(5):
        lib[f"q{j:010d}"] = vid(f"q{j:010d}", "small", 300_000 + j * 10_000, 9 + j, "PT30S")
    calls, mode = [], {"fail": None}

    def fake(url, k):
        assert k == "AIzaTEST" and "AIzaTEST" not in url, "the key belongs in the header"
        u = urllib.parse.urlparse(url)
        p, q = u.path.rsplit("/", 1)[1], dict(urllib.parse.parse_qsl(u.query))
        calls.append(p)
        if mode["fail"]:
            return 403, {"error": {"errors": [{"reason": mode["fail"]}], "message": "no"}}
        if p == "search":
            assert q["order"] == "viewCount" and q["type"] == "video" and q["publishedAfter"].endswith("Z")
            ids = ["shrt0000001"] if q["videoDuration"] == "short" else ["hit00000001", "big00000001", "hid00000001", "lone0000001"] + (["shrt0000001"] if q["videoDuration"] == "any" else [])
            return 200, {"items": [{"id": {"videoId": i}} for i in ids] if q["videoDuration"] != "long" else {"items": []}.get("items")}
        if p == "videos" and q.get("chart"):
            return 200, {"items": [lib["big00000001"], lib["hit00000001"]]}
        if p == "videos":
            return 200, {"items": [lib[i] for i in q["id"].split(",") if i in lib]}
        if p == "channels":
            return 200, {"items": [{"id": c, "statistics": {"subscriberCount": {"small": "30000", "giant": "9000000", "new": "100"}[c]},
                                    "contentDetails": {"relatedPlaylists": {"uploads": "UU" + c}}} for c in q["id"].split(",") if c in ("small", "giant", "new")]}
        if p == "playlistItems":
            c = q["playlistId"][2:]
            pre = {"small": "sq", "giant": "g", "new": ""}[c]
            ids = [i for i in lib if i[0] in pre and i[1:].isdigit()] + [i for i, v in lib.items() if v.get("snippet", {}).get("channelId") == c and not i[1:].isdigit()]
            return 200, {"items": [{"contentDetails": {"videoId": i}} for i in ids]}
        raise AssertionError(p)

    with tempfile.TemporaryDirectory() as d:
        os.environ["AI_EDITOR_HOME"] = d
        os.environ.pop("YOUTUBE_API_KEY", None)
        assert key() is None
        try:
            find("history explained", get=fake, now=now)
            raise AssertionError("no key must stop it")
        except Refused as e:
            assert "Settings" in str(e)
        (Path(d) / ".env").write_text("GEMINI_API_KEY=AIzaOTHER\nYOUTUBE_API_KEY=AIzaTEST\n", encoding="utf-8")
        assert key() == "AIzaTEST"
        said = []
        r = find("History  explained", get=fake, now=now, say=said.append)
        rows = r["rows"]
        assert [x["id"] for x in rows[:2]] == ["hit00000001", "shrt0000001"], [x["id"] for x in rows]   # the small channel's hit beats the giant's usual day
        hit, shrt, big, lone = (next(x for x in rows if x["id"] == i) for i in ("hit00000001", "shrt0000001", "big00000001", "lone0000001"))
        assert hit["usual"] == 23500 and hit["times"] == 38.3 and hit["days"] == 5 and hit["per_day"] == 180000 and hit["subs"] == 30000
        assert shrt["usual"] == 320000 and shrt["times"] == 1.2          # a Short is measured against the channel's Shorts
        assert big["times"] == 1.1 and lone["times"] is None and rows[-1]["id"] == "lone0000001"
        assert "hid00000001" not in [x["id"] for x in rows] and "channel_id" not in hit
        assert said == ["Searching YouTube", "Reading each channel's usual views"] and r["units"] == 100 + 1 + 1 + 3 + 1, r["units"]
        assert says(hit) == "Chan small: T hit00000001 (900K views, 38.3x its usual)" and says(big) == "Chan giant: T big00000001 (5M views)"
        k0 = len(calls)
        again = find("history explained", get=fake, now=now + 3600)      # same search, same day: nothing is asked
        assert again["cached"] and len(calls) == k0 and again["rows"] == rows
        assert not find("history explained", get=fake, now=now + FRESH + 5).get("cached")
        assert [x["id"] for x in find("history explained", kind="short", get=fake, now=now)["rows"]] == ["shrt0000001"]
        assert "shrt0000001" not in [x["id"] for x in find("history explained", kind="long", get=fake, now=now)["rows"]]
        p = popular("GB", get=fake, now=now)
        assert p["popular"] and p["region"] == "GB" and [x["id"] for x in p["rows"]] == ["big00000001", "hit00000001"] and p["units"] == 1
        for reason, word in (("quotaExceeded", "allowance"), ("accessNotConfigured", "turned on"), ("keyInvalid", "Paste it again")):
            mode["fail"] = reason
            try:
                find("something new " + reason, get=fake, now=now)
                raise AssertionError(reason)
            except Refused as e:
                assert word in str(e), str(e)
        mode["fail"] = None
        old = Path(d) / "trends" / "old.json"
        old.write_text("{}", encoding="utf-8")
        os.utime(old, (time.time() - KEEP - 60,) * 2)
        find("another subject", get=fake, now=now)
        assert not old.exists()                                           # held no longer than 30 days
        try:
            find("x", get=fake)
            raise AssertionError("a subject is needed")
        except Refused:
            pass
    assert secs("PT1H2M3S") == 3723 and secs("PT45S") == 45 and secs("P1DT1S") == 86401 and secs("") == 0
    assert n(2_400_000) == "2.4M" and n(5_000_000) == "5M" and n(950) == "950" and n(23_500) == "23.5K"
    assert video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3") == "dQw4w9WgXcQ" and video_id("https://youtube.com/shorts/abcdefghijk") == "abcdefghijk" and not video_id("hello")
    vtt = "WEBVTT\nKind: captions\n\n00:00:00.000 --> 00:00:02.000\nthe fire <c>began</c>\n\n00:00:02.000 --> 00:00:04.000\nthe fire began\nin a bakery\n"
    assert vtt_text(vtt) == "the fire began in a bakery"

    def ran(cmd):
        assert "--skip-download" in cmd
        Path(cmd[cmd.index("-o") + 1].replace("%(id)s", "dQw4w9WgXcQ") + ".en.vtt").write_text(vtt, encoding="utf-8")
    assert words("dQw4w9WgXcQ", run=ran) == "the fire began in a bakery"
    try:
        words("dQw4w9WgXcQ", run=lambda c: argparse.Namespace(stderr="ERROR: Sign in to confirm you're not a bot"))
        raise AssertionError("a block must be reported")
    except Refused as e:
        assert "not a bot" in str(e) and "Do not retry" in str(e)
    print("trends demo ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("q")
    f.add_argument("--days", type=int, default=30)
    f.add_argument("--kind", choices=KINDS, default="any")
    p = sub.add_parser("popular")
    for s in (f, p):
        s.add_argument("--region", default="US")
        s.add_argument("--json", action="store_true")
        s.add_argument("--fresh", action="store_true")
    sub.add_parser("words").add_argument("video")
    sub.add_parser("status")
    sub.add_parser("demo")
    a = ap.parse_args()
    try:
        if a.cmd == "demo":
            return demo()
        if a.cmd == "status":
            print("YouTube key: saved" if key() else "YouTube key: none. The user adds a free one in Settings, Connections.")
            return 0 if key() else 1
        if a.cmd == "words":
            print(words(a.video))
            return 0
        d = find(a.q, a.days, a.kind, a.region.upper(), fresh=a.fresh) if a.cmd == "find" else popular(a.region.upper(), fresh=a.fresh)
        print(json.dumps(d, indent=1)) if a.json else show(d)
        return 0
    except Refused as e:
        print("FAIL: " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
