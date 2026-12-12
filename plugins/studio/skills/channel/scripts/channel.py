#!/usr/bin/env python3
"""The channel: who the videos are for, what has been made, and what to make next.

One file in the videos folder, channel.json, holds the channel's profile (name, what it is about, the one viewer,
the promise, the voice, what to avoid), the lessons learned, and a backlog of topics. What has been made is never
written down: it is read from the videos themselves (each one's idea.json, kit.json and viewer test), so it is
always true.

    python3 channel.py state ROOT                 everything the Channel page shows, as JSON
    python3 channel.py memory ROOT                the same as a page of text for a skill to read
    python3 channel.py for EDIT                   the channel, as it bears on one video (its topic, what not to repeat)
    python3 channel.py set ROOT FIELD "text"      a profile field (--draft: only when it is empty, marked as Claude's)
    python3 channel.py add ROOT topics.json       topics into the backlog; each refused one prints a FIX line
    python3 channel.py drop ROOT ID               a topic out of the backlog
    python3 channel.py note ROOT "a lesson"       a lesson learned (--drop N takes the Nth out)
    python3 channel.py check ROOT                 FIX lines until it prints CHANNEL ok
    python3 channel.py demo                       the self-check

ROOT is the videos folder (the one holding edits/). Plain Python, no packages.
"""
import json
import re
import sys
import time
from pathlib import Path

FIELDS = ("name", "about", "viewer", "promise", "voice", "avoid", "length")
ASK = {"name": "the channel's name", "about": "what the channel is about", "viewer": "who it is for",
       "promise": "what a viewer gets from every video"}
STOP = set("a an and are as at be but by for from had has have how in is it its of on or so than that the their then "
           "there this to was were what when which who why will with you your did do does not only most just into over "
           "about after all can could would should they them he she his her we our".split())
SAME = 0.55       # two topics sharing this much of their words are the same video
TOPICS_MAX = 40


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def words(text):
    return re.findall(r"[A-Za-z0-9']+", str(text or ""))


def keys(text):
    """The words that carry a topic: no small words, plurals folded."""
    out = set()
    for w in words(text):
        w = w.lower().strip("'")
        if w.endswith("'s"):
            w = w[:-2]
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if w and w not in STOP and (len(w) > 2 or w.isdigit()):
            out.add(w)
    return out


def same(a, b):
    """How much two topics overlap, 0 to 1: the shared words over the smaller set."""
    ka, kb = keys(a), keys(b)
    if len(ka) < 2 or len(kb) < 2:
        return 0.0
    return len(ka & kb) / min(len(ka), len(kb))


def short(text, n=80):
    """A long prompt as a title: its first sentence, cut at a word."""
    text = re.split(r"(?<=[.?!])\s|: ", str(text or "").strip())[0].rstrip(".")
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


KIND = re.compile(r"^(a question people (actually )?ask|a contradiction|one case that stands for the whole|a single case that stands for the whole|"
                  r"a number that surprises|a comparison)\s*[:,]\s*", re.I)


def angle_of(text):
    """The angle itself: the name of its kind ("a contradiction: ...") is taken off the front."""
    return KIND.sub("", re.sub(r"\s+", " ", str(text or "")).strip())[:300]


def file_of(root):
    return Path(root) / "channel.json"


def load(root):
    d = jload(file_of(root), {})
    d = d if isinstance(d, dict) else {}
    out = {"v": 1, "drafted": [f for f in d.get("drafted") or [] if f in FIELDS],
           "notes": [str(n).strip() for n in d.get("notes") or [] if str(n).strip()][:30],
           "topics": [t for t in d.get("topics") or [] if isinstance(t, dict) and t.get("id") and t.get("title")]}
    for t in out["topics"]:
        t["angle"] = angle_of(t.get("angle"))
    for f in FIELDS:
        out[f] = str(d.get(f) or "").strip()
    return out


def save(root, ch):
    f = file_of(root)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(ch, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def finished(edit):
    for n in ("render.mp4", "final.mp4"):
        if (Path(edit) / n).is_file():
            return (Path(edit) / n).stat().st_mtime
    return None


def made(root):
    """Every video in the folder that has an idea or a title, newest first: what the channel has already said."""
    out = []
    ed = Path(root) / "edits"
    for e in sorted(ed.iterdir()) if ed.is_dir() else []:
        if not e.is_dir() or e.name.startswith("."):
            continue
        idea, kit, brief = jload(e / "idea.json", {}), jload(e / "kit.json", {}), jload(e / "brief.json", {})
        idea, kit, brief = (x if isinstance(x, dict) else {} for x in (idea, kit, brief))
        title = str(kit.get("title") or (kit.get("titles") or [""])[0] or "").strip()
        prompt = str(brief.get("prompt") or brief.get("text") or brief.get("topic") or "").strip()
        if not (title or idea.get("angle") or prompt):
            continue
        done = finished(e)
        row = {"dir": str(e), "name": e.name, "title": title or short(prompt), "prompt": prompt,
               "angle": str(idea.get("angle") or "").strip(), "promise": str(idea.get("promise") or "").strip(),
               "viewer": str(idea.get("viewer") or "").strip(), "done": bool(done),
               "at": done or max((p.stat().st_mtime for p in (e / "idea.json", e / "kit.json", e / "brief.json") if p.is_file()), default=0),
               "pack": (e / "exports" / "publish.json").is_file()}
        res = jload(e / "test" / "result.json", {})
        best = (res.get("titles") or [{}])[0] if isinstance(res, dict) else {}
        if isinstance(best, dict) and best.get("name") and best.get("share"):
            row["tested"] = {"title": str(best["name"]), "share": best["share"]}
        out.append(row)
    out.sort(key=lambda r: -r["at"])
    return out


def says(row):
    return " ".join([row.get("title", ""), row.get("angle", "")])


def link(ch, vids):
    """A backlog topic belongs to the video whose prompt starts from its title. True when a link changed."""
    by = {v["dir"]: v for v in vids}
    changed = False
    for t in ch["topics"]:
        if t.get("edit") and t["edit"] not in by:      # that video is gone: the topic is an idea again
            t.pop("edit")
            changed = True
        if not t.get("edit"):
            want = t["title"].lower()
            hit = next((v for v in vids if v["at"] >= t.get("added", 0) - 60 and want in v["prompt"].lower()), None)
            if hit and not any(o.get("edit") == hit["dir"] for o in ch["topics"]):
                t["edit"] = hit["dir"]
                changed = True
    return changed


def state_of(t, by):
    v = by.get(t.get("edit") or "")
    return "idea" if not v else "made" if v["done"] else "making"


def profile_gaps(ch):
    out = [f"[channel] {ASK[f]} is empty" for f in ASK if not ch[f]]
    if ch["viewer"] and len(words(ch["viewer"])) < 6:
        out.append("[channel] who it is for is one person you could describe to a friend, in 6 words or more")
    if ch["promise"] and len(words(ch["promise"])) < 5:
        out.append("[channel] the promise says what a viewer gets from every video, in 5 words or more")
    return out


def topic_gaps(t, ch, vids, others=()):
    """Why a topic cannot go in the backlog. A topic from Claude also needs its evidence: a video people watched."""
    out, title, angle = [], str(t.get("title") or "").strip(), str(t.get("angle") or "").strip()
    name = f"[topic] “{title[:50]}”"
    if len(words(title)) < 3:
        return [f"{name}: a working title of 3 words or more"]
    if len(title) > 70:
        out.append(f"{name}: the working title is {len(title)} characters; 70 or fewer")
    mine = t.get("from") == "you"
    if not mine:
        if len(words(angle)) < 6:
            out.append(f"{name}: the angle is missing. Say what the video shows that the topic's name does not, in 6 words or more")
        elif same(title, angle) >= 0.9 and len(keys(angle)) <= len(keys(title)) + 1:
            out.append(f"{name}: the angle repeats the title")
        seen = [s for s in t.get("seen") or [] if re.search(r"\d", str(s))]
        if not seen:
            out.append(f"{name}: no evidence. Name one video on it that people watched, with its views")
        if len(words(t.get("why") or "")) < 5:
            out.append(f"{name}: say why this suits the channel, in 5 words or more")
    me = " ".join([title, angle])
    for v in vids:
        if v["dir"] != t.get("edit") and same(me, says(v)) >= SAME:
            out.append(f"{name}: already made as “{v['title'][:60]}”")
            break
    for o in others:
        if o.get("id") != t.get("id") and same(me, " ".join([o.get("title", ""), o.get("angle", "")])) >= SAME:
            out.append(f"{name}: the backlog already has “{o['title'][:60]}”")
            break
    return out


def state(root):
    ch = load(root)
    vids = made(root)
    if link(ch, vids):
        save(root, ch)
    by = {v["dir"]: v for v in vids}
    topics = []
    for t in ch["topics"]:
        st = state_of(t, by)
        topics.append({**t, "state": st, **({"name": by[t["edit"]]["name"]} if st != "idea" else {})})
    order = {"making": 0, "idea": 1, "made": 2}
    topics.sort(key=lambda t: (order[t["state"]], -t.get("added", 0)))
    return {"profile": {f: ch[f] for f in FIELDS}, "drafted": ch["drafted"], "notes": ch["notes"], "topics": topics,
            "videos": [{k: v[k] for k in ("dir", "name", "title", "angle", "done", "at", "pack") if k in v} | ({"tested": v["tested"]} if "tested" in v else {}) for v in vids],
            "gaps": profile_gaps(ch), "has": file_of(root).is_file()}


def memory(root, skip=None):
    """The channel as a page of text: what a skill reads before it decides a video."""
    st = state(root)
    p, L = st["profile"], []
    L.append(f"# Channel: {p['name'] or '(not named yet)'}")
    for f, label in (("about", "About"), ("viewer", "For"), ("promise", "Every video gives"), ("voice", "Voice"), ("avoid", "Never"), ("length", "Usual length")):
        if p[f]:
            L.append(f"- {label}: {p[f]}")
    if not any(p[f] for f in FIELDS):
        L.append("- No profile yet. Decide each video on its own brief.")
    if st["notes"]:
        L += ["", "## Lessons learned"] + [f"- {n}" for n in st["notes"]]
    vids = [v for v in st["videos"] if v["dir"] != skip]
    if vids:
        L += ["", "## Already made (do not repeat these angles)"]
        for v in vids[:25]:
            L.append(f"- {v['title']}" + (f": {v['angle']}" if v.get("angle") else "") +
                     (f" (tested best at {v['tested']['share']}%: {v['tested']['title']})" if v.get("tested") else ""))
    ideas = [t for t in st["topics"] if t["state"] == "idea"]
    if ideas:
        L += ["", "## In the backlog"] + [f"- {t['title']}" + (f": {t['angle']}" if t.get("angle") else "") for t in ideas[:25]]
    return "\n".join(L) + "\n"


def cmd_for(edit):
    """The channel for one video: the profile and lessons, the topic it came from, and what it must not repeat."""
    edit = Path(edit).resolve()
    root = edit.parent.parent
    st = state(root)
    out = memory(root, skip=str(edit))
    t = next((t for t in st["topics"] if t.get("edit") == str(edit)), None)
    if t:
        out += "\n## This video's topic, from the backlog\n" + f"- Working title: {t['title']}\n" + \
            (f"- Angle: {t['angle']}\n" if t.get("angle") else "") + (f"- Why: {t['why']}\n" if t.get("why") else "") + \
            "".join(f"- People watched: {s}\n" for s in t.get("seen") or [])
    me = next((v for v in made(root) if v["dir"] == str(edit)), None)
    if me:
        for v in st["videos"]:
            if v["dir"] != str(edit) and same(says(me), says(v)) >= SAME:
                out += f"\nFIX  [idea] this repeats “{v['title']}”. Take another angle, or say what this one adds.\n"
                break
    return out


def cmd_set(root, field, text, draft=False):
    if field not in FIELDS:
        raise SystemExit(f"FAIL: no such field. One of: {', '.join(FIELDS)}")
    ch = load(root)
    text = re.sub(r"\s+", " ", str(text or "")).strip()[:300]
    if draft:
        if ch[field]:
            print(f"KEPT {field}: the user's own words stay")
            return
        ch["drafted"] = sorted(set(ch["drafted"]) | {field})
    else:
        ch["drafted"] = [f for f in ch["drafted"] if f != field]
    ch[field] = text
    save(root, ch)
    print(f"SET  {field}")


def add(root, rows):
    """Topics into the backlog. The ones refused, with why."""
    ch = load(root)
    vids = made(root)
    kept, refused = [], []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        n, used = int(time.time() * 1000) % 10 ** 10, {o["id"] for o in ch["topics"] + kept}
        while "t" + format(n, "x") in used:      # two added in one millisecond still get their own ids
            n += 1
        t = {"id": "t" + format(n, "x"),
             "title": re.sub(r"\s+", " ", str(r.get("title") or "")).strip(),
             "angle": angle_of(r.get("angle")),
             "why": re.sub(r"\s+", " ", str(r.get("why") or "")).strip()[:300],
             "seen": [str(s).strip()[:140] for s in (r.get("seen") or [])[:4] if str(s).strip()],
             "from": "you" if r.get("from") == "you" else "claude", "added": round(time.time())}
        g = topic_gaps(t, ch, vids, ch["topics"] + kept)
        if g:
            refused += g
        else:
            kept.append(t)
    if kept:
        ch["topics"] = (kept + ch["topics"])[:TOPICS_MAX]
        save(root, ch)
    return kept, refused


def cmd_add(root, file):
    kept, refused = add(root, jload(file, []))
    for g in refused:
        print("FIX  " + g)
    print(f"ADDED {len(kept)} topic{'s' if len(kept) != 1 else ''}" + (f", {len(refused)} refused" if refused else ""))
    return 1 if refused and not kept else 0


def cmd_drop(root, tid):
    ch = load(root)
    n = len(ch["topics"])
    ch["topics"] = [t for t in ch["topics"] if t["id"] != tid]
    save(root, ch)
    print("DROPPED" if len(ch["topics"]) < n else "NOT FOUND")


def cmd_note(root, text=None, drop=None):
    ch = load(root)
    if drop is not None:
        if 0 <= drop < len(ch["notes"]):
            ch["notes"].pop(drop)
    else:
        text = re.sub(r"\s+", " ", str(text or "")).strip()[:240]
        if len(words(text)) < 4:
            raise SystemExit("FAIL: a lesson is a sentence: what happened and what to do about it")
        if not any(same(text, n) >= 0.8 for n in ch["notes"]):
            ch["notes"].insert(0, text)
    save(root, ch)
    print(f"NOTES {len(ch['notes'])}")


def cmd_check(root):
    ch = load(root)
    vids = made(root)
    link(ch, vids)
    by = {v["dir"]: v for v in vids}
    out = profile_gaps(ch)
    ideas = [t for t in ch["topics"] if state_of(t, by) == "idea"]
    for t in ideas:
        out += topic_gaps(t, ch, vids, [o for o in ideas if o is not t and o.get("added", 0) >= t.get("added", 0)])
    for g in out:
        print("FIX  " + g)
    print(f"CHANNEL {'ok' if not out else str(len(out)) + ' to fix'}   {len(ideas)} topic{'s' if len(ideas) != 1 else ''} to make, {len(vids)} video{'s' if len(vids) != 1 else ''} made")
    return 1 if out else 0


def demo():
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        e = root / "edits" / "great-fire"
        e.mkdir(parents=True)
        (e / "brief.json").write_text(json.dumps({"prompt": "Why the Great Fire of London killed so few people"}), encoding="utf-8")
        (e / "idea.json").write_text(json.dumps({"angle": "a fire that left 70,000 homeless has only six recorded deaths", "promise": "you will know why so few died", "viewer": "someone who half remembers it from school"}), encoding="utf-8")
        (e / "kit.json").write_text(json.dumps({"title": "A fire left 70,000 homeless. Why did only six die?", "titles": []}), encoding="utf-8")
        (e / "render.mp4").write_bytes(b"x")
        (e / "test").mkdir()
        (e / "test" / "result.json").write_text(json.dumps({"titles": [{"name": "A fire left 70,000 homeless. Why did only six die?", "share": 48}]}), encoding="utf-8")

        assert short("Why compound interest feels slow and then explodes: an animated explainer with one clear chart") == "Why compound interest feels slow and then explodes"
        assert short("word " * 40).endswith("word…") and len(short("word " * 40)) <= 81
        st = state(root)
        assert not st["has"] and len(st["videos"]) == 1 and st["videos"][0]["done"] and st["videos"][0]["tested"]["share"] == 48
        assert len(st["gaps"]) == 4                                            # an empty profile names what it lacks

        cmd_set(root, "name", "Small Histories", draft=True)
        cmd_set(root, "viewer", "curious", draft=True)
        assert load(root)["drafted"] == ["name", "viewer"]
        assert any("one person" in g for g in profile_gaps(load(root)))        # "curious" is not a viewer
        cmd_set(root, "viewer", "someone who liked history at school and wants the part the textbook left out")
        cmd_set(root, "name", "Claude's guess", draft=True)                    # a draft never overwrites
        ch = load(root)
        assert ch["name"] == "Small Histories" and ch["drafted"] == ["name"]

        good = {"title": "The London Beer Flood of 1814", "angle": "a vat burst and a wave of porter knocked down two houses in St Giles",
                "why": "one strange event told through its numbers, like the Great Fire video", "seen": ["Qxir: The London Beer Flood (2.4M)"]}
        kept, refused = add(root, [good,
                                   {"title": "Why did only six die in the Great Fire of London", "angle": "the fire left 70,000 homeless but six deaths were recorded", "why": "it is the same thing again really", "seen": ["x (1M)"]},
                                   {"title": "Volcanoes", "angle": "", "why": ""},
                                   {"title": "The year without a summer", "angle": "a volcano in Indonesia ruined harvests in Europe in 1816", "why": "one event with a number at its centre", "seen": []},
                                   {"title": "Beer flood of London in 1814", "angle": "a burst vat of porter and the wave that knocked down houses in St Giles", "why": "one strange event with numbers in it", "seen": ["a (2M)"]}])
        assert [t["title"] for t in kept] == [good["title"]], kept
        assert any("already made" in g for g in refused) and any("3 words" in g for g in refused)
        assert any("no evidence" in g for g in refused) and any("backlog already has" in g for g in refused)
        assert angle_of("A contradiction:  everyone says X, the data says Y") == "everyone says X, the data says Y"
        kept, refused = add(root, [{"title": "How the Thames froze solid", "from": "you"}])   # the user's own topic needs only a title
        assert len(kept) == 1 and not refused

        # a video started from a topic's title is linked to it, and the topic follows the video
        tid = next(t["id"] for t in load(root)["topics"] if t["title"] == good["title"])
        e2 = root / "edits" / "beer-flood"
        e2.mkdir()
        (e2 / "brief.json").write_text(json.dumps({"prompt": "The London Beer Flood of 1814. A vat burst and a wave of porter knocked down two houses"}), encoding="utf-8")
        st = state(root)
        t = next(t for t in st["topics"] if t["id"] == tid)
        assert t["state"] == "making" and t["edit"] == str(e2) and st["topics"][0]["id"] == tid
        text = cmd_for(e2)
        assert "This video's topic" in text and "Qxir" in text and "A fire left 70,000 homeless" in text and "FIX" not in text
        (e2 / "render.mp4").write_bytes(b"x")
        assert next(t for t in state(root)["topics"] if t["id"] == tid)["state"] == "made"
        shutil.rmtree(e2)
        assert next(t for t in state(root)["topics"] if t["id"] == tid)["state"] == "idea"

        # a video that repeats one already made is told so
        e3 = root / "edits" / "fire-again"
        e3.mkdir()
        (e3 / "idea.json").write_text(json.dumps({"angle": "only six died in a fire that left 70,000 homeless in London"}), encoding="utf-8")
        (e3 / "kit.json").write_text(json.dumps({"title": "Why did only six die in the Great Fire?"}), encoding="utf-8")
        assert "FIX  [idea] this repeats" in cmd_for(e3)
        shutil.rmtree(e3)

        cmd_note(root, "Titles with a number in them tested better than questions")
        cmd_note(root, "Titles with a number in them tested better than questions")
        assert load(root)["notes"] == ["Titles with a number in them tested better than questions"]
        m = memory(root)
        assert "Small Histories" in m and "Lessons learned" in m and "Already made" in m and "tested best at 48%" in m and "In the backlog" in m
        cmd_drop(root, tid)
        assert all(t["id"] != tid for t in load(root)["topics"])
        cmd_note(root, drop=0)
        assert not load(root)["notes"]
        for f in ("about", "promise"):
            cmd_set(root, f, "the strange true events history books give one line to")
        assert cmd_check(root) == 0
    print("channel demo ok")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    c = a[0]
    if c == "demo":
        demo()
        return 0
    if len(a) < 2:
        raise SystemExit("FAIL: which folder?")
    p = Path(a[1]).expanduser().resolve()
    if c == "for":
        print(cmd_for(p), end="")
        return 0
    if not p.is_dir():
        raise SystemExit(f"FAIL: no folder {p}")
    if c == "state":
        print(json.dumps(state(p), indent=1, ensure_ascii=False))
    elif c == "memory":
        print(memory(p), end="")
    elif c == "set" and len(a) >= 4:
        cmd_set(p, a[2], a[3], draft="--draft" in a)
    elif c == "add" and len(a) >= 3:
        return cmd_add(p, a[2])
    elif c == "drop" and len(a) >= 3:
        cmd_drop(p, a[2])
    elif c == "note" and len(a) >= 3:
        if a[2] == "--drop":
            cmd_note(p, drop=int(a[3]) - 1)
        else:
            cmd_note(p, a[2])
    elif c == "check":
        return cmd_check(p)
    else:
        raise SystemExit("FAIL: see channel.py --help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
