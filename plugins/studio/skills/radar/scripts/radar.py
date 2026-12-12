"""Radar: what is new this month for making videos with Claude. Three public sources, no key and no sign-in:

- GitHub's search: projects created in the last 30 days about video skills, motion graphics, thumbnails and YouTube
  tooling, by stars.
- Hugging Face: the models trending now for video, pictures, speech and music, with their licence.
- Hacker News (Algolia's search): the tools people launched there ("Show HN") in the last 30 days whose title is
  about video, animation, thumbnails or YouTube.

Only names, numbers, descriptions and links are read. Nothing is downloaded, installed or run. A refresh is at most
once every six hours unless asked for; the list is kept in ~/.ai-video-editor/radar/radar.json with what the user
kept and which items were there last time, so a new one is marked new.

    python3 radar.py refresh [--force]    fetch and print the list
    python3 radar.py list                 print what is saved
    python3 radar.py keep ID | drop ID    keep one for later, or let it go
    python3 radar.py demo                 the self-check, no network
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

AGE = 6 * 3600            # a refresh sooner than this returns what is saved
GH_DAYS, HN_DAYS = 30, 30
# six searches a refresh: GitHub allows ten a minute without an account
GH = [("skills", 'claude skill video in:name,description,topics'),
      ("motion", 'remotion in:name,description,topics'),
      ("motion", 'motion graphics agent in:name,description'),
      ("youtube", 'youtube automation agent in:name,description'),
      ("youtube", 'thumbnail generator ai in:name,description'),
      ("youtube", 'video editing agent in:name,description')]
GH_MIN = 25               # stars, for a project a month old or less
# GitHub's search is loose ("remotion" finds remote desktops): a project stays only when its own words are about making video
ABOUT = re.compile(r"\b(videos?|animat\w+|motion|remotion|manim|hyperframes|thumbnails?|youtube|shorts|reels?|captions?|subtitles?|explainers?|voiceover|sfx|sound effects?|storyboards?|b-roll|footage|film\w*)\b", re.I)
HF = [("text-to-video", "Video from text"), ("image-to-video", "Video from a picture"), ("text-to-image", "Pictures"),
      ("text-to-speech", "Voice"), ("text-to-audio", "Music and sound")]
HN = ["video", "animation", "motion graphics", "thumbnail", "YouTube", "subtitles", "Remotion", "video editor"]
HN_MIN = 10               # points
ADULT = re.compile(r"uncensored|nsfw|eros|porn|nude", re.I)                                      # not for this page
OPEN = ("mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "cc0-1.0", "unlicense", "mpl-2.0", "openrail", "openrail++", "creativeml-openrail-m")
TEAM = ("agpl-3.0", "gpl-3.0", "gpl-2.0", "lgpl-3.0", "cc-by-4.0", "cc-by-sa-4.0")
KIND = {"repo": "Projects", "model": "Models", "talk": "Launched"}


class Refused(Exception):
    """A source said no, in words for the user."""


def home():
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    return (Path(h) if h else Path.home() / ".ai-video-editor") / "radar"


def file():
    return home() / "radar.json"


def load():
    try:
        d = json.loads(file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"at": d.get("at") or 0, "rows": d.get("rows") or [], "kept": d.get("kept") or {}, "seen": d.get("seen") or [], "missed": d.get("missed") or []}


def save(d):
    home().mkdir(parents=True, exist_ok=True)
    tmp = file().with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    tmp.replace(file())


def http(url):
    req = urllib.request.Request(url, headers={"User-Agent": "framewise-radar/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:   # noqa: S310  (three fixed https hosts)
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise Refused(f"{urllib.parse.urlsplit(url).hostname} answered {e.code}" + (": too many requests for now, try again in a few minutes" if e.code in (403, 429) else "")) from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise Refused(f"{urllib.parse.urlsplit(url).hostname} could not be reached ({getattr(e, 'reason', e)})") from None


def clean(s, n=200):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def use_of(licence):
    """What a licence lets this team do, in a few words."""
    k = str(licence or "").lower()
    if not k or k in ("none", "noassertion", "other", "unknown"):
        return "No licence given: read only"
    if k in OPEN:
        return "Free to use"
    if k in TEAM or "gpl" in k:
        return "Inside the team only"
    if "nc" in k or "noncommercial" in k or "non-commercial" in k:
        return "Not for paid work"
    return "Check its terms"


def day(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def github(get, now):
    since, out = day(now - GH_DAYS * 86400), {}
    for topic, q in GH:
        u = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": f"{q} created:>{since} stars:>={GH_MIN}", "sort": "stars", "order": "desc", "per_page": 12})
        for x in (get(u).get("items") or []):
            name = str(x.get("full_name") or "")
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or x.get("fork") or x.get("archived"):
                continue
            if not ABOUT.search(f'{name.replace("-", " ").replace("/", " ")} {x.get("description") or ""} {" ".join(x.get("topics") or [])}'):
                continue
            lic = ((x.get("license") or {}).get("spdx_id") or "none")
            out.setdefault("gh:" + name.lower(), {"id": "gh:" + name.lower(), "kind": "repo", "topic": topic, "name": name, "what": clean(x.get("description")),
                                                   "url": "https://github.com/" + name, "n": int(x.get("stargazers_count") or 0), "unit": "stars",
                                                   "licence": lic, "use": use_of(lic), "born": str(x.get("created_at") or "")[:10]})
    return sorted(out.values(), key=lambda r: -r["n"])[:30]


def models(get, now):
    out = {}
    for tag, label in HF:
        u = "https://huggingface.co/api/models?" + urllib.parse.urlencode({"pipeline_tag": tag, "sort": "trendingScore", "direction": -1, "limit": 6})
        for x in (get(u) or []):
            name = str(x.get("id") or "")
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or ADULT.search(name):
                continue
            lic = next((t.split(":", 1)[1] for t in (x.get("tags") or []) if str(t).startswith("license:")), "none")
            out.setdefault("hf:" + name.lower(), {"id": "hf:" + name.lower(), "kind": "model", "topic": label, "name": name, "what": label,
                                                   "url": "https://huggingface.co/" + name, "n": int(x.get("likes") or 0), "unit": "likes",
                                                   "licence": lic, "use": use_of(lic), "born": str(x.get("createdAt") or "")[:10]})
    return list(out.values())


def talk(get, now):
    since, out = int(now - HN_DAYS * 86400), {}
    for q in HN:
        u = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode({"query": q, "tags": "show_hn", "restrictSearchableAttributes": "title",
                                                                              "numericFilters": f"created_at_i>{since},points>{HN_MIN}", "hitsPerPage": 8})
        for x in (get(u).get("hits") or []):
            i = str(x.get("objectID") or "")
            if not i.isdigit() or not x.get("title") or not ABOUT.search(x["title"]):
                continue
            out.setdefault("hn:" + i, {"id": "hn:" + i, "kind": "talk", "topic": q, "name": clean(re.sub(r"^Show HN:\s*", "", x["title"]), 140), "what": "",
                                       "url": "https://news.ycombinator.com/item?id=" + i, "n": int(x.get("points") or 0), "unit": "points",
                                       "licence": "", "use": "", "born": day(int(x.get("created_at_i") or now))})
    return sorted(out.values(), key=lambda r: -r["n"])[:15]


def refresh(force=False, get=http, now=None, say=None):
    """The list, fetched when it is older than six hours (or `force`). A source that says no is named in `missed` and
    its rows from last time are kept, so one refusal never empties the page."""
    now = now or time.time()
    d = load()
    if not force and d["rows"] and now - d["at"] < AGE:
        return view(d)
    old = {r["id"]: r for r in d["rows"]}
    rows, missed = [], []
    for kind, label, fn in (("repo", "GitHub", github), ("model", "Hugging Face", models), ("talk", "Hacker News", talk)):
        if say:
            say(f"Asking {label}")
        try:
            rows += fn(get, now)
        except Refused as e:
            missed.append(str(e))
            rows += [r for r in d["rows"] if r["kind"] == kind]
    if not rows:
        raise Refused(missed[0] if missed else "Nothing came back.")
    first = not d["rows"]
    for r in rows:
        r["new"] = not first and r["id"] not in old and r["id"] not in d["seen"]
    seen = sorted(set(d["seen"]) | set(old))[-2000:]
    d.update(at=int(now), rows=rows, seen=seen, missed=missed)
    save(d)
    return view(d)


def view(d=None):
    d = d or load()
    rows = [{**r, "kept": r["id"] in d["kept"]} for r in d["rows"]]
    have = {r["id"] for r in rows}
    rows += [{**r, "kept": True, "new": False, "gone": True} for i, r in d["kept"].items() if i not in have]   # kept, no longer on the lists
    return {"at": d["at"], "rows": rows, "missed": d["missed"], "new": sum(1 for r in rows if r.get("new")), "kept": sum(1 for r in rows if r["kept"])}


def keep(i, on=True):
    d = load()
    row = next((r for r in d["rows"] if r["id"] == i), None) or d["kept"].get(i)
    if not row:
        return False
    if on:
        d["kept"][i] = {k: v for k, v in row.items() if k not in ("new", "kept", "gone")}
    else:
        d["kept"].pop(i, None)
    save(d)
    return True


def line(r):
    return f'{"NEW " if r.get("new") else "    "}{"* " if r.get("kept") else "  "}{r["name"]}  ({r["n"]} {r["unit"]}{", " + r["licence"] if r["licence"] else ""})  {r["url"]}' + (f'\n        {r["what"]}' if r["what"] and r["kind"] == "repo" else "")


def show(v):
    for kind, label in KIND.items():
        rows = [r for r in v["rows"] if r["kind"] == kind]
        if rows:
            print(f"\n{label}")
            for r in rows:
                print(line(r))
    for m in v["missed"]:
        print(f"MISSED {m}")


def demo():
    import tempfile
    os.environ["AI_EDITOR_HOME"] = tempfile.mkdtemp()
    t0 = 1_800_000_000
    box = {"stars": 90, "extra": False, "gh_down": False}

    def get(u):
        if "api.github.com" in u:
            if box["gh_down"]:
                raise Refused("api.github.com answered 403: too many requests for now, try again in a few minutes")
            assert "created%3A%3E" + day(t0 - 30 * 86400) in u, u
            items = [{"full_name": "maker/shot-cards", "description": "Shot  recipes\nfor video", "stargazers_count": box["stars"], "license": {"spdx_id": "MIT"}, "created_at": "2027-01-01T00:00:00Z"},
                     {"full_name": "maker/a-fork", "fork": True, "stargazers_count": 999}, {"full_name": "far/remote-desktop", "description": "Low latency remote desktop", "stargazers_count": 9999}, {"full_name": "bad name/x", "stargazers_count": 5}]
            if box["extra"]:
                items.append({"full_name": "other/new-thing", "description": "video " + "x" * 400, "stargazers_count": 40, "license": None, "created_at": "2027-01-10T00:00:00Z"})
            return {"items": items}
        if "huggingface.co" in u:
            return [{"id": "x/Some-Uncensored-Mix", "likes": 999}, {"id": "lab/video-model", "likes": 12, "tags": ["license:agpl-3.0"], "createdAt": "2027-01-02T00:00:00.000Z"}]
        return {"hits": [{"objectID": "123", "title": "Show HN: An AI video editor", "points": 77, "created_at_i": t0 - 86400}, {"objectID": "x", "title": "bad id"}, {"objectID": "124", "title": "Show HN: A faster database", "points": 900}]}

    v = refresh(get=get, now=t0)
    ids = [r["id"] for r in v["rows"]]
    assert ids == ["gh:maker/shot-cards", "hf:lab/video-model", "hn:123"], ids
    assert v["new"] == 0 and v["rows"][0]["what"] == "Shot recipes for video" and v["rows"][0]["use"] == "Free to use"
    assert v["rows"][1]["use"] == "Inside the team only" and v["rows"][2]["url"].endswith("id=123") and v["rows"][2]["name"] == "An AI video editor"
    box["stars"] = 500
    assert refresh(get=get, now=t0 + 60)["rows"][0]["n"] == 90                      # six hours not up: what is saved
    box["extra"] = True
    v = refresh(get=get, now=t0 + AGE + 1)
    new = [r for r in v["rows"] if r["new"]]
    assert v["rows"][0]["n"] == 500 and [r["id"] for r in new] == ["gh:other/new-thing"] and len(new[0]["what"]) == 200 and new[0]["use"].startswith("No licence")
    assert keep("gh:other/new-thing") and not keep("gh:nothing/here") and view()["kept"] == 1
    box["extra"], box["gh_down"] = False, True
    v = refresh(force=True, get=get, now=t0 + AGE + 9)
    assert v["missed"] and "403" in v["missed"][0] and any(r["id"] == "gh:other/new-thing" and r["kept"] for r in v["rows"]), v   # GitHub said no: its rows stay
    box["gh_down"] = False
    v = refresh(force=True, get=get, now=t0 + 2 * AGE)
    gone = [r for r in v["rows"] if r.get("gone")]
    assert not v["missed"] and [r["id"] for r in gone] == ["gh:other/new-thing"] and not any(r["new"] for r in v["rows"]), v     # kept, though off the lists
    assert keep("gh:other/new-thing", False) and view()["kept"] == 0 and len(view()["rows"]) == 3
    assert use_of("cc-by-nc-4.0") == "Not for paid work" and use_of("weird") == "Check its terms"
    print("radar demo ok")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "demo":
        return demo()
    try:
        if cmd == "refresh":
            return show(refresh(force="--force" in argv, say=lambda s: print(s, file=sys.stderr)))
        if cmd == "list":
            return show(view())
        if cmd in ("keep", "drop") and len(argv) > 2:
            return print("ok" if keep(argv[2], cmd == "keep") else "That is not on the list.")
    except Refused as e:
        print(f"RADAR stopped: {e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv) or 0)
