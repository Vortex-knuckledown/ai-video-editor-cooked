#!/usr/bin/env python3
"""The sounds of the things on screen: rain when it rains, a drop when water drops, coins when money lands.

A script names them per scene (scenes.json, each scene's "sounds"); this finds a real recording of each, cuts the part
that is wanted and hands it to the mix. Recordings come from Openverse's index (api.openverse.org, no key), only ones
their makers gave to the public domain (CC0, almost all from freesound.org), so a video that uses them can be
published anywhere with nothing owed. They are fetched onto this computer (~/.ai-video-editor/foley), never shipped.

  foley.py find "rain on a window" [--len 4]     what would be used, and the runners-up
  foley.py place EDIT                            every scene's sounds -> EDIT/audio/sounds.json and EDIT/audio/foley/*.wav
  foley.py demo                                  self-check (no internet)
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOME = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor")
CACHE = HOME / "foley"
UA = "video-tool/1.0"
API = "https://api.openverse.org/v1/audio/?"
SR = 48000
# a recording that is music, a voice or a bundle is never the sound of a thing
NOT = {"music", "song", "melody", "remix", "beat", "loop", "speech", "voice", "talking", "interview", "podcast", "pack", "mix",
       "synth", "bass", "drum", "guitar", "piano", "bpm"}
STOP = {"a", "an", "the", "of", "on", "in", "at", "to", "and", "with", "from", "into", "onto", "as", "is", "one", "some", "sound", "sfx"}
LEVELS = {"under": 0.20, "hit": 0.28}      # under: an air beneath the voice. hit: one event, heard clearly but below the voice
#                                            (measured against a narration at -19 dB: 0.85 put a hit 5 dB over the voice and clipped it)
MAX_PER_SCENE = 3


def toks(s):
    return [w for w in re.findall(r"[a-z]+", str(s).lower()) if w not in STOP and len(w) > 1]


def search(what, n=20, get=None):
    """Public-domain recordings for these words, best first by Openverse's own ranking."""
    q = urllib.parse.urlencode({"q": " ".join(toks(what)) or what, "license": "cc0", "page_size": n, "mature": "false"})
    if get:
        return get(API + q)
    with urllib.request.urlopen(urllib.request.Request(API + q, headers={"User-Agent": UA}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8")).get("results") or []


def rank(what, rows, seconds):
    """The recordings that can be this sound, best first. Every word asked for should be in the title or tags; the
    recording is long enough to cut from (or a short one-off for a hit) and never an hour of field tape."""
    want = set(toks(what))
    out = []
    for i, r in enumerate(rows):
        title = toks(r.get("title") or "")
        tags = set(t for x in r.get("tags") or [] for t in toks(x.get("name") if isinstance(x, dict) else x))
        if NOT & (set(title) | tags) and not NOT & want:
            continue
        dur = (r.get("duration") or 0) / 1000
        url = str(r.get("url") or "")
        if not url.lower().split("?")[0].endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a")) or dur < 0.15 or dur > 600:
            continue
        hit = len(want & set(title)) + 0.5 * len((want & tags) - set(title))
        if not want or hit < max(1, 0.5 * len(want)):
            continue
        fit = 1.0 if dur >= seconds else dur / max(seconds, 0.1)          # a short one can be looped, but a long one is better
        out.append((hit / len(want) + 0.3 * fit + 0.2 * (dur <= 90) - 0.01 * i, r))
    return [r for _, r in sorted(out, key=lambda x: -x[0])]


def fetch(r):
    """The recording on this computer (kept, so the same sound is never fetched twice), with who made it beside it."""
    CACHE.mkdir(parents=True, exist_ok=True)
    url = r["url"]
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + "." + url.lower().split("?")[0].rsplit(".", 1)[-1])
    if not f.is_file() or f.stat().st_size < 2000:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as resp:
            data = resp.read(40 * 1024 * 1024)
        f.write_bytes(data)
        f.with_suffix(".json").write_text(json.dumps({"title": r.get("title"), "by": r.get("creator"), "page": r.get("foreign_landing_url"),
                                                      "license": "CC0", "url": url}), encoding="utf-8")
    return f


def eleven_key():
    """The user's own ElevenLabs key (Settings, Connections), or None."""
    if os.environ.get("ELEVENLABS_API_KEY", "").strip():
        return os.environ["ELEVENLABS_API_KEY"].strip()
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "ai-editor" / "lib"))
        from ai_editor import keys
        return keys.get("elevenlabs")[0]
    except Exception:
        return None


def eleven_error(e):
    """An ElevenLabs refusal in plain words: which permission the key lacks and where to switch it on."""
    try:
        d = json.loads(e.read().decode("utf-8", "replace")).get("detail") or {}
        code, msg = (d.get("status") or d.get("code") or ""), (d.get("message") or "")
    except Exception:
        code, msg = "", ""
    if getattr(e, "code", 0) in (401, 403):
        return (f"ElevenLabs refused the key ({code or e.code}). Keys are restricted when made: on elevenlabs.io open Developers, API Keys, edit "
                "the key and switch on Sound Effects (and Text to Speech and Voices for the narrator). " + msg)[:300]
    return f"ElevenLabs: {code or getattr(e, 'code', '')} {msg}"[:300]


def generate(what, seconds, key=None, post=None):
    """A sound made for this video by ElevenLabs (the user's own account pays for it): {"file", "title", ...}. Kept in the
    cache by what was asked, so the same sound is never paid for twice."""
    key = key or eleven_key()
    if not key:
        raise RuntimeError("no ElevenLabs key is connected (Settings, Connections)")
    secs = round(max(0.5, min(30.0, float(seconds))), 1)
    f = CACHE / ("gen-" + hashlib.sha1(f"{what}|{secs}".encode()).hexdigest()[:16] + ".mp3")
    if not f.is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request("https://api.elevenlabs.io/v1/sound-generation",
                                     data=json.dumps({"text": what, "duration_seconds": secs, "prompt_influence": 0.5}).encode(),
                                     headers={"xi-api-key": key, "Content-Type": "application/json", "User-Agent": UA})
        try:
            data = post(req) if post else urllib.request.urlopen(req, timeout=120).read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(eleven_error(e))
        if len(data) < 2000:
            raise RuntimeError("ElevenLabs sent back no sound")
        f.write_bytes(data)
    return {"file": str(f), "title": what + " (made by ElevenLabs)", "creator": "ElevenLabs", "foreign_landing_url": None, "license": "made for this video"}


def cut(src, out, seconds, hit=False):
    """The part that is wanted, as a 48 kHz stereo WAV at one level: for a hit, from where the sound starts; for an air,
    the steadiest stretch of that length (looped when the recording is shorter), with soft edges."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.astype(np.float64)
    if x.shape[1] < SR // 20:
        raise ValueError("an empty recording")
    n = max(SR // 5, int(seconds * SR))
    hop = SR // 20
    env = np.array([np.sqrt((x[:, i:i + hop] ** 2).mean()) for i in range(0, x.shape[1] - hop + 1, hop)] or [0.0])
    if env.max() < 1e-4:
        raise ValueError("a silent recording")
    if hit:
        a = int(np.argmax(env > 0.15 * env.max())) * hop                 # where it starts, not the hiss before it
        a = max(0, a - SR // 100)
    else:
        while x.shape[1] < n + hop:
            x = np.concatenate([x, x], axis=1)
            env = np.concatenate([env, env])
        k = max(1, n // hop)
        # the steadiest loud stretch: high level, little change (rain that stays rain, not the car that passes in it)
        best, a = -1e9, 0
        for i in range(0, max(1, len(env) - k), max(1, k // 8)):
            w = env[i:i + k]
            score = w.mean() - 1.5 * w.std()
            if score > best:
                best, a = score, i * hop
    y = x[:, a:a + n].copy()
    f_in, f_out = (int(0.004 * SR), int(min(0.25, seconds / 3) * SR)) if hit else (int(min(0.4, seconds / 4) * SR), int(min(0.6, seconds / 3) * SR))
    f_in, f_out = max(1, min(f_in, y.shape[1] // 2)), max(1, min(f_out, y.shape[1] // 2))
    y[:, :f_in] *= np.linspace(0, 1, f_in)
    y[:, -f_out:] *= np.linspace(1, 0, f_out)
    rms = float(np.sqrt((y ** 2).mean())) or 1.0
    y *= 0.1 / rms
    peak = float(np.abs(y).max())
    if peak > 0.9:                                                       # a spiky hit: its peak sets the level, not its average
        y *= 0.9 / peak
    out.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(y, -1, 1).T * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", str(out)], input=pcm, check=True)
    return y.shape[1] / SR


def when(snd, row, words):
    """Seconds into the video. "on": a word of the scene's line (the sound lands as it is said); else "at": seconds into
    the scene; else the scene's start."""
    a, z = row["start"], row["start"] + row["dur"]
    on = re.sub(r"[^a-z0-9]", "", str(snd.get("on") or "").lower())
    if on:
        for w in words:
            if a - 0.05 <= w["start"] < z and re.sub(r"[^a-z0-9]", "", str(w["w"]).lower()) == on:
                return w["start"]
    try:
        return min(z - 0.2, a + max(0.0, float(snd.get("at") or 0)))
    except (TypeError, ValueError):
        return a


def problems(scenes):
    """What is wrong with the sounds a script names (shown to whoever wrote it)."""
    errs = []
    for s in scenes:
        snds = s.get("sounds")
        if snds is None:
            continue
        if not isinstance(snds, list) or len(snds) > MAX_PER_SCENE:
            errs.append(f"scene {s.get('id')}: \"sounds\" is a list of at most {MAX_PER_SCENE}")
            continue
        for x in snds:
            if not isinstance(x, dict) or len(toks(x.get("what") or "")) < 1:
                errs.append(f"scene {s.get('id')}: every sound has \"what\" (the thing heard, 2 to 4 plain words: \"rain on window\")")
            elif x.get("level") not in (None, "under", "hit"):
                errs.append(f"scene {s.get('id')}: a sound's \"level\" is \"under\" (an air beneath the voice) or \"hit\" (one event)")
    return errs


def place(edit, find=None):
    """Every scene's sounds, found, cut and timed: EDIT/audio/sounds.json, read by the mix. A sound that cannot be found
    is left out and said, never replaced by a guess."""
    edit = Path(edit)
    sc = json.loads((edit / "scenes.json").read_text(encoding="utf-8"))
    tm = json.loads((edit / "timing.json").read_text(encoding="utf-8"))
    wf = edit / "words.json"
    words = json.loads(wf.read_text(encoding="utf-8")) if wf.is_file() else []
    rows = {r["id"]: r for r in tm["scenes"]}
    out, missed = [], []
    try:
        made = json.loads((edit / "brief.json").read_text(encoding="utf-8")).get("sounds_by") == "elevenlabs"
    except (OSError, ValueError):
        made = False
    d = edit / "audio" / "foley"
    for old in d.glob("*.wav") if d.is_dir() else []:
        old.unlink()
    for s in sc["scenes"]:
        row = rows.get(s["id"])
        for k, snd in enumerate((s.get("sounds") or [])[:MAX_PER_SCENE] if row else []):
            what = str(snd.get("what") or "").strip()
            try:
                want = float(snd.get("len") or 0)
            except (TypeError, ValueError):
                want = 0
            hit = (snd.get("level") or ("hit" if 0 < want <= 1.2 else "under")) == "hit"
            at = when(snd, row, words)
            seconds = max(0.3, min(want or (1.5 if hit else row["start"] + row["dur"] - at), tm["length"] - at))
            try:
                got = None
                if made and not find:              # the user ticked "sounds made for this video": a recording is the fallback
                    try:
                        got = [generate(what, seconds)]
                    except Exception as e:
                        if not any(str(e)[:60] in m for m in missed):
                            missed.append(f"made sounds are off for this video, recordings were used instead: {str(e)[:220]}")
                        made = False
                got = got or (find or (lambda w, sec: rank(w, search(w), sec)))(what, seconds)
                if not got:
                    missed.append(f"{s['id']}: no recording of \"{what}\" (say it in plainer words: the thing and what it does)")
                    continue
                r = got[0]
                f = d / f"{s['id']}-{k + 1}.wav"
                dur = cut(fetch(r) if not r.get("file") else Path(r["file"]), f, seconds, hit)
            except Exception as e:
                missed.append(f"{s['id']}: \"{what}\" could not be fetched ({str(e)[:80]})")
                continue
            out.append({"scene": s["id"], "what": what, "file": f"audio/foley/{f.name}", "at": round(at, 3), "dur": round(dur, 3),
                        "level": "hit" if hit else "under", "gain": LEVELS["hit" if hit else "under"],
                        "title": r.get("title"), "by": r.get("creator"), "page": r.get("foreign_landing_url"), "license": r.get("license") if r.get("file") else "CC0"})
    (edit / "audio").mkdir(exist_ok=True)
    (edit / "audio" / "sounds.json").write_text(json.dumps({"sounds": out, "missed": missed}, indent=1), encoding="utf-8")
    return out, missed


def landed(edit, read_audio):
    """The placed sounds as the mix takes them: (kind, samples, when, gain)."""
    edit = Path(edit)
    try:
        rows = json.loads((edit / "audio" / "sounds.json").read_text(encoding="utf-8")).get("sounds") or []
    except Exception:
        return []
    out = []
    for r in rows:
        f = edit / r["file"]
        if f.is_file():
            out.append((re.sub(r"[^a-z0-9]+", "-", r["what"].lower()).strip("-")[:24] or "sound", read_audio(f), r["at"], r["gain"]))
    return out


def demo():
    import tempfile
    import numpy as np
    rows = [{"title": "Rain on window", "duration": 44000, "url": "https://x/a.mp3", "tags": [{"name": "rain"}]},
            {"title": "Rainy day lofi music", "duration": 60000, "url": "https://x/b.mp3", "tags": [{"name": "music"}]},
            {"title": "window squeak", "duration": 900, "url": "https://x/c.mp3", "tags": []},
            {"title": "Field recording", "duration": 3600000, "url": "https://x/d.mp3", "tags": [{"name": "rain"}, {"name": "window"}]},
            {"title": "rain", "duration": 5000, "url": "https://x/e.txt", "tags": []}]
    got = rank("rain on a window", rows, 4)
    assert [r["title"] for r in got][:1] == ["Rain on window"] and all("music" not in r["title"] for r in got), got
    assert not any(r["title"] == "Field recording" for r in got) and rank("", rows, 2) == [] and rank("thunder", rows, 2) == []
    assert problems([{"id": "a", "sounds": [{"what": "rain"}]}]) == [] and problems([{"id": "a", "sounds": [{"what": ""}]}])
    assert problems([{"id": "a", "sounds": [{"what": "x y"}] * 4}]) and problems([{"id": "a", "sounds": [{"what": "rain", "level": "loud"}]}])
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        src = t / "src.wav"
        tone = np.concatenate([np.zeros(SR), 0.3 * np.sin(np.arange(3 * SR) * 0.05)])        # a second of nothing, then the sound
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", str(src)],
                       input=(tone * 32767).astype("<i2").tobytes(), check=True)
        e = t / "edit"
        (e / "audio").mkdir(parents=True)
        (e / "scenes.json").write_text(json.dumps({"scenes": [
            {"id": "a", "say": "Rain falls hard", "sounds": [{"what": "rain on window"}, {"what": "water drop", "on": "falls", "level": "hit"}]},
            {"id": "b", "say": "Then quiet", "sounds": [{"what": "nothing findable"}]}]}), encoding="utf-8")
        (e / "timing.json").write_text(json.dumps({"length": 6.0, "scenes": [{"id": "a", "start": 0, "dur": 3}, {"id": "b", "start": 3, "dur": 3}]}), encoding="utf-8")
        (e / "words.json").write_text(json.dumps([{"w": "Rain", "start": 0.2, "end": 0.6}, {"w": "falls", "start": 0.9, "end": 1.3}]), encoding="utf-8")
        out, missed = place(e, find=lambda w, sec: [] if "nothing" in w else [{"file": str(src), "title": w, "creator": "me"}])
        assert [(x["scene"], x["at"], x["level"]) for x in out] == [("a", 0.0, "under"), ("a", 0.9, "hit")] and len(missed) == 1, (out, missed)
        assert abs(out[0]["dur"] - 3.0) < 0.05 and abs(out[1]["dur"] - 1.5) < 0.05
        read = lambda f: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "f32le", "-ac", "2", "-"], capture_output=True).stdout, dtype=np.float32).reshape(-1, 2).T   # noqa: E731
        L = landed(e, read)
        assert len(L) == 2 and L[1][0] == "water-drop" and float(np.abs(L[1][1][:, :SR // 10]).max()) > 0.02, "a hit starts at the sound, not the silence before it"
    print("foley demo ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("find")
    s.add_argument("what")
    s.add_argument("--len", type=float, default=3.0)
    s = sp.add_parser("place")
    s.add_argument("edit")
    sp.add_parser("demo")
    a = ap.parse_args()
    if a.cmd == "demo":
        return demo()
    if a.cmd == "find":
        got = rank(a.what, search(a.what), a.len)
        for r in got[:5]:
            print(f"{(r.get('duration') or 0) / 1000:6.1f} s  {r.get('title')}  (by {r.get('creator')}, CC0)  {r.get('foreign_landing_url')}")
        if not got:
            print("nothing found: say it in plainer words (the thing and what it does)")
        return 0 if got else 1
    out, missed = place(a.edit)
    for x in out:
        print(f"{x['scene']:<16} {x['at']:6.2f}s  {x['dur']:4.1f}s  {x['level']:<5}  {x['what']}  <-  {x['title']} (by {x['by']})")
    for m in missed:
        print("MISSED  " + m)
    print(f"{len(out)} sounds placed" + (f", {len(missed)} not found" if missed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
