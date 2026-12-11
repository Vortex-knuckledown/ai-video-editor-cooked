"""Thumbnail and title test: which of a video's thumbnails and titles would be clicked, asked of simulated viewers.

A video's three thumbnails (EDIT/exports/thumbnail-N.jpg) and its kit's titles (EDIT/kit.json "titles") are shown to
50 simulated viewers in 5 groups of 10. Every group sees the thumbnails in a different order under different letters,
and the titles in a different order, so no option wins by sitting first. A viewer is a short description of a person
(age, where they are watching, how they feel about the topic); the model answering for them picks the one thumbnail and
the one title that person would tap, and says why in a few words. This script draws the sheets, writes each group's
prompt, checks the answers and counts them. It never calls a model itself: the skill's Claude does, one agent a group.

What this is and is not: a quick, consistent second opinion from a model looking at the real pictures at phone size. It
is not click data. A real test is YouTube's own "Test & compare" once the video is up; the result says so.

    python3 viewertest.py prepare EDIT [--viewers 50] [--topic "..."]   sheets and prompts into EDIT/test/
    python3 viewertest.py tally EDIT                                    votes -> EDIT/test/result.json, the kit, the winner
    python3 viewertest.py demo
"""
import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

GROUPS, PER = 5, 10
LETTERS = "ABCDEF"
AGES = ["17, at school", "22, a student", "27, works in an office", "31, a new parent", "36, runs a small business", "44, an engineer",
        "52, a teacher", "63, retired"]
WHERE = ["scrolling the phone in bed, tired", "on the phone on a train, sound off", "on a laptop over lunch", "on the TV app in the evening",
         "on the phone, waiting in a queue, in a hurry", "at a desk, looking for something to watch while eating"]
STANCE = ["loves this subject and has seen many videos on it", "is mildly curious about this subject", "has never thought about this subject",
          "is tired of clickbait and distrusts loud thumbnails", "clicks on anything that promises a surprising fact",
          "prefers calm, well-made documentaries", "mostly watches gaming and comedy, rarely this kind of video",
          "wants to learn something useful in a few minutes"]


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def viewers(n, seed):
    """n different viewers, the same ones for the same video (so a second run can be compared with the first)."""
    rnd, out, seen = random.Random(seed), [], set()
    while len(out) < n:
        v = (rnd.choice(AGES), rnd.choice(WHERE), rnd.choice(STANCE))
        if v not in seen:
            seen.add(v)
            out.append(f"{v[0]}; {v[1]}; {v[2]}")
    return out


def options(edit):
    """(thumbnail files, titles) the video has to test. A test needs two of at least one of them."""
    edit = Path(edit)
    thumbs = sorted((edit / "exports").glob("thumbnail-*.jpg"))[:len(LETTERS)]
    kit = jload(edit / "kit.json", {}) or {}
    own = jload(edit / "test" / "titles.json", [])       # a video with no kit yet: titles written for the test alone
    titles = [" ".join(str(t).split()) for t in (kit.get("titles") or (own if isinstance(own, list) else [])) if str(t).strip()][:len(LETTERS)]
    return thumbs, titles


def sheet(files, letters, out):
    """One phone-sized feed: the thumbnails stacked as a phone shows them (about 360 px wide), a letter beside each. What
    cannot be read at this size cannot be read by a viewer either."""
    from PIL import Image, ImageDraw, ImageFont
    w, pad, gap, lab = 360, 20, 18, 46
    th = round(w * 9 / 16)
    im = Image.new("RGB", (lab + w + pad * 2, pad * 2 + len(files) * th + (len(files) - 1) * gap), (15, 15, 15))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 30)
    except OSError:
        font = ImageFont.load_default()
    for i, (f, L) in enumerate(zip(files, letters)):
        y = pad + i * (th + gap)
        t = Image.open(f).convert("RGB").resize((w, th), Image.LANCZOS)
        im.paste(t, (pad + lab, y))
        d.text((pad, y + th // 2 - 18), L, fill=(240, 240, 240), font=font)
    im.save(out, quality=90)
    return out


def cmd_prepare(edit, n=GROUPS * PER, topic=""):
    edit = Path(edit)
    thumbs, titles = options(edit)
    if len(thumbs) < 2 and len(titles) < 2:
        sys.exit("ERROR: nothing to compare: the test needs at least two thumbnails (longvideo.py thumbs) or two titles (kit.json).")
    n = max(PER, min(100, int(n)) // PER * PER)
    groups = n // PER
    topic = " ".join(str(topic or (jload(edit / "scenes.json", {}) or {}).get("title") or edit.name.replace("-", " ")).split())[:160]
    out = edit / "test"
    out.mkdir(exist_ok=True)
    for f in list(out.glob("feed-*.jpg")) + list(out.glob("group-*.md")) + list(out.glob("votes-*.json")):
        f.unlink()
    rnd, people, plan = random.Random(edit.name), viewers(n, edit.name), {"topic": topic, "viewers": n, "groups": []}
    for g in range(1, groups + 1):
        torder, korder = list(range(len(thumbs))), list(range(len(titles)))
        rnd.shuffle(torder)
        rnd.shuffle(korder)
        if len(thumbs) >= 2:
            sheet([thumbs[i] for i in torder], LETTERS, out / f"feed-{g}.jpg")
        mine = people[(g - 1) * PER:g * PER]
        plan["groups"].append({"n": g, "thumbs": [thumbs[i].name for i in torder] if len(thumbs) >= 2 else [],
                               "titles": [titles[i] for i in korder] if len(titles) >= 2 else [], "viewers": mine})
        lines = [f"# Viewer group {g}", "",
                 f"You are answering for {PER} different people, one at a time. Each is about to pick ONE video to watch from their feed.",
                 f"The video is about: {topic}", ""]
        if len(thumbs) >= 2:
            lines += [f"Look at the picture `{out / f'feed-{g}.jpg'}` (Read it). It shows {len(thumbs)} thumbnails for the same video at the size a phone",
                      f"shows them, lettered {', '.join(LETTERS[:len(thumbs)])}. Judge only what can be seen at that size.", ""]
        if len(titles) >= 2:
            lines += ["The possible titles:"] + [f"{i}. {t}" for i, t in enumerate(plan["groups"][-1]["titles"], 1)] + [""]
        lines += ["The people:"] + [f"{i}. {p}" for i, p in enumerate(mine, 1)] + ["",
                  "For each person, decide as THAT person would, in that moment, in about a second: which thumbnail would they tap, and which",
                  "title would make them tap. People differ: do not give everyone the same answer unless they truly would agree. A person may",
                  "dislike all of them; they still pick the one they would most likely tap. Do not pick by position or letter.",
                  "", f"Write `{out / f'votes-{g}.json'}`: a JSON list of exactly {PER} objects, in the people's order:",
                  '`{"viewer": 1, ' + ('"thumb": "<letter>", ' if len(thumbs) >= 2 else "") + ('"title": <number>, ' if len(titles) >= 2 else "") +
                  '"why": "<under 12 words, in that person\'s voice, about what they saw>"}`', "Nothing else in the file. Then reply with one word: done."]
        (out / f"group-{g}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"TEST prepared in {out}: {n} viewers in {groups} groups, {len(thumbs) if len(thumbs) >= 2 else 0} thumbnails, {len(titles) if len(titles) >= 2 else 0} titles")
    for g in range(1, groups + 1):
        print(f"  {out / f'group-{g}.md'}")
    return 0


def count(plan, votes):
    """({thumbnail file: votes}, {title: votes}, {option: [reasons]}, problems). votes: {group number: the list an agent wrote}."""
    tc, kc, why, bad = {}, {}, {}, []
    for g in plan["groups"]:
        for t in g["thumbs"]:
            tc.setdefault(t, 0)
        for t in g["titles"]:
            kc.setdefault(t, 0)
        rows = votes.get(g["n"])
        if not isinstance(rows, list) or len(rows) != len(g["viewers"]):
            bad.append(f"votes-{g['n']}.json: {len(g['viewers'])} answers are needed, one per person" + (f", it has {len(rows)}" if isinstance(rows, list) else ", it is missing or not a list"))
            continue
        for i, r in enumerate(rows, 1):
            r = r if isinstance(r, dict) else {}
            reason = " ".join(str(r.get("why") or "").split())[:120]
            if g["thumbs"]:
                L = str(r.get("thumb") or "").strip().upper()[:1]
                if not L or L not in LETTERS[:len(g["thumbs"])]:
                    bad.append(f"votes-{g['n']}.json person {i}: \"thumb\" must be one of {', '.join(LETTERS[:len(g['thumbs'])])}")
                    continue
                t = g["thumbs"][LETTERS.index(L)]
                tc[t] += 1
                if reason:
                    why.setdefault(t, []).append(reason)
            if g["titles"]:
                try:
                    k = int(r.get("title"))
                except (TypeError, ValueError):
                    k = 0
                if not 1 <= k <= len(g["titles"]):
                    bad.append(f"votes-{g['n']}.json person {i}: \"title\" must be a number from 1 to {len(g['titles'])}")
                    continue
                kc[g["titles"][k - 1]] += 1
    return tc, kc, why, bad


def shares(counts):
    total = sum(counts.values())
    rows = [{"name": k, "votes": v, "share": round(100 * v / total) if total else 0} for k, v in counts.items()]
    return sorted(rows, key=lambda r: (-r["votes"], r["name"]))


def verdict(rows, n):
    """How far to trust the lead, in plain words. With 50 answers a lead under about 14 points is inside the noise."""
    if len(rows) < 2 or not n:
        return ""
    lead = rows[0]["share"] - rows[1]["share"]
    return "a clear lead" if lead >= 20 else "a small lead" if lead >= 10 else "too close to call"


def cmd_tally(edit):
    edit = Path(edit)
    out = edit / "test"
    plan = jload(out / "plan.json")
    if not plan:
        sys.exit("ERROR: run `prepare` first.")
    tc, kc, why, bad = count(plan, {g["n"]: jload(out / f"votes-{g['n']}.json") for g in plan["groups"]})
    if bad:
        print("\n".join("FIX  " + b for b in bad))
        return 1
    tr, kr = shares(tc), shares(kc)
    for r in tr:
        r["why"] = why.get(r["name"], [])[:4]
    res = {"viewers": plan["viewers"], "topic": plan["topic"], "at": int(time.time()), "thumbs": tr, "titles": kr,
           "thumb_verdict": verdict(tr, plan["viewers"]), "title_verdict": verdict(kr, plan["viewers"]),
           "note": "Simulated viewers: a model's judgement of the real pictures at phone size, not click data. For real numbers use YouTube's own Test & compare after upload."}
    (out / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    # the kit says which to use: the tested section is replaced on a second run, the rest of the file is left alone
    kit = edit / "exports" / "publish.md"
    if kit.is_file():
        body = re.sub(r"\n## Thumbnail and title test\n.*?(?=\n## |\Z)", "", kit.read_text(encoding="utf-8"), flags=re.S).rstrip("\n")
        sec = ["", "", "## Thumbnail and title test", "", f"{plan['viewers']} simulated viewers (a model's judgement, not click data)."]
        if tr:
            sec += ["", "Thumbnails: " + ", ".join(f"{r['name']} {r['share']}%" for r in tr) + f" ({res['thumb_verdict']})."]
        if kr:
            sec += ["", "Titles:"] + [f"- {r['share']}%  {r['name']}" for r in kr] + [f"({res['title_verdict']})"]
        kit.write_text(body + "\n".join(sec) + "\n", encoding="utf-8")
    print(f"TEST {plan['viewers']} viewers   {out / 'result.json'}")
    if tr:
        print("  thumbnails: " + "   ".join(f"{r['name']} {r['share']}%" for r in tr) + f"   ({res['thumb_verdict']})")
    for r in kr:
        print(f"  {r['share']:>3}%  {r['name']}")
    if kr:
        print(f"  ({res['title_verdict']})")
    return 0


def demo():
    import tempfile
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        edit = Path(td) / "why-honey-never-spoils"
        (edit / "exports").mkdir(parents=True)
        for i, c in enumerate([(200, 60, 40), (40, 90, 200), (30, 160, 90)], 1):
            Image.new("RGB", (1280, 720), c).save(edit / "exports" / f"thumbnail-{i}.jpg")
        (edit / "kit.json").write_text(json.dumps({"titles": ["Why honey never spoils", "The food that lasts 3,000 years", "Honey: the science of forever"]}), encoding="utf-8")
        (edit / "exports" / "publish.md").write_text("# Kit\n\n## Titles\n\n- Why honey never spoils\n", encoding="utf-8")
        assert cmd_prepare(edit) == 0
        plan = jload(edit / "test" / "plan.json")
        assert plan["viewers"] == 50 and len(plan["groups"]) == 5 and all(len(g["viewers"]) == 10 and len(g["thumbs"]) == 3 for g in plan["groups"])
        assert len({v for g in plan["groups"] for v in g["viewers"]}) == 50, "fifty different viewers"
        assert len({tuple(g["thumbs"]) for g in plan["groups"]}) > 1 and len({tuple(g["titles"]) for g in plan["groups"]}) > 1, "the order differs between groups"
        assert all((edit / "test" / f"feed-{g}.jpg").is_file() and "feed-" in (edit / "test" / f"group-{g}.md").read_text(encoding="utf-8") for g in range(1, 6))
        assert "thumbnail-" not in (edit / "test" / "group-1.md").read_text(encoding="utf-8"), "a viewer never sees which file is which"
        assert cmd_tally(edit) == 1, "no votes yet"
        # everyone taps thumbnail-2 and the second title of the kit, whatever letter or number it has in their group
        for g in plan["groups"]:
            rows = [{"viewer": i, "thumb": LETTERS[g["thumbs"].index("thumbnail-2.jpg")], "title": g["titles"].index("The food that lasts 3,000 years") + 1, "why": "the blue one reads"} for i in range(1, 11)]
            (edit / "test" / f"votes-{g['n']}.json").write_text(json.dumps(rows), encoding="utf-8")
        assert cmd_tally(edit) == 0
        res = jload(edit / "test" / "result.json")
        assert res["thumbs"][0] == {"name": "thumbnail-2.jpg", "votes": 50, "share": 100, "why": ["the blue one reads"] * 4} and res["titles"][0]["name"] == "The food that lasts 3,000 years"
        assert res["thumb_verdict"] == "a clear lead" and "not click data" in res["note"]
        kit = (edit / "exports" / "publish.md").read_text(encoding="utf-8")
        assert kit.count("## Thumbnail and title test") == 1 and "thumbnail-2.jpg 100%" in kit and kit.startswith("# Kit")
        assert cmd_tally(edit) == 0 and (edit / "exports" / "publish.md").read_text(encoding="utf-8").count("## Thumbnail and title test") == 1, "a second run replaces the section"
        (edit / "test" / "votes-3.json").write_text(json.dumps([{"viewer": 1, "thumb": "Z", "title": 9}] * 10), encoding="utf-8")
        assert cmd_tally(edit) == 1, "a letter that is not on the sheet is refused"
        assert verdict([{"share": 40}, {"share": 34}], 50) == "too close to call" and verdict([{"share": 46}, {"share": 34}], 50) == "a small lead"
    print("viewertest demo ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("edit")
    p.add_argument("--viewers", type=int, default=GROUPS * PER)
    p.add_argument("--topic", default="")
    t = sub.add_parser("tally")
    t.add_argument("edit")
    sub.add_parser("demo")
    a = ap.parse_args()
    if a.cmd == "prepare":
        return cmd_prepare(a.edit, a.viewers, a.topic)
    if a.cmd == "tally":
        return cmd_tally(a.edit)
    return demo()


if __name__ == "__main__":
    sys.exit(main())
