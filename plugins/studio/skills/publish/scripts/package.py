#!/usr/bin/env python3
"""The publishing package of any video (the studio plugin's publish skill): the idea it rests on, its titles, its
thumbnails, its opening, its description with chapters, tags and hashtags. One set of files and one set of checks
for every kind of video: a long video, an animated one, a UGC ad, a stream clip, the user's own edited footage.

    python3 package.py check EDIT [--stage idea|titles|thumb|hook|copy|kit]   FIX lines; exit 1 while any is left
    python3 package.py thumbs EDIT                       exports/thumbnail-1..3.jpg from thumb.json's three concepts, and
                                                         exports/thumbnails-sheet.jpg: all three at a phone's sizes
    python3 package.py seen EDIT N "what you see"        thumbnail N was looked at on the sheet (check asks for each)
    python3 package.py kit EDIT                          exports/publish.md and exports/publish.json
    python3 package.py state EDIT                        what the package holds and lacks, as JSON (the app reads it)
    python3 package.py demo

What it reads in EDIT (the video's folder), all written by the skills, none by this script:
    idea.json    {"viewer", "angle", "promise", "seen": ["a watched video on the topic", ...], "different"}
    kit.json     {"titles": [3], "title": "the one chosen", "description", "tags": [...], "hashtags": [...],
                  "pinned": "the first comment", "chapters": [[seconds, "Name"], ...] (only when the script has no sections)}
    thumb.json   {"concepts": [{"layout", "words", "mark", "at", "second_at", "why"} x3]}  (or the older {"words", "mark", "frame"})
                 "at": the second of the video the picture is taken from ("frame": a picture file instead); "second_at"
                 ("second") the other half of a split. Frames come from the video before its captions were drawn on:
                 the sharpest still one within a second of `at`. "make": "a picture to generate" builds the concept on
                 a generated picture instead (the user's OpenAI key, paid): only with "paid": true in thumb.json, set
                 after the user said yes, or when the video's brief has AI pictures on.
    scenes.json, timing.json, words.json, shots.json, research.md   when the video has them

The limits are YouTube's own where it publishes one (title 100 characters, description 5000 bytes, tags 500
characters together, hashtags: three shown, over 60 all ignored, chapters: three or more from 0:00, each 10 s or
longer). The rest are house rules, each said in its FIX line. Run through the editor's run.py (thumbs needs its
OpenCV and Pillow); check, kit and state need nothing but Python.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "long-video" / "scripts"))

STAGES = ("idea", "titles", "thumb", "hook", "copy", "kit")
THUMBS_TOOL = 4      # raised when thumbnails made by the older tool should be made again (a better cut-out, a new measure)
LAYOUTS = ("right", "left", "frame", "band", "type", "split")
RECIPES = ("label", "face-arrow", "collage-bars", "flat", "portrait", "object", "serif-underline", "inset", "tags", "surreal", "highlighter")   # thumbnail/references/recipes.md
PAGE_SMALL = 30      # px on a 1280 picture: type under this is unreadable in a feed, so a designed page may not carry any
TITLE_MAX, TITLE_SEEN = 100, 60          # YouTube's limit; about what a phone shows before it cuts the line
STOP = set("a an and are as at be but by for from has have how in into is it its not of on or so than that the "
           "their then there these they this to was were what when where which who why will with you your".split())
GREET = ("hi ", "hey ", "hello", "welcome", "what's up", "whats up", "in this video", "in today's video", "today we",
         "today i", "before we start", "before we begin", "my name is")
FILLER = ("in today's video", "without further ado", "let's dive in", "let's dive into", "dive right in", "buckle up",
          "it's important to note", "it is important to note", "it's worth noting", "at the end of the day",
          "game changer", "game-changer", "in conclusion", "that's it for", "thanks for watching", "in the world of",
          "have you ever wondered", "let's get started", "needless to say", "as we all know", "stay tuned")


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def words_of(text):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'’.,%$-]*", str(text or ""))


def keys(text):
    """The words of a line that carry its meaning, lower case, without endings that only mark number or tense."""
    out = set()
    for w in words_of(text):
        w = re.sub(r"[^a-z0-9]", "", w.lower())
        if len(w) > 2 and w not in STOP:
            cut = re.sub(r"(ing|ed|es|s)$", "", w)
            out.add(cut if len(cut) >= 4 else w)
    return out


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if s.strip()]


def mmss(t):
    t = int(round(t))
    return f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- what the video is
def video_of(edit):
    """The finished file of a video's folder, whichever kind of video it is."""
    edit = Path(edit)
    for n in ("render.mp4", "final.mp4"):
        if (edit / n).is_file():
            return edit / n
    seen = sorted((edit / "review").glob("v-*.mp4"), key=lambda f: f.stat().st_mtime) if (edit / "review").is_dir() else []
    if seen:
        return seen[-1]
    for pat in ("styled/clip*/render.mp4", "clips/clip*/render.mp4", "versions/*/render.mp4"):
        got = sorted(edit.glob(pat))
        if got:
            return got[0]
    return edit / "cut.mp4" if (edit / "cut.mp4").is_file() else None


def spoken(edit):
    """[(seconds, word)] of what is said. From the timed words when the voice exists, else the script's lines at 2.6
    words a second (so the opening can be checked before a voice is recorded), else nothing."""
    edit = Path(edit)
    ws = jload(edit / "words.json")
    if ws is None:      # filmed footage: the editor's own transcript, named by the review page's file
        tr = (jload(edit / "review.json") or {}).get("transcript")
        ws = jload(tr) if tr else None
    if isinstance(ws, dict):
        ws = ws.get("words")
    if isinstance(ws, list) and ws and isinstance(ws[0], dict):
        return [(float(w.get("start") or 0), str(w.get("w") or w.get("word") or w.get("text") or "")) for w in ws]
    out, t = [], 0.0
    for s in (jload(edit / "scenes.json") or {}).get("scenes") or []:
        for w in words_of(s.get("say")):
            out.append((t, w))
            t += 1 / 2.6
    return out


def script_lines(edit):
    """The lines a script says, when the video was written (not filmed)."""
    return [str(s.get("say") or "").strip() for s in (jload(Path(edit) / "scenes.json") or {}).get("scenes") or [] if str(s.get("say") or "").strip()]


def length_of(edit):
    tm = jload(Path(edit) / "timing.json") or {}
    if tm.get("length"):
        return float(tm["length"])
    sp = spoken(edit)
    return sp[-1][0] + 1 if sp else 0.0


def vertical(edit):
    a = str((jload(Path(edit) / "brief.json") or {}).get("aspect") or "")
    rv = jload(Path(edit) / "review.json") or {}
    return a in ("9:16", "4:5", "tall", "vertical") or bool(rv.get("vertical"))


def chapters_of(edit, kit=None):
    """[(seconds, name)]: the script's sections where it has them, else kit.json's own list. A video with neither has none."""
    edit = Path(edit)
    sc, tm = jload(edit / "scenes.json") or {}, jload(edit / "timing.json") or {}
    rows = {r.get("id"): r for r in tm.get("scenes") or []}
    out, seen = [], None
    for s in sc.get("scenes") or []:
        if s.get("section") and s["section"] != seen and s.get("id") in rows:
            seen = s["section"]
            out.append((0.0 if not out else float(rows[s["id"]].get("start") or 0), str(seen)))
    if not out:
        for c in (kit or {}).get("chapters") or []:
            if isinstance(c, (list, tuple)) and len(c) == 2:
                try:
                    out.append((float(c[0]), str(c[1]).strip()))
                except (TypeError, ValueError):
                    pass
    return out


def concepts_of(tj, title=""):
    """Three thumbnail concepts from thumb.json. The older form (one set of words) becomes three layouts of it."""
    tj = tj or {}
    cs = [c for c in tj.get("concepts") or [] if isinstance(c, dict)]
    if not cs and (tj.get("words") or title):
        w = " ".join(str(tj.get("words") or title).split()[:5])
        cs = [{"layout": lay, "words": w, "mark": tj.get("mark"), "frame": tj.get("frame")} for lay in ("right", "frame", "type")]
    return cs[:3]


# ---------------------------------------------------------------- the checks
def idea_gaps(idea):
    idea = idea if isinstance(idea, dict) else {}
    out = []
    if not idea:
        return ['no idea.json: write it before the titles: {"viewer": "who watches, in one line", "angle": "the one way in this video takes", '
                '"promise": "what the viewer has by the end", "seen": ["two or more watched videos on this topic"], "different": "what this one does that those do not"}']
    for k, least, why in (("viewer", 4, "who this is for, as one person you could describe (not 'everyone')"),
                          ("angle", 5, "the one way in: a question, a contradiction or a single case, not the topic's name"),
                          ("promise", 5, "what the viewer has by the end that they did not have at the start"),
                          ("different", 5, "what this video does that the watched ones do not")):
        if len(words_of(idea.get(k))) < least:
            out.append(f"idea.{k}: {why}")
    if len(words_of(idea.get("promise"))) > 25:
        out.append("idea.promise: one sentence, 25 words or fewer; a promise that needs two sentences is two videos")
    if re.search(r"\b(everyone|everybody|anyone|all people|general audience)\b", str(idea.get("viewer") or ""), re.I):
        out.append("idea.viewer: 'everyone' is nobody; name the viewer this is made for first")
    if len([s for s in idea.get("seen") or [] if str(s).strip()]) < 2 and not idea.get("unchecked"):
        out.append('idea.seen: two or more videos on this topic that people watched (from research.md); with no web, "unchecked": true')
    return out


def title_gaps(kit, idea=None, thumb=None):
    kit = kit if isinstance(kit, dict) else {}
    ts = [str(t).strip() for t in kit.get("titles") or [] if str(t).strip()]
    out = []
    if len(ts) != 3:
        return [f"{len(ts)} titles in kit.json: 3, each a different promise (what people search; a question it answers; a claim it proves). YouTube tests up to 3."]
    for t in ts:
        if len(t) > TITLE_MAX:
            out.append(f'title over {TITLE_MAX} characters ({len(t)}), YouTube refuses it: "{t[:40]}..."')
        elif len(t) > TITLE_SEEN:
            out.append(f'title over {TITLE_SEEN} characters ({len(t)}), a phone cuts it: "{t[:40]}..."')
        caps = [w for w in words_of(t) if len(w) > 3 and w.isupper()]
        if len(caps) > 1:
            out.append(f'more than one word in capitals: "{t[:40]}"')
        if len(words_of(t)) < 3:
            out.append(f'title under 3 words says too little to be found or clicked: "{t}"')
        if re.search(r"[!?]{2,}|\b(you won'?t believe|shocking|insane|mind[- ]blowing|must[- ]see)\b", t, re.I):
            out.append(f'title leans on hype the video then has to match: "{t[:40]}"')
    for i in range(3):
        for j in range(i + 1, 3):
            a, b = keys(ts[i]), keys(ts[j])
            if ts[i].lower() == ts[j].lower() or (a and b and len(a & b) / len(a | b) > 0.6):
                out.append(f"titles {i + 1} and {j + 1} are the same promise reworded; make one a different way in")
    first = [" ".join(words_of(t)[:2]).lower() for t in ts]
    if len(set(first)) == 1:
        out.append("all three titles open with the same two words; the words that matter go first, and they differ")
    chosen = str(kit.get("title") or "").strip()
    if chosen and chosen not in ts:
        out.append('kit.title is not one of the three titles')
    pk = keys((idea or {}).get("promise")) | keys((idea or {}).get("angle"))
    if pk and not any(keys(t) & pk for t in ts):
        out.append("no title shares a word with the idea's promise or angle: the titles describe another video")
    for c in concepts_of(thumb):
        tw = keys(c.get("words"))
        for t in ts:
            if tw and len(tw) >= 2 and tw <= keys(t):
                out.append(f'thumbnail words "{c.get("words")}" only repeat the title "{t[:30]}": the picture adds to the title, it never says it again')
                break
    return out


def thumb_gaps(thumb, edit=None):
    cs = concepts_of(thumb)
    if not isinstance(thumb, dict) or not (thumb.get("concepts") or thumb.get("words")):
        return ['no thumb.json: {"concepts": [{"layout": "right|left|frame|band|type|split", "words": "0 to 5 words", "mark": "the one word in the accent", '
                '"at": the second of the video its picture is taken from, "why": "what makes someone tap"} x3]}']
    out = []
    if len(cs) != 3:
        out.append(f"{len(cs)} thumbnail concepts: 3")
    for i, c in enumerate(cs, 1):
        n = len(str(c.get("words") or "").split())
        if n > 5:
            out.append(f"concept {i}: {n} words; 5 at most, 2 to 4 read best at phone size")
        if c.get("page"):
            if not str(c["page"]).endswith(".html"):
                out.append(f'concept {i}: "page" is the designed picture\'s file, e.g. "thumb/{i}.html"')
            if c.get("recipe") not in RECIPES:
                out.append(f"concept {i}: a designed page names its recipe: one of {', '.join(RECIPES)} (thumbnail/references/recipes.md)")
            if len(str(c.get("focus") or "").split()) < 2:
                out.append(f'concept {i}: "focus": the one thing the eye lands on first, in a few words ("the melted bell", "the number 6")')
            continue
        if c.get("layout") not in LAYOUTS:
            out.append(f"concept {i}: layout is one of {', '.join(LAYOUTS)}, or make it a designed page (\"page\", \"recipe\", \"focus\")")
        if c.get("layout") in ("band", "type") and not n:
            out.append(f"concept {i}: the {c.get('layout')} layout is made of words; give it some or use frame")
        if c.get("layout") == "split" and not c.get("second") and c.get("second_at") is None:
            out.append(f'concept {i}: split shows two pictures; say where the second is ("second_at": the second of the video it is taken from)')
        for k in ("at", "second_at"):
            if c.get(k) is not None and not (isinstance(c[k], (int, float)) and c[k] >= 0 and (not edit or not length_of(edit) or c[k] <= length_of(edit))):
                out.append(f"concept {i}: {k} is a second inside the video")
        mk = str(c.get("mark") or "").upper().strip(".,!?")
        if mk and mk not in [w.upper().strip(".,!?") for w in str(c.get("words") or "").split()]:
            out.append(f'concept {i}: the accent word "{c.get("mark")}" is not one of its words')
        for k in ("frame", "second"):
            if c.get(k) and edit and not (Path(edit) / str(c[k])).is_file() and not Path(str(c[k])).is_file():
                out.append(f"concept {i}: {k} {c[k]} is not a file")
    if len(cs) == 3:
        # three options that change one small thing teach nothing: each differs from the others in layout or in words
        sig = [(("page:" + str(c.get("recipe"))) if c.get("page") else c.get("layout"), " ".join(sorted(keys(c.get("words"))))) for c in cs]
        if len({s[0] for s in sig}) < 2 and len({s[1] for s in sig}) < 2:
            out.append("the three concepts are one picture three times: change the layout, the subject or the words between them")
        elif len(set(sig)) < 3:
            out.append("two concepts are the same layout with the same words")
        if all(c.get("words") for c in cs) and len({s[1] for s in sig}) == 1 and len({s[0] for s in sig}) < 3:
            out.append("same words on every concept and a repeated layout: vary one more thing so the test can tell them apart")
    return out + (made_gaps(edit) if edit else [])


def sig_of(f):
    f = Path(f)
    return f"{f.stat().st_size}:{f.stat().st_mtime_ns}" if f.is_file() else ""


def made_gaps(edit):
    """What is wrong with the thumbnails as made (exports/thumbnails.json, written by `thumbs`): a layout that could
    not be drawn, type too small for a phone, a blurred or black frame, two that are one picture, one not looked at."""
    ex = Path(edit) / "exports"
    made = jload(ex / "thumbnails.json") or {}
    if not any((ex / n).is_file() for n in made if n != "v"):      # not made yet
        return []
    if made.get("tool") != THUMBS_TOOL:
        return ["the thumbnails were made by an older version of the tool: run `thumbs` again (it is free), then look at the new sheet"]
    out, ts = [], [(n, m) for n, m in sorted(made.items()) if isinstance(m, dict) and (ex / n).is_file()]      # "v" and "tool" are not pictures
    for i, (n, m) in enumerate(ts, 1):
        if m.get("fell"):
            out.append(f"thumbnail {i}: asked for {m.get('asked')}, drawn as {m.get('layout')} ({m['fell']}): move its `at` to a moment where one thing "
                       "stands clear, or choose a layout that keeps the whole frame (frame, band, type)")
        if m.get("words") and 0 < (m.get("type") or 0) < m.get("type_min", 84):
            out.append(f"thumbnail {i}: its words are too small to read in a phone's feed ({m['type']} px, {m.get('type_min', 84)} at least): fewer or shorter words, or the type layout")
        if m.get("sharp") is not None and m["sharp"] < 12:
            out.append(f"thumbnail {i}: the frame at {m.get('at')} s is blurred or nearly empty: choose another moment")
        if m.get("light") is not None and m["light"] < 14:
            out.append(f"thumbnail {i}: the frame at {m.get('at')} s is almost black: choose another moment")
        for f in m.get("page_faults") or []:
            out.append(f"thumbnail {i}: {f}")
        if m.get("make_skipped"):
            out.append(f"thumbnail {i}: its generated picture was not made ({m['make_skipped']}); it is built on the video's frame. Ask the user, or drop \"make\" from the concept")
    for i in range(len(ts)):
        for j in range(i + 1, len(ts)):
            a, b = ts[i][1].get("hash"), ts[j][1].get("hash")
            if a is not None and b is not None and bin(int(a) ^ int(b)).count("1") <= 5:
                out.append(f"thumbnails {i + 1} and {j + 1} are nearly the same picture: change one's moment or layout")
    if not out:                      # looking comes last: nobody is asked to look at a picture that is about to be remade
        for i, (n, m) in enumerate(ts, 1):
            if not m.get("seen") or m.get("seen_sig") != sig_of(ex / n):
                out.append(f"thumbnail {i} has not been looked at: Read exports/thumbnails-sheet.jpg, then `package.py seen EDIT {i} \"what a viewer sees at phone size\"` "
                           "(or change the concept and run thumbs again)")
    return out


def cmd_seen(edit, n, note):
    ex = Path(edit) / "exports"
    made = jload(ex / "thumbnails.json") or {}
    name = f"thumbnail-{int(n)}.jpg"
    if not isinstance(made.get(name), dict) or not (ex / name).is_file():
        sys.exit(f"ERROR: no {name}: run thumbs first")
    if len(str(note).split()) < 4:
        sys.exit("ERROR: say what a viewer sees at phone size, in a few words (the subject, whether the words read)")
    made[name].update({"seen": " ".join(str(note).split())[:200], "seen_sig": sig_of(ex / name)})
    (ex / "thumbnails.json").write_text(json.dumps(made, indent=1), encoding="utf-8")
    print(f"SEEN {name}")
    return 0


def hook_gaps(edit, kit=None, idea=None):
    """The first 30 seconds: YouTube's own measure of an opening is who is still there at 0:30."""
    sp = spoken(edit)
    if not sp:
        return []
    out = []
    open30 = " ".join(w for t, w in sp if t < 30)
    first = sentences(open30)[0] if sentences(open30) else open30
    if (Path(edit) / "words.json").is_file() and sp[0][0] > 2.0:
        out.append(f"nothing is said for the first {sp[0][0]:.1f} s; the voice starts within 2 s (a logo or a silence first loses the viewer)")
    low = open30.lower()[:160]
    for g in GREET:
        if low.startswith(g) or f". {g}" in low[:90]:
            out.append(f'opens on "{g.strip()}": the first line is the question, the fact or the stakes, never a greeting or an announcement')
            break
    most = 12 if vertical(edit) and length_of(edit) <= 90 else 24      # a short is decided in three seconds, not ten
    if len(words_of(first)) > most:
        out.append(f"the first sentence is {len(words_of(first))} words; {most} at most{' on a short' if most == 12 else ''}, so it lands before the viewer decides")
    chosen = str((kit or {}).get("title") or ((kit or {}).get("titles") or [""])[0] or "")
    tk = keys(chosen)
    if tk and not (tk & keys(open30)):
        out.append(f'the first 30 seconds never say a word of the title "{chosen[:40]}": the opening confirms what the viewer tapped on')
    pk = keys((idea or {}).get("promise"))
    if pk and len(pk & keys(" ".join(w for t, w in sp if t < 60))) < 1:
        out.append("the first minute never touches the idea's promise; say what the viewer will have by the end")
    return out


def copy_gaps(edit):
    """The written script, read as speech. Only for a video that was written: filmed speech is what the person said."""
    lines = script_lines(edit)
    if not lines:
        return []
    out, text = [], " ".join(lines)
    ss = sentences(text)
    long_ = [s for s in ss if len(words_of(s)) > 30]
    if long_:
        out.append(f'{len(long_)} sentence{"s" if len(long_) > 1 else ""} over 30 words, hard to follow by ear: "{long_[0][:50]}..."')
    avg = sum(len(words_of(s)) for s in ss) / max(1, len(ss))
    if avg > 20:
        out.append(f"sentences average {avg:.0f} words; 20 or fewer for speech (one idea a sentence)")
    low = text.lower().replace("’", "'")
    hit = [f for f in FILLER if f in low]
    if hit:
        out.append("filler a listener skips: " + ", ".join(f'"{h}"' for h in hit[:4]) + "; cut it or say the thing")
    joins = len(re.findall(r"\b(but|so|because|which means|until|except|instead|therefore|that's why|that is why)\b", low))
    if len(ss) >= 8 and joins < len(ss) / 8:
        out.append(f"{joins} turns (but, so, because, until) in {len(ss)} sentences: the lines list facts; join them so each causes or contradicts the next")
    tm = jload(Path(edit) / "timing.json") or {}
    if tm.get("length"):
        wpm = len(words_of(text)) / float(tm["length"]) * 60
        if wpm > 185:
            out.append(f"{wpm:.0f} words a minute; over 185 is hard to follow, cut words rather than speed the voice")
    last = ss[-1].lower() if ss else ""
    if any(x in last for x in ("thanks for watching", "that's it", "see you", "subscribe")):
        out.append("the last line winds down; end on the payoff or the one next thing to watch")
    return out


def kit_gaps(kit, edit=None, chapters=None):
    kit = kit if isinstance(kit, dict) else {}
    out = []
    desc = str(kit.get("description") or "")
    lines = [x for x in desc.splitlines() if x.strip()]
    if len(lines) < 3:
        out.append("description: two opening lines that stand alone (they show above 'more'), then what the video covers")
    elif any(len(x) > 150 for x in lines[:2]):
        out.append("description: each of the first two lines under 150 characters (the page shows only those)")
    if re.search(r"https?://\S+", "\n".join(lines[:2])):
        out.append("description: no link in the first two lines; they are for the viewer deciding to watch")
    tags = [str(t).strip() for t in kit.get("tags") or [] if str(t).strip()]
    if not 5 <= len(tags) <= 15:
        out.append(f"{len(tags)} tags: 5 to 15, the exact topic first, then how people misspell or rename it")
    if len(", ".join(tags)) > 500:
        out.append("tags are over 500 characters together: YouTube drops the rest")
    if len({t.lower() for t in tags}) < len(tags) or any(len(t) < 2 or len(t) > 100 for t in tags):
        out.append("a tag is repeated, one character, or over 100 characters: YouTube drops those")
    hs = [str(h).strip() for h in kit.get("hashtags") or [] if str(h).strip()]
    if len(hs) > 5:
        out.append(f"{len(hs)} hashtags: 3 show above the title, 5 at most here (over 60 and YouTube ignores all of them)")
    if any(" " in h or not re.fullmatch(r"#?[\w]+", h) for h in hs):
        out.append("a hashtag has a space or a symbol in it; one word each")
    ch = chapters if chapters is not None else (chapters_of(edit, kit) if edit else [])
    if ch:
        ts = [c[0] for c in ch]
        if len(ts) < 3 or ts[0] != 0 or any(z - a < 10 for a, z in zip(ts, ts[1:])):
            out.append("chapters: YouTube needs 3 or more, the first at 0:00, in order, each 10 s or longer (merge the short ones)")
    elif edit and length_of(edit) >= 180 and not vertical(edit):
        out.append('a video of 3 minutes or more has chapters: kit.json "chapters": [[0, "Name"], [seconds, "Name"], ...]')
    if edit and len(full_description(kit, edit).encode("utf-8")) > 5000:
        out.append("the whole description is over 5000 bytes with its chapters and credits: YouTube refuses it; shorten what it covers")
    if not str(kit.get("pinned") or "").strip():
        out.append('kit.pinned: the first comment, one question a viewer can answer in a line (it starts the thread)')
    return out


STAGE_FN = {"idea": lambda e, k, i, t: idea_gaps(i), "titles": lambda e, k, i, t: title_gaps(k, i, t),
            "thumb": lambda e, k, i, t: thumb_gaps(t, e), "hook": lambda e, k, i, t: hook_gaps(e, k, i),
            "copy": lambda e, k, i, t: copy_gaps(e), "kit": lambda e, k, i, t: kit_gaps(k, e)}


def gaps(edit, stages=STAGES):
    edit = Path(edit)
    kit, idea, thumb = jload(edit / "kit.json"), jload(edit / "idea.json"), jload(edit / "thumb.json")
    return {s: STAGE_FN[s](edit, kit, idea, thumb) for s in stages}


def cmd_check(edit, stage=None):
    got = gaps(edit, (stage,) if stage else STAGES)
    n = 0
    for s, fs in got.items():
        for f in fs:
            print(f"FIX  [{s}] {f}")
            n += 1
    print(f"PACKAGE {'ok' if not n else str(n) + ' to fix'}" + (f" ({stage})" if stage else ""))
    return 1 if n else 0


# ---------------------------------------------------------------- the description, the kit
def credits_of(edit):
    edit = Path(edit)
    sources, credits = [], []
    for s in (jload(edit / "scenes.json") or {}).get("scenes") or []:
        if s.get("source") and s["source"] not in sources:
            sources.append(str(s["source"]))
    if not sources and (edit / "research.md").is_file():      # the research's own numbered list
        txt = (edit / "research.md").read_text(encoding="utf-8", errors="replace")
        tail = txt.split("## Sources", 1)[1] if "## Sources" in txt else ""
        sources = [re.sub(r"^\[\d+\]\s*", "", x.strip()) for x in tail.splitlines() if re.match(r"\s*\[\d+\]", x)][:20]
    for g in (jload(edit / "shots.json") or {}).values():
        if isinstance(g, dict) and g.get("from") and g.get("file"):
            line = f"{g.get('title') or ''}" + (f" by {g['by']}" if g.get("by") else "") + (f" ({g['license']})" if g.get("license") else "") + f": {g['from']}"
            if line not in credits:
                credits.append(line)
    music = (jload(edit / "audio" / "music.json") or {}).get("credit") if (edit / "audio" / "music.mp3").exists() else None
    voice = None
    if (jload(edit / "timing.json") or {}).get("engine") == "pocket":      # the voice model's licence asks for a credit
        try:
            sys.path.insert(0, str(HERE.parents[1] / "animated-video" / "scripts"))
            import studio
            voice = studio.POCKET_CREDIT
        except Exception:
            voice = "Voice: Pocket TTS (Kyutai), CC BY 4.0"
    return {"sources": sources, "credits": credits, "music": music, "voice": voice}


def full_description(kit, edit):
    """The description as it is pasted into YouTube: the opening, the chapters, the sources and credits, the hashtags."""
    cr, ch = credits_of(edit), chapters_of(edit, kit)
    out = [str(kit.get("description") or "").strip(), ""]
    if len(ch) >= 3:
        out += ["Chapters", *[f"{mmss(t)} {n}" for t, n in ch], ""]
    if cr["sources"]:
        out += ["Sources", *[f"- {u}" for u in cr["sources"]], ""]
    if cr["credits"]:
        out += ["Footage and pictures", *[f"- {c}" for c in cr["credits"]], ""]
    if cr["music"]:
        out += ["Music", str(cr["music"]), ""]
    if cr["voice"]:
        out += ["Voice", str(cr["voice"]), ""]
    hs = [h if h.startswith("#") else "#" + h for h in (str(x).strip() for x in kit.get("hashtags") or []) if h]
    if hs:
        out += [" ".join(hs), ""]
    return "\n".join(out).strip() + "\n"


def state(edit):
    """Everything the app's Publish view shows, and what is still missing."""
    edit = Path(edit).resolve()      # the skills run it with a path relative to the library; the kit's file names the real folder
    kit, idea, thumb = jload(edit / "kit.json") or {}, jload(edit / "idea.json") or {}, jload(edit / "thumb.json") or {}
    ex = edit / "exports"
    thumbs = sorted(f.name for f in ex.glob("thumbnail-*.jpg")) if ex.is_dir() else []
    made = jload(ex / "thumbnails.json") or {}
    test = jload(edit / "test" / "result.json")
    g = gaps(edit)
    ch = chapters_of(edit, kit)
    return {"edit": str(edit), "has": bool(kit.get("description") or kit.get("titles") or thumbs),
            "idea": idea, "titles": [str(t) for t in kit.get("titles") or []], "title": str(kit.get("title") or ""),
            "thumbnails": [{"name": n, **{k: v for k, v in (made.get(n) or {}).items() if k not in ("hash", "seen_sig", "cut")}} for n in thumbs],
            "sheet": (ex / "thumbnails-sheet.jpg").is_file(), "vertical": vertical(edit),
            "stamp": max([int((ex / n).stat().st_mtime) for n in thumbs] or [0]),      # the page shows a remade thumbnail, not the one it kept
            "description": full_description(kit, edit) if kit.get("description") else "",
            "tags": [str(t) for t in kit.get("tags") or []], "hashtags": [str(h) for h in kit.get("hashtags") or []],
            "chapters": [[mmss(t), n] for t, n in ch] if len(ch) >= 3 else [], "pinned": str(kit.get("pinned") or ""),
            "test": test if isinstance(test, dict) else None, "gaps": g, "left": sum(len(v) for v in g.values()),
            "video": bool(video_of(edit)), "length": round(length_of(edit), 1)}


def cmd_kit(edit):
    edit = Path(edit)
    kit = jload(edit / "kit.json")
    if not isinstance(kit, dict) or not kit.get("description"):
        sys.exit('ERROR: write EDIT/kit.json first: {"titles": [3], "title": "the chosen one", "description": "...", "tags": [...], "hashtags": [...], "pinned": "..."}')
    g = gaps(edit, ("titles", "kit"))
    n = 0
    for s, fs in g.items():
        for f in fs:
            print(f"FIX  [{s}] {f}")
            n += 1
    (edit / "exports").mkdir(exist_ok=True)
    st = state(edit)
    ts = st["titles"]
    md = ["# Publishing kit", "", "## Title", st["title"] or (ts[0] if ts else ""), "", "## Title options to test", *[f"- {t}" for t in ts], "",
          "## Description", "", st["description"].rstrip(), ""]
    if st["tags"]:
        md += ["## Tags", ", ".join(st["tags"]), ""]
    if st["pinned"]:
        md += ["## First comment (pin it)", st["pinned"], ""]
    if st["thumbnails"]:
        md += ["## Thumbnails", *[f"- {t['name']}" + (f": {t['why']}" if t.get("why") else "") + (" (generated picture)" if t.get("ai") else "") for t in st["thumbnails"]], ""]
    (edit / "exports" / "publish.md").write_text("\n".join(md), encoding="utf-8")
    (edit / "exports" / "publish.json").write_text(json.dumps({**st, "made": int(time.time())}, indent=1), encoding="utf-8")
    print(f"KIT {edit / 'exports' / 'publish.md'}")
    return 1 if n else 0


# ---------------------------------------------------------------- thumbnails
def clean_video(edit):
    """The video with no captions on it where the folder keeps one (film.mp4), else the finished file."""
    edit = Path(edit)
    return edit / "film.mp4" if (edit / "film.mp4").is_file() else video_of(edit)


def frame_at(edit, sec):
    import cv2
    v = clean_video(edit)
    if v is None:
        return None
    cap = cv2.VideoCapture(str(v))
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(sec)) * 1000)
    ok, fr = cap.read()
    cap.release()
    return fr if ok else None


def best_frame(edit, sec, reach=1.0):
    """The frame to build on near second `sec`: of nine within `reach` seconds, the sharpest that is not mid-move (a
    cut, a wipe, a blur) and not dark, a little in favour of the asked second. Returns (frame, second, {"sharp", "light"})."""
    import cv2
    v = clean_video(edit)
    if v is None:
        return None, None, {}
    cap = cv2.VideoCapture(str(v))
    total = (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    got, prev = [], None
    for k in range(-4, 5):
        t = float(sec) + k * reach / 4
        if t < 0 or (total and t > total - 0.05):
            continue
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(fr, (480, max(1, int(480 * fr.shape[0] / fr.shape[1])))), cv2.COLOR_BGR2GRAY)
        sharp, light = float(cv2.Laplacian(g, cv2.CV_64F).var()), float(g.mean())
        move = float(cv2.absdiff(g, prev).mean()) if prev is not None and prev.shape == g.shape else 0.0
        prev = g
        got.append({"t": round(t, 2), "fr": fr, "sharp": sharp, "light": light, "move": move})
    cap.release()
    if not got:
        return None, None, {}
    for i, c in enumerate(got):      # a frame is mid-move when it differs much from the one before or the one after
        c["move"] = max(c["move"], got[i + 1]["move"] if i + 1 < len(got) else 0.0)
    top = max(c["sharp"] for c in got) or 1.0
    best = max(got, key=lambda c: c["sharp"] / top - min(1.0, c["move"] / 18.0) - (0.6 if c["light"] < 20 else 0) - 0.12 * abs(c["t"] - float(sec)) / reach)
    return best["fr"], best["t"], {"sharp": round(best["sharp"], 1), "light": round(best["light"], 1)}


def gen_picture(edit, prompt, tall=False, post=None):
    """A generated picture for a thumbnail (the user's OpenAI key, paid), kept in exports/gen/ under its prompt so
    it is never paid for twice. Returns (frame, "") or (None, why). `post` stands in for the request in the self-test."""
    import base64
    import hashlib
    import cv2
    edit = Path(edit)
    tj, brief = jload(edit / "thumb.json") or {}, jload(edit / "brief.json") or {}
    f = edit / "exports" / "gen" / (hashlib.sha1(f"{prompt}|{tall}".encode()).hexdigest()[:12] + ".png")
    if f.is_file():
        fr = cv2.imread(str(f))
        if fr is not None:
            return fr, ""
    if tj.get("paid") is not True and not brief.get("ai"):
        return None, "a generated picture costs money and the user has not said yes"
    try:
        if post is None:
            import longvideo
            k = longvideo.openai_key()
            if not k:
                return None, "no OpenAI key in Settings, Connections"
            post = lambda body: longvideo.http_json("https://api.openai.com/v1/images/generations",   # noqa: E731
                                                    {"Authorization": f"Bearer {k}", "Content-Type": "application/json"}, body, timeout=240)
        d = post({"model": str(tj.get("model") or __import__("os").environ.get("STUDIO_IMAGE_MODEL") or "gpt-image-1"), "n": 1, "size": "1024x1536" if tall else "1536x1024",
                  "prompt": str(prompt) + " One clear subject, strong contrast, a calm dark area for a headline. No text, no letters, no logos, no watermark, no real person's face."})
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(base64.b64decode(d["data"][0]["b64_json"]))
        fr = cv2.imread(str(f))
        return (fr, "") if fr is not None else (None, "the picture that came back could not be read")
    except Exception as e:   # noqa: BLE001  (refused, out of credit, a changed API)
        said = ""
        try:
            said = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")[:140] if hasattr(e, "read") else ""
        except Exception:   # noqa: BLE001
            pass
        return None, f"the request failed: {type(e).__name__}" + (f" ({said})" if said else "") + ('. If OpenAI has retired this picture model, name the current one in thumb.json as "model"' if "model" in said.lower() else "")


def frames_of(edit, want=8):
    """Pictures a thumbnail can be built on, best first: the fetched shots, frames of the video without its captions,
    and the stills only when there is no video to take a clean frame from (a still has the caption drawn on it)."""
    import cv2
    edit = Path(edit)
    files = []
    for g in (jload(edit / "shots.json") or {}).values():
        if isinstance(g, dict) and g.get("file") and (edit / g["file"]).is_file():
            files.append(edit / g["file"])
    if (edit / "stills").is_dir() and clean_video(edit) is None:
        files += sorted(f for f in (edit / "stills").iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png"))
    got = []
    for f in files:
        if f.suffix.lower() in (".jpg", ".jpeg", ".png"):
            fr = cv2.imread(str(f))
            if fr is not None:
                got.append((f.name, fr))
    v = clean_video(edit)
    if v is not None and len(got) < want:
        cap = cv2.VideoCapture(str(v))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        for k in range(12):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (0.08 + 0.84 * k / 11)))
            ok, fr = cap.read()
            if ok:
                got.append((f"{v.name}@{k}", fr))
        cap.release()
    faces = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml") if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data") else None
    scored = []
    for name, fr in got:
        g = cv2.cvtColor(cv2.resize(fr, (480, max(1, int(480 * fr.shape[0] / fr.shape[1])))), cv2.COLOR_BGR2GRAY)
        sc = min(1.0, cv2.Laplacian(g, cv2.CV_64F).var() / 600.0) + 0.5 * (1 - abs(float(g.mean()) - 125) / 125)
        if faces is not None and len(faces.detectMultiScale(g, 1.2, 5, minSize=(60, 60))) > 0:
            sc += 0.8
        scored.append((sc, name, fr))
    scored.sort(key=lambda x: -x[0])
    return [(n, fr) for _, n, fr in scored[:want]]


PROBE = """<script>(function(){function go(){var W=innerWidth,H=innerHeight,d=document;
var txt=function(e){return [].some.call(e.childNodes,function(n){return n.nodeType===3&&n.nodeValue.trim().length>0})};
var out={w:W,h:H,words:[].map.call(d.querySelectorAll('[data-words]'),function(e){var rg=d.createRange();rg.selectNodeContents(e);var k=rg.getBoundingClientRect(),b=e.getBoundingClientRect();var r=k.width?{left:k.left,right:k.right,top:b.top,bottom:b.bottom}:b;
var cut=false;for(var a=e.parentElement;a&&a!==d.body;a=a.parentElement){if(getComputedStyle(a).overflow!=='visible'){var q=a.getBoundingClientRect();if(r.left<q.left-2||r.right>q.right+2||r.top<q.top-2||r.bottom>q.bottom+2)cut=true}}
if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflow!=='visible')cut=true;
return{text:e.innerText.replace(/\\s+/g,' ').trim(),size:parseFloat(getComputedStyle(e).fontSize),x:r.left,y:r.top,r:r.right,b:r.bottom,cut:cut}}),
broken:[].filter.call(d.images,function(i){return !i.complete||!i.naturalWidth}).map(function(i){return i.getAttribute('src')}),
over:d.documentElement.scrollWidth>W+2||d.documentElement.scrollHeight>H+2,
small:[].filter.call(d.querySelectorAll('body *'),function(e){return txt(e)&&!/^(SCRIPT|STYLE|TITLE)$/.test(e.tagName)&&!e.closest('svg')&&parseFloat(getComputedStyle(e).fontSize)*1280/W<SMALL}).length};
d.documentElement.setAttribute('data-probe',JSON.stringify(out))}
(d=document,d.fonts&&d.fonts.ready?d.fonts.ready:Promise.resolve()).then(function(){setTimeout(go,250)})})();</script>"""


def page_faults(m, words, size):
    """What is wrong with a designed page as the browser drew it (the probe's measures). The same rules as a composed
    thumbnail: few words, large, inside the picture, clear of the corner where the length is drawn."""
    out, W, H = [], size[0], size[1]
    ws = m.get("words") or []
    said = " ".join(w["text"] for w in ws)
    if str(words or "").strip() and not ws:
        out.append('its page draws no headline the tool can measure: put data-words on the element that holds the words')
    if len(said.split()) > 5:
        out.append(f"its page shows {len(said.split())} words in the headline; 5 at most")
    if keys(words) and ws and not (keys(words) & keys(said)):
        out.append(f'its page says "{said[:40]}" but the concept\'s words are "{str(words)[:40]}": make them the same')
    for w in ws:
        if w["size"] * 1280 / W < TYPE_MIN_PAGE:
            out.append(f'"{w["text"][:24]}" is {w["size"] * 1280 / W:.0f} px tall on a 1280 picture; {TYPE_MIN_PAGE} at least to be read on a phone')
        if w.get("cut"):
            out.append(f'"{w["text"][:24]}" is cut off by the box it sits in: make it smaller or the box wider')
        if w["x"] < -2 or w["y"] < -2 or w["r"] > W + 2 or w["b"] > H + 2:
            out.append(f'"{w["text"][:24]}" runs off the picture')
        elif w["r"] > 0.80 * W and w["b"] > 0.84 * H:
            out.append(f'"{w["text"][:24]}" sits in the bottom right corner, under the video\'s length: move it')
    if m.get("broken"):
        out.append("a picture on the page did not load: " + ", ".join(str(b)[:40] for b in m["broken"][:3]))
    if m.get("small"):
        out.append(f"{m['small']} piece(s) of small type on the page: nothing under {PAGE_SMALL} px is read in a feed; make it large or take it out")
    if m.get("over"):
        out.append("the page is bigger than the picture: something overflows it")
    return out


TYPE_MIN_PAGE = 84


def render_page(page, out, size, run=None):
    """A designed thumbnail page drawn by the animation tool's browser: (the measures, "") or (None, why). The page is
    measured first (a copy with a probe that writes what it finds into the page), then photographed as it is."""
    import html as html_
    import subprocess
    from PIL import Image
    page, out = Path(page), Path(out)
    if not page.is_file():
        return None, f"{page.name} is not written yet"
    if run is None:
        import longvideo
        exe = longvideo.chrome()
        if not exe:
            return None, "the animation tool's browser is missing (the setup skill installs it)"
        run = lambda args: subprocess.run([str(exe), "--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",   # noqa: E731
                                           f"--window-size={size[0]},{size[1]}", "--virtual-time-budget=3000", *args], capture_output=True, text=True, timeout=120)
    probe = page.with_name(f".probe-{page.name}")
    src = page.read_text(encoding="utf-8")
    add = PROBE.replace("SMALL", str(PAGE_SMALL))
    probe.write_text(src.replace("</body>", add + "</body>") if "</body>" in src else src + add, encoding="utf-8")
    try:
        r = run(["--dump-dom", probe.as_uri()])
    finally:
        probe.unlink(missing_ok=True)
    m = re.search(r'data-probe="([^"]*)"', getattr(r, "stdout", "") or "")
    try:
        meas = json.loads(html_.unescape(m.group(1))) if m else None
    except ValueError:
        meas = None
    if not isinstance(meas, dict):
        return None, "the page could not be measured (a script error on it, or it never finished loading)"
    png = out.with_suffix(".png")
    png.unlink(missing_ok=True)
    run([f"--screenshot={png}", page.as_uri()])
    if not png.is_file() or png.stat().st_size < 2000:
        return None, "the page did not draw"
    im = Image.open(png).convert("RGB")
    if im.size != tuple(size):
        im = im.resize(tuple(size), Image.LANCZOS)
    im.save(out, quality=93)
    png.unlink(missing_ok=True)
    return meas, ""


def cmd_frame(edit, sec, cut=False):
    """A clean picture of the video for a designed thumbnail to use: thumb/frame-<sec>.jpg, the sharpest still frame
    near that second with no captions on it, and with --cut its subject alone on a clear ground: thumb/cut-<sec>.png."""
    import cv2
    from PIL import Image
    import thumbs
    edit = Path(edit)
    fr, t, m = best_frame(edit, sec)
    if fr is None:
        sys.exit("ERROR: no frame there: the video has no finished file yet, or the second is past its end")
    d = edit / "thumb"
    d.mkdir(exist_ok=True)
    tag = f"{float(t):.1f}".rstrip("0").rstrip(".")
    f = d / f"frame-{tag}.jpg"
    cv2.imwrite(str(f), fr, [cv2.IMWRITE_JPEG_QUALITY, 94])
    print(f"FRAME {f}  ({fr.shape[1]}x{fr.shape[0]}, sharpness {m.get('sharp')}, light {m.get('light')})")
    if cut:
        c = thumbs.cutout(Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)))
        box, share = thumbs.subject_box(c) if c is not None else (None, 0.0)
        q = (c.info.get("cut") if c is not None else None) or {}
        if c is None or box is None:
            print("FIX  no single subject stands clear of its background in that frame: choose another moment, or use the whole frame")
            return 1
        g = d / f"cut-{tag}.png"
        c.crop(box).save(g)
        print(f"CUT   {g}  ({box[2] - box[0]}x{box[3] - box[1]}, {share:.0%} of the frame" + (f", {q}" if q else "") + "). Look at it before using it: a torn edge or a missing piece shows on a thumbnail")
    return 0


KIT_CSS = """/* Framewise thumbnail kit: written by `package.py thumbkit`, do not edit. Link it from a page in this folder. */
%FACES%
html, body { margin: 0; width: %W%px; height: %H%px; overflow: hidden; background: #0A0A0A; }
body { position: relative; font-family: 'Anton', Impact, 'Arial Black', sans-serif; color: #fff; -webkit-font-smoothing: antialiased; }
.fill { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.words { position: absolute; margin: 0; font-weight: 400; line-height: .92; letter-spacing: .005em; text-transform: uppercase; font-size: %BIG%px; text-shadow: 0 6px 30px rgba(0,0,0,.55); }
.words .mark { color: var(--accent, #FFD400); }
.bar { display: inline-block; padding: .06em .22em .02em; background: #0A0A0A; color: #fff; }
.bar.light { background: #fff; color: #0A0A0A; text-shadow: none; }
.bar.hi { background: var(--accent, #FFD400); color: #0A0A0A; text-shadow: none; }
.serif { font-family: 'PlayfairDisplay', 'Fraunces', Georgia, serif; text-transform: none; letter-spacing: -.01em; line-height: 1.02; }
.under { background: linear-gradient(var(--accent, #E5372C), var(--accent, #E5372C)) 0 100% / 100% .09em no-repeat; padding-bottom: .08em; }
.tilt { transform: rotate(-4deg); transform-origin: left bottom; }
.shade-l { position: absolute; inset: 0; background: linear-gradient(90deg, rgba(0,0,0,.82) 0%, rgba(0,0,0,.5) 38%, rgba(0,0,0,0) 68%); }
.shade-b { position: absolute; inset: 0; background: linear-gradient(0deg, rgba(0,0,0,.86) 0%, rgba(0,0,0,0) 55%); }
.vignette { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 45%, rgba(0,0,0,.7) 100%); }
.glow { filter: drop-shadow(0 0 28px var(--accent, #FFD400)) drop-shadow(0 0 80px var(--accent, #FFD400)); }
.cut { position: absolute; filter: drop-shadow(0 18px 40px rgba(0,0,0,.6)); }
.cut.rim { filter: drop-shadow(0 0 3px #fff) drop-shadow(0 0 3px #fff) drop-shadow(0 18px 40px rgba(0,0,0,.6)); }
.inset { position: absolute; border-radius: 50%; overflow: hidden; border: 10px solid #fff; box-shadow: 0 16px 50px rgba(0,0,0,.6); }
.inset img { width: 100%; height: 100%; object-fit: cover; }
.arrow { position: absolute; overflow: visible; fill: none; stroke: var(--accent, #E5372C); stroke-width: 16; stroke-linecap: round; stroke-linejoin: round; filter: drop-shadow(0 6px 14px rgba(0,0,0,.5)); }
.ring { position: absolute; border: 12px solid var(--accent, #E5372C); border-radius: 50%; filter: drop-shadow(0 6px 14px rgba(0,0,0,.5)); }
.stripe { position: absolute; top: 0; right: 0; width: 0; height: 0; border-style: solid; border-width: 0 %STRIPE%px %STRIPE%px 0; border-color: transparent var(--accent, #FF7A00) transparent transparent; }
.grain::after { content: ''; position: absolute; inset: 0; opacity: .08; background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2'/></filter><rect width='200' height='200' filter='url(%23n)'/></svg>"); mix-blend-mode: overlay; pointer-events: none; }
"""


def cmd_thumbkit(edit):
    """thumb/kit.css for the designed pages of this video: the heavy faces Framewise already has on this computer,
    the picture's size, and the handful of devices the recipes use (label bars, an underline, an arrow, a ring, an
    inset circle, shades, a glow). A page links it and draws only what is its own."""
    import thumbs
    edit = Path(edit)
    d = edit / "thumb"
    d.mkdir(exist_ok=True)
    W, H = (1080, 1920) if vertical(edit) else (1280, 720)
    try:
        thumbs.font(40)          # makes sure the headline face is on this computer
    except Exception:   # noqa: BLE001
        pass
    fonts = sorted((thumbs.home() / "fonts").glob("*.ttf")) if (thumbs.home() / "fonts").is_dir() else []
    faces = "\n".join(f"@font-face {{ font-family: '{f.stem.split('-')[0]}'; src: url('{f.as_uri()}'); font-weight: 100 900; }}" for f in fonts)
    css = KIT_CSS.replace("%FACES%", faces).replace("%W%", str(W)).replace("%H%", str(H)).replace("%BIG%", str(round(W * 0.13))).replace("%STRIPE%", str(round(W * 0.09)))
    (d / "kit.css").write_text(css, encoding="utf-8")
    print(f"KIT   {d / 'kit.css'}  ({W}x{H}; faces: {', '.join(f.stem.split('-')[0] for f in fonts) or 'the system heavy face'})")
    print(f'PAGE  write {d}/1.html (and 2, 3): <link rel="stylesheet" href="kit.css">, the headline in an element with data-words, pictures from `frame EDIT SEC --cut`')
    return 0


def cmd_feed(edit, q="", fetch=None, find=None):
    """thumb/feed.jpg: this video's thumbnails where they will really be seen, mixed among the thumbnails of the videos
    people watched on the subject (the trends skill's outliers, the user's YouTube key). For judging only: the other
    channels' pictures are fetched for this one sheet, shown small, and never kept on their own or reused."""
    import io
    import urllib.request
    from PIL import Image, ImageDraw
    import thumbs
    edit = Path(edit)
    ex = edit / "exports"
    mine = sorted(ex.glob("thumbnail-*.jpg"))
    if not mine or vertical(edit):
        print("FEED skipped: " + ("a tall cover is not shown in this kind of feed" if mine else "no thumbnails yet (run thumbs first)"))
        return 0
    kit = jload(edit / "kit.json") or {}
    title = str(kit.get("title") or ((kit.get("titles") or [""])[0]) or "")
    q = q or " ".join(sorted(keys(title), key=lambda w: -len(w))[:3]) or str((jload(edit / "brief.json") or {}).get("prompt") or "")[:60]
    rows = []
    try:
        if find is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_trends", HERE.parents[1] / "trends" / "scripts" / "trends.py")
            tm = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(tm)
            find = lambda s: tm.find(s, days=365, kind="long")["rows"]   # noqa: E731
        rows = find(q)
    except Exception as e:   # noqa: BLE001  (no key, the allowance used, no connection)
        print(f"FEED skipped: the watched videos on the subject could not be listed ({str(e)[:90]}). The sheet from `thumbs` still shows the three at a phone's sizes.")
        return 0
    fetch = fetch or (lambda vid: urllib.request.urlopen(urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", headers={"User-Agent": "framewise"}), timeout=20).read())
    theirs = []
    for r in rows:
        if len(theirs) >= 9 - len(mine[:3]):
            break
        try:
            theirs.append((Image.open(io.BytesIO(fetch(r["id"]))).convert("RGB"), r["title"], r["channel"]))
        except Exception:   # noqa: BLE001
            continue
    if len(theirs) < 3:
        print("FEED skipped: fewer than three watched videos were found on the subject; try `feed EDIT --q \"<the subject as people search it>\"`")
        return 0
    cards, spots = [], {1: 0, 4: 1, 6: 2}        # ours go second, fifth and seventh: never first, never side by side
    its = iter(theirs)
    for k in range(len(theirs) + len(mine[:3])):
        if k in spots and spots[k] < len(mine[:3]):
            cards.append((Image.open(mine[spots[k]]).convert("RGB"), title or "This video", "Your channel", spots[k] + 1))
        else:
            n = next(its, None)
            if n:
                cards.append((*n, 0))
    tw, th, pad = 336, 189, 20
    cols = 3
    rows_n = (len(cards) + cols - 1) // cols
    sheet = Image.new("RGB", (pad + cols * (tw + pad), pad + rows_n * (th + 78)), (15, 15, 15))
    dr = ImageDraw.Draw(sheet)
    f1, f2 = thumbs.ui_font(15, True), thumbs.ui_font(12)
    for i, (im, ti, chn, n) in enumerate(cards):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + 78)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        line = ti if len(ti) <= 42 else ti[:40].rsplit(" ", 1)[0] + "…"
        dr.text((x, y + th + 8), line, font=f1, fill=(241, 241, 241))
        dr.text((x, y + th + 30), chn[:44] + (f"   ·   yours, thumbnail {n}" if n else ""), font=f2, fill=(170, 170, 170))
    d = edit / "thumb"
    d.mkdir(exist_ok=True)
    sheet.save(d / "feed.jpg", quality=90)
    print(f"FEED  {d / 'feed.jpg'}: your {len(mine[:3])} among {len(theirs)} videos people watched on “{q}”. Read it and say, for each of yours, whether the eye "
          "goes to it before its neighbours and why. One that disappears beside them is redesigned (a different recipe, a simpler picture), not recoloured.")
    return 0


def cmd_thumbs(edit, title=""):
    """Three thumbnails, one a concept of thumb.json, each on a different picture where the video has three."""
    import cv2
    from PIL import Image
    import thumbs
    edit = Path(edit)
    kit, tj = jload(edit / "kit.json") or {}, jload(edit / "thumb.json") or {}
    title = title or str(kit.get("title") or ((kit.get("titles") or [""])[0]) or (jload(edit / "scenes.json") or {}).get("title") or "")
    cs = concepts_of(tj, title)
    if not cs:
        sys.exit("ERROR: no thumb.json and no title: write EDIT/thumb.json first (package.py check EDIT --stage thumb says how)")
    pool = frames_of(edit)
    if not pool:
        sys.exit("ERROR: no picture to build a thumbnail on: the video has no finished file, shots or stills yet")
    look = (jload(edit / "scenes.json") or {}).get("look")
    accent = look.get("accent") if isinstance(look, dict) and look.get("accent") else "#4D8DFF"
    tall = vertical(edit)

    def pic(ref, i, at=None, note=None):
        if at is not None:
            fr, t, m = best_frame(edit, at)
            if fr is not None:
                if note is not None:
                    note.update({"at": t, **m})
                return fr
        if ref:
            p = edit / str(ref) if (edit / str(ref)).is_file() else Path(str(ref))
            fr = cv2.imread(str(p)) if p.is_file() else None
            if fr is not None:
                return fr
        return pool[i % len(pool)][1]
    out = edit / "exports"
    out.mkdir(exist_ok=True)
    for old in out.glob("thumbnail-*.jpg"):
        old.unlink()
    meta, used = {"v": 2, "tool": THUMBS_TOOL}, []
    for i, c in enumerate(cs, 1):
        note, base = {}, None
        if c.get("page"):        # a designed picture: drawn by the browser from the page Claude wrote, then measured
            size = (1080, 1920) if tall else (1280, 720)
            meas, why = render_page(edit / str(c["page"]), out / f"thumbnail-{i}.jpg", size)
            if meas is not None:
                faults = page_faults(meas, c.get("words"), size)
                big = max([w["size"] * 1280 / size[0] for w in meas.get("words") or []] or [0])
                used.append("page:" + str(c.get("recipe")))
                meta[f"thumbnail-{i}.jpg"] = {"layout": "page", "asked": "page", "recipe": str(c.get("recipe") or ""), "focus": str(c.get("focus") or ""),
                                              "words": str(c.get("words") or ""), "why": str(c.get("why") or ""), "fell": "", "type": round(big), "type_min": TYPE_MIN_PAGE,
                                              "page": str(c["page"]), "page_faults": faults, "hash": str(thumbs.dhash(out / f"thumbnail-{i}.jpg"))}
                continue
            note["page_faults"] = [f"its designed page was not used ({why}); it is built on the video's frame instead. Write {c['page']} and run thumbs again"]
            print(f"PAGE  thumbnail {i}: {why}; built on the video's frame instead")
        if c.get("make"):
            base, why = gen_picture(edit, c["make"], tall)
            note.update({"ai": "openai"} if base is not None else {"make_skipped": why})
            if base is None:
                print(f"PAID thumbnail {i}: {why}; built on the video's frame instead")
        if base is None:
            base = pic(c.get("frame"), i - 1, c.get("at"), note)
        im = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB))
        two = Image.fromarray(cv2.cvtColor(pic(c.get("second"), i, c.get("second_at")), cv2.COLOR_BGR2RGB)) if c.get("layout") == "split" else None
        lay = c.get("layout") if c.get("layout") in LAYOUTS else ("band" if c.get("page") and c.get("words") else "frame")
        if tall and lay in ("right", "left", "split"):      # a tall cover has no room beside the subject
            lay = "band" if c.get("words") else "frame"
        got = thumbs.make(im, c.get("words") or "", out / f"thumbnail-{i}.jpg", layout=lay, accent=accent, mark=c.get("mark"),
                          second=two, size=(1080, 1920) if tall else None)
        used.append(got)
        last = dict(thumbs.LAST)
        meta[f"thumbnail-{i}.jpg"] = {"layout": got, "asked": c.get("layout"), "words": str(c.get("words") or ""), "why": str(c.get("why") or ""),
                                      "fell": last.get("fell") if lay == c.get("layout") and not c.get("page") else "", "type": last.get("type") or 0,
                                      "type_min": int(thumbs.TYPE_MIN * (1.5 if tall else 1)), "cut": last.get("cut"),
                                      "hash": str(thumbs.dhash(out / f"thumbnail-{i}.jpg")), **note}
    names = [n for n in meta if n.startswith("thumbnail-")]
    (out / "thumbnails.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    ln = length_of(edit)
    thumbs.sheet([out / n for n in names], title or "The video's title", out / "thumbnails-sheet.jpg", mmss(ln) if ln else "8:42")
    print(f"THUMBS {len(names)} in {out}: " + " ".join(names) + "   layouts: " + " ".join(used))
    print(f"LOOK  {out / 'thumbnails-sheet.jpg'}: all three at a phone's sizes. Read it, then `seen EDIT N \"what a viewer sees\"` for each, or change a concept and run thumbs again")
    for f in made_gaps(edit):
        if "not been looked at" not in f:
            print(f"FIX  [thumb] {f}")
    if len(set(used)) < min(2, len(used)):
        print("FIX  every thumbnail came out as the same layout (no clear subject to cut out, or no second picture): change a concept's layout or name its frame")
        return 1
    return 0


def demo():
    import tempfile
    assert keys("Why time slows down near light speed") == {"time", "slow", "down", "near", "light", "speed"}
    assert sentences("One. Two? Three!") == ["One.", "Two?", "Three!"] and mmss(125.4) == "2:05"
    good_idea = {"viewer": "someone who lifts twice a week", "angle": "why the last two reps do most of the work",
                 "promise": "you will know how close to failure to train", "seen": ["a", "b"], "different": "it shows the study's own numbers on screen"}
    assert idea_gaps(good_idea) == [] and len(idea_gaps({})) == 1
    bad = idea_gaps({**good_idea, "viewer": "everyone who likes fitness a lot", "seen": ["a"]})
    assert any("everyone" in x for x in bad) and any("idea.seen" in x for x in bad), bad
    assert idea_gaps({**good_idea, "seen": [], "unchecked": True}) == []
    kit = {"titles": ["How close to failure should you train", "The last two reps do most of the work", "Training to failure: what 15 studies found"],
           "title": "The last two reps do most of the work", "description": "One line that stands alone.\nA second line.\nWhat it covers.",
           "tags": ["training to failure", "reps in reserve", "hypertrophy", "muscle growth", "lifting"], "hashtags": ["fitness", "#lifting"],
           "pinned": "How close to failure do you usually stop?"}
    thumb = {"concepts": [{"layout": "right", "words": "STOP HERE", "mark": "STOP"}, {"layout": "type", "words": "2 REPS LEFT"},
                          {"layout": "split", "words": "", "second": "b.jpg"}]}
    assert title_gaps(kit, good_idea, thumb) == [], title_gaps(kit, good_idea, thumb)
    tg = title_gaps({"titles": ["You WON'T BELIEVE this", "You won't believe this trick", "x" * 101]}, good_idea)
    assert any("capitals" in x for x in tg) and any("hype" in x for x in tg) and any("refuses" in x for x in tg) and any("promise or angle" in x for x in tg), tg
    assert any("reworded" in x for x in title_gaps({"titles": ["Why honey never spoils", "Why honey never ever spoils", "Bees and jars of old honey"]}))
    assert any("only repeat" in x for x in title_gaps(kit, None, {"concepts": [{"layout": "type", "words": "last two reps"}]}))
    assert thumb_gaps(thumb) == [], thumb_gaps(thumb)
    same = {"concepts": [{"layout": "type", "words": "big number"}] * 3}
    assert any("three times" in x for x in thumb_gaps(same))
    tb = thumb_gaps({"concepts": [{"layout": "band", "words": ""}, {"layout": "split", "words": "a", "at": -3}, {"layout": "nope", "words": "one two three four five six", "mark": "zzz"}]})
    assert len(tb) >= 6 and any('second inside' in x for x in tb), tb
    assert len(concepts_of({"words": "time stops", "mark": "stops"})) == 3 and thumb_gaps({"words": "time stops"}) == []
    # a designed page is a concept: it names its recipe and what the eye lands on, and two pages of one recipe with the same words are one picture
    pg = {"concepts": [{"page": "thumb/1.html", "recipe": "label", "focus": "the melted bell", "words": "ONLY 6?"}, {"page": "thumb/2.html", "recipe": "object", "focus": "one death list", "words": ""},
                       {"layout": "band", "words": "13,200 HOUSES GONE"}]}
    assert thumb_gaps(pg) == [], thumb_gaps(pg)
    bad = thumb_gaps({"concepts": [{"page": "thumb/1.png", "recipe": "nope", "words": "A"}, {"page": "thumb/2.html", "recipe": "label", "focus": "the bell tower", "words": "x"}, {"page": "thumb/3.html", "recipe": "label", "focus": "the bell tower", "words": "x"}]})
    assert any("recipe" in x for x in bad) and any('"focus"' in x for x in bad) and any(".html" in x for x in bad) and any("same layout with the same words" in x for x in bad), bad
    ok_m = {"w": 1280, "h": 720, "words": [{"text": "ONLY 6?", "size": 170, "x": 60, "y": 400, "r": 700, "b": 600}], "broken": [], "over": False, "small": 0}
    assert page_faults(ok_m, "ONLY 6?", (1280, 720)) == []
    pf = page_faults({"w": 1280, "h": 720, "words": [{"text": "one two three four five six", "size": 40, "x": 900, "y": 640, "r": 1290, "b": 730}], "broken": ["cut-4.png"], "over": True, "small": 2}, "BELL", (1280, 720))
    assert len(pf) == 7 and any("5 at most" in x for x in pf) and any("84 at least" in x for x in pf) and any("runs off" in x for x in pf) and any("did not load" in x for x in pf), pf
    assert any("bottom right" in x for x in page_faults({"words": [{"text": "GONE", "size": 120, "x": 1000, "y": 620, "r": 1260, "b": 715}]}, "GONE", (1280, 720)))
    assert any("cut off" in x for x in page_faults({"words": [{"text": "70,000", "size": 250, "x": 10, "y": 100, "r": 700, "b": 350, "cut": True}]}, "70,000", (1280, 720)))
    assert any("data-words" in x for x in page_faults({"words": []}, "GONE", (1280, 720))) and page_faults({"words": []}, "", (1280, 720)) == []
    with tempfile.TemporaryDirectory() as t:
        e = Path(t)
        assert state(e)["has"] is False and video_of(e) is None and hook_gaps(e) == []
        sc = {"title": "x", "scenes": [{"id": "a", "section": "The reps", "say": "The last two reps of a set do most of the work, but almost nobody reaches them."},
                                       {"id": "b", "section": "The study", "say": "Fifteen studies measured it, so we know how close you need to get."},
                                       {"id": "c", "section": "What to do", "say": "Stop two reps short, because that keeps the growth and drops the fatigue."}]}
        (e / "scenes.json").write_text(json.dumps(sc), encoding="utf-8")
        (e / "timing.json").write_text(json.dumps({"length": 200, "scenes": [{"id": "a", "start": 0}, {"id": "b", "start": 40}, {"id": "c", "start": 120}]}), encoding="utf-8")
        (e / "kit.json").write_text(json.dumps(kit), encoding="utf-8")
        (e / "idea.json").write_text(json.dumps(good_idea), encoding="utf-8")
        (e / "thumb.json").write_text(json.dumps(thumb), encoding="utf-8")
        (e / "research.md").write_text("# R\n\n## Sources\n[1] A paper, Journal, 2021, https://example.org/a\n", encoding="utf-8")
        assert chapters_of(e) == [(0.0, "The reps"), (40.0, "The study"), (120.0, "What to do")]
        assert hook_gaps(e, kit, good_idea) == [] and copy_gaps(e) == [], (hook_gaps(e, kit, good_idea), copy_gaps(e))
        assert kit_gaps(kit, e) == [], kit_gaps(kit, e)
        assert cmd_kit(e) == 0
        md, pj = (e / "exports" / "publish.md").read_text(encoding="utf-8"), json.loads((e / "exports" / "publish.json").read_text(encoding="utf-8"))
        assert "0:40 The study" in md and "https://example.org/a" in md and "#fitness #lifting" in md and "pin it" in md, md
        assert pj["left"] == 1 and pj["gaps"]["thumb"] and pj["chapters"][1] == ["0:40", "The study"], pj["gaps"]      # b.jpg is not a file
        (e / "b.jpg").write_bytes(b"x")
        assert state(e)["left"] == 0 and cmd_check(e) == 0
        # a script that greets, lists and winds down
        sc["scenes"][0]["say"] = "Hello and welcome back to the channel, in this video we look at lifting."
        sc["scenes"][2]["say"] = "Thanks for watching, see you next time."
        (e / "scenes.json").write_text(json.dumps(sc), encoding="utf-8")
        hg, cg = hook_gaps(e, kit, good_idea), copy_gaps(e)
        assert any("greeting" in x for x in hg) and any("title" in x for x in hg), hg
        assert any("winds down" in x for x in cg), cg
        # a filmed video: words with times, chapters given by hand, a late start
        (e / "scenes.json").unlink(); (e / "timing.json").unlink()
        (e / "words.json").write_text(json.dumps([{"w": w, "start": 3.0 + i * 0.4, "end": 3.3 + i * 0.4} for i, w in enumerate("the last two reps do most of the work".split())]), encoding="utf-8")
        assert any("first 3.0 s" in x for x in hook_gaps(e, kit))
        k2 = {**kit, "chapters": [[0, "Start"], [5, "Too soon"], [60, "End"]]}
        assert any("chapters" in x for x in kit_gaps(k2, e)) and not any("chapters" in x for x in kit_gaps({**kit, "chapters": [[0, "A"], [30, "B"], [60, "C"]]}, e))
        assert any("5000 bytes" in x for x in kit_gaps({**kit, "description": "a\nb\n" + "x" * 5100}, e))
        assert any("hashtag" in x for x in kit_gaps({**kit, "hashtags": ["two words"]}, e)) and any("pinned" in x for x in kit_gaps({**kit, "pinned": ""}, e))
    with tempfile.TemporaryDirectory() as t:      # the thumbnails as made: measured, then looked at
        e = Path(t)
        (e / "exports").mkdir()
        for n in (1, 2, 3):
            (e / "exports" / f"thumbnail-{n}.jpg").write_bytes(b"x" * n)
        ok = {"layout": "band", "asked": "band", "words": "TWO WORDS", "type": 150, "type_min": 84, "sharp": 300, "light": 90, "fell": ""}
        def put(**m):
            (e / "exports" / "thumbnails.json").write_text(json.dumps({"v": 2, "tool": THUMBS_TOOL, **{f"thumbnail-{n}.jpg": {**ok, "hash": str(7 << (n * 12)), **m.get(str(n), {})} for n in (1, 2, 3)}}), encoding="utf-8")
        put()
        g = made_gaps(e)
        assert len(g) == 3 and all("not been looked at" in x for x in g), g
        try:
            cmd_seen(e, 1, "ok")
            raise AssertionError("a one-word look is refused")
        except SystemExit:
            pass
        for n in (1, 2, 3):
            assert cmd_seen(e, n, "the ship is clear and the words read") == 0
        assert made_gaps(e) == []
        (e / "exports" / "thumbnail-2.jpg").write_bytes(b"remade")
        assert len(made_gaps(e)) == 1 and "thumbnail 2" in made_gaps(e)[0]           # a remade picture is looked at again
        put(**{"1": {"fell": "the subject's edge comes out torn", "asked": "right", "layout": "frame"}, "2": {"type": 50}, "3": {"light": 5, "at": 9}})
        g = made_gaps(e)
        assert len(g) == 3 and "torn" in g[0] and "too small" in g[1] and "almost black" in g[2], g      # faults first, looking after
        put(**{"2": {"hash": str(7 << 12)}})
        assert any("nearly the same picture" in x for x in made_gaps(e))
        (e / "exports" / "thumbnails.json").write_text(json.dumps({"thumbnail-1.jpg": {"layout": "band"}}), encoding="utf-8")
        assert len(made_gaps(e)) == 1 and "older version" in made_gaps(e)[0]             # made by the older tool: made again
        try:
            import cv2
            import numpy as np
        except ImportError:
            cv2 = None
        if cv2 is not None:
            import base64
            png = base64.b64encode(cv2.imencode(".png", np.full((64, 96, 3), 120, np.uint8))[1].tobytes()).decode()
            calls = []
            def post(body):
                calls.append(body)
                return {"data": [{"b64_json": png}]}
            assert gen_picture(e, "a burning city", post=post)[0] is None and not calls      # no yes from the user: nothing is spent
            (e / "thumb.json").write_text(json.dumps({"paid": True}), encoding="utf-8")
            fr, why = gen_picture(e, "a burning city", post=post)
            assert fr is not None and len(calls) == 1 and "No text" in calls[0]["prompt"], why
            assert gen_picture(e, "a burning city", post=post)[0] is not None and len(calls) == 1     # kept: not paid for twice
            assert gen_picture(e, "another", post=lambda b: 1 / 0)[1].startswith("the request failed")
    print("package demo ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("edit"); p.add_argument("--stage", choices=STAGES)
    p = sub.add_parser("thumbs"); p.add_argument("edit"); p.add_argument("--title", default="")
    p = sub.add_parser("seen"); p.add_argument("edit"); p.add_argument("n", type=int); p.add_argument("note")
    p = sub.add_parser("frame"); p.add_argument("edit"); p.add_argument("sec", type=float); p.add_argument("--cut", action="store_true")
    sub.add_parser("thumbkit").add_argument("edit")
    p = sub.add_parser("feed"); p.add_argument("edit"); p.add_argument("--q", default="")
    sub.add_parser("kit").add_argument("edit")
    sub.add_parser("state").add_argument("edit")
    sub.add_parser("demo")
    a = ap.parse_args()
    if a.cmd == "state":
        print(json.dumps(state(a.edit)))
        return 0
    return {"check": lambda: cmd_check(a.edit, a.stage), "thumbs": lambda: cmd_thumbs(a.edit, a.title), "seen": lambda: cmd_seen(a.edit, a.n, a.note),
            "frame": lambda: cmd_frame(a.edit, a.sec, a.cut), "thumbkit": lambda: cmd_thumbkit(a.edit), "feed": lambda: cmd_feed(a.edit, a.q),
            "kit": lambda: cmd_kit(a.edit), "demo": demo}[a.cmd]()


if __name__ == "__main__":
    sys.exit(main())
