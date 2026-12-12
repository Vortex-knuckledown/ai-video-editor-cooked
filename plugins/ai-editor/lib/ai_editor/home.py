#!/usr/bin/env python3
"""The home page: first run in the browser. Setup checks, optional keys, pick a creator, watch their
videos get studied, see the style and the skill it became, drop a video. Stdlib only.

Claude stays the brain. The page only queues jobs; Claude takes each one with `wait`, runs the skill
for it, and reports back with `status`:

    python3 home.py serve [--root DIR] [--no-open]   serve the page and open it (run in the background);
                                                 DIR defaults to the library (library.py), wherever this runs
    python3 home.py wait [--job ID]              block until the page queues a job, print it as one line,
                                                 exit (run in the background, again after each job).
                                                 --job: take that one job (a Claude the page opened for it)
        JOB teardown @handle platform=tiktok take=captions,pace root=DIR
        JOB teardown @name urls=DIR/creator-teardowns/name/picks.txt take= root=DIR
        JOB skill @handle take=captions,pace,graphics,entrances,layout root=DIR
        JOB video /path/take.mov as=@handle aspect=9:16 edit=DIR/edits/take root=DIR
                                                 (as=mine: the saved style; as=defaults: no creator)
        JOB video takes=DIR/edits/a/takes.txt as=mine aspect=9:16 edit=DIR/edits/a root=DIR
                                                 (several clips as one video: join them in the listed order)
                                                 (either may end with script=DIR/edits/a/script.md before root=)
        JOB video ... skill=<name> chain=motion   a skill style; chain= is the style's "What runs" when not the default
        JOB video ~/.ai-video-editor/home/sample/sample-take.mp4 as=@sample-card-edit aspect=9:16 edit=DIR/edits/sample-video sample=1 root=DIR
                                                 (Try it with a sample video: its decisions are already in edit=)
        JOB style-change @handle style=DIR/creator-teardowns/handle/style.json text=<the user's words>
        JOB skill-change <skill> path=<its SKILL.md> text=<the user's words>   Skills: Improve with feedback (skill-improver)
        JOB skill-new [text=<what it should do>]  Skills: Make a new skill (skill-maker)
        JOB cancel <type>                         the user pressed Cancel or Stop on that job: stop it
        ALREADY ...                               another wait is running: nothing to do
        GONE ...                                  (--job) that job is done, cancelled or another Claude's
    python3 home.py status <job> [--step "..."] [--detail "video 6 of 10"] [--progress 0.6]
                                 [--result '<json>' | --result @file.json] [--done] [--failed "..."]
                                 <job> is teardown, skill, video or setup: its latest job
    python3 home.py chain <style> <skill> --at before|after   chain a skill onto a style's What runs (--off: take it off)
    python3 home.py demo                         self-check (no network, no keys)

Connect Modal, Test render and Update run here, not through Claude: the server runs `setup.py modal-connect`,
`modal-test` or `update.py market` and shows its STEP lines as the job's steps (jobs `modal`, `modal-test` and
`update`, owner "home"). A finished update restarts the server from the new version (restart_on).

State: $AI_EDITOR_HOME/home/state.json (default ~/.ai-video-editor). Keys typed on the page go
straight to keys.py (prefix check, one free verify request, then saved 0600); a key value is never
written to state.json, printed, logged or sent back to the page.

Numbers on the page come from the teardown's own style.json and videos.json, read by this server.
Claude's `--result` adds words only (the skill, prompts, what not to copy). Nothing is made up: a part
not measured yet shows as empty.

The server listens on 127.0.0.1 only and every request needs the token in the URL it prints (then a
SameSite cookie), as review.py does. The address stays the same: port 47821 (the next free one if that is
taken, remembered in state.json) and one random token per install ($AI_EDITOR_HOME/home/token, 0600), so
the launcher and a bookmark always open the same page.

Sessions: the window is shared by every Claude Code session on the computer, so each job remembers the
session that took it (`owner`, from CLAUDE_CODE_SESSION_ID). `status` from another session never writes
to it, `wait` never takes a job reserved for the Claude opened for that video (every video gets one, claude_for), and a
question (askhook.py) reaches this page only from a session holding one of its jobs or listening for one, or when
the hook knows which video it is about (askhook.asking_edit), labelled with that video's name.
Every video job also gets <edit>/style.json from its as= (seed_style) when it is made and when a Claude takes it.
"""
import argparse
import base64
import glob
import hmac
import http.client
import json
import os
import platform
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import askhook  # noqa: E402
import shortcuts  # noqa: E402
import assets  # noqa: E402
import brandkit  # noqa: E402
import broll  # noqa: E402
import custom  # noqa: E402
import keys  # noqa: E402
import post  # noqa: E402
import library  # noqa: E402
import links  # noqa: E402
import live  # noqa: E402
import presets  # noqa: E402
from review import disposition, download_name, load, now, save, set_theme, theme, themed  # noqa: E402  (atomic write; review.py's server owns the rest)

HTML = Path(__file__).with_name("home.html")
SETUP = Path(__file__).resolve().parents[2] / "skills" / "setup" / "scripts" / "setup.py"
UPDATE = Path(__file__).resolve().parents[2] / "skills" / "update" / "scripts" / "update.py"
TRANSCRIBE = Path(__file__).resolve().parents[2] / "skills" / "cut" / "scripts" / "transcribe.py"
EDIT_PY = Path(__file__).resolve().parents[2] / "skills" / "style-edit" / "scripts" / "edit.py"
BEAT_S = 6
# studio: the voice picker. Kokoro's voices (free, on this computer) and, with a key, the user's ElevenLabs voices.
VOICE_CACHE = {}


def voice_of(b):
    """brief.json's voice fields from a job's body: {"voice_engine", "voice_id"} or {} (the skill's default)."""
    eng, vid = str(b.get("voice_engine") or ""), str(b.get("voice_id") or "")
    if eng == "kokoro" and re.fullmatch(r"[ab][fm]_[a-z]{2,12}", vid):
        return {"voice_engine": "kokoro", "voice_id": vid}
    if eng == "eleven" and re.fullmatch(r"[A-Za-z0-9]{12,40}", vid):
        return {"voice_engine": "eleven", "voice_id": vid}
    if eng == "edge" and re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z]{3,40}Neural", vid):
        return {"voice_engine": "edge", "voice_id": vid}
    if eng == "narrator" and re.fullmatch(r"[a-z]{3,20}", vid):       # studio: the Narrator voices (on this Mac)
        sp = b.get("voice_speed")
        return {"voice_engine": "narrator", "voice_id": vid, **({"voice_speed": float(sp)} if isinstance(sp, (int, float)) and 0.8 <= sp <= 1.25 and sp != 1 else {})}
    if eng == "pocket" and re.fullmatch(r"[a-z_]{3,20}", vid):       # studio: the Pocket TTS voices
        sp = b.get("voice_speed")
        return {"voice_engine": "pocket", "voice_id": vid, **({"voice_speed": float(sp)} if isinstance(sp, (int, float)) and 0.8 <= sp <= 1.25 and sp != 1 else {})}
    return {}


def studio_voices():
    """{"kokoro": {"ready", "voices"}, "eleven": {"ready", "voices", "msg"?}}: what the page's voice picker shows."""
    t = studio_script("animated-video", "studio.py")
    kd = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "models" / "kokoro"
    ready = bool(t) and (kd / "kokoro-v1.0.onnx").is_file() and (kd / "voices-v1.0.bin").is_file()
    ids = re.findall(r'"([ab][fm]_[a-z]+)"', t.read_text(encoding="utf-8").split("KOKORO_VOICES = [", 1)[1].split("]", 1)[0]) if t else []
    kind = {"am": "American · man", "af": "American · woman", "bm": "British · man", "bf": "British · woman"}
    src = t.read_text(encoding="utf-8") if t else ""
    edge = re.findall(r'\("([a-z]{2}-[A-Z]{2}-\w+Neural)", "(\w+)", "([^"]+)"\)', src.split("EDGE_VOICES = [", 1)[1].split("]\n", 1)[0]) if "EDGE_VOICES = [" in src else []
    try:
        import run
        edge_ok = bool(edge) and subprocess.run([str(run.venv_python()), "-c", "import edge_tts"], capture_output=True, timeout=20).returncode == 0
    except Exception:   # noqa: BLE001
        edge_ok = False
    pocket = re.findall(r'\("([a-z_]+)", "(\w+)", "([^"]+)"\)', src.split("POCKET_VOICES = [", 1)[1].split("]\n", 1)[0]) if "POCKET_VOICES = [" in src else []
    pk = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "pocket"
    mine = [{"id": "mine", "name": "My voice", "desc": "Yours"}] if (pk.parent / "voices" / "mine.wav").is_file() and keys.get("huggingface")[0] else []
    narr = re.findall(r'\("([a-z]+)", "(\w+)", "([^"]+)"\)', src.split("NARRATOR_VOICES = [", 1)[1].split("]\n", 1)[0]) if "NARRATOR_VOICES = [" in src else []
    nd = pk.parent / "voice-mlx"
    out = {"narrator": {"ready": bool(narr) and any(nd.glob("hf/hub/models--mlx-community--ZONOS3-Mini/snapshots/*/model.safetensors")) and any(nd.glob("lib/python*/site-packages/mlx_audio")),
                        "voices": [{"id": i, "name": n, "desc": d} for i, n, d in narr]},   # studio
           "pocket": {"ready": any(pk.glob("lib/python*/site-packages/pocket_tts")), "voices": mine + [{"id": i, "name": n, "desc": d} for i, n, d in pocket]},   # studio
           "edge": {"ready": edge_ok, "voices": [{"id": i, "name": n, "desc": d} for i, n, d in edge]},
           "kokoro": {"ready": ready, "voices": [{"id": v, "name": v[3:].title(), "desc": kind[v[:2]]} for v in ids]},
           "eleven": {"ready": False, "voices": []}}
    key = keys.get("elevenlabs")[0]
    if key:
        c = VOICE_CACHE.get(key[-6:])
        if not c or time.time() - c[0] > 600:
            try:
                req = urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key, "User-Agent": "ai-video-editor"})
                with keys.net.urlopen(req, 20) as r:
                    vs = json.loads(r.read().decode("utf-8")).get("voices") or []
                c = (time.time(), [{"id": v["voice_id"], "name": str(v.get("name") or "")[:40],
                                    "desc": " · ".join(x for x in ((v.get("labels") or {}).get("accent"), (v.get("labels") or {}).get("gender"),
                                                                    v.get("category")) if x)[:60],
                                    "preview": v.get("preview_url")} for v in vs if v.get("voice_id")][:60], None)
            except Exception as e:   # noqa: BLE001  a key without the voices permission, no network: say so, Kokoro still works
                c = (time.time(), [], "ElevenLabs did not list your voices (" + (f"HTTP {e.code}" if hasattr(e, "code") else type(e).__name__) + "). Its default voice is used.")
            VOICE_CACHE[key[-6:]] = c
        out["eleven"] = {"ready": True, "voices": c[1], **({"msg": c[2]} if c[2] else {})}
    return out


# studio: the Claude account behind the app. Signing in and out are Claude Code's own commands, run for the user's click.
_CLAUDE_LOGIN = {"p": None, "at": 0}


def studio_claude():
    exe = shutil.which("claude")
    if not exe:
        return {"installed": False, "loggedIn": False}
    try:
        d = json.loads(subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True, timeout=20).stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        d = {}
    p = _CLAUDE_LOGIN["p"]
    return {"installed": True, "loggedIn": bool(d.get("loggedIn")), "email": d.get("email") or "", "plan": d.get("subscriptionType") or "",
            "org": d.get("orgName") or "", "signing_in": bool(p and p.poll() is None and time.time() - _CLAUDE_LOGIN["at"] < 600)}


def studio_claude_do(what):
    exe = shutil.which("claude")
    if not exe:
        return {"ok": False, "msg": "Claude Code is not installed on this computer."}
    if what == "login":   # opens the browser on Claude's own sign-in page and waits there for the user
        p = _CLAUDE_LOGIN["p"]
        if p and p.poll() is None:
            p.terminate()
        _CLAUDE_LOGIN.update(p=subprocess.Popen([exe, "auth", "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                             at=time.time())
        return {"ok": True}
    if what == "logout":
        subprocess.run([exe, "auth", "logout"], capture_output=True, timeout=30)
        return {"ok": True}
    return {"ok": False, "msg": "unknown"}


# studio: the wider craft library (craftx.py): open-source video skills fetched from their authors onto this computer, never into the repo
_CRAFTX = {"p": None}


def studio_craftx(do=None):
    d = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "craft-ext"
    n = len(list(d.glob("*/.fetched"))) if d.is_dir() else 0
    p = _CRAFTX["p"]
    t = studio_script("animated-video", "craftx.py")
    if do == "install" and t and not (p and p.poll() is None):
        _CRAFTX["p"] = p = subprocess.Popen([sys.executable, str(t), "setup"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ready": n > 0 and (d / "INDEX.md").is_file(), "projects": n, "busy": bool(p and p.poll() is None)}


# studio: one setup for everything the studio downloads (voices, models, the 3D kit, sounds, the craft library), all into
# the one editor folder, so the app stays small and each computer fetches its own copies from their publishers.
_PACKS = set()   # studio: the edit folders an export pack or Shorts run is working in: one at a time each


def studio_steps(d, logname, steps, copy=None):
    """Commands run one after the other in the background, each as its own argument list (never through a shell),
    their output in <d>/<logname>; the log is closed and every process waited for."""
    _PACKS.add(str(d))

    def work():
        try:
            with open(Path(d) / logname, "w", encoding="utf-8") as log:
                if copy:
                    try:
                        shutil.copyfile(copy[0], copy[1])
                    except OSError as e:
                        log.write(f"could not copy the video: {e}\n")
                for argv in steps:
                    log.flush()
                    try:
                        subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=7200)
                    except (OSError, subprocess.TimeoutExpired) as e:
                        log.write(f"{type(e).__name__}\n")
        finally:
            _PACKS.discard(str(d))
    threading.Thread(target=work, daemon=True).start()


def studio_skills():
    """studio: what the Skills page shows beside the user's own skills. own: the skills this app is made of (the SKILL.md
    of every plugin beside this one). craft: the outside skills fetched into the craft library (craft-ext/index.json),
    reference reading for the agents that build scenes; never run."""
    def front(f):
        try:
            t = f.read_text(encoding="utf-8", errors="replace")[:6000]
        except OSError:
            return None
        m = re.match(r"---\n(.*?)\n---", t, re.S)
        if not m:
            return None
        g = lambda k: (re.search(rf"^{k}:\s*(.+)$", m.group(1), re.M) or [None, ""])[1].strip().strip("\"'")   # noqa: E731
        desc = g("description")
        if desc in (">", "|", ">-", "|-"):      # a description written as a folded block: its indented lines
            blk = re.search(r"^description:[^\n]*\n((?:[ \t]+.*\n?)+)", m.group(1), re.M)
            desc = " ".join(blk.group(1).split()) if blk else ""
        return {"name": g("name") or f.parent.name, "desc": desc[:400], "path": str(f)}
    own = []
    for f in sorted(Path(__file__).resolve().parents[3].glob("*/skills/*/SKILL.md")):
        x = front(f)
        if x:
            own.append({**x, "plugin": f.parents[2].name})
    home = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor")
    craft = []
    try:
        rows = json.loads((home / "craft-ext" / "index.json").read_text(encoding="utf-8"))
        craft = [{"name": str(r.get("name") or ""), "desc": str(r.get("desc") or "")[:300], "repo": str(r.get("repo") or ""), "license": str(r.get("license") or ""),
                  "stars": int(r.get("stars") or 0), "path": str(r.get("path") or "")} for r in rows if isinstance(r, dict)]
    except (OSError, ValueError):
        pass
    return {"own": own, "craft": craft}


STUDIO_AUTO = True   # studio: the self-check turns this off, so it never starts a real download


# fork: a build whose hidden Claude is gone (the computer restarted, the session crashed) is started again and told to
# carry on from the files already made. Twice at most; after that it is marked failed with a plain reason, so a build
# that keeps taking the computer down is not started for ever.
STUDIO_REVIVE = ("longvideo", "animated", "streamclips", "ugc", "subtitles")
STUDIO_RESUME = ("\nRESUME: this build was interrupted (the computer restarted or the session stopped) and is being picked up. "
                 "Everything already in the edit folder is good: look at what is there first. Do not research, write or ask about the script "
                 "again when scenes.json exists (the user approved it), do not record the voice again when the audio is there, and build "
                 "only the clips that have no renders/clip.mp4. Then carry on from the first step whose files are missing.")
_REVIVE_AT = [0.0]


def studio_revive(force=False, launch=None, live=None):
    """Starts interrupted builds again. The ids restarted."""
    if not force and (not STUDIO_AUTO or time.time() - _REVIVE_AT[0] < 60):
        return []
    _REVIVE_AT[0] = time.time()
    if live is None:
        import launcher
        if not launcher.hidden():
            return []
        live = {s for s, _ in launcher.screen_sessions()}

    def mark(d):
        out = []
        for j in d["jobs"]:
            if j["state"] != "taken" or j["type"] not in STUDIO_REVIVE or j.get("owner") == "home":
                continue
            ed = j["args"].get("edit") if isinstance(j.get("args"), dict) else None      # fork: its video was deleted: nothing is being made
            if ed and Path(str(ed)).is_absolute() and Path(str(ed)).parent.is_dir() and not Path(str(ed)).exists() and time.time() - max(j.get("u") or 0, j.get("reserved") or 0) > 180:
                j.update(state="failed", finished=time.time(), error="This video was removed before it was finished.")
                continue
            if ed and any(o is not j and isinstance(o.get("args"), dict) and o["args"].get("edit") == ed and o["state"] == "done"
                          and (o.get("started") or 0) > (j.get("started") or 0) for o in d["jobs"]):      # fork: a later job made this video
                j.update(state="failed", finished=time.time(), error="Another run made this video.")
                continue
            scr = (j.get("claude") or {}).get("screen")
            if (scr in live) if scr else bool(live):      # its session is there (or, for an older job, some session is)
                continue
            if time.time() - max(j.get("u") or 0, j.get("reserved") or 0) < 180:
                continue
            if (Path(str(j["args"].get("edit") or "-")) / "render.mp4").exists():      # the video is made: only its notes are left, and the editor handles those
                continue
            if j.get("revived", 0) >= 2:
                j.update(state="failed", finished=time.time(), error="This video stopped three times before it finished, so it was not started again. Start it again from New video.")
                continue
            j["revived"], j["state"] = j.get("revived", 0) + 1, "queued"
            j.pop("owner", None)
            j.pop("reserved", None)
            j["args"]["resume"] = 1
            out.append(j["id"])
        return out
    ids = update(mark)
    for jid in ids:
        (launch or claude_for)(jid)
    return ids


_PKG = {}


def studio_package():
    """studio: the publish skill's package.py, loaded once: one set of checks for the skills and for the Publish page."""
    if "m" not in _PKG:
        f = studio_script("publish", "package.py")
        m = None
        if f:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_package", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        _PKG["m"] = m
    return _PKG["m"]


def studio_publish(d, jobs=None):
    """studio: a video's publishing package for its Publish page: the titles, thumbnails, description, tags, what is
    still missing, and whether Claude is making it now."""
    pk = studio_package()
    if not pk:
        return {"ok": False}
    st = pk.state(d)
    job = next((j for j in reversed(read()["jobs"] if jobs is None else jobs) if j["type"] == "publish" and (j.get("args") or {}).get("edit") == str(d)), None)
    st.update(ok=True, running=bool(job and job["state"] in ("queued", "taken")), auto=bool(read().get("autopublish", True)),
              step=((job or {}).get("steps") or [{}])[-1].get("text") if job else None,
              failed=(job or {}).get("error") if job and job["state"] == "failed" and not st["has"] else None)
    return st


def studio_channel_mod():
    """studio: the channel skill's channel.py, loaded once: the profile, the topic backlog and what has been made."""
    if "c" not in _PKG:
        f = studio_script("channel", "channel.py")
        m = None
        if f:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_channel", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        _PKG["c"] = m
    return _PKG["c"]


def studio_channel(jobs=None):
    """studio: the Channel page: who the videos are for, the topics to make next, what has been made, and whether
    Claude is finding topics now."""
    cm = studio_channel_mod()
    if not cm:
        return {"ok": False}
    st = cm.state(library.path())
    job = next((j for j in reversed(read()["jobs"] if jobs is None else jobs) if j["type"] == "channel"), None)
    st.update(ok=True, running=bool(job and job["state"] in ("queued", "taken")),
              step=((job or {}).get("steps") or [{}])[-1].get("text") if job else None,
              failed=(job or {}).get("error") if job and job["state"] == "failed" else None)
    return st


def studio_youtube_mod():
    """studio: the publish skill's youtube.py, loaded once: the user's own YouTube connection and the upload."""
    if "y" not in _PKG:
        f = studio_script("publish", "youtube.py")
        m = None
        if f:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_youtube", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        _PKG["y"] = m
    return _PKG["y"]


_YT_UP = {}   # studio: uploads to YouTube, video folder -> {"state": running|done|failed, "sent", "total", "step", "error"}


def studio_youtube(d=None, opts=None):
    """studio: the YouTube connection for Settings, and for a video's Publish page what an upload would send, how far
    one has got, and where the last one went."""
    ym = studio_youtube_mod()
    if not ym:
        return {"ok": False}
    out = dict(ym.status(), ok=True, categories=ym.CATEGORIES)
    if d is not None:
        o = opts or {}
        try:
            out["plan"] = {k: v for k, v in ym.plan(d, o.get("privacy") or "private", o.get("thumb"), o.get("category"), bool(o.get("kids")), bool(o.get("synthetic"))).items()
                           if k not in ("description", "file", "edit")}
        except Exception as e:   # a folder with nothing to read yet
            out["plan"] = {"stop": [str(e) or "This video cannot be read yet."], "note": [], "thumbs": [], "tags": []}
        out["up"] = _YT_UP.get(str(d))
        out["record"] = ym.record(d)
    return out


def studio_youtube_upload(d, opts, run=None):
    """studio: one upload in the background, started by the user's own press on the video's Publish page."""
    ym, key = studio_youtube_mod(), str(d)
    if (_YT_UP.get(key) or {}).get("state") == "running":
        return
    _YT_UP[key] = {"state": "running", "sent": 0, "total": 0, "step": "Starting", "error": ""}

    def work():
        try:
            (run or ym.upload)(d, opts.get("privacy") or "private", opts.get("thumb"), opts.get("category"), bool(opts.get("kids")), bool(opts.get("synthetic")),
                               progress=lambda **k: _YT_UP[key].update(k))
            _YT_UP[key].update(state="done", step="Done")
        except Exception as e:
            _YT_UP[key].update(state="failed", error=str(e) if isinstance(e, ym.Refused) else f"The upload stopped: {e}")
    threading.Thread(target=work, daemon=True).start()


def studio_trends_mod():
    """studio: the trends skill's trends.py, loaded once: what people are watching on YouTube, from its own Data API."""
    if "t" not in _PKG:
        f = studio_script("trends", "trends.py")
        m = None
        if f:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_trends", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        _PKG["t"] = m
    return _PKG["t"]


_TRENDS = {"state": None, "step": "", "error": "", "result": None}   # studio: the Trends page's one search at a time


def studio_trends():
    """studio: the Trends page: is there a key, is a search running, and the last result."""
    tm = studio_trends_mod()
    if not tm:
        return {"ok": False}
    cm = studio_channel_mod()
    about = (cm.load(library.path()).get("about") or "") if cm else ""
    return {"ok": True, "key": bool(keys.get("youtube")[0]), "regions": tm.REGIONS, "about": about, "running": _TRENDS["state"] == "running",
            "step": _TRENDS["step"], "error": _TRENDS["error"], "result": _TRENDS["result"]}


def studio_trends_find(opts, run=None):
    """studio: one search in the background, with the user's own YouTube key. `run` stands in for YouTube in the self-check."""
    tm = studio_trends_mod()
    if _TRENDS["state"] == "running":
        return
    _TRENDS.update(state="running", step="Starting", error="")
    k = keys.get("youtube")[0]

    def work():
        try:
            if opts.get("popular"):
                r = (run or tm.popular)(str(opts.get("region") or "US"), k=k, fresh=bool(opts.get("fresh")))
            else:
                r = (run or tm.find)(opts.get("q"), opts.get("days") or 30, str(opts.get("kind") or "any"), str(opts.get("region") or "US"), k=k,
                                     fresh=bool(opts.get("fresh")), say=lambda s: _TRENDS.update(step=s))
            _TRENDS.update(state="done", result=r, step="")
        except Exception as e:
            _TRENDS.update(state="failed", step="", error=str(e) if isinstance(e, tm.Refused) else f"The search stopped: {e}")
    threading.Thread(target=work, daemon=True).start()


def studio_radar_mod():
    """studio: the radar skill's radar.py, loaded once: what is new this month for making videos with Claude."""
    if "r" not in _PKG:
        f = studio_script("radar", "radar.py")
        m = None
        if f:
            import importlib.util
            spec = importlib.util.spec_from_file_location("studio_radar", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        _PKG["r"] = m
    return _PKG["r"]


_RADAR = {"state": None, "step": "", "error": ""}   # studio: the Radar page's one refresh at a time


def studio_radar():
    """studio: the Radar page: the saved list, and whether a refresh is running."""
    rm = studio_radar_mod()
    if not rm:
        return {"ok": False}
    return {"ok": True, "running": _RADAR["state"] == "running", "step": _RADAR["step"], "error": _RADAR["error"], **rm.view()}


def studio_radar_refresh(force=False, run=None):
    """studio: one refresh in the background, from three public lists, with no key. `run` stands in for them in the self-check."""
    rm = studio_radar_mod()
    if _RADAR["state"] == "running":
        return
    _RADAR.update(state="running", step="Starting", error="")

    def work():
        try:
            (run or rm.refresh)(force=force, say=lambda t: _RADAR.update(step=t))
            _RADAR.update(state="done", step="")
        except Exception as e:
            _RADAR.update(state="failed", step="", error=str(e) if isinstance(e, rm.Refused) else f"The refresh stopped: {e}")
    threading.Thread(target=work, daemon=True).start()


_AUTOPUB_AT = [0.0]


def studio_autopublish(force=False, launch=None, now=time.time):
    """studio: a finished edit of the user's own footage gets its publishing package without being asked (the videos made
    from a prompt make theirs as their last step). One job a video, only for an edit finished in the last two days
    that has a finished file and no kit yet, and only while Settings, Publishing has it switched on. The ids started."""
    if not force and (not STUDIO_AUTO or now() - _AUTOPUB_AT[0] < 60):
        return []
    _AUTOPUB_AT[0] = now()
    pk = studio_package()
    if not pk or not read().get("autopublish", True):
        return []
    if not force:
        import launcher
        if not launcher.hidden():
            return []

    def mark(d):
        out, busy = [], {(j.get("args") or {}).get("edit") for j in d["jobs"] if j["type"] == "publish"}
        for j in list(d["jobs"]):
            ed = (j.get("args") or {}).get("edit") if isinstance(j.get("args"), dict) else None
            if j["type"] != "video" or j["state"] != "done" or not ed or ed in busy or now() - (j.get("finished") or 0) > 2 * 86400:
                continue
            e = Path(str(ed))
            if not e.is_dir() or (e / "kit.json").exists() or pk.video_of(e) is None:
                continue
            busy.add(ed)
            out.append(queue(d, "publish", {"edit": str(e)})["id"])
        return out
    ids = update(mark)
    for jid in ids:
        (launch or claude_for)(jid)
    return ids


_ACCESS = {"state": "wait", "root": ""}   # studio: can the videos folder be read yet
_STUCK = {}   # studio: /state and /library requests in flight, id -> when each began


def studio_access(again=False, listdir=os.listdir, now=time.time):
    """studio: on a Mac the first read of a folder in Desktop, Documents or Downloads stops until the user answers
    macOS's own access question, and every request that lists videos stops with it, so the page stayed blank. One
    listing is tried in a thread of its own and this says how it went, at once: wait (no answer yet), ok, or denied.
    A refusal comes back at once; an error that took seconds is macOS giving up on an unanswered question, so that
    is still wait and the listing is tried again. A video-list request stuck for 4 seconds is wait too, whatever
    the listing said."""
    root = read()["root"]
    if again or root != _ACCESS["root"]:
        _ACCESS.clear()
        gen = object()   # a newer check retires this one
        _ACCESS.update({"state": "wait", "root": root, "err": "", "gen": gen})

        def work():
            while _ACCESS.get("gen") is gen:
                t0 = now()
                try:
                    listdir(root)
                    out = "ok"
                except (FileNotFoundError, NotADirectoryError):   # no such folder yet: nothing to wait for
                    out = "ok"
                except OSError as e:
                    _ACCESS["err"] = f"{type(e).__name__} {e.errno} after {now() - t0:.1f}s"
                    out = "denied" if now() - t0 < 2 else "wait"
                if _ACCESS.get("gen") is not gen:
                    return
                _ACCESS["state"] = out
                if out != "wait":
                    return
                time.sleep(1)
        threading.Thread(target=work, daemon=True).start()
    home_dir = str(Path.home())
    stuck = any(now() - t > 4 for t in list(_STUCK.values()))
    return {"state": "wait" if stuck and _ACCESS["state"] == "ok" else _ACCESS["state"], "err": _ACCESS.get("err", ""),
            "folder": ("~" + root[len(home_dir):]) if root.startswith(home_dir) else root}


def studio_resources(do=None, ids=None):
    t = studio_script("animated-video", "resources.py")
    if not t:
        return {"packs": [], "ready": True, "busy": False}
    if do == "setup":
        ids = [str(i) for i in ids if isinstance(i, str) and re.fullmatch(r"[a-z0-9-]{1,20}", i)][:12] if isinstance(ids, list) else []
        p = subprocess.Popen([sys.executable, str(t), "setup", *ids], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        threading.Thread(target=p.wait, daemon=True).start()
        time.sleep(0.6)
    try:
        r = subprocess.run([sys.executable, str(t), "status"], capture_output=True, text=True, encoding="utf-8", timeout=20)
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"packs": [], "ready": True, "busy": False}


# studio: topic ideas. The app goes on YouTube for a niche: what is being watched on it now (the most-viewed of the
# top results and of the newest), so the user picks a topic that has an audience instead of guessing.
_IDEAS = {}


def studio_ideas(niche):
    niche = re.sub(r"\s+", " ", str(niche or "")).strip()[:80]
    if len(niche) < 3:
        return {"ok": False, "msg": "Type a niche first: space, Bollywood, personal finance, fitness..."}
    c = _IDEAS.get(niche.lower())
    if c and time.time() - c[0] < 1800:
        return c[1]
    y = links.ytdlp()
    if not y:
        return {"ok": False, "msg": "The downloader is not installed yet. Run setup first."}
    rows, seen, refused = [], set(), False
    for q in (f"ytsearch14:{niche}", f"ytsearchdate14:{niche}"):
        try:
            r = subprocess.run(y + ["--no-warnings", "--force-ipv4", "--flat-playlist", "--print", "%(id)s\t%(view_count)s\t%(duration)s\t%(title)s\t%(channel)s", q],
                               capture_output=True, text=True, timeout=120)
        except subprocess.SubprocessError:
            continue
        refused = refused or "confirm you" in r.stderr
        for ln in r.stdout.splitlines():
            p = ln.split("\t")
            if len(p) < 5 or p[0] in seen:
                continue
            try:
                views, dur = int(float(p[1])), float(p[2])
            except ValueError:
                continue
            if dur < 60:      # not a Short: a topic for a full video
                continue
            seen.add(p[0])
            rows.append({"id": p[0], "title": p[3][:110], "by": p[4][:40], "views": views, "minutes": round(dur / 60), "new": q.startswith("ytsearchdate")})
    rows.sort(key=lambda x: -x["views"])
    out = {"ok": bool(rows), "niche": niche, "ideas": rows[:12],
           "msg": "" if rows else ("YouTube has stopped answering this computer for now. Try again in an hour." if refused else "Nothing found for that. Try other words.")}
    if rows:
        _IDEAS[niche.lower()] = (time.time(), out)
    return out


# studio: the clip downloader. A link and a from/to time become a clip in <library>/clips, kept with where it came from
# (for the credit line). Long videos can then use it as the user's own clip.
_CLIPS = {"busy": {}, "last": ""}


def clips_dir():
    return Path(read()["root"]) / "clips"


def studio_clips():
    d = clips_dir()
    out = []
    for f in sorted(d.glob("*.mp4"), key=lambda f: -f.stat().st_mtime)[:60] if d.is_dir() else []:
        try:
            m = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = {}
        out.append({"name": f.name, "path": str(f), "title": m.get("title") or f.stem, "by": m.get("by") or "", "from": m.get("from") or "", "seconds": m.get("seconds") or 0,
                    "mb": round(f.stat().st_size / 1e6, 1)})
    return {"folder": str(d), "clips": out, "busy": [v for v in _CLIPS["busy"].values()], "last": _CLIPS["last"]}


def _clock(t):
    """Seconds from "1:23", "83", "0:01:23". None when it is not a time."""
    p = [x for x in str(t or "").strip().split(":")]
    try:
        v = [float(x) for x in p]
    except ValueError:
        return None
    return sum(x * 60 ** i for i, x in enumerate(reversed(v))) if 1 <= len(v) <= 3 else None


def studio_clip_get(url, start, end):
    url = str(url or "").strip()
    a, z = _clock(start), _clock(end)
    if not re.match(r"https?://", url):
        return {"ok": False, "msg": "Paste the link of the video."}
    if a is None or z is None or a < 0 or not 1 <= z - a <= 600:
        return {"ok": False, "msg": "Give a start and an end, like 1:20 and 1:45 (10 minutes at most)."}
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if not host or "." not in host or host == "localhost" or re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?", host) or host.endswith((".local", ".internal", ".lan")):
        return {"ok": False, "msg": "That is not the link of a video on a public site."}   # never this computer, an address or the local network
    if len(_CLIPS["busy"]) >= 3:
        return {"ok": False, "msg": "Three clips are downloading. Add this one when one of them finishes."}
    y = links.ytdlp()
    if not y:
        return {"ok": False, "msg": "The downloader is not installed yet. Run setup first."}
    d = clips_dir()
    d.mkdir(parents=True, exist_ok=True)
    key = secrets.token_hex(4)
    _CLIPS["busy"][key] = {"url": url, "start": start, "end": end}

    def run():
        try:
            info = subprocess.run(y + ["--no-warnings", "--no-playlist", "--force-ipv4", "--skip-download", "--print", "%(title)s\t%(channel)s", url],
                                  capture_output=True, text=True, timeout=120).stdout.strip().split("\t")
            title = (info[0] if info and info[0] else "clip")[:80]
            name = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-")[:40] or "clip"
            out = d / f"{name}-{int(a)}-{int(z)}.mp4"
            r = subprocess.run(y + ["--no-warnings", "--no-playlist", "--force-ipv4", "-f", "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/b[height<=1080]/b",
                                    "--download-sections", f"*{a:.1f}-{z:.1f}", "--force-keyframes-at-cuts", "--merge-output-format", "mp4", "-o", str(out).replace("%", "%%"), url],
                               capture_output=True, text=True, timeout=1200)
            if r.returncode or not out.is_file():
                err = (r.stderr.strip().splitlines() or ["the download failed"])[-1]
                _CLIPS["last"] = "The site has stopped answering this computer for now. Try again in an hour." if "confirm you" in err else "That clip did not download: " + err[:140]
            else:
                out.with_suffix(".json").write_text(json.dumps({"title": title, "by": info[1] if len(info) > 1 else "", "from": url, "start": a, "end": z, "seconds": round(z - a, 1)}), encoding="utf-8")
                _CLIPS["last"] = ""
        except Exception as e:   # noqa: BLE001
            _CLIPS["last"] = f"That clip did not download ({type(e).__name__})."
        finally:
            _CLIPS["busy"].pop(key, None)
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True}


# studio: the Studio voice (Pocket TTS in its own Python environment), installed in the background for the user's click.
_POCKET_SETUP = {"p": None}


def studio_pocket(do=None):
    pk = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "pocket"
    ready = any(pk.glob("lib/python*/site-packages/pocket_tts"))
    p = _POCKET_SETUP["p"]
    t = studio_script("animated-video", "studio.py")
    if do == "install" and not ready and t and not (p and p.poll() is None):
        _POCKET_SETUP["p"] = p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("run.py")), str(t), "pocket-setup"],
                                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        VOICE_CACHE.clear()
    return {"ready": ready, "busy": bool(p and p.poll() is None) and not ready, "mine": (pk.parent / "voices" / "mine.wav").is_file(),
            "hf": bool(keys.get("huggingface")[0])}


def studio_myvoice(handler):
    """A recording of the user's own voice (any audio or video file, up to 60 MB): its first 30 seconds, as the sample the Studio voice copies."""
    n = body_len(handler.headers)
    if not 0 < n <= 60 * 1024 * 1024:
        return {"ok": False, "msg": "Add a recording of your voice, up to 60 MB."}
    d = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "voices"
    d.mkdir(parents=True, exist_ok=True)
    raw, left = d / "mine.upload", n
    with open(raw, "wb") as f:
        while left > 0:
            b = handler.rfile.read(min(1 << 20, left))
            if not b:
                break
            f.write(b)
            left -= len(b)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vn", "-t", "30", "-af", "silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18:TP=-2",
                        "-ac", "1", "-ar", "24000", str(d / "mine.part.wav")], capture_output=True)
    raw.unlink(missing_ok=True)
    if r.returncode or not (d / "mine.part.wav").is_file() or (d / "mine.part.wav").stat().st_size < 24000 * 2 * 5:
        (d / "mine.part.wav").unlink(missing_ok=True)
        return {"ok": False, "msg": "That file has no usable sound. Add 10 to 30 seconds of yourself speaking clearly."}
    (d / "mine.part.wav").replace(d / "mine.wav")
    VOICE_CACHE.clear()
    for f in (home() / "voice-previews").glob("pocket-mine*"):
        f.unlink(missing_ok=True)
    return {"ok": True}


# studio: Export all. The studio plugin sits beside this one in the repo, or in Claude Code's plugin cache.
def studio_script(skill, name):
    here = Path(__file__).resolve()
    for f in [here.parents[3] / "studio" / "skills" / skill / "scripts" / name,
              *sorted(here.parents[3].parent.glob(f"studio/*/skills/{skill}/scripts/{name}"), reverse=True),
              *sorted(here.parents[4].glob(f"studio/*/skills/{skill}/scripts/{name}"), reverse=True)]:
        if f.is_file():
            return f
    return None


def stream_clips(edit):
    """How many of a Clip a stream video's clips are finished (rendered in the gaming look or in a style)."""
    edit = Path(edit)
    try:
        return sum(1 for c in (edit / "clips").glob("clip*")
                   if (c / "render.mp4").is_file() or (edit / "styled" / c.name / "render.mp4").is_file())
    except OSError:
        return 0


JOBS = ("teardown", "skill", "video", "modal", "modal-test", "setup", "style-change", "update", "skill-change", "skill-new", "animated", "streamclips", "subtitles", "longvideo", "ugc", "viewertest", "publish", "channel")   # studio: "animated" is Create from a prompt, "streamclips" Clip a stream
TAKE = ("captions", "pace", "graphics", "sound")          # the page's parts; editplan.py --take names
# The page's "graphics" box is her visuals as a whole: what she shows, how it moves in and where it sits.
EDITPLAN_PARTS = {"graphics": ("graphics", "entrances", "layout")}
KEY_NAMES = tuple(keys.VARS)
TOOLS = {"python": ("Python", "runs the editor"), "ffmpeg": ("ffmpeg", "cuts and joins video"),
         "node": ("Node", "draws captions and zooms"), "git": ("git", "for the installers"),
         "python packages": ("Python packages", "pinned versions"),
         "transcription model": ("Transcription model", "500 MB, runs offline"),
         "renderer": ("The renderer", "700 MB"), "motion clips": ("Motion tools", "animations, 500 MB"),
         "cutout model": ("Cutout model", "cards behind you, 15 MB"), "free disk": ("Free disk", "3 GB or more")}
TOP, CONTROL, SPARE = 5, 2, 2   # creator-teardown quick mode: 5 most viewed + 2 closest to the median + 2 spares
PORT = 47821              # the fixed address; the next free one up to PORT + 19 when it is taken
REVIEW = Path(__file__).with_name("review.py")
HANDLE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
PLUGIN_JSON = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"
RAW = "https://raw.githubusercontent.com/nextwork-projects/ai-video-editor-cooked/main/"
REPO_GIT = "https://github.com/nextwork-projects/ai-video-editor-cooked.git"
COVER_MAX = 50 << 20   # a style's chosen image, or a short clip to take a frame from
SCRIPT_MAX = 200_000   # a script's text, in bytes; the file it came from may be up to 1 MB (a .docx with a logo)
SCRIPT_EXT = (".txt", ".md", ".docx", ".pdf")
# "Try it with a sample video": the repo's public sample take (a GitHub release asset), and next to the plugin the
# transcript, cut, style and visuals already decided for it (presets/sample/), so it needs no keys, no transcriber
# and no judge: the cut, the editor, the stills and the render, in a couple of minutes.
SAMPLE = Path(__file__).resolve().parents[2] / "presets" / "sample"
SAMPLE_URL = "https://github.com/nextwork-projects/ai-video-editor-cooked/releases/download/sample-video/sample-take.mp4"
SAMPLE_SHA = "0f4718b97060c5e7a5cd843f48fe6815d62cf93a08a8485138dfbfbd41527441"
SAMPLE_NAME = "Sample video"


SCRIPT_UNPACK = 20 << 20   # what a .pdf's streams or a .docx's document.xml may unpack to; more is refused
PDF_TOKEN = re.compile(rb"\((?:\\.|[^\\()])*\)|/[^\s/\[\]()<>{}%]*|<[^<>]*>|[\[\]]|[-+]?(?:\d+\.?\d*|\.\d+)|[A-Za-z*'\"]+")


def pdf_text(data):
    """The words of a simple PDF: literal strings shown by Tj, TJ, ' and \" in its content streams (plain or
    Flate). '' when they do not come out as words, or the streams unpack past SCRIPT_UNPACK."""
    # ponytail: no font maps, so hex strings and custom encodings (most Word exports) read as nothing and the
    # page asks for a paste; a real PDF parser is the upgrade if pasting turns out to be a chore
    import zlib
    esc = {b"n": b"\n", b"r": b"", b"t": b" ", b"(": b"(", b")": b")", b"\\": b"\\"}
    lit = lambda b: re.sub(rb"\\([0-7]{1,3}|.)", lambda m: bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1].isdigit()
                           else esc.get(m.group(1), m.group(1)), b[1:-1], flags=re.S)
    out, left = [], SCRIPT_UNPACK
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        s = m.group(1)
        try:
            d = zlib.decompressobj()
            s = d.decompress(s, left + 1)
            if d.unconsumed_tail:
                return ""
        except zlib.error:
            pass
        left -= len(s)
        if left < 0:
            return ""
        line, args = [], []
        for t in PDF_TOKEN.findall(s):   # one pass over tokens: strings never split on an apostrophe inside them
            if t[:1] in b"(/<[]0123456789+-.":
                args.append(t)
                continue
            if t in (b"Tj", b"TJ"):
                for a in (args[args.index(b"["):] if t == b"TJ" and b"[" in args else args[-1:]):
                    if a[:1] == b"(":
                        line.append(lit(a))
                    elif a[:1] not in b"[]</" and float(a) < -200:
                        line.append(b" ")
            elif t in (b"'", b'"', b"Td", b"TD", b"T*", b"Tm", b"BT", b"ET"):
                out.append(b"".join(line).decode("latin-1").strip())
                line = [lit(args[-1])] if t in (b"'", b'"') and args and args[-1][:1] == b"(" else []
            args = []
        out.append(b"".join(line).decode("latin-1").strip())
    text = "\n".join(x for x in out if x)
    ok = sum(c.isalpha() or c.isspace() or c in ".,!?'\"-:;" for c in text)
    return text if len(text.split()) >= 3 and ok >= 0.85 * len(text) else ""


def body_len(headers):
    """Content-Length as an int; -1 when it is not a number (the caller answers 400)."""
    try:
        return int(headers.get("Content-Length") or 0)
    except ValueError:
        return -1


def script_text(name, data):
    """A script file's words as plain text: .txt and .md as they are, .docx from its paragraphs, a simple .pdf
    from its text. '' when nothing readable comes out."""
    import io
    import zipfile
    from xml.etree import ElementTree as ET
    ext = Path(name).suffix.lower()
    try:
        if ext == ".docx":
            W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            with zipfile.ZipFile(io.BytesIO(data)) as z, z.open("word/document.xml") as f:
                xml = f.read(SCRIPT_UNPACK + 1)   # the zip's declared size can lie: read at most the limit
            if len(xml) > SCRIPT_UNPACK or b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:   # old expat expands entities
                return ""
            root = ET.fromstring(xml)
            text = "\n".join("".join(e.text or "" if e.tag == W + "t" else " " if e.tag == W + "tab" else "\n"
                                      for e in p.iter() if e.tag in (W + "t", W + "tab", W + "br")) for p in root.iter(W + "p"))
        elif ext == ".pdf":
            text = pdf_text(data)
        else:
            text = data.decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, ET.ParseError, UnicodeDecodeError, ValueError, OSError, EOFError):
        return ""
    return re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n").replace("\x00", "")).strip()


def home():
    return Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "home"


def claudes():
    """The Claude page: one row per video that has had a Claude (review/.claude) or has one listening, running ones
    first, then the latest: {"dir", "name", "video", **review.claude_state}."""
    import review
    out = []
    for e in library.entries():
        d = Path(e["dir"])
        if not (d / "review" / ".claude").exists() and not review.listening(d):
            continue
        out.append({"dir": e["dir"], "video": e.get("video"), **review.claude_state(d), "name": e["name"]})   # fork: the video's name, not its session's code
    return sorted(out, key=lambda x: (x["state"] == "off", -(x["last"] or 0)))


def claude_act(edit, act):
    """Show, Start or Stop the Claude of one video in the library. (ok, what the page says)."""
    import review
    d = Path(str(edit or "")).resolve()
    if not any(d == Path(x).resolve() for x in library.edit_dirs()):
        return False, "That video is not in your library."
    if act == "show":
        return (True, "") if review.show_claude(d) else (False, "Its Terminal window was not found. Start Claude opens it again.")
    if act == "stop":
        return (True, "Stopped. Your video, notes and drafts stay.") if review.stop_claude(d) else (False, "That Claude was not running.")
    if act == "start":
        r = review.reopen(d, d / "review.json", force=True) or {}
        if r.get("opened"):
            return True, "Claude is opening in Terminal."
        return False, ("Terminal did not open. Run this in a terminal: " + r["command"]) if r.get("command") else "Claude did not start."
    return False, "show, start or stop"


def staged():
    """Where New video's added videos and images and dropped b-roll clips wait for their job: <root>/.staged/<random>/
    (beside the edits, so linking them in is instant). Folders over a day old go on the next upload."""
    d = Path(read()["root"]) / ".staged"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.iterdir():   # ponytail: swept on upload only; a job made a day after its upload loses the file
        try:
            if time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    return d


def state_path():
    return home() / "state.json"


def read():
    try:
        return load(state_path())
    except (OSError, ValueError):
        return {"root": str(library.path()), "jobs": []}


class _Lock:
    """Cross-process: the server, `wait` and `status` all write state.json. A lock file made with O_EXCL."""
    def __init__(self, wait=10):
        self.tries = int(wait / 0.025)

    def __enter__(self):
        self.p = home() / ".lock"
        self.p.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(self.tries):
            try:
                os.close(os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except (FileExistsError, PermissionError):   # Windows: a lock being deleted refuses a new open
                try:   # a writer that died holding it: older than 10 s is stale
                    if time.time() - self.p.stat().st_mtime > 10:
                        self.p.unlink(missing_ok=True)
                except OSError:
                    pass
                time.sleep(0.025)
        raise TimeoutError(f"{self.p} is held; delete it if no home.py is running")

    def __exit__(self, *a):
        self.p.unlink(missing_ok=True)


def update(fn, wait=10):
    with _Lock(wait):
        d = read()
        out = fn(d)
        d["home_py"] = Path(__file__).resolve().as_posix()   # where progress.py finds this file
        save(state_path(), d)
        return out


FOLDER_KINDS = ("videos", "styles")


def folders():
    """folders.json: {videos|styles: {folders: [{id, name}], items: {edit dir | style id: folder id}}}."""
    try:
        d = json.loads((home() / "folders.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {k: {"folders": list((d.get(k) or {}).get("folders") or []), "items": dict((d.get(k) or {}).get("items") or {})}
            for k in FOLDER_KINDS}


def folder_change(kind, op, body, listed):
    """One folder change, validated, written atomically. listed: the items the page can file (edit dirs or style
    ids). Raises ValueError with a line the page shows."""
    if kind not in FOLDER_KINDS:
        raise ValueError("not a list")
    with _Lock(10):
        d = folders()
        k = d[kind]
        ids = {f["id"] for f in k["folders"]}
        fid = body.get("id")

        def name():
            n = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()
            if not n:
                raise ValueError("Give the folder a name.")
            if len(n) > 40:
                raise ValueError("Keep the name under 40 letters.")
            if any(f["name"].lower() == n.lower() and f["id"] != fid for f in k["folders"]):
                raise ValueError(f"There is already a folder called {n}.")
            return n
        if op != "create" and op != "move" and fid not in ids:
            raise ValueError("no such folder")
        if op == "create":
            fid = secrets.token_hex(4)
            k["folders"].append({"id": fid, "name": name()})
        elif op == "rename":
            next(f for f in k["folders"] if f["id"] == fid)["name"] = name()
        elif op == "delete":   # its items go back to All; nothing is deleted
            k["folders"] = [f for f in k["folders"] if f["id"] != fid]
            k["items"] = {i: f for i, f in k["items"].items() if f != fid}
        else:
            item, to = str(body.get("item") or ""), body.get("folder")
            if kind == "videos":
                item = str(Path(item).resolve()) if item else ""
            if item not in listed:
                raise ValueError("That is not on your list.")
            if to is not None and to not in ids:
                raise ValueError("no such folder")
            if to is None:
                k["items"].pop(item, None)
            else:
                k["items"][item] = to
        home().mkdir(parents=True, exist_ok=True)
        save(home() / "folders.json", d)
        return {"ok": True, "id": fid, "folders": d}


def link_set(vids):
    """Pasted video links as one study: the creator when every link names the same one, the app they are on
    (instagram when any is, since it ranks by likes), and a plain note."""
    handles = {i.get("handle") for i in vids}
    plats = {i.get("platform") for i in vids}
    plat = "instagram" if "instagram" in plats else plats.pop() if len(plats) == 1 else "tiktok"
    n = len(vids)
    note = f"{n} video link{'s' if n > 1 else ''}." + (" 6 or more gives a truer style." if n < 6 else "") \
        + (" Instagram ranks by likes, not views." if plat == "instagram" else "")
    h = handles.pop() if len(handles) == 1 else None
    return {"kind": "creator", "platform": plat, "urls": [i["url"] for i in vids],
            "handle": re.sub(r"[^a-z0-9._-]", "", h.lower()) if h else None, "note": note}


def latest(d, kind):
    return next((j for j in reversed(d["jobs"]) if j["type"] == kind), None)


REF_EXT = links.VIDEO_EXT + (".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".pdf", ".txt", ".md", ".docx")   # Analyse a format's files
RESERVE_S = 180   # a job the page opened a new Claude for: other waits leave it alone this long (home.html too)
OPENED_S = 900    # ... and this long once its Terminal window opened (a trust prompt can hold it there)
STALE_S = 900     # a taken job nobody reported on this long: its session stopped, another may adopt it


def job_name(j):
    """What a job is about, in a few words: the video's edit folder name, the creator, the style."""
    a = j.get("args") or {}
    if a.get("edit"):
        return Path(a["edit"]).name
    if a.get("handle"):
        return handle_name(a["handle"])
    return {"style-change": "your style", "modal": "cloud renders", "modal-test": "a test render"}.get(j["type"], j["type"])


def shown_name(sp):
    """A style's name as every card, job and question shows it: the name the user gave, else the style's own; a
    pasted-links format nobody named yet is "New format" (its links-<n> folder is not a name)."""
    n = _taste()[1].display(sp)
    return "New format" if n.startswith("@links-") else n


def handle_name(handle):
    try:
        return shown_name(style_of(read()["root"], "@" + handle)[0])
    except (KeyError, OSError, ValueError):
        return "New format" if handle.startswith("links-") else "@" + handle


def stale(j):
    """A taken job whose session stopped reporting STALE_S ago."""
    return j["state"] == "taken" and time.time() - (j.get("u") or 0) > STALE_S


def may_write(j, sid):
    """True when session sid may write to job j: it took it, nobody did, sid is unknown (outside Claude), or
    its session stopped (stale: sid adopts it)."""
    return not sid or not j.get("owner") or j["owner"] == sid or stale(j)


def adopt(j, sid):
    """sid takes over a stale job of a stopped session. A line to print, or None."""
    if sid and j.get("owner") and j["owner"] != sid:
        j["owner"] = sid
        return f"adopted {j['id']}: the Claude session that had it stopped reporting {STALE_S // 60} minutes ago"
    return None


def asks_for(sid):
    """askhook's owner rule for the home page: the job sid is working on, "" when it only listens, else None.
    Nobody listening and no job owned: only the session that started this server, or a question with no session
    (Claude Code without CLAUDE_CODE_SESSION_ID). Another project's Claude never asks here."""
    d = read()
    taken = [j for j in reversed(d["jobs"]) if j["state"] == "taken"]
    j = next((j for j in taken if sid and j.get("owner") == sid), None)
    if j:
        return job_name(j)
    lis = listener()
    if sid and sid == lis:
        return ""
    if not lis and not any(j.get("owner") for j in taken) and (not sid or sid == askhook.session()):
        return job_name(taken[0]) if taken else ""
    return None


def asks_dir(sid):
    """Where an answer's images are saved: the asking session's edit folder (<edit>/asks) once it exists, else
    $AI_EDITOR_HOME/asks."""
    j = next((j for j in reversed(read()["jobs"]) if sid and j["state"] == "taken" and j.get("owner") == sid), None)
    e = Path((j or {}).get("args", {}).get("edit") or "")
    return e / "asks" if str(e) != "." and e.is_dir() else home().parent / "asks"


def listening():
    try:
        return time.time() - (home() / ".listening").stat().st_mtime < BEAT_S
    except OSError:
        return False


def listener():
    """The session of the `wait` that is listening now ("" when it has none, None when nobody listens)."""
    if not listening():
        return None
    try:
        return (home() / ".listening").read_text(encoding="utf-8").strip()
    except OSError:
        return None


# ---------------------------------------------------------------- creator: listing and measured numbers
def fetch_py():
    """creator-teardown's fetch.py: beside this plugin in the repo, or in the plugin cache."""
    env = os.environ.get("AI_EDITOR_FETCH_PY")
    here = Path(__file__).resolve()
    cands = ([env] if env else []) + [str(here.parents[3] / "creator-teardown" / "skills" / "creator-teardown" / "scripts" / "fetch.py")] \
        + sorted(glob.glob(str(here.parents[4] / "creator-teardown" / "*" / "skills" / "creator-teardown" / "scripts" / "fetch.py")))
    return next((Path(c) for c in cands if c and Path(c).is_file()), None)


def reach(v):
    return v.get("view_count") or v.get("like_count") or 0


def picks(vids, median, pasted=False):
    """What quick mode studies, as fetch.py pick: the TOP most viewed, SPARE more for its format check, then the
    CONTROL closest to the median, all of the creator's usual length (within 2x of the median) when enough are.
    Pasted links: every one."""
    ds = [v["duration"] for v in vids if v.get("duration")]
    if not pasted and len(ds) >= max(3, len(vids) / 2):
        m = statistics.median(ds)
        usual = [v for v in vids if v.get("duration") and m / 2 <= v["duration"] <= m * 2]
        vids = usual if len(usual) >= TOP + CONTROL + SPARE else vids
    ranked = sorted(vids, key=reach, reverse=True)
    if pasted:
        return [dict(v, role=f"Top {i + 1}") for i, v in enumerate(ranked)]
    ctrl = sorted((v for v in ranked[TOP:] if reach(v)), key=lambda v: abs(reach(v) - median))[:CONTROL]
    spare = [v for v in ranked[TOP:] if v not in ctrl][:SPARE]   # the control first: spares give way on a small profile
    return [dict(v, role=f"Top {i + 1}") for i, v in enumerate(ranked[:TOP])] + \
        [dict(v, role=f"Top {TOP + i + 1}, spare") for i, v in enumerate(spare)] + \
        [dict(v, role="Control, median") for v in ctrl]


def listing(root, handle):
    """videos.json (written by fetch.py list) -> what H2 and H3 show. None when not listed."""
    try:
        d = json.loads((Path(root) / "creator-teardowns" / handle / "videos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    keep = ("id", "title", "duration", "view_count", "like_count", "vs_median", "thumbnail", "webpage_url")
    return {"handle": d.get("handle"), "platform": d.get("platform"), "count": d.get("count"),
            "median": d.get("median_views"), "ranked_by": d.get("ranked_by"),
            "videos": [{k: v.get(k) for k in keep + ("role",)} for v in picks(d.get("videos") or [], d.get("median_views") or 0, d.get("pasted"))]}


def run_listing(root, handle, platform):
    """fetch.py list in the background (yt-dlp --flat-playlist: no downloads, no key, a few seconds)."""
    f = fetch_py()
    if not f:
        return update(lambda d: d.__setitem__("lookup", {**d.get("lookup", {}), "status": "nofetch"}))
    try:
        r = subprocess.run([sys.executable, str(f), "list", handle, "--platform", platform, "--limit", "40"],
                           cwd=root, capture_output=True, text=True, timeout=120)
        ok = r.returncode == 0
        msg = "" if ok else (r.stderr.strip().splitlines() or ["yt-dlp returned nothing"])[-1][:200]
    except (OSError, subprocess.TimeoutExpired) as e:
        ok, msg = False, f"listing stopped: {e}"[:200]

    def put(d):
        if (d.get("lookup") or {}).get("handle") == handle:
            d["lookup"].update(status="ok" if ok else "failed", msg=msg)
    update(put)


def num(x, unit=""):
    return None if x is None else f"{x:g}{unit}" if isinstance(x, (int, float)) else str(x)


def measured(root, handle):
    """Plain lines from creator-teardowns/<handle>/style.json. Each part is there only once a script
    measured it, so the page fills in as the teardown runs. No number here comes from anywhere else."""
    try:
        s = json.loads((Path(root) / "creator-teardowns" / handle / "style.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"tiles": [], "rows": {}, "videos": None}
    p, z, c, g = (s.get(k) or {} for k in ("pace", "zoom", "captions", "graphics"))
    snd, hook, win = s.get("sound") or {}, (s.get("hook") or {}).get("winner") or {}, s.get("winners") or {}
    tiles, rows = [], {}
    if p.get("median_shot_s") is not None:
        tiles.append({"big": num(p["median_shot_s"], " s"), "label": "between cuts"})
    if z.get("kind") and z.get("per_min"):
        tiles.append({"big": num(z["scale"], "x"), "label": f"{z['kind']} zoom, {num(z['per_min'])} a minute"} if z.get("scale")
                     else {"big": num(z["per_min"]), "label": f"{z['kind']} zooms a minute"})
    if hook.get("first_word_s") is not None:
        tiles.append({"big": num(hook["first_word_s"], " s"), "label": "to the first word"})
    if p.get("wpm"):
        tiles.append({"big": num(p["wpm"]), "label": "words a minute"})
    if p:
        rows["pace"] = " ".join(x for x in (
            p.get("median_shot_s") is not None and f"A cut every {num(p['median_shot_s'])} s.",
            p.get("max_pause_s") is not None and f"Pauses top out at {num(p['max_pause_s'])} s.",
            p.get("wpm") and f"{num(p['wpm'])} words a minute.") if x)
    if z:
        rows["zooms"] = ("No zooms." if not z.get("kind") or z.get("per_min") == 0 else
                         f"{z['kind'].capitalize()} zooms" + (f", {num(z['per_min'])} a minute" if z.get("per_min") else "")
                         + (f", to {num(z['scale'])}x" if z.get("scale") else "")   # a style without a scale: no "to Nonex"
                         + (f", {z['ease']}" if z.get("ease") and z["ease"] != "none" else "") + ".")
    if c:
        if c.get("present") is False:
            rows["captions"] = "No captions."
        elif c.get("words_per_caption") is not None:
            wpc = c["words_per_caption"]
            rows["captions"] = " ".join(x for x in (
                f"{num(wpc)} word{'' if wpc == 1 else 's'} at a time"
                + (f", {num(round(c['y_pct']))}% down the frame." if c.get("y_pct") is not None else "."),
                c.get("case") and f"{c['case'].capitalize()} case" + (f", weight {c['weight']}" if c.get("weight") else "") + ".",
                c.get("color") and f"{c['color']}" + ((f" on a {c['box_color']} box" if c.get("box_color") else " on a box") if c.get("box") else "")
                + "".join(f", keywords {h}" for h in [c.get("emphasis_color") or c.get("highlight_color")]   # the plan's keyword colour too
                          if h and str(h).upper() != str(c["color"]).upper()) + ".",
                c.get("entrance") and f"Enters: {c['entrance']}.") if x)
    gpm, gsh = (g.get(k + "_measured", g.get(k)) for k in ("per_min", "share_pct"))   # graphics.py's count wins, as in look.md
    if gpm is not None or gsh is not None:
        rows["graphics"] = " ".join(x for x in (
            gpm is not None and f"{num(gpm)} graphics a minute.",
            gsh is not None and f"On screen {num(gsh)}% of the time.") if x)
    if snd:
        m = (snd.get("music") or {}).get("present_pct")
        rows["sound"] = " ".join(x for x in (
            snd.get("sfx_per_min") is not None and f"{num(snd['sfx_per_min'])} sound effects a minute.",
            m is not None and f"Music in {num(m)}% of videos.") if x)
    if hook:
        rows["hook"] = " ".join(x for x in (
            hook.get("first_word_s") is not None and f"First word at {num(hook['first_word_s'])} s.",
            hook.get("first_caption_s") is not None and f"Caption at {num(hook['first_caption_s'])} s.",
            hook.get("first_cut_s") is not None and f"First cut at {num(hook['first_cut_s'])} s.") if x)
    if win.get("differs"):
        rows["winners"] = " ".join(win["differs"][:2]) + \
            f" ({win.get('n_winners')} top against {win.get('n_control')} median: a lead, not proof.)"
    rows = {k: v for k, v in rows.items() if v}
    return {"tiles": tiles, "rows": rows, "videos": s.get("videos"), "warnings": s.get("warnings") or [],   # report.py's
            "report": (Path(root) / "creator-teardowns" / handle / "teardown.html").exists()}


# ---------------------------------------------------------------- styles: the "Pick a style" cards
def place(p):
    """A folder as the page shows it: under the home folder by name ("Movies › AI Editor"), else in full."""
    p = Path(p)
    try:
        return " › ".join(p.relative_to(Path.home()).parts) or str(p)
    except ValueError:
        return str(p)


def facts(s):
    """[[label, value]] measured in a style.json, at most three. A part not measured is left out."""
    p, z, c = (s.get(k) or {} for k in ("pace", "zoom", "captions"))
    out = []
    if p.get("median_shot_s") is not None:
        out.append(["Cut every", num(p["median_shot_s"], " s")])
    if z.get("kind") and z.get("per_min") == 0:   # a kind with no zooms a minute (the sample Card edit): none
        out.append(["Zooms", "None"])
    elif z.get("kind"):
        out.append(["Zooms", z["kind"].capitalize() + (f", {num(z['per_min'])} a minute" if z.get("per_min") else "")])
    if c.get("present") is False:
        out.append(["Captions", "None"])
    elif c.get("words_per_caption") is not None:
        out.append(["Captions", f"{num(c['words_per_caption'])} word{'' if c['words_per_caption'] == 1 else 's'} at a time"])
    m = ((s.get("sound") or {}).get("music") or {}).get("present_pct")
    if m is not None and len(out) < 3:
        out.append(["Music", f"In {num(m)}% of videos"])
    return out[:3]


def look(s):
    """How the caption sample on a card is drawn: only what the style.json says."""
    c = s.get("captions") or {}
    if c.get("present") is False:
        return None
    return {k: c.get(k) for k in ("color", "box", "box_color", "case", "weight", "y_pct", "stroke")}


def _taste():
    """taste.py and styleskill.py, imported late so AI_EDITOR_HOME set by a self-check is the one they use."""
    sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
    from ai_editor import styleskill, taste
    return taste, styleskill


def _profile():
    try:
        return json.loads((home().parent / "profile.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def style_of(root, sid):
    """(style.json path or None for My style, the style as edits use it: measured < corrections)."""
    taste, ss = _taste()
    if sid == "mine":
        have = dict(library.styles(root))
        base = next((c["handle"] for c in _profile().get("creators") or [] if c.get("handle") in have), None)
        from ai_editor.profile import DEFAULT_STYLE
        return None, taste.merge(have[base] if base else DEFAULT_STYLE, taste.read_json()), base
    h = re.sub(r"[^a-z0-9._-]", "", str(sid).lstrip("@").lower())
    p = Path(root) / "creator-teardowns" / h / "style.json"
    if not h or not p.is_file():
        raise KeyError(sid)
    sp = ss.preferred(p)
    return sp, taste.merge(json.loads(sp.read_text(encoding="utf-8") or "{}"), ss.load_overrides(sp)), h


def suggest_name(sid, base):
    """The name a style's field falls back to: My style "Like @<creator>", else the user's login + " style";
    a creator's style "@<handle> style" (so the two never claim one skill name)."""
    if sid != "mine":
        return f"@{base} style"[:40]
    if base:
        return f"Like @{base}"[:40]
    import getpass
    try:
        who = re.sub(r"[^A-Za-z0-9._-]", "", getpass.getuser())[:33]
    except Exception:
        who = ""
    return f"{who} style" if len(who) >= 2 else "My style"


def naming(sid, sp, base):
    """named: the user gave (or kept) a name; suggest: what the name field offers until they do."""
    taste, ss = _taste()
    return {"named": bool(ss.names().get(ss.key(sp), {}).get("name")), "suggest": suggest_name(sid, base)}


def skill_of(st):
    """The skill a skill style names (style.json "skill"), when it is a usable skill name, else None."""
    v = st.get("skill") if isinstance(st, dict) else None
    return v if isinstance(v, str) and re.fullmatch(r"[a-z0-9][a-z0-9:_-]{0,63}", v) else None


OWN_PLUGINS = ("ai-editor", "creator-teardown")   # the editor's own plugins: their skills are its steps, not styles


def plugin_skill_dirs():
    """[(plugin, its skills folder)] of every plugin Claude Code has installed and not turned off, other than the
    editor's own: installed_plugins.json for where, settings.json enabledPlugins for off (read only)."""
    from ai_editor import skillrules
    cd = skillrules.claude_dir()
    try:
        inst = json.loads((cd / "plugins" / "installed_plugins.json").read_text(encoding="utf-8")).get("plugins") or {}
    except (OSError, ValueError, AttributeError):
        inst = {}
    try:
        on = json.loads((cd / "settings.json").read_text(encoding="utf-8")).get("enabledPlugins") or {}
    except (OSError, ValueError, AttributeError):
        on = {}
    out = []
    for key, rows in sorted(inst.items()):
        name = key.split("@")[0]
        if name in OWN_PLUGINS or on.get(key) is False or not isinstance(rows, list) or not rows:
            continue
        p = rows[-1].get("installPath") if isinstance(rows[-1], dict) else None
        if p and (Path(p) / "skills").is_dir():
            out.append((name, Path(p) / "skills"))
    return out


def skill_dirs(root):
    """Where Claude Code loads skills from for a session in the library, as far as the page can see (read only):
    $AI_EDITOR_SKILLS, the library's and the working folder's .claude/skills, the user's skills, the editor's own
    plugin skills, then every other installed plugin's. [(plugin or "", folder)]."""
    from ai_editor import skillrules
    env = [Path(x) for x in os.environ.get("AI_EDITOR_SKILLS", "").split(os.pathsep) if x]
    mine = [("", d) for d in env + [Path(root) / ".claude" / "skills", Path.cwd() / ".claude" / "skills", skillrules.claude_dir() / "skills"]]
    own = [(q.parent.name if q.parent.name in OWN_PLUGINS else "ai-editor", q) for q in sorted(Path(__file__).resolve().parents[3].glob("*/skills"))]
    return mine + own + plugin_skill_dirs()


def skill_head(md):
    """(the whole description, the body) of a SKILL.md."""
    text = md.read_text(encoding="utf-8", errors="replace")
    head, body = (text.split("---", 2)[1:] + [""])[:2] if text.startswith("---") else ("", text)
    m = re.search(r"^description:[ \t]*(.*(?:\n[ \t]+.*)*)", head, re.M)
    return re.sub(r"^[>|][-+]?\s*", "", " ".join((m.group(1) if m else "").split())).strip("'\""), body


def find_skill(root, name, calls=False):
    """A skill style's skill: found, the first sentence of its description and, with calls, the other skills its
    SKILL.md names (hyphenated or in backticks, and only names of skills that exist here). A plugin skill
    (plugin:skill) is looked for in that plugin's folder first."""
    dirs = skill_dirs(root)
    plug, _, name = name.rpartition(":")
    md = next((d / name / "SKILL.md" for p, d in sorted(dirs, key=lambda x: x[0] != plug) if (d / name / "SKILL.md").is_file()), None)
    if not md:
        return {"found": False, "description": "", "calls": [], "path": None}
    desc, body = skill_head(md)
    out = {"found": True, "description": re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0][:240], "calls": [], "path": str(md)}
    if calls:
        known = {q.parent.name for _, d in dirs for q in d.glob("*/SKILL.md")} - {name}
        said = re.findall(r"`/?([a-z0-9][a-z0-9-]*)`|\b([a-z0-9]+(?:-[a-z0-9]+)+)\b", body)
        out["calls"] = [x for x in dict.fromkeys(a or b for a, b in said) if x in known][:8]
    return out


def editing_skills(root):
    """The Skills view and "Use your own skill": every skill Claude Code loads in the library outside the editor's
    own plugins, split into skills for editing videos (skillrules.for_editing on the name and the whole description,
    or a style runs it) and the rest ("Not for editing"). A plugin skill is named plugin:skill, as Claude Code
    calls it, with "plugin" set. Each one says whether the user hid it and whether Delete may move it to the Trash.
    First found wins."""
    from ai_editor import skillrules
    _, ss = _taste()
    ours = {ss.MINE} | {v.get("skill") for v in ss.names().values()}   # the editor's own thin style skills
    used = set()
    for f in (Path(root) / "creator-teardowns").glob("*/style.json"):
        try:
            used.add((skill_of(json.loads(f.read_text(encoding="utf-8"))) or "").split(":")[-1])
        except (OSError, ValueError):
            pass
    hidden = set(read().get("hidden_skills") or [])
    seen, video, other = set(), [], []
    for plug, d in skill_dirs(root):
        if plug in OWN_PLUGINS:   # the editor's own steps (cut, overlays, logo-pack...) already run inside every edit
            continue
        for md in sorted(d.glob("*/SKILL.md")):
            n = (plug + ":" if plug else "") + md.parent.name
            if n in seen or md.parent.name in ours or md.parent.name.startswith("edit-like-") or not skill_of({"skill": n}):
                continue
            seen.add(n)
            desc, _ = skill_head(md)
            f = {"found": True, "description": re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0][:240], "path": str(md)}
            x = {**skill_info(root, n, f), "plugin": plug, "hidden": n in hidden, "deletable": bool(deletable_skill(n))}
            (video if md.parent.name in used or skillrules.for_editing(n, desc) else other).append(x)
    return {"skills": video, "other": other}


def user_skills_roots():
    """The user's own skills folders, the only place Delete may touch: $AI_EDITOR_SKILLS, else ~/.claude/skills."""
    from ai_editor import skillrules
    env = [Path(x) for x in os.environ.get("AI_EDITOR_SKILLS", "").split(os.pathsep) if x]
    return [p.resolve() for p in env or [skillrules.claude_dir() / "skills"]]


def deletable_skill(name):
    """The folder Delete moves to the Trash, or None: a skill straight inside the user's own skills folder, after
    resolving symlinks (a link to somewhere else is refused), never a plugin's, a project's or a style's thin skill."""
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        return None
    _, ss = _taste()
    if name == ss.MINE or name in {v.get("skill") for v in ss.names().values()}:
        return None
    for r in user_skills_roots():
        d = (r / name).resolve()
        if d.parent == r and d.name == name and (d / "SKILL.md").is_file():
            return d
    return None


def skill_info(root, n, f=None):
    """A skill as the Skills view shows it: its first sentence, whether this editor may write its learned rules
    (a skill in the user's own folders, never a plugin's) and how many it has."""
    from ai_editor import skillrules
    f = f or find_skill(root, n)
    own = skillrules.find_skill(n)
    return {"name": n, "description": f["description"], "found": f["found"], "own": bool(own),
            "rules": len(skillrules.learned(own.read_text(encoding="utf-8"))) if own else 0}


def skill_rules(root, sk):
    """A skill style's learned rules, from that skill's own file: [{rule, why, date, video}], and whether the
    page may remove them (the user's own skill)."""
    from ai_editor import skillrules
    md = skillrules.find_skill(sk) or (Path(find_skill(root, sk)["path"]) if find_skill(root, sk)["found"] else None)
    if not md:
        return [], False
    return skillrules.listing(md.read_text(encoding="utf-8", errors="replace")), md == skillrules.find_skill(sk)


def chain_steps(sp, sk, motion):
    """The steps a style runs, in order, as the style page shows them: the cut, real logos (logo-pack), animations
    (the motion skill) and the edit itself (its skill, or captions, zooms and cards). on/off where it can change."""
    _, ss = _taste()
    c = ss.chain(sp)
    added = lambda at: [{"key": "skill:" + x["skill"], "name": "/" + x["skill"], "added": x["skill"], "at": at,
                         "what": "Runs on the cut, before the edit." if at == "before" else "Runs on the finished video."}
                        for x in ss.chain_skills(sp) if x["at"] == at]
    return [{"key": "cut", "name": "Cut", "what": "Takes out the mistakes and long pauses."},
            {"key": "logos", "name": "Real logos", "what": "The real logo of every app or tool you name.", "on": c["logos"]},
            {"key": "motion", "name": "Animations", "what": "Moving graphics made for the lines that need one.",
             "on": c["motion"] if sk else bool(motion and motion["amount"] > 0)}] + added("before") + \
        [{"key": "edit", "name": f"/{sk}" if sk else "Captions, zooms and cards",
          "what": "Your skill makes the captions, visuals and the finished video." if sk else "Then the finished video."}] + added("after")


def chain_arg(sp, sk):
    """A video job's chain= (home.md): the extra skills Claude runs around the edit, when not the default (logo-pack)."""
    _, ss = _taste()
    c = ss.chain(sp)
    steps = (["logo-pack"] if c["logos"] else []) + (["motion"] if sk and c["motion"] else [])
    steps += [f"{x['at']}:{x['skill']}" for x in ss.chain_skills(sp)]   # the skills the user chained on
    return None if steps == ["logo-pack"] else ",".join(steps) or "none"


def style_cards(root):
    """My style first (the profile's first copied creator, else the default style, with the user's
    corrections), then every creator studied in the library (with that style's corrections), then the
    plugin's sample styles. Each card
    names its skill."""
    taste, ss = _taste()
    out = []
    studied = sorted(library.styles(root), key=lambda hs: bool(hs[1].get("sample")))   # the plugin's samples last
    for sid in ["mine"] + ["@" + h for h, _ in studied if not h.endswith("-mine")]:
        try:
            sp, st, base = style_of(root, sid)
        except (KeyError, OSError, ValueError):
            continue
        sc = ss.scope(sp)
        mine = [r for r in taste.load_rules() if r["scope"] == sc] if taste.rules_path().exists() else []
        n = len(mine)
        vids = len({c["edit"] for r in mine for c in r["corrections"] if c.get("edit")})   # edits it learned from
        if sid == "mine":
            line = (f"Your saved style. Started from @{base}." if base else "The default style.") + \
                (f" {n} change{'s' if n != 1 else ''} from your feedback." if n else " Change it any time.")
        else:
            line = (st.get("about") if st.get("sample") else f"Measured from {st['videos']} of their videos." if st.get("videos")
                    else "Copied by the editor.") + (f" {n} change{'s' if n != 1 else ''} from your feedback." if n else "")
        # when it was made (a creator: their listing, the first thing a copy writes) and last changed (feedback rules)
        made = next((f.stat().st_mtime for f in (sp.parent / "videos.json", sp) if f.is_file()), None) if sp else None
        changed = taste.rules_path().stat().st_mtime if n and taste.rules_path().exists() else None
        sk = skill_of(st) if sp else None   # a skill style: making a video runs that skill, no settings of ours
        fresh = sid == "mine" and not base   # My style with no creator: the defaults, nothing measured, so no facts
        out.append({"id": sid, "name": shown_name(sp), "facts": [] if sk or fresh else facts(st), "look": look(st), "base": base,
                    "videos": st.get("videos"), "line": line, "skill": ss.name(sp), "changes": n, "learned_from": vids, "made": made, "changed": changed, "cover": cover_of(root, sid), **thumb_of(root, sid), "face": face_of(root, base),
                    "own": sid == "mine" or bool(st.get("own")),
                    "captions_off": sid == "mine" and (_profile().get("captions") or {}).get("on") is False,
                    "sample": bool(st.get("sample")), **naming(sid, sp, base), "kind": "skill" if sk else "settings"})
        out[-1]["runs"] = [x["name"] for x in chain_steps(sp, sk, {"amount": dig(st, "motion.amount") or 0})
                           if x.get("on") is not False]   # New video: what making a video with it runs
        if sk:
            f = find_skill(root, sk)
            out[-1].update(skill=sk, found=f["found"], description=f["description"],
                           deleted=not f["found"] and sk.split(":")[-1] in (read().get("deleted_skills") or []))
    return out


# The style page's controls: the settings the scripts read (taste skill's table), never a look of their own. The card
# look is not one: it is part of the style (measured, or built by the user), so no page default can override it.
# (section, type, low, high); "choice" keys take one of the names presets.py lists.
CONTROLS = {"captions.size_pct": ("captions", float, 2.5, 9), "captions.words_per_caption": ("captions", int, 1, 6),
            "captions.y_pct": ("captions", float, 40, 85), "captions.preset": ("captions", "choice", None, None),
            "zoom.per_min": ("visuals", float, 0, 20), "zoom.preset": ("visuals", "choice", None, None),
            "cut.max_pause": ("cut", float, 0.05, 3.0), "cut.max_pause_wide": ("cut", float, 0.05, 3.0), "cards.on": ("visuals", bool, None, None),
            "cards.per_min": ("visuals", float, 1, 20),
            "sfx": ("sound", bool, None, None), "music": ("sound", bool, None, None),
            "motion.amount": ("visuals", float, 0, 1), "motion.look": ("visuals", "choice", None, None),
            **{f"motion.kinds.{k}": ("visuals", bool, None, None) for k in ("counter", "list", "flow", "before_after", "ui_demo", "curve", "logo")}}
MOTION_KINDS = {"counter": "Counters", "list": "Lists and steps", "flow": "Flows", "before_after": "Before and after",
                "ui_demo": "The app in use", "curve": "Curves", "logo": "Logos together"}
# Reset per section: every setting under these prefixes goes back to the style's own (or the default).
SECTIONS = {"captions": ("captions.",), "zoom": ("zoom.",), "cut": ("cut.",), "cards": ("cards.", "look."), "sound": ("sfx", "music"),
            "motion": ("motion.",)}   # look.: clears an old pick


def choices(key):
    return {"captions.preset": ["", "none"] + list(presets.captions()), "zoom.preset": list(presets.ZOOM),
            "motion.look": ["default", *motion_mod().PRESETS]}[key]


def control_rule(key, v):
    if key == "captions.preset":
        r = "No captions" if v == "none" else f"Captions: the {presets.label(v)} preset" if v else "Captions: the creator's own"
    elif key == "zoom.preset":
        r = f"Zooms: {presets.ZOOM[v]['label']} ({presets.ZOOM[v]['sub'].lower()})"
    elif key == "cards.per_min":
        r = f"Cards {presets.CARDS[presets.nearest(presets.CARDS, 'per_min', v)]['label'].lower()}, at most {v:g} a minute"
    else:
        r = {"captions.size_pct": lambda: f"Captions {v:g}% of the frame tall",
             "captions.words_per_caption": lambda: f"{v} word{'s' if v != 1 else ''} a caption",
             "captions.y_pct": lambda: f"Captions {v:g}% down the frame",
             "zoom.per_min": lambda: "No zooms" if not v else f"About {v:g} zooms a minute",
             "cut.max_pause": lambda: "Pauses kept, only mistakes cut" if v >= presets.CUT["none"]["max_pause"] else f"Pauses cut down to {v:g} s", "sfx": lambda: "Sound effects on" if v else "No sound effects",
             "cards.on": lambda: "Logos and screenshots on" if v else "No logos or screenshots",
             "music": lambda: "Background music on" if v else "No background music",
             "motion.amount": lambda: "No animations" if not v else f"Animations: {'lots' if v >= 0.75 else 'some'} of the beats",
             "motion.look": lambda: f"Animations in the {v} look"}.get(key, lambda: (
                 f"{MOTION_KINDS[key.rsplit('.', 1)[1]]} animated" if v else f"No {MOTION_KINDS[key.rsplit('.', 1)[1]].lower()} animations"))()
    return r + " (set on the style page)"


def motion_mod():
    """The motion skill's motion.py (its config, looks and library)."""
    import importlib.util
    if "motion" not in sys.modules:
        f = Path(__file__).resolve().parents[2] / "skills" / "motion" / "scripts" / "motion.py"
        spec = importlib.util.spec_from_file_location("motion", f)
        m = importlib.util.module_from_spec(spec)
        sys.modules["motion"] = m
        spec.loader.exec_module(m)
    return sys.modules["motion"]


def motion_state(st, changed):
    """The style page's Motion section: how many beats become clips, which kinds, the look (palette and font, with
    what a preview tile needs), and the saved clips (the library)."""
    mm = motion_mod()
    cfg = mm.motion_cfg(st)
    looks = [{"id": k, **{t: v for t, v in {**mm.DEFAULT_LOOK, **({} if k == "default" else mm.PRESETS[k])}.items()
                          if t in ("ground", "ink", "accent", "font")}} for k in ["default", *mm.PRESETS]]
    lib = [{**{k: e.get(k) for k in ("id", "kind", "line", "style", "look", "made", "archived", "use_next")},
            "kind_name": MOTION_KINDS.get(e.get("kind"), e.get("kind")), "thumb": f"/motion/thumb?id={e['id']}"}
           for e in mm.lib_entries()]
    return {"amount": cfg["amount"], "kinds": cfg["kinds"], "look": cfg["look"], "engine": cfg["engine"], "looks": looks,
            "names": MOTION_KINDS, "changed": any(k.startswith("motion.") and dig(changed, k) is not None for k in CONTROLS),
            "library": lib}


def dig(d, key):
    for k in key.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def newest_edit(need=("words.json",), entries=None):
    """The newest edit folder in the library holding all of `need`, else None."""
    return next((Path(e["dir"]) for e in (library.entries() if entries is None else entries)
                 if all((Path(e["dir"]) / f).is_file() for f in need)), None)


def preview_source(root, sid):
    """(picture for the previews, what it is): the style's chosen image, else the user's newest raw take (a video, never
    a finished render or an audio file), else a plain tile (never a stranger's photo)."""
    d = style_dir(root, sid)
    if d and (d / "cover.jpg").is_file():
        return d / "cover.jpg", "Your image"
    eds = [Path(e).resolve() for e in library.edit_dirs()]
    raw = next((Path(r["path"]) for r in recent_list(read()) if Path(r["path"]).suffix.lower() in links.VIDEO_EXT
                and Path(r["path"]).is_file() and not is_output(Path(r["path"]).resolve(), eds)), None)
    return (raw, "Your video") if raw else (plain_tile(), "No picture yet")


def plain_tile():
    """A 9x16 PNG in the page's tile colour (#44403C), written once: what the caption previews sit on before the
    user has a clip or an image of their own."""
    f = home() / "plain-tile-grey.png"   # fork: a neutral grey frame (was a brown one, plain-tile.png)
    if not f.is_file():
        import struct
        import zlib
        chunk = lambda t, b: struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
        rows = b"".join(b"\0" + bytes((0x2E, 0x2E, 0x2E)) * 9 for _ in range(16))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 9, 16, 8, 2, 0, 0, 0))
                      + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return f


def preset_state(root, sid, st, base, changed):
    """The style page's preset sections: which tile is on in each, where it came from, and the caption stills
    (real renders, made in the background on the first ask). The tiles are rendered at each preset's own height, so
    dragging the caption re-renders only the big preview."""
    prof = _profile()
    tag = lambda prefixes, measured: "you changed this" if any(k.startswith(prefixes) and dig(changed, k) is not None for k in CONTROLS) \
        else f"from {creator.get('name') or '@' + base}" if base and measured else "default"
    creator = {}
    if base:
        try:
            creator = json.loads((Path(root) / "creator-teardowns" / base / "style.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            creator = {}
    from ai_editor.profile import DEFAULT_STYLE
    caps = {k: v for k, v in (st.get("captions") or {}).items() if k != "preset"}
    own_y = (creator.get("captions") or DEFAULT_STYLE["captions"]).get("y_pct") or 66   # the style's height, before the user's
    size = dig(changed, "captions.size_pct")
    user_y = dig(changed, "captions.y_pct")
    src, what = preview_source(root, sid)
    entries = library.entries()
    ws, real = presets.phrase(newest_edit(entries=entries))
    blocks = [(name, presets.label(name), {**caps, **block}) for name, block in presets.captions().items()]
    if base and (creator.get("captions") or {}).get("present") is not False and creator.get("captions"):
        blocks.insert(0, ("", "Theirs" if sid != "mine" else creator.get("name") or f"@{base}'s", dict(caps)))
    tiles = []
    for tid, name, full in blocks:
        full = {**full, "y_pct": full.get("y_pct") if tid else own_y, **({"size_pct": size} if size is not None else {}), "present": True}
        if tid and "y_pct" not in presets.caption(tid):
            full["y_pct"] = own_y
        _, img, err = presets.tile(full, ws, real, src)
        tiles.append({"id": tid, "name": name, "note": presets.note(full, caps.get("words_per_caption")), "img": img,
                      "err": bool(err), "block": {k: full.get(k) for k in ("size_pct", "y_pct")}, "_full": full})
    ids = [t["id"] for t in tiles]
    cp = dig(changed, "captions.preset")
    answer = (prof.get("captions") or {}).get("style")
    sel = cp if cp in ids or cp == "none" else answer if sid == "mine" and answer in ids and answer != "creator" else "" if "" in ids else "plain"
    pick = next((t for t in tiles if t["id"] == sel), tiles[0])
    y = user_y or pick["block"]["y_pct"] or 66
    _, big, big_err = presets.tile({**pick["_full"], "y_pct": y}, ws, real, src) if user_y else (None, pick["img"], pick["err"])
    for t in tiles:
        t.pop("_full")
    zp = dig(changed, "zoom.preset")
    zsel = zp if zp in presets.ZOOM else presets.closest_zoom(st.get("zoom"))
    cut = dig(st, "cut.max_pause") or 0.15
    cpm = dig(st, "cards.per_min")   # what caps the cards (plan.py thin_cards): the user's pick, or the default style's 4
    rate = cpm if cpm is not None else dig(st, "graphics.per_min")   # shown: the cap, else the style's measured rate
    sfx = (prof.get("sound") or {}).get("sfx", True) if sid == "mine" and st.get("sfx") is None else st.get("sfx", True)
    pm = (prof.get("sound") or {}).get("music")   # unset: the creator decides (a bed in half their videos or more)
    music = st["music"] if "music" in st else pm if pm is not None else (((creator.get("sound") or {}).get("music") or {}).get("present_pct") or 0) >= 50
    clips = newest_edit(("report.json", "words.raw.json"), entries)
    return {"pic": what,
            "captions": {"tiles": tiles, "sel": sel, "tag": tag(("captions.",), sel == ""), "size": pick["block"]["size_pct"] or 4.2,
                         "y": y, "big": big, "big_err": bool(big_err), "off": caps.get("present") is False or sel == "none"},
            "zoom": {"opts": [{"id": k, "label": v["label"], "sub": v["sub"]} for k, v in presets.ZOOM.items()], "sel": zsel,
                     "tag": tag(("zoom.",), bool(creator.get("zoom")))},
            "cut": {"opts": [{"id": k, "label": v["label"], "sub": v["sub"], "value": v["max_pause"]} for k, v in presets.CUT.items()],
                    "sel": presets.nearest(presets.CUT, "max_pause", cut), "value": cut, "tag": tag(("cut.",), False),
                    "clips": bool(clips)},
            "cards": {"on": dig(st, "cards.on") is not False, "opts": [{"id": k, "label": v["label"], "value": v["per_min"]} for k, v in presets.CARDS.items()],
                      "sel": presets.nearest(presets.CARDS, "per_min", rate) if rate is not None else "",
                      "tag": tag(("cards.",), False)},
            "sound": {"sfx": bool(sfx), "music": bool(music), "tag": tag(("sfx", "music"), False)}}


def style_page(root, sid):
    """Everything the style page shows: the settings now (measured < corrections), which ones the user
    changed, what the style copies, its skill and the rules learned at its scope."""
    taste, ss = _taste()
    sp, st, base = style_of(root, sid)
    changed = ss.load_overrides(sp) if sp else taste.read_json()
    sc = ss.scope(sp)
    rules = [{"id": r["id"], "rule": r["rule"], "setting": r.get("setting"), "value": r.get("value"),
              "said": len(r["corrections"]), "last": (r["corrections"][-1]["at"][:10] if r["corrections"] else None),
              "video": next((c["edit"] for c in reversed(r["corrections"]) if c.get("edit")), None),
              "applied": r.get("applied", 0), "regressions": len(r.get("regressions") or [])}
             for r in (taste.load_rules() if taste.rules_path().exists() else []) if r["scope"] == sc]
    job = next((j for j in reversed(read()["jobs"]) if j["type"] == "style-change" and j["args"].get("style") == sid), None)
    sk = skill_of(st) if sp else None
    if sk:   # a skill style: its skill does the edit, so the page shows the skill and no controls
        srules, removable = skill_rules(root, sk)   # its learned rules live in the skill's own file
        rules = [{"id": None, "rule": r["rule"], "why": r["why"], "last": r["date"], "video": r["video"], "said": 1,
                  "removable": removable} for r in srules]
        return {"id": sid, "kind": "skill", "name": shown_name(sp), "base": base, "rules": rules, "style_path": str(sp),
                "chain": chain_steps(sp, sk, None),
                "skill": {"name": sk, **find_skill(root, sk, calls=True), "deleted": sk.split(":")[-1] in (read().get("deleted_skills") or [])}, "cover": cover_of(root, sid), **thumb_of(root, sid), "face": face_of(root, base),
                "own": bool(st.get("own")), "videos": st.get("videos"), "sample": bool(st.get("sample")),
                "references": references(sp.parent) if not st.get("own") else {"videos": [], "profile": None},
                "made": next((f.stat().st_mtime for f in (sp.parent / "videos.json", sp) if f.is_file()), None),
                "job": job, **naming(sid, sp, base)}
    md = ss.skills_dir() / ss.name(sp) / "SKILL.md"
    prof = _profile()
    vals = {k: dig(st, k) for k in CONTROLS}
    if vals["cut.max_pause"] is None:
        vals["cut.max_pause"] = 0.15   # the cut's default (taste skill's table)
    if vals["sfx"] is None:
        vals["sfx"] = (prof.get("sound") or {}).get("sfx", True) if sp is None else st.get("sfx", True)
    copies = ss.copies(st) if sp else [f"@{base}'s style" if base else "the default style", "your corrections"]
    motion = motion_state(st, changed)
    return {"id": sid, "name": shown_name(sp), "use_for": ss.use_for(sp), "base": None if base and "@" + base == sid else base,
            "combined_from": st.get("combined_from"), "values": vals, "sample": bool(st.get("sample")),
            "changed": [k for k in CONTROLS if dig(changed, k) is not None], "look": look(st), "facts": facts(st),
            "motion": motion, "chain": chain_steps(sp, None, motion),
            "copies": copies, "rules": rules, "style_path": str(sp) if sp else None, "presets": preset_state(root, sid, st, base, changed),
            "skill": {"name": ss.name(sp), "path": str(md), "exists": md.exists()}, "job": job, "cover": cover_of(root, sid), **thumb_of(root, sid), "face": face_of(root, base),
            "own": sid == "mine" or bool(st.get("own")), "videos": st.get("videos"), "warnings": st.get("warnings") or [],
            "references": references(sp.parent) if sp and not st.get("own") else {"videos": [], "profile": None},
            "made": next((f.stat().st_mtime for f in (sp.parent / "videos.json", sp) if f.is_file()), None) if sp else None,
            "delete_note": f"My style started from @{base}. It goes back to the default style." if sp and base and style_of(root, "mine")[2] == base else None,
            **naming(sid, sp, base)}


def forget_where(sp, keep):
    """Forget every setting rule at this style's scope whose setting `keep` rejects (taste.forget unsets it too)."""
    taste, ss = _taste()
    if taste.rules_path().exists():
        for r in [r for r in taste.load_rules() if r["scope"] == ss.scope(sp) and r.get("setting") and not keep(r["setting"])]:
            taste.forget(r["id"])


def set_control(root, sid, key, value):
    """One change on the style page: a correction at that style's scope, through styleskill/taste, so the
    overrides file (or taste.json for My style) and the skill's "Learned from your feedback" both update."""
    taste, ss = _taste()
    sp, _, _ = style_of(root, sid)
    section, typ, lo, hi = CONTROLS[key]
    if typ == "choice":
        v = str(value if value is not None else "")
        if v not in choices(key):
            raise ValueError(f"{key} must be one of {', '.join(c or '(the creator own)' for c in choices(key))}")
    else:
        v = bool(value) if typ is bool else typ(value)
    if lo is not None and not lo <= v <= hi:
        raise ValueError(f"{key} must be between {lo} and {hi}")
    # a preset replaces the older single settings it covers, so they cannot quietly win over it
    if key == "zoom.preset":
        forget_where(sp, lambda k: not (k.startswith("zoom.") and k != "zoom.preset"))
    if key == "captions.preset":
        forget_where(sp, lambda k: k != "captions.words_per_caption")
    return ss.learn(sp, section, control_rule(key, v), key, v)


def reset_section(root, sid, section):
    """Every setting of one section back to the style's own: its rules forgotten, any loose key unset."""
    taste, ss = _taste()
    sp, _, _ = style_of(root, sid)
    pre = SECTIONS[section]
    forget_where(sp, lambda k: not k.startswith(pre))
    for k in CONTROLS:
        if k.startswith(pre):
            if sp:
                ss.set_override(sp, k, drop=True)
            else:
                taste.save_json(taste.unset_key(taste.read_json(), k))
    ss.write(str(sp) if sp else None)


def reset_mine():
    """My style back to the default: every feedback rule at its scope forgotten, taste.json and taste.md
    emptied, the my-style skill rewritten. My style itself stays (every video uses it)."""
    taste, ss = _taste()
    if taste.rules_path().exists():
        for r in [r for r in taste.load_rules() if r["scope"] == ss.scope(None)]:
            taste.forget(r["id"])
    taste.save_json({})
    taste.save_md({s: [] for s in taste.SECTIONS})
    ss.write(None)


_UPD = {"at": 0.0, "latest": None, "notes": [], "busy": False}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or ""))[:3])


def main_commit_raw():
    """RAW at main's current commit. raw.githubusercontent serves a branch URL from a 5-minute cache and ignores any
    query string, so Check now read the old version for minutes after a release; a commit URL is never stale.
    git ls-remote has no rate limit. Without git or a network: the branch URL."""
    try:
        sha = subprocess.run(["git", "ls-remote", REPO_GIT, "refs/heads/main"], capture_output=True, text=True,
                             timeout=8).stdout.split()[0]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return RAW
    return RAW.replace("/main/", f"/{sha}/") if re.fullmatch(r"[0-9a-f]{40}", sha) else RAW


def fetch_latest():
    """The version on GitHub main and the first lines of its CHANGELOG entry. (None, []) offline."""
    base = main_commit_raw()
    try:
        v = json.loads(urllib.request.urlopen(base + "plugins/ai-editor/.claude-plugin/plugin.json", timeout=5).read())["version"]
        log = urllib.request.urlopen(base + "CHANGELOG.md", timeout=5).read().decode("utf-8", "replace")
    except (OSError, ValueError, KeyError, TypeError):
        return None, []
    secs = re.split(r"(?m)^## ", log)
    sec = next((x for x in secs if re.match(rf"ai-editor {re.escape(str(v))}\b", x)), secs[1] if len(secs) > 1 else "")
    bullets = [" ".join(b.split()) for b in re.findall(r"(?ms)^- (.*?)(?=^- |^\S|\Z)", sec)]
    notes = [re.split(r"(?<=\.) ", re.sub(r"[*`]", "", b))[0] for b in bullets][:3]   # each one's first sentence
    return v, notes


def my_version():
    """This copy's plugin.json version, or None. A Claude session's commands run the copy it loaded, so after an
    update this says whether that session has typed /reload-plugins yet."""
    try:
        return json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return None


def update_info():
    """Installed vs latest. The GitHub check runs in the background at most once an hour; offline it says nothing."""
    if time.time() - _UPD["at"] > 3600 and not _UPD["busy"]:
        _UPD["busy"] = True

        def go():
            v, notes = fetch_latest()
            _UPD.update(at=time.time(), busy=False, offline=not v, **({"latest": v, "notes": notes} if v else {}))
        threading.Thread(target=go, daemon=True).start()
    mine = my_version()
    newer = bool(mine and _UPD["latest"] and vtuple(_UPD["latest"]) > vtuple(mine))
    from ai_editor import skillrules
    plug, cache = PLUGIN_JSON.resolve().parents[1], (skillrules.claude_dir() / "plugins" / "cache").resolve()
    up = [q for q in [plug, *plug.parents] if cache in q.parents] if cache in plug.parents else [plug, *plug.parents]
    dev = any((q / ".git").exists() for q in up if q != cache)   # a git checkout (a clone or worktree): Update pulls it
    fork = False
    if dev:   # a fork is the user's own: the update skill merges it with them, the button does not
        try:
            o = subprocess.run(["git", "-C", str(plug), "remote", "get-url", "origin"], capture_output=True, text=True, timeout=5).stdout
            fork = "nextwork-projects/ai-video-editor-cooked" not in o.strip().lower().removesuffix(".git") and bool(o.strip())
        except (OSError, subprocess.TimeoutExpired):
            pass
    if studio_bundled():   # fork: the Mac app is this fork's own build. The original's update would swap its pages for theirs
        newer, fork = False, True
    return {"installed": mine, "latest": _UPD["latest"], "newer": newer, "notes": _UPD["notes"] if newer else [],
            "checking": _UPD["busy"], "checked": _UPD["at"] or None, "offline": bool(_UPD.get("offline")), "dev": dev, "fork": fork}


def studio_bundled(path=None):
    """fork: True when this file runs from inside a Mac app (Framewise.app/Contents/Resources/plugins/...). The app
    is updated by installing its next release, never by the original's updater."""
    return ".app/Contents/Resources/" in Path(path or __file__).resolve().as_posix()


def auto_update(d, u, start=None):
    """A new version installs itself while this window or a video page is open: never for a checkout or a fork, not after
    Settings turned it off, and only while nothing is being made (no job running, no video's Claude working). One try per
    version: a failure leaves the Update button. True when it started."""
    if d.get("auto_update") is False or not u.get("newer") or u.get("dev") or u.get("fork") or d.get("auto_tried") == u["latest"]:
        return False
    if time.time() - _UPD.get("auto_at", 0) < 60:   # the library's videos are read at most once a minute, not on every poll
        return False
    _UPD["auto_at"] = time.time()
    if any(j.get("state") in ("queued", "taken") for j in d.get("jobs") or []):
        return False
    import review
    if any(review.claude_state(Path(e["dir"]))["state"] == "working" for e in library.entries()):
        return False
    update(lambda x: x.__setitem__("auto_tried", u["latest"]))
    (start or start_modal)("update")
    return True


def trash(p):
    """To the Trash (Finder, Recycle Bin, gio). True when the file is gone from where it was."""
    r = subprocess.run(library.trash_cmd(p), capture_output=True, timeout=60)
    return r.returncode == 0 and not Path(p).exists()


def to_review(vids):
    """Videos view, Rules to review: the videos whose learn panel waits on the user (learn state proposed), newest first,
    as {slug, title, count, url}. One stuck on "reading" with nobody listening gets cooked.'s own learn job."""
    import review
    out = []
    for v in vids:
        lr = (library._review(Path(v["dir"])) or {}).get("learn") or {}
        if lr.get("state") == "proposed" and lr.get("rules"):
            out.append({"slug": Path(v["dir"]).name, "title": v["name"], "count": len(lr["rules"]),
                        "url": "/review?dir=" + quote(v["dir"])})
        elif lr.get("state") == "reading":
            try:
                review.start_learn_job(Path(v["dir"]), stuck=True)
            except Exception:   # noqa: BLE001  the list shows either way
                pass
    return out


def recent_list(st):
    """The clips the page lists: the library's videos/, picked files, the opt-in scan; minus hidden ones."""
    hidden = set(st.get("hidden") or [])
    return [r for r in library.recent(st.get("picked") or [], bool(st.get("scan_home"))) if r["path"] not in hidden]


def is_output(p, edits=()):
    """A finished render, not a raw take: its burned-in captions would clash with a style's sample caption."""
    p = Path(p)
    return bool(p.name in ("render.mp4", "cut.mp4", "final.mp4") or re.match(r"v-.*\.mp4$", p.name)
                or ("edits" in p.parts and "review" in p.parts) or any(d in p.parents for d in edits))


def style_dir(root, sid):
    """A style's own folder: the creator's study folder, or <library>/my-style. None for anything else."""
    if sid == "mine":
        return Path(root) / "my-style"
    h = str(sid)[1:] if str(sid).startswith("@") else ""
    if not HANDLE.fullmatch(h) or h.endswith("-mine") or ".." in h:
        return None
    return Path(root) / "creator-teardowns" / h


def cover_of(root, sid):
    d = style_dir(root, sid)
    f = d / "cover.jpg" if d else None
    return f"/style/cover?id={quote(sid)}&v={int(f.stat().st_mtime)}" if f and f.is_file() else None


def thumb_of(root, sid):
    """A style's own picture and example video (thumbs.py make: thumb.jpg, thumb.json, example.mp4), with the
    focus the window crops it around (CSS object-position, x/y %). Empty when the style has none."""
    d = style_dir(root, sid)
    f = d / "thumb.jpg" if d else None
    if not f or not f.is_file():
        return {"thumb": None, "focus": None, "example": None}
    try:
        fx, fy = json.loads((d / "thumb.json").read_text(encoding="utf-8"))["focus"]
        focus = [max(0, min(100, float(fx))), max(0, min(100, float(fy)))]
    except (OSError, ValueError, KeyError, TypeError):
        focus = None
    ex = d / "example.mp4"
    return {"thumb": f"/style/thumb?id={quote(sid)}&v={int(f.stat().st_mtime)}", "focus": focus,
            "example": f"/style/example?id={quote(sid)}&v={int(ex.stat().st_mtime)}" if ex.is_file() else None}


def references(d):
    """What a style was analysed from: references.json ({"videos": [{url, title}]}) when there is one, else the
    videos.json entries that have a transcript (the ones actually measured). http(s) links only."""
    ok = lambda u: isinstance(u, str) and re.match(r"https?://", u)
    try:
        r = json.loads((d / "references.json").read_text(encoding="utf-8"))
        vids = [{"url": v["url"], "title": v.get("title") or "", "thumbnail": v.get("thumbnail") if ok(v.get("thumbnail")) else None}
                for v in r.get("videos") or [] if ok(v.get("url"))]
        return {"videos": vids, "profile": r.get("profile") if ok(r.get("profile")) else None}
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        pass
    try:
        vj = json.loads((d / "videos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"videos": [], "profile": None}
    have = {f.name.split(".")[0] for f in (d / "transcripts").glob("*.txt")} if (d / "transcripts").is_dir() else set()
    vids = [{"url": v.get("webpage_url"), "title": v.get("title") or "", "thumbnail": v.get("thumbnail") if ok(v.get("thumbnail")) else None}
            for v in vj.get("videos") or [] if ok(v.get("webpage_url")) and str(v.get("id")) in have]
    h, plat = vj.get("handle") or d.name, vj.get("platform")
    prof = None if h.startswith("links-") or plat not in ("tiktok", "youtube") else \
        (f"https://www.tiktok.com/@{h}" if plat == "tiktok" else f"https://www.youtube.com/@{h}")
    return {"videos": vids, "profile": prof}


def write_references(d):
    """At the end of an analysis: references.json from what was measured, so the style keeps its sources."""
    if (d / "references.json").exists() or not (d / "videos.json").is_file():
        return
    r = references(d)
    if r["videos"]:
        (d / "references.json").write_text(json.dumps(r, indent=2), encoding="utf-8")


def make_face(d):
    """creator-teardowns/<h>/face.jpg, once: the brightest of 1, 2 and 4 s into their top downloaded video
    (videos.json order), else the first cell of a contact sheet (visual.py's 3 x 3). False when neither is there."""
    try:
        ids = [v.get("id") for v in json.loads((d / "videos.json").read_text(encoding="utf-8")).get("videos") or []]
    except (OSError, ValueError, AttributeError):
        ids = []
    fit = "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280"
    mp4 = next((d / "video" / f"{i}.mp4" for i in ids if i and (d / "video" / f"{i}.mp4").is_file()), None)
    sheet = next((d / "sheets" / f"{i}.jpg" for i in ids if i and (d / "sheets" / f"{i}.jpg").is_file()), None)
    if mp4:
        def light(t):   # mean brightness of a 16x16 grey thumbnail; 0 when the frame cannot be read
            px = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(mp4), "-frames:v", "1", "-vf",
                                 "scale=16:16,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=30).stdout
            return sum(px) / len(px) if px else 0
        dur = library.meta(mp4).get("duration") or 0   # the middle third shows the style (captions, cards), not an intro
        src, pre = ["-ss", str(max([round(dur * f, 2) for f in (0.35, 0.5, 0.65)] if dur > 6 else [1, 2, 4], key=light)), "-i", str(mp4)], fit
    elif sheet:
        src, pre = ["-i", str(sheet)], "crop=iw/3:ih/3:0:0," + fit
    else:
        return False
    tmp = d / "face.tmp.jpg"
    tmp.unlink(missing_ok=True)
    r = subprocess.run(["ffmpeg", "-v", "error", "-n", *src, "-frames:v", "1", "-vf", pre, "-q:v", "4", str(tmp)],
                       capture_output=True, timeout=60)
    if r.returncode or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, d / "face.jpg")
    return True


def face_pic(d):
    """A creator's picture: their account picture (avatar.jpg, fetch.py list saves it) over a frame (face.jpg)."""
    return next((f for f in (d / "avatar.jpg", d / "face.jpg") if f.is_file()), None) if d else None


def face_of(root, h):
    """The URL of a creator's picture: avatar.jpg as soon as the listing saved it, else their face frame (make_face),
    made the first time it is asked for once they are studied. &a=1 marks an account picture. None without one."""
    d = style_dir(root, "@" + h) if h else None
    if d and (d / "avatar.jpg").is_file():
        return f"/style/face?id={quote('@' + h)}&v={int((d / 'avatar.jpg').stat().st_mtime)}&a=1"
    if d is None or not (d / "style.json").is_file():
        return None
    f = d / "face.jpg"
    if not f.is_file():
        try:
            make_face(d)
        except (OSError, subprocess.SubprocessError):
            return None
    return f"/style/face?id={quote('@' + h)}&v={int(f.stat().st_mtime)}" if f.is_file() else None


def save_cover(root, sid, src):
    """The image (or a clip's first frame) the user picked for a style's preview, cropped to 9:16 at 720x1280."""
    d = style_dir(root, sid)
    if d is None or (sid != "mine" and not (d / "style.json").is_file()):
        raise KeyError(sid)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "cover.tmp.jpg"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf",
                        "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280", "-q:v", "4", str(tmp)],
                       capture_output=True, timeout=60)
    if r.returncode or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, d / "cover.jpg")
    return True


def new_own_style(root, name, skill=None, start=None):
    """A style the user builds themselves ("Build it yourself"): stored like a studied creator's, in
    creator-teardowns/own-<slug>/style.json (the default style, own: true), named, with its skill written.
    Returns its id ("@own-<slug>")."""
    from ai_editor.profile import DEFAULT_STYLE
    _, ss = _taste()
    name = " ".join(str(name or "").split())
    base = "own-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].rstrip("-") or "style")
    h, i = base, 2
    while (Path(root) / "creator-teardowns" / h).exists():
        h, i = f"{base}-{i}", i + 1
    d = Path(root) / "creator-teardowns" / h
    d.mkdir(parents=True)
    p = d / "style.json"
    p.write_text(json.dumps({**(start or DEFAULT_STYLE), "handle": h, "own": True, **({"skill": skill} if skill else {})}, indent=2), encoding="utf-8")
    try:
        ss.rename(p, name)
    except ValueError:
        shutil.rmtree(d)
        raise
    ss.write(str(p))
    return "@" + h


def combine_styles(root, ids, name=None):
    """Combine styles: one new own style from 2+ styles (profile.blend; the first picked gives every part, the
    words the user wrote go to Claude as a style-change). Skill styles run their own skill, so they cannot mix.
    Returns (new id, [(name, style.json path)] of the sources)."""
    from ai_editor import profile
    styles, src = {}, []
    for sid in dict.fromkeys(str(x) for x in ids or []):
        sp, st, h = style_of(root, sid)   # KeyError: no such style
        if skill_of(st):
            raise ValueError(f"{shown_name(sp) if sp else 'My style'} runs its own skill, so it cannot be combined.")
        k = h or "mine"
        styles[k] = {key: v for key, v in st.items() if key not in ("handle", "own", "name", "skill", "source")}
        src.append((shown_name(sp) if sp else "My style", str(sp) if sp else "my-style"))
    if len(styles) < 2:
        raise ValueError("Pick two or more styles to combine.")
    mixed = profile.blend(styles, [{"handle": k} for k in styles])
    mixed.pop("blend", None)
    mixed["combined_from"] = [n for n, _ in src]
    name = name or re.sub(r"[^A-Za-z0-9 -]+", "", " and ".join(n for n, _ in src).replace("/", "-"))[:40].strip() or "Combined style"
    return new_own_style(root, name, start=mixed), src


def default_style(cards):
    """The style New video starts on: the one the user made default while it exists, else My style."""
    d = read().get("default_style")
    return d if any(c["id"] == d for c in cards) else "mine"


def delete_style(root, sid, measured=False):
    """A style goes, to the Trash (never a permanent delete): its picks (<h>-mine), its style.json, corrections
    and cover, its skill folder, and its place in profile.json. A studied creator's measured videos stay unless
    `measured`; a style the user built (own-*) goes with its whole folder. My style is never deleted. Returns
    the paths removed ([] when it was already gone)."""
    d = style_dir(root, sid)
    if d is None or sid == "mine":
        raise ValueError("not a creator style")
    try:
        st = json.loads((d / "style.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("sample"):
        raise ValueError("a sample style ships with the editor and cannot be deleted")
    _, ss = _taste()
    gone = []
    if (d / "style.json").is_file():
        sk = ss.remove(d / "style.json", rm=trash)   # its skill folder and its name; the other style skills stop naming it
        gone.append(str(sk))
    whole = measured or st.get("own") or d.name.startswith("own-")
    parts = [d.with_name(d.name + "-mine")] + ([d] if whole else [d / f for f in ("style.json", ss.OVERRIDES, "cover.jpg")])
    for p in parts:
        if p.resolve().parent in (d.parent.resolve(), d.resolve()) and p.exists() and trash(p):
            gone.append(str(p))
    update(lambda x: x.__setitem__("archived_styles", [a for a in x.get("archived_styles") or [] if a != sid]))
    pf, prof = home().parent / "profile.json", _profile()
    h = d.name
    if any(c.get("handle") == h for c in prof.get("creators") or []):
        prof["creators"] = [c for c in prof["creators"] if c.get("handle") != h]
        pf.write_text(json.dumps(prof, indent=2), encoding="utf-8")
        gone.append(str(pf))
    return gone


# ---------------------------------------------------------------- setup checks
def doctor_rows(text):
    """setup.py doctor's lines -> [{id, ok, name, what, detail}] for the tools only (keys are their own rows)."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^(ok |FIX|--)\s+(.+?)\s{2,}(.*)$", line)
        if m and m[2].strip() in TOOLS:
            name, what = TOOLS[m[2].strip()]
            v = re.search(r"(?:version )?v?(\d+\.\d+)", m[3]) if m[2].strip() in ("python", "ffmpeg", "node") else None
            out.append({"id": m[2].strip(), "ok": m[1] != "FIX", "name": f"{name} {v[1]}" if v else name,   # "--": optional, not here yet
                        "what": "downloads the first time it is needed" if m[1] == "--" else what})
    return out


def run_doctor():
    try:
        r = subprocess.run([sys.executable, str(SETUP), "doctor"], capture_output=True, text=True, timeout=180)
        rows = doctor_rows(r.stdout)
    except (OSError, subprocess.TimeoutExpired):
        rows = []
    update(lambda d: d.__setitem__("doctor", {"rows": rows, "at": now()}))


def key_rows(d=None):
    """Per key: set, from the environment, its last 4 characters and the last check of that same key.
    Never the key itself."""
    checks = (d if d is not None else read()).get("keychecks") or {}
    out = {}
    for n in KEY_NAMES:
        k, where = keys.get(n)
        c = checks.get(n) or {}
        out[n] = {"set": bool(k), "env": bool(k) and not str(where).endswith(".env"),
                  "last4": k[-4:] if k and len(k) >= 12 else None,
                  "check": {x: c[x] for x in ("ok", "msg", "at")} if k and c.get("last4") == k[-4:] else None}
    return out


def note_check(name, key, ok, msg):
    """Remember a key check by the key's last 4 characters, so a key changed elsewhere shows as not checked."""
    update(lambda d: d.setdefault("keychecks", {}).__setitem__(name, {"ok": ok, "msg": msg, "at": now(), "last4": key[-4:]}))


def remove_key(name):
    """Drop VAR= from the key file, keeping every other line. False when the key comes from the environment."""
    k, where = keys.get(name)
    if k and not str(where).endswith(".env"):
        return False
    if keys.key_file().exists():
        keys.remove(name)
    update(lambda d: (d.get("keychecks") or {}).pop(name, None))
    return True


def modal_state():
    """For the page, read from files only (no network, cheap enough for every /state): installed in the
    editor's venv, and logged in (`modal setup` saved a token; setup.py modal_config)."""
    venv = home().parent / "venv"
    inst = (venv / "bin" / "modal").exists() or (venv / "Scripts" / "modal.exe").exists()
    try:
        cfg = Path(os.environ.get("MODAL_CONFIG_PATH") or Path.home() / ".modal.toml").read_text(encoding="utf-8")
    except OSError:
        cfg = ""
    return {"installed": inst, "logged_in": inst and ("token_id" in cfg or bool(os.environ.get("MODAL_TOKEN_ID")))}


_SRV = []   # the running window server, for the restart onto a new version


def run_home(kind, jid):
    """A job the window runs itself, without Claude: Connect Modal (setup.py modal-connect), Test render
    (modal-test) or Update (update.py market). Each STEP line becomes a step, LOGIN/CREDIT/TIME/VERSION/PATH go into
    the result, FAIL fails the job. Modal's CLI keeps the token itself; no line here carries it. A finished update
    restarts the window on the new version (restart_on)."""
    def edit(fn):
        def f(d):
            j = next(x for x in d["jobs"] if x["id"] == jid)
            t = time.time()
            j["u"] = t
            fn(j, t)
        update(f)

    def step(text):
        def f(j, t):
            for s in j["steps"]:
                if not s.get("done"):
                    s["done"], s["secs"] = True, round(t - s["t"])
            j["steps"].append({"text": text, "detail": None, "progress": None, "t": t, "done": False})
        edit(f)

    def finish(err):
        def f(j, t):
            for s in j["steps"]:
                if not s.get("done"):
                    s["done"], s["secs"] = True, round(t - s["t"])
            j["state"], j["error"], j["finished"] = ("failed" if err else "done"), err, t
        edit(f)
    err = "The update stopped without saying why. Try again." if kind == "update" else "The setup step stopped without saying why. Try again."
    try:
        cmd = {"modal": [SETUP, "modal-connect"], "modal-test": [SETUP, "modal-test"], "update": [UPDATE, "window"]}[kind]
        p = subprocess.Popen([sys.executable, *map(str, cmd)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            word, _, rest = line.strip().partition(" ")
            if word == "STEP":
                step(rest)
            elif word in ("LOGIN", "CREDIT", "TIME", "VERSION", "PATH"):
                edit(lambda j, t, k=word.lower(), v=rest: j["result"].__setitem__(k, v))
            elif word == "FAIL":
                err = rest
            elif word in ("Connected.", "Tested.", "Updated."):
                err = None
        p.wait()
    except OSError as e:
        err = f"Could not start the setup step: {e}"
    finish(err)
    if kind == "update" and not err:   # What's new for the pages once they are back: the notes are in memory only until the restart
        job = next((j for j in read()["jobs"] if j["id"] == jid), {})
        update(lambda d: d.__setitem__("just_updated", {"version": job.get("result", {}).get("version"), "notes": list(_UPD.get("notes") or []),
                                                        "at": time.time()}))
        restart_on(next((j["result"].get("path") for j in read()["jobs"] if j["id"] == jid), None))


def restart_on(plugin):
    """After an update: the window server starts again from the new version's home.py, on the same port with the
    same token (both kept in AI_EDITOR_HOME), so the open tab reconnects and reloads itself (its page version
    changes). The launcher is pointed at the new version by that server's own start (serve, may_refresh)."""
    new = Path(plugin or "") / "lib" / "ai_editor" / "home.py"
    if not plugin or not new.is_file() or new.resolve() == Path(__file__).resolve() or not _SRV:
        return False
    if studio_bundled():   # fork: the Mac app never restarts onto another copy of the code
        return False
    while live._busy[0]:   # an upload in flight finishes first
        time.sleep(0.5)
    srv = _SRV[0]
    port = srv.server_address[1]
    srv.server_close()
    argv = live.argv_with_port(sys.argv, port)
    os.execv(sys.executable, [sys.executable, str(new), *argv[1:]])


def drop_modal_runs(d):
    """A server starting: a Connect, Test or Update left running by the last one has no thread watching it now.
    An Update a Claude session took (before the window ran updates itself) is closed too: none finishes it."""
    for j in d["jobs"]:
        if j["type"] in ("modal", "modal-test") and j["state"] == "taken" and j.get("owner") == "home" \
                or j["type"] == "update" and j["state"] in ("queued", "taken"):
            j.update(state="failed", error="Stopped when the window restarted. Press it again.", finished=time.time())


def start_modal(kind):
    """One Connect (or Test, or Update) at a time: a running one is returned instead of a second."""
    group = ("update",) if kind == "update" else ("modal", "modal-test")

    def f(d):
        j = next((x for x in reversed(d["jobs"]) if x["type"] in group and x["state"] == "taken"), None)
        if j:
            return j, False
        j = queue(d, kind, {})
        j.update(state="taken", owner="home", started=time.time(), u=time.time())
        return j, True
    j, new = update(f)
    if new:
        threading.Thread(target=run_home, args=(kind, j["id"]), daemon=True).start()
    return j


# ---------------------------------------------------------------- queueing jobs
def queue(d, kind, args):
    j = {"id": f"{kind}-{sum(x['type'] == kind for x in d['jobs']) + 1}", "type": kind, "args": args,
         "state": "queued", "at": now(), "steps": [], "result": {}}
    d["jobs"].append(j)
    d["jobs"] = d["jobs"][-40:]
    return j


def phase(e):
    """Where a library video is, in the words the cards use: ask (Claude's question about it waits on the user,
    askhook's <edit>/review/asking), cutting, notes (Claude has the user's notes), stills
    (making the stills after the cut was approved), rendering (the stills approved), cut / approve / edit (the
    user's turn: watch the cut, approve the stills, watch the edit), done (the finished video exists)."""
    r = library._review(Path(e["dir"])) or {}
    last = (r.get("events") or [{}])[-1]
    try:   # Claude's question waits on the user (askhook.mark): their turn, whatever the step
        if e["status"] != "done" and time.time() - (Path(e["dir"]) / "review" / "asking").stat().st_mtime < askhook.MARK_S:
            return "ask"
    except OSError:
        pass
    if e["status"] == "cutting":
        return "cutting"
    if e["status"] == "done" or r.get("final") and r.get("sent") and last.get("type") == "approve":
        return "done"
    if e["status"] == "making":
        if last.get("type") == "approve":
            return "rendering" if last.get("stills") else "stills"
        return "notes"
    return "cut" if r.get("stage") == "cut" else "approve" if r.get("stills") else "edit"


def job_line(j, root):
    # fork: a build started again after its Claude died is told to carry on from the files already made
    return job_line_of(j, root) + (STUDIO_RESUME if j["args"].get("resume") and j["type"] in STUDIO_REVIVE else "")


def job_line_of(j, root):
    a = j["args"]
    if j["type"] == "teardown":
        src = f"urls={a['urls']}" if a.get("urls") else f"platform={a['platform']}"
        return f"JOB teardown @{a['handle']} {src} take={','.join(a.get('take') or [])}" + \
            (f" notes={a['notes']}" if a.get("notes") else "") + f" root={root}"
    if j["type"] == "skill":
        return f"JOB skill @{a['handle']} take={','.join(x for t in a.get('take') or [] for x in EDITPLAN_PARTS.get(t, (t,)))} root={root}"
    if j["type"] == "video":
        src = f"takes={a['takes']}" if a.get("takes") else a["path"]
        return f"JOB video {src} as={a['as']} aspect={a['aspect']}" + (f" edit={a['edit']}" if a.get("edit") else "") + \
            (f" script={a['script']}" if a.get("script") else "") + (f" skill={a['skill']}" if a.get("skill") else "") + \
            (f" chain={a['chain']}" if a.get("chain") else "") + (" sample=1" if a.get("sample") else "") + \
            (f" assets={Path(a['edit']) / 'assets.json'}" if a.get("edit") and (Path(a["edit"]) / "assets.json").exists() else "") + \
            (f" broll={a['broll']}" if a.get("broll") else "") + (f" instructions={a['instructions']}" if a.get("instructions") else "") + \
            (f" mode={a['mode']}" if a.get("mode") else "") + \
            f" root={root}"
    if j["type"] == "animated":   # studio: the studio plugin's animated-video skill takes it
        return f"JOB animated edit={a['edit']} brief={a['brief']} aspect={a['aspect']} root={root}"
    if j["type"] == "streamclips":   # studio: the studio plugin's stream-clips skill takes it
        return f"JOB streamclips edit={a['edit']} brief={a['brief']} aspect={a['aspect']} root={root}"
    if j["type"] == "ugc":   # studio: the studio plugin's ugc-ad skill takes it
        return f"JOB ugc edit={a['edit']} brief={a['brief']} aspect=9:16 root={root}"
    if j["type"] == "longvideo":   # studio: the studio plugin's long-video skill takes it
        return f"JOB longvideo edit={a['edit']} brief={a['brief']} aspect={a['aspect']} root={root}"
    if j["type"] == "subtitles":   # studio: the studio plugin's subtitles skill takes it
        return f"JOB subtitles edit={a['edit']} langs={a['langs']} root={root}"
    if j["type"] == "viewertest":   # studio: the studio plugin's viewer-test skill takes it
        return f"JOB viewertest edit={a['edit']} root={root}"
    if j["type"] == "publish":   # studio: the studio plugin's publish skill takes it
        return f"JOB publish edit={a['edit']} root={root}"
    if j["type"] == "channel":   # studio: the studio plugin's channel skill takes it
        return f"JOB channel want={a.get('want') or 'topics'} root={root}"
    if j["type"] == "skill-change":
        return f"JOB skill-change {a['skill']} path={a['path']} text={a['text']}"
    if j["type"] == "skill-new":
        return "JOB skill-new" + (f" text={a['text']}" if a.get("text") else "")
    if j["type"] == "style-change":
        return f"JOB style-change {'my-style' if a['style'] == 'mine' else a['style']}" + \
            (f" style={a['path']}" if a.get("path") else "") + f" text={a['text']}"
    return f"JOB {j['type']}"


def getting_started(d):
    """The sidebar's Getting started block, from the real state (so it holds across reloads): the tools set up,
    a format analysed (or the default style chosen instead), the first video made (a cut ready or done)."""
    rows = (d.get("doctor") or {}).get("rows") or []
    running = any(j["type"] == "setup" and j["state"] in ("queued", "taken") for j in d["jobs"])   # the tools pass mid-install
    setup = not running and (any(j["type"] == "setup" and j["state"] == "done" for j in d["jobs"]) or bool(rows) and all(r.get("ok") for r in rows))
    style = bool(d.get("style_skipped")) or any(j["type"] == "teardown" and j["state"] == "done" for j in d["jobs"]) \
        or any(not h.startswith(("own-", "sample-")) for h, _ in library.styles(d["root"]))
    es = library.entries()
    video = any(e["status"] in ("ready", "done") and not e.get("sample") for e in es)   # the sample is not your first video
    sample = any(e.get("sample") and e["status"] in ("ready", "done") for e in es)
    # a user with a made video set up long ago (before the doctor rows were checked): never back to step 1
    return {"setup": setup or (video or sample) and not running, "style": style or video, "video": video, "sample": sample}


def seed_style(args, root):
    """<edit>/style.json from the job's as= (profile.py style --as), written by the page when the job is made and again
    when a Claude takes it, so the style the user picked is the edit's whichever Claude makes it. Left alone when it
    already is that style. "written", "kept", or None (the sample, or a creator still being analysed: the take writes it)."""
    if args.get("sample") or not args.get("edit") or not args.get("as"):
        return None
    import contextlib
    import io
    from ai_editor import profile as pf
    e = Path(args["edit"])
    try:
        if pf.picked(json.loads((e / "style.json").read_text(encoding="utf-8")), args["as"]) is None:
            return "kept"
    except (OSError, ValueError):
        pass
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            pf.write_style(e, root=Path(root), as_=args["as"])
        return "written"
    except (SystemExit, OSError, ValueError):
        return None


def claude_for(jid):
    """A new terminal with a Claude that takes video job jid only ("take job <id>", `wait --job`): reserved first, so
    the listening Claude leaves it alone. {opened, command} (also kept on the job as "claude", so the page shows it, or
    the command to run where no terminal opened), or None when the job is not queued any more."""
    def reserve(d):
        j = next((j for j in d["jobs"] if j["id"] == jid and j["state"] == "queued"), None)
        if j:
            j["reserved"] = time.time()
        return d["root"] if j else None
    root = update(reserve)
    if not root:
        return None
    import launcher
    before = {s for s, _ in launcher.screen_sessions()} if STUDIO_AUTO else set()   # fork: which hidden session is this job's
    opened, cmd = launcher.open_claude(root, f"/ai-editor:start take job {jid}")
    r = {"opened": opened, "command": cmd}
    if STUDIO_AUTO and opened and launcher.hidden():   # fork: remembered, so a session that is gone can be told from one still working
        time.sleep(0.6)
        new = [s for s, _ in launcher.screen_sessions() if s not in before]
        if len(new) == 1:
            r["screen"] = new[0]
    update(lambda d: [j.__setitem__("claude", r) for j in d["jobs"] if j["id"] == jid])
    return r


def stop_file(sid):
    """toolhook.py denies every tool call of this session while the file is fresh: the window's Stop."""
    return home().parent / "stop" / sid


def claude_unless_idle(jid):
    """A Claude of its own for job jid (claude_for), unless a listening Claude is idle and takes it now."""
    lis = listener()
    if lis is None or busy_with(read(), lis):
        return claude_for(jid)


WORK_S = 3600   # any file in an edit written this recently: its Claude is still on it (a render, a plan, a round)


def edit_touched(e):
    """Seconds since anything in an edit was last written: its own files, review/ and the render folders. A render or a
    long round writes files for many minutes without touching review/.claude."""
    newest = 0.0
    for d in (e, e / "review", e / ".render", e / "stills"):
        try:
            with os.scandir(d) as it:
                for x in it:
                    try:
                        newest = max(newest, x.stat().st_mtime)
                    except OSError:
                        pass
        except OSError:
            pass
    return time.time() - newest if newest else float("inf")


def editing(j):
    """A video whose cut is done but whose edit is not finished, with its Claude still on it: the editor's `wait`
    listening (review/.listening) in the last 30 s, Claude working there (review/.claude) in the last STALE_S, or any
    file of the edit written in the last WORK_S. Before 2.7.52 a render or a long round (no .claude touch for 15 min)
    looked idle, so the session's home `wait` took the next new video too and two projects clogged one Claude."""
    try:
        e = Path(j["args"]["edit"])
        if library.status(library._review(e)) == "done":
            return False
        ago = lambda n: time.time() - (e / "review" / n).stat().st_mtime
        for n, s in ((".listening", 30), (".claude", STALE_S)):
            try:
                if ago(n) < s:
                    return True
            except OSError:
                pass
        return edit_touched(e) < WORK_S
    except (KeyError, TypeError, OSError, ValueError):
        pass
    return False


def busy_with(d, sid):
    """The job session sid is on now, or None: one it holds (a creator, a video's cut, a skill; setup is left out, the
    Claude installing takes the next video, as a second one would install again), or a video whose cut it made and
    whose edit it is still on (editing). A new video then gets a Claude of its own."""
    if not sid:
        return None
    mine = [j for j in reversed(d["jobs"]) if j.get("owner") == sid and j["type"] not in ("setup", "modal", "modal-test")]
    return next((j for j in mine if j["state"] == "taken"), None) or \
        next((j for j in mine if j["type"] == "video" and j["state"] == "done" and editing(j)), None)


def takeable(j, sid, d, job=None):
    """A queued job this wait may take: --job names it, else one not reserved for a new Claude. One video at
    a time per session: the next one waits for it, and meanwhile the page offers a new Claude for it."""
    if j["state"] != "queued":
        return False
    if job:
        return j["id"] == job
    if j.get("reserved") and time.time() - j["reserved"] < (OPENED_S if (j.get("claude") or {}).get("opened") else RESERVE_S):
        return False
    return not (j["type"] == "video" and not j["args"].get("sample") and busy_with(d, sid))   # the sample: the first Claude


def cmd_wait(poll=1.0, job=None):
    sid = askhook.session()
    if job:   # the Claude the page opened for this job: it takes that job and nothing else
        return _take_one(job, sid, poll)
    beat = home() / ".listening"
    beat.parent.mkdir(parents=True, exist_ok=True)
    if listening():   # one waiter at a time, so each job reaches exactly one background task
        print("ALREADY: another `home.py wait` is running; the next job comes out of that one.", flush=True)
        return "ALREADY"
    update(lambda d: d.update(claude_seen=time.time(), claude_v=my_version()) or d.pop("connect", None))   # a pending "Connect Claude" has connected
    beat.write_text(sid, encoding="utf-8")   # who listens: the page's "busy" and askhook read it
    try:
        while True:
            beat.touch()
            d = read()
            if any(takeable(j, sid, d) or (j.get("cancel") and not j.get("cancel_sent") and may_write(j, sid)) for j in d["jobs"]):
                break
            time.sleep(poll)
    finally:
        beat.unlink(missing_ok=True)

    def take(d):
        for j in d["jobs"]:
            if j.get("cancel") and not j.get("cancel_sent") and may_write(j, sid):
                j["cancel_sent"] = True
                return f"JOB cancel {j['type']}" + (f" @{j['args']['handle']}" if j["type"] == "teardown" and j["args"].get("handle") else "")
        j = next((j for j in d["jobs"] if takeable(j, sid, d)), None)
        if not j:   # a --job Claude took it between the read and the lock: wait again
            return None
        j["state"], j["u"] = "taken", time.time()
        if sid:
            j["owner"] = sid
        d["claude_seen"] = j["u"]
        got[:] = [j["type"], j["args"], d["root"]]
        return job_line(j, d["root"])
    got = []
    line = update(take)
    if line is None:
        return cmd_wait(poll)
    if got and got[0] == "video":   # the picked style is in the edit before Claude reads the line
        seed_style(got[1], got[2])
    print(line, flush=True)
    return line


def _take_one(job, sid, poll):
    for _ in range(int(60 / poll) + 1):   # the job is there by the time the new Claude starts; a minute at most
        def take(d):
            j = next((j for j in d["jobs"] if j["id"] == job), None)
            if not j or j["state"] in ("done", "failed", "cancelled") or not may_write(j, sid):
                return "GONE"
            if j["state"] == "taken" and (j.get("owner") == sid or stale(j)):
                note = adopt(j, sid)
                j["u"] = time.time()
                return (note + "\n" if note else "") + job_line(j, d["root"])   # asked twice: the same job again
            if not takeable(j, sid, d, job):
                return "GONE"
            j["state"], j["u"] = "taken", time.time()
            if sid:
                j["owner"] = sid
            d["claude_seen"] = j["u"]
            return job_line(j, d["root"])
        line = update(take)
        if line != "GONE" or any(j["id"] == job for j in read()["jobs"]):
            break
        time.sleep(poll)
    j = next((j for j in read()["jobs"] if j["id"] == job and j["type"] == "video"), None)
    if j and line != "GONE":   # the picked style is in the edit before Claude reads the line
        seed_style(j["args"], read()["root"])
    if line == "GONE":
        line = f"GONE: {job} is finished, cancelled or another Claude has it. Nothing to do."
    print(line, flush=True)
    return line


def same_key(j, key):
    """A script's key names its job: a video's edit folder (the key is that folder or a file inside it),
    a teardown's handle."""
    try:
        if j["type"] == "video":
            e, k = Path(j["args"]["edit"]).resolve(), Path(key).resolve()
            return k == e or e in k.parents
        slug = lambda h: re.sub(r"[^a-z0-9._-]", "", str(h).lstrip("@").lower())
        return slug(j["args"]["handle"]) == slug(key)
    except (KeyError, TypeError, OSError):
        return False


def mine(d, kind, key=None, sid=""):
    """The taken job a script's report belongs to: of the ones its session may write to (may_write), the one its
    key names; with no key, the only one. Key and session must both hold."""
    taken = [j for j in d["jobs"] if j["type"] == kind and j["state"] == "taken" and may_write(j, sid)]
    if key:
        return next((j for j in reversed(taken) if same_key(j, key)), None)
    return taken[0] if len(taken) == 1 else None


def cmd_status(a):
    def f(d):
        t = time.time()
        d["claude_seen"], d["claude_v"] = t, my_version()   # the page's heartbeat: Claude (or a script it runs) is still at work
        sid = askhook.session()
        if if_active:   # a script's own report (progress.py): only onto a taken job of this session, never makes or takes one
            j = mine(d, a.job, getattr(a, "key", None), sid)
            if not j:
                return None
        else:   # this session's own taken job first, then one nobody owns, then a stopped session's (adopted)
            every = [j for j in d["jobs"] if j["type"] == a.job and j["state"] in ("queued", "taken")]
            taken = [j for j in reversed(every) if j["state"] == "taken"]
            j = next((j for j in taken if sid and j.get("owner") == sid), None) or next((j for j in taken if may_write(j, sid)), None)
            if not j and not sid:   # outside Claude only: inside, `wait` hands queued jobs out
                j = next((j for j in reversed(every) if j["state"] == "queued"), None)
            if not j and every:
                return None
            j = j or next((j for j in reversed(d["jobs"]) if j["type"] == a.job and may_write(j, sid)), None)
            if not j and a.job != "setup" and any(x["type"] == a.job for x in d["jobs"]):   # only another session's
                return None
        if not j or (a.job == "setup" and j["state"] in ("done", "failed")):
            j = queue(d, a.job, {})
        if j["state"] == "queued":   # the first step takes the job
            j["state"] = "taken"
            if sid:
                j["owner"] = sid
        note = adopt(j, sid) if j["state"] == "taken" else None
        if note:
            print(note)
        j["u"] = t
        same = j["steps"][-1] if a.step and j["steps"] and j["steps"][-1]["text"] == a.step else None   # only the newest
        if a.step and not same:
            for s in j["steps"]:
                if not s.get("done"):
                    s["done"], s["secs"] = True, round(t - s["t"])
            j["steps"].append({"text": a.step, "detail": a.detail, "progress": a.progress, "t": t, "done": False})
        elif (same or j["steps"]) and (a.detail is not None or a.progress is not None):   # same text: in place
            (same or j["steps"][-1]).update({k: v for k, v in (("detail", a.detail), ("progress", a.progress)) if v is not None})
        if a.result:
            r = json.loads(Path(a.result[1:]).read_text(encoding="utf-8") if a.result.startswith("@") else a.result)
            j["result"].update(r)
        if a.done and j["type"] == "teardown" and j["args"].get("handle"):
            try:
                write_references(Path(d["root"]) / "creator-teardowns" / j["args"]["handle"])
            except OSError:
                pass
        if a.done or a.failed:
            for s in j["steps"]:
                if not s.get("done"):
                    s["done"], s["secs"] = True, round(t - s["t"])
            j["state"] = "failed" if a.failed else "done"
            j["error"] = a.failed
            j["finished"] = t
        j.setdefault("started", t)
        return j
    if_active = getattr(a, "if_active", False)
    try:   # a script's report gives up after 2 s, well before progress.py's 5 s kill could strand the lock
        j = update(f, wait=2 if if_active else 10)
    except TimeoutError:
        if not if_active:
            raise
        j = None
    if j is None:
        print(f"no {a.job} job on the page" + (" for this Claude session" if askhook.session() else ""))
        return 1   # progress.py reads the exit code: nothing was written
    if a.job == "setup" and (a.step or a.done or a.failed):   # a step finished: the tool rows tick as it goes
        run_doctor()
    print(f"{j['id']}: {j['state']}" + (f", {a.step}" if a.step else ""))


# ---------------------------------------------------------------- server
def make_handler(token):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):   # never log a request: a key travels in one
            pass

        def handle(self):   # a tab that closed mid-reply (an /ask poll, a reload): nothing to log
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def cookie_name(self):
            return f"ave-home-{self.server.server_address[1]}"

        def authorized(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            if host not in ("127.0.0.1", "localhost"):   # DNS rebinding: another name pointing here
                return False
            q = parse_qs(urlsplit(self.path).query).get("t", [""])[0]
            c = SimpleCookie()
            try:
                c.load(self.headers.get("Cookie") or "")
            except Exception:
                pass
            got = c[self.cookie_name()].value if self.cookie_name() in c else ""
            return any(hmac.compare_digest(v.encode(), token.encode()) for v in (q, got) if v)

        def finish(self):   # studio: a request that ended, however it ended, is no longer stuck
            _STUCK.pop(id(self), None)
            super().finish()

        def send(self, code, body, ctype="application/json", cookie=False, cache="no-store"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            if cookie:
                self.send_header("Set-Cookie", f"{self.cookie_name()}={token}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if urlsplit(self.path).path == "/studio/youtube/callback":   # studio: Google's answer to the sign-in, in the user's own browser (no cookie there): let in by the one-time state it carries
                return self.youtube_back()
            if not self.authorized():
                return self.send(403, {"error": "open the page with the URL home.py printed"})
            path = unquote(urlsplit(self.path).path)
            if askhook.route(self, "GET", path, {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}):   # Claude's questions
                return
            if shortcuts.route(self, "GET", path):   # the keyboard shortcuts, Settings edits them (shortcuts.py)
                return
            if brandkit.route(self, "GET", path, parse_qs(urlsplit(self.path).query)):   # the Brand page
                return
            if path == "/":
                return self.send(200, themed(HTML.read_bytes()), "text/html; charset=utf-8", cookie=True)
            if path == "/post/accounts":   # Settings, Auto-post your videos: asked when the card opens and on return from a sign-in, never per poll
                try:
                    return self.send(200, {"accounts": post.accounts()})
                except post.NoKey:
                    return self.send(200, {"accounts": [], "nokey": True})
                except post.Refused as e:
                    return self.send(200, {"accounts": [], "msg": str(e)})
            if path in ("/state", "/library"):   # studio: so the access check can see one that is stuck
                _STUCK[id(self)] = time.time()
            if path == "/state":
                studio_autopublish()   # studio: an own-footage edit that just finished gets its publishing package
            if path == "/state":
                studio_revive()   # fork: a build whose Claude is gone is picked up again (checked once a minute)
                d = read()
                d["listening"], d["keys"], d["theme"] = listening(), key_rows(d), theme()
                d["modal"] = modal_state()
                d.pop("keychecks", None)
                bz = busy_with(d, listener())   # the listening Claude is making a video: the next one can get its own
                d["busy"] = bz and {"id": bz["id"], "name": job_name(bz)}
                d["profile"] = (home().parent / "profile.json").exists()   # set up before: a returning user
                d["update"] = {**update_info(), "claude": d.get("claude_v")}   # the version the last Claude command ran
                auto_update(d, d["update"])
                d["getting_started"] = getting_started(d)
                import launcher   # a Claude of its own per video only where a terminal window can be opened
                d["new_claude"] = bool(launcher.terminal(d["root"], ["claude"], platform.system()))
                d["page"] = f'{live.page_version(HTML, HTML.with_name("ask.js"), shortcuts.JS)}-{my_version()}'   # the tab reloads when this changes (an update too)
                lk = d.get("lookup") or {}
                if lk.get("handle"):
                    lk["listing"] = listing(d["root"], lk["handle"])
                td = latest(d, "teardown")
                if td:
                    td["measured"] = measured(d["root"], td["args"]["handle"])
                    td["listing"] = listing(d["root"], td["args"]["handle"])
                    td["face"] = face_of(d["root"], td["args"]["handle"])   # the account picture, once the listing saved it
                    try:   # creator-teardown's format check, when it ran: which links it left out
                        td["format"] = json.loads((Path(d["root"]) / "creator-teardowns" / td["args"]["handle"] / "format.json").read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        td["format"] = None
                return self.send(200, d)
            q = parse_qs(urlsplit(self.path).query)
            if path == "/library":
                root, jobs = read()["root"], read()["jobs"]
                raw = {str(Path(j["args"]["edit"]).resolve()): j for j in jobs if j["type"] == "video" and j["args"].get("edit")}
                # no cut yet: the raw clip's frame (as New video shows it), and the job the card follows
                names = read().get("edit_names") or {}   # Rename on the card: a name for this window, the folder keeps its own
                vids = [dict(e, name=names.get(e["dir"]) or e["name"], thumb=f"/thumb?p={quote(e['video'] or raw[e['dir']]['args']['path'])}&u={int(e['updated'])}"
                             if e["video"] or e["dir"] in raw else None,
                             media=e["video"] and "/media?p=" + quote(e["video"]), job=(raw.get(e["dir"]) or {}).get("id"))
                        for e in library.entries() if e["dir"] not in set(read().get("hidden_edits") or [])]   # Remove from this list
                with ThreadPoolExecutor(8) as ex:   # its length and shape (cached ffprobe): "Done. 2:14 long", a wide or tall frame
                    ms = list(ex.map(lambda v: library.meta(v["video"]) if v["video"] else {}, vids))
                for v in vids:
                    v["phase"] = phase(v)
                    v["exported"] = max((f.stat().st_mtime for f in (Path(v["dir"]) / "exports").glob("*.mp4")), default=None)   # review.py Export
                    v["clips"] = stream_clips(v["dir"])   # studio: a Clip a stream video's finished clips, for Export all
                    v["long"] = (Path(v["dir"]) / "render.mp4").is_file() and (Path(v["dir"]) / "shots.json").is_file()   # studio: a finished Long video, for Make Shorts
                    v["made"] = ("Long video" if (Path(v["dir"]) / "shots.json").is_file() else "Animated" if (Path(v["dir"]) / "scenes.json").is_file() else "")   # studio: a video made from a prompt is not an "edit" of footage
                    v["pack"] = (Path(v["dir"]) / "exports" / "publish.json").is_file() or (Path(v["dir"]) / "kit.json").is_file()   # studio: has a publishing package, for the Publish page
                    v["rendered"] = any((Path(v["dir"]) / n).is_file() for n in ("render.mp4", "final.mp4"))   # studio: has a finished file, for the thumbnail and title test
                for v, m in zip(vids, ms):
                    a = (raw.get(v["dir"]) or {}).get("args", {}).get("aspect")
                    v["duration"] = m.get("duration") if v["status"] in ("ready", "done") else None
                    v["wide"] = a == "16:9" if a and v["status"] == "cutting" or not m.get("h") else m["w"] > m["h"]   # the raw take is not the shape it is cut to
                cards = style_cards(root)
                for j in read()["jobs"]:   # a creator still being studied: a card the user can already pick
                    h = j["args"].get("handle")
                    if j["type"] == "teardown" and j["state"] in ("queued", "taken") and "@" + str(h) not in [c["id"] for c in cards]:
                        cards.append({"id": "@" + h, "name": handle_name(h), "facts": [], "look": None, "studying": True, "face": face_of(root, h),
                                      "line": "Being analysed now. Your cut starts first. The style waits for it."})
                arch = set(read().get("archived_styles") or [])   # Archive: off Styles, Home and Pick a style; files untouched
                return self.send(200, {"path": root, "place": place(root), "env": bool(os.environ.get("AI_EDITOR_LIBRARY", "").strip()),
                                       "custom": str(custom.path(False)), "videos": vids, "folders": folders(),
                                       "styles": [c for c in cards if c["id"] not in arch], "archived_styles": [c for c in cards if c["id"] in arch],
                                       "default_style": default_style(cards), "to_review": to_review(vids)})
            if path == "/skills":   # the Skills view and New style, "Use your own skill"
                return self.send(200, editing_skills(read()["root"]))
            if path == "/recent":
                st = read()
                rs = recent_list(st)
                with ThreadPoolExecutor(8) as ex:
                    ms = list(ex.map(lambda r: library.meta(r["path"]), rs))
                eds = [Path(e).resolve() for e in library.edit_dirs()]
                return self.send(200, {"scan_home": bool(st.get("scan_home")), "videos": [
                    dict(r, duration=m["duration"], vertical=bool(m["h"] and m["w"] and m["h"] > m["w"]),
                         raw=not is_output(Path(r["path"]).resolve(), eds),
                         thumb=f"/thumb?p={quote(r['path'])}&m={int(r['mtime'])}") for r, m in zip(rs, ms)]})
            if path == "/claudes":   # the Claude page: every video's Claude and its state
                return self.send(200, {"claudes": claudes()})
            if path == "/broll":   # New video's B-roll: the saved libraries and the Drive app's mounts
                rows = broll.listing()
                return self.send(200, {"libraries": [dict(r, thumb=f"/thumb?p={quote(r['first'])}" if r["first"] else "") for r in rows],
                                       "drives": broll.drives()})
            if path == "/broll/clips":   # Pick from folders: one library's clips (their pictures come from /thumb)
                got = broll.folder_clips(q.get("name", [""])[0])
                return self.send(200, {"clips": got}) if got is not None else self.send(404, {"clips": []})
            if path == "/broll/browse":   # one level of a Drive folder, for Connect a folder
                f = Path(q.get("p", [""])[0])
                roots = [Path(x["path"]) for x in broll.drives()]
                if not any(f == r or r in f.parents for r in roots) or not f.is_dir():
                    return self.send(404, {"msg": "That folder is not in Google Drive."})
                return self.send(200, broll.browse(f))
            if path == "/motion/thumb":   # a saved motion clip's thumbnail
                try:
                    mid = q.get("id", [""])[0]
                    f = motion_mod().library_dir() / mid / "thumb.jpg"
                    ok = re.fullmatch(r"[a-z_]+-[0-9a-f]{10}", mid) and f.is_file()
                except Exception:   # noqa: BLE001
                    ok = False
                return self.send(200, f.read_bytes(), "image/jpeg", cache="private, max-age=86400") if ok else self.send(404, {})
            if path == "/studio/access":   # studio: is macOS still asking whether the videos folder may be read
                return self.send(200, studio_access(again="again" in parse_qs(urlsplit(self.path).query)))
            if path == "/studio/resources":   # studio: what is downloaded on this computer, and what is left
                return self.send(200, studio_resources())
            if path == "/studio/craftx":   # studio: is the wider craft library on this computer
                return self.send(200, studio_craftx())
            if path == "/studio/clips":   # studio: the clip downloader's clips
                return self.send(200, studio_clips())
            if path in ("/studio/test", "/studio/test/img"):   # studio: the thumbnail and title test of a video: its result, its pictures
                d = Path(q.get("dir", [""])[0]).resolve()
                if d not in library.edit_dirs():
                    return self.send(404, {})
                if path.endswith("/img"):
                    n = q.get("name", [""])[0]
                    f = d / "exports" / n
                    if not re.fullmatch(r"thumbnail-\d{1,2}\.jpg", n) or not f.is_file():
                        return self.send(404, {})
                    return self.send(200, f.read_bytes(), "image/jpeg", cache="private, max-age=60")
                try:
                    res = json.loads((d / "test" / "result.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    res = None
                job = next((j for j in reversed(read()["jobs"]) if j["type"] == "viewertest" and (j.get("args") or {}).get("edit") == str(d)), None)
                return self.send(200, {"result": res, "running": bool(job and job["state"] in ("queued", "taken")),
                                       "failed": (job or {}).get("error") if job and job["state"] == "failed" else None,
                                       "step": ((job or {}).get("steps") or [{}])[-1].get("text") if job else None})
            if path == "/studio/publish":   # studio: a video's publishing package, for its Publish page
                if "auto" in q:   # Settings: only the switch
                    return self.send(200, {"auto": bool(read().get("autopublish", True))})
                d = Path(q.get("dir", [""])[0]).resolve()
                if d not in library.edit_dirs():
                    return self.send(404, {})
                return self.send(200, studio_publish(d))
            if path == "/studio/channel":   # studio: the Channel page
                return self.send(200, studio_channel())
            if path == "/studio/trends":   # studio: the Trends page
                return self.send(200, studio_trends())
            if path == "/studio/radar":    # studio: the Radar page
                return self.send(200, studio_radar())
            if path == "/studio/youtube":   # studio: the YouTube connection, and for a video what an upload would send
                dq = q.get("dir", [""])[0]
                d = Path(dq).resolve() if dq else None
                if d is not None and d not in library.edit_dirs():
                    return self.send(404, {})
                return self.send(200, studio_youtube(d, {k: v[0] for k, v in q.items()}))
            if path == "/studio/pocket":   # studio: is the Studio voice installed
                return self.send(200, studio_pocket())
            if path == "/studio/claude":   # studio: whose Claude account does the editing (claude auth status), for Settings
                return self.send(200, studio_claude())
            if path in ("/studio/library", "/studio/library/thumb"):   # studio: the shared 3D library (characters, worlds, props), as a page
                t = studio_script("animated-video", "lib3d.py")
                if not t:
                    return self.send(404, {})
                import importlib.util
                spec = importlib.util.spec_from_file_location("lib3d", t)
                lib3d = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(lib3d)
                if path == "/studio/library" and q.get("json"):   # the Library section inside the app
                    return self.send(200, lib3d.data())
                if path == "/studio/library":
                    return self.send(200, lib3d.page(), "text/html; charset=utf-8")
                f = lib3d.thumb(q.get("kind", [""])[0], q.get("id", [""])[0])
                return self.send(200, f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg") if f else self.send(404, {})
            if path == "/studio/skills":   # studio: the Skills page's own two lists (the app's skills, the craft library)
                return self.send(200, studio_skills())
            if path == "/studio/voices":   # studio: the voice picker's list
                return self.send(200, studio_voices())
            if path == "/studio/voice/preview":   # studio: a few seconds of a Kokoro voice, made once and kept
                vid, eng = q.get("id", [""])[0], q.get("engine", ["kokoro"])[0]
                t = studio_script("animated-video", "studio.py")
                okid = re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z]{3,40}Neural", vid) if eng == "edge" else re.fullmatch(r"[ab][fm]_[a-z]{2,12}", vid)
                if eng == "narrator":   # studio
                    okid = re.fullmatch(r"[a-z]{3,20}", vid)
                if eng == "pocket":     # studio
                    okid = re.fullmatch(r"[a-z_]{3,20}", vid)
                    if vid == "mine":   # the sample may be replaced: its preview is keyed by the sample's own time
                        mv = Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "voices" / "mine.wav"
                        vid = f"mine-{int(mv.stat().st_mtime)}" if mv.is_file() else vid
                if not t or eng not in ("kokoro", "edge", "pocket", "narrator") or not okid:
                    return self.send(404, {})
                f = home() / "voice-previews" / f"{eng}-{vid}.wav"
                if not f.is_file():
                    subprocess.run([sys.executable, str(Path(__file__).with_name("run.py")), str(t), "preview", "--engine", eng, "--voice", vid,
                                    "--out", str(f)], capture_output=True, timeout=120)
                if not f.is_file():
                    return self.send(404, {})
                return self.send(200, f.read_bytes(), ctype="audio/wav", cache="max-age=86400")
            if path == "/thumb":
                f = Path(q.get("p", [""])[0])
                t = None
                for _ in range(4):   # a clip added a moment ago may still be settling: wait for it (QA round 4: a 404)
                    t = library.thumb(f) if f.suffix.lower() in links.VIDEO_EXT and f.is_file() else None
                    if t or not f.is_file() or time.time() - f.stat().st_mtime > 120:
                        break
                    time.sleep(1)
                return self.send(200, t.read_bytes(), "image/jpeg", cache="private, max-age=86400") if t else self.send(404, {})
            if path == "/media":   # a library video's file, to watch or download
                f = Path(q.get("p", [""])[0]).resolve()
                if not any(d in f.parents for d in library.edit_dirs()) or not f.is_file() or f.suffix.lower() not in links.VIDEO_EXT:
                    return self.send(404, {})
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(f.stat().st_size))
                rj = f.parent.parent / "review.json"
                try:   # the edit's latest video: "<video> - <style>.mp4", like the editor's Download
                    d = load(rj) if f.parent.name == "review" and rj.is_file() else None
                    nm = download_name(rj.parent, d) if d and Path(d.get("video") or "").resolve() == f else f.name
                except (OSError, ValueError):
                    nm = f.name
                self.send_header("Content-Disposition", disposition(nm))
                self.end_headers()
                with open(f, "rb") as fh:
                    shutil.copyfileobj(fh, self.wfile)
                return
            if path in ("/style/cover", "/style/face", "/style/thumb", "/style/example"):
                d = style_dir(read()["root"], q.get("id", [""])[0])
                f = face_pic(d) if path.endswith("face") else d / {"/style/cover": "cover.jpg", "/style/thumb": "thumb.jpg",
                                                                     "/style/example": "example.mp4"}[path] if d else None
                if path.endswith("example") and f and f.is_file():   # a small clip, but Safari plays only with 206 ranges
                    b = f.read_bytes()
                    m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
                    if not (m and (m[1] or m[2])):
                        return self.send(200, b, "video/mp4", cache="private, max-age=86400")
                    a, z = (int(m[1]), int(m[2]) if m[2] else len(b) - 1) if m[1] else (len(b) - int(m[2]), len(b) - 1)
                    z = min(z, len(b) - 1)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {a}-{z}/{len(b)}")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Content-Length", str(z - a + 1))
                    self.end_headers()
                    return self.wfile.write(b[a:z + 1])
                return self.send(200, f.read_bytes(), "image/jpeg", cache="private, max-age=86400") if f and f.is_file() else self.send(404, {})
            if path in ("/style/tile", "/style/clip"):   # a preset's rendered still, a cut preview clip (presets.py cache)
                k = q.get("k", [""])[0]
                ok = re.fullmatch(r"[0-9a-f]{20}", k) if path == "/style/tile" else re.fullmatch(r"[0-9a-f]{20}-(before|[0-9.]+)\.mp4", k)
                f = presets.cache_dir() / (k + ".jpg" if path == "/style/tile" else k) if ok else None
                if not f or not f.is_file():
                    return self.send(404, {})
                return self.send(200, f.read_bytes(), "image/jpeg" if path == "/style/tile" else "video/mp4", cache="private, max-age=86400")
            if path == "/style":
                try:
                    return self.send(200, style_page(read()["root"], q.get("id", ["mine"])[0]))
                except KeyError:
                    return self.send(404, {"error": "no such style"})
            if path == "/disk":
                return self.send(200, library.disk())
            if path == "/review":   # a library video's review page: its own server, started if it is not running
                d = Path(q.get("dir", [""])[0]).resolve()
                if d not in library.edit_dirs() or not (d / "review.json").exists():
                    return self.send(404, {"error": "This video has no editor page yet."})
                url = review_url(d)
                if not url:
                    return self.send(500, {"error": "The editor did not open. Try again."})
                self.send_response(302)
                self.send_header("Location", url)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            m = re.match(r"^/td/([a-z0-9._-]+)/(.+)$", path)   # the teardown page and its own files
            if m:
                base = (Path(read()["root"]) / "creator-teardowns" / m[1]).resolve()
                p = (base / m[2]).resolve()
                if base in p.parents and p.is_file():
                    ct = {".html": "text/html; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg",
                          ".json": "application/json", ".mp4": "video/mp4", ".gif": "image/gif"}.get(p.suffix, "application/octet-stream")
                    return self.send(200, p.read_bytes(), ct)
            self.send(404, {})

        def do_POST(self):
            if not self.authorized():
                return self.send(403, {"error": "open the page with the URL home.py printed"})
            if not askhook.same_origin(self):   # a POST from another site's page, even with the cookie
                return self.send(403, {"error": "not from this page"})
            path = urlsplit(self.path).path
            if path == "/script":
                return self.script()
            if path == "/studio/myvoice":   # studio: the user's own voice sample, streamed like an upload
                with live.busy():
                    return self.send(200, studio_myvoice(self))
            if path in ("/upload", "/style/cover"):
                with live.busy():   # no live-reload restart under an upload
                    return self.upload() if path == "/upload" else self.cover()
            try:
                cap = askhook.MAX_BODY if path in ("/ask/answer", "/job", "/brand/claude") else 1 << 20   # an answer or a new video can carry images
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), cap)) or b"{}")
            except ValueError:
                return self.send(400, {"error": "not json"})
            if askhook.route(self, "POST", path, {}, body):
                return
            if shortcuts.route(self, "POST", path, {}, body):
                return
            if brandkit.route(self, "POST", path, {}, body):
                return
            if path == "/post/connect":   # one more account: Zernio's sign-in opens in a new tab, Settings re-lists on return
                try:
                    return self.send(200, {"url": post.connect_url(str(body.get("platform") or ""))})
                except (post.NoKey, post.Refused) as e:
                    return self.send(400, {"msg": str(e)})
            if path == "/theme":   # the toggle: one choice for the window and every review page (review.py)
                try:
                    set_theme(body.get("theme"))
                except ValueError:
                    return self.send(400, {"error": "light, dark or system"})
                return self.send(200, {"theme": theme()})
            if path == "/key":
                name, val = body.get("name"), str(body.get("value") or "").strip()
                if name not in KEY_NAMES or not val or len(val) > 400 or re.search(r"\s", val):
                    return self.send(400, {"ok": False, "msg": "Paste only the key: one line, no spaces."})
                ok, msg = keys.verify(name, val)
                if ok:
                    keys.save(name, val)
                    note_check(name, val, True, msg)
                return self.send(200, {"ok": ok, "msg": "Verified. The key works." if ok else f"Not saved. {msg[0].upper()}{msg[1:]}"})
            if path in ("/key/check", "/key/remove"):   # Settings: test the saved key again, or delete it
                name = body.get("name")
                if name not in KEY_NAMES:
                    return self.send(400, {"msg": "no such key"})
                if path == "/key/remove":
                    return self.send(200, {}) if remove_key(name) else self.send(409, {"msg": "This key comes from an environment variable. Remove it there."})
                k = keys.get(name)[0]
                if not k:
                    return self.send(404, {"msg": "No key saved."})
                ok, msg = keys.verify(name, k)
                note_check(name, k, ok, msg)
                return self.send(200, {"ok": ok, "msg": msg})
            if path == "/update/check":   # Settings: ask GitHub now instead of within the hour
                if not _UPD["busy"]:   # every press asks GitHub; a press while one runs gets that one's answer
                    _UPD["at"] = 0.0
                update_info()
                return self.send(200, {})
            if path == "/later":
                if body.get("names") == ["style"]:   # first run: "Skip, use the default style"
                    update(lambda d: d.__setitem__("style_skipped", True))
                    return self.send(200, {})
                for n in body.get("names") or []:
                    if n in KEY_NAMES + ("modal",):
                        subprocess.run([sys.executable, str(SETUP), "later", n], capture_output=True, timeout=30)
                update(lambda d: d.__setitem__("setup_skipped", True))
                return self.send(200, {})
            if path in ("/modal/connect", "/modal/test"):   # Settings and onboarding: Connect Modal, Test render
                return self.send(200, {"id": start_modal("modal" if path == "/modal/connect" else "modal-test")["id"]})
            if path == "/recheck":
                threading.Thread(target=run_doctor, daemon=True).start()
                return self.send(200, {})
            if path == "/lookup":
                return self.lookup(str(body.get("text") or "").strip(), body.get("platform"))
            if path == "/probe":
                return self.send(200, added(probe(body.get("path") or "")))
            if path == "/job":
                return self.job(body)
            if path == "/reveal":   # Show in Finder / Explorer: the library, one of its videos, or the custom folder
                if body.get("export"):   # a video's last export (review.py Export), picked in <edit>/exports/
                    d = Path(str(body["export"])).resolve()
                    fs = sorted((d / "exports").glob("*.mp4"), key=lambda f: f.stat().st_mtime) if d in library.edit_dirs() else []
                    if not fs:
                        return self.send(404, {})
                    subprocess.Popen(library.reveal_cmd(fs[-1]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return self.send(200, {})
                p = custom.path().resolve() if body.get("custom") else Path(str(body.get("dir") or read()["root"])).resolve()
                if p not in (Path(read()["root"]).resolve(), custom.path(False).resolve()) and p not in library.edit_dirs():
                    return self.send(400, {})
                subprocess.Popen(library.reveal_cmd(p), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send(200, {})
            if path == "/studio/resources":   # studio: fetch everything that is missing (or the packs named), in the background
                return self.send(200, studio_resources("setup", body.get("ids") if isinstance(body, dict) else None))
            if path == "/studio/craftx":   # studio: fetch the wider craft library in the background
                return self.send(200, studio_craftx("install"))
            if path == "/studio/ideas":   # studio: what is being watched on a niche
                return self.send(200, studio_ideas(body.get("niche") if isinstance(body, dict) else ""))
            if path == "/studio/clips":   # studio: download one clip (a link, a start, an end) into the library's clips folder
                return self.send(200, studio_clip_get(body.get("url"), body.get("start"), body.get("end")) if isinstance(body, dict) else {"ok": False})
            if path == "/studio/skills/reveal":   # studio: show one listed skill's file in Finder (only a path the list itself holds)
                want = str(body.get("path") or "") if isinstance(body, dict) else ""
                ok = any(x["path"] == want for k in ("own", "craft") for x in studio_skills()[k])
                if ok and Path(want).exists():
                    subprocess.Popen(library.reveal_cmd(Path(want)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send(200, {"ok": ok})
            if path == "/studio/clips/reveal":
                subprocess.Popen(library.reveal_cmd(clips_dir()), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send(200, {})
            if path == "/studio/pocket":   # studio: install the Studio voice in the background
                return self.send(200, studio_pocket("install"))
            if path == "/studio/claude":   # studio: sign in to Claude (the browser opens) or sign out
                return self.send(200, studio_claude_do((body or {}).get("do") if isinstance(body, dict) else None))
            if path == "/studio/radar":    # studio: the Radar page: refresh the list, or keep one for later
                b_, rm = body if isinstance(body, dict) else {}, studio_radar_mod()
                if not rm:
                    return self.send(400, {"ok": False})
                msg = ""
                if b_.get("refresh"):
                    studio_radar_refresh(force=True)
                elif b_.get("keep") or b_.get("drop"):
                    if not rm.keep(str(b_.get("keep") or b_.get("drop")), bool(b_.get("keep"))):
                        msg = "That is no longer on the list."
                st = studio_radar()
                st["msg"] = msg
                return self.send(200, st)
            if path == "/studio/trends":   # studio: the Trends page: a search with the user's YouTube key, or a found video kept as a topic
                b_, tm = body if isinstance(body, dict) else {}, studio_trends_mod()
                if not tm:
                    return self.send(400, {"ok": False})
                msg = ""
                if isinstance(b_.get("find"), dict):
                    f_ = b_["find"]
                    if not keys.get("youtube")[0]:
                        msg = "Add your free YouTube key in Settings first."
                    elif not f_.get("popular") and len(str(f_.get("q") or "").strip()) < 2:
                        msg = "Say what subject to look in first."
                    else:
                        studio_trends_find(f_)
                elif b_.get("topic"):
                    cm = studio_channel_mod()
                    row = next((r for r in (_TRENDS["result"] or {}).get("rows", []) if r["id"] == b_["topic"]), None)
                    if not cm or not row:
                        msg = "That video is no longer in the list."
                    else:
                        kept, refused = cm.add(library.path(), [{"title": cm.short(row["title"], 70), "seen": [tm.says(row)], "from": "you"}])
                        msg = "" if kept else re.sub(r"^\[topic\] “.*?”: ", "", refused[0]) if refused else "That was not added."
                        if kept:
                            row["kept"] = True
                st = studio_trends()
                st["msg"] = msg[:1].upper() + msg[1:]
                return self.send(200, st)
            if path == "/studio/channel":   # studio: the Channel page's own changes: a profile field, a topic in or out, a lesson
                b_, cm = body if isinstance(body, dict) else {}, studio_channel_mod()
                if not cm:
                    return self.send(400, {"ok": False})
                import contextlib
                import io
                root, msg = library.path(), ""
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        if isinstance(b_.get("set"), dict):
                            for f, v in b_["set"].items():
                                if f in cm.FIELDS:
                                    cm.cmd_set(root, f, v)
                        elif isinstance(b_.get("add"), dict):
                            kept, refused = cm.add(root, [{"title": b_["add"].get("title"), "angle": b_["add"].get("angle"), "from": "you"}])
                            msg = "" if kept else re.sub(r"^\[topic\] “.*?”: ", "", refused[0]) if refused else "Type a working title first."
                        elif b_.get("drop"):
                            cm.cmd_drop(root, str(b_["drop"]))
                        elif b_.get("note"):
                            cm.cmd_note(root, str(b_["note"]))
                        elif isinstance(b_.get("unnote"), int):
                            cm.cmd_note(root, drop=b_["unnote"])
                    except SystemExit as e:
                        msg = str(e).replace("FAIL: ", "")
                st = studio_channel()
                st["msg"] = msg[:1].upper() + msg[1:]
                return self.send(200, st)
            if path == "/studio/youtube":   # studio: the user's own YouTube: the client they made, sign in, sign out, and an upload they pressed
                b_, ym = body if isinstance(body, dict) else {}, studio_youtube_mod()
                if not ym:
                    return self.send(400, {"ok": False})
                try:
                    if isinstance(b_.get("client"), dict):
                        ym.set_client(b_["client"].get("id"), b_["client"].get("secret"))
                    elif b_.get("connect"):
                        url = ym.connect(f"http://127.0.0.1:{self.server.server_address[1]}/studio/youtube/callback")
                        if not b_.get("quiet"):   # the self-check asks for the address only
                            webbrowser.open(url)
                        return self.send(200, dict(studio_youtube(), started=True, **({"url": url} if b_.get("quiet") else {})))
                    elif b_.get("disconnect"):
                        ym.disconnect(forget=bool(b_.get("forget")))
                    elif isinstance(b_.get("upload"), dict):
                        u = b_["upload"]
                        d = Path(str(u.get("dir") or "")).resolve()
                        if d not in library.edit_dirs():
                            return self.send(404, {})
                        if not ym.status()["connected"]:
                            raise ym.Refused("YouTube is not connected. Connect it in Settings, Publishing.")
                        stop = ym.plan(d, u.get("privacy") or "private", u.get("thumb"), u.get("category"))["stop"]
                        if stop:
                            raise ym.Refused(stop[0])
                        studio_youtube_upload(d, u)
                        return self.send(200, studio_youtube(d, u))
                    elif b_.get("clear"):   # a finished or failed upload's line is put away
                        _YT_UP.pop(str(Path(str(b_["clear"])).resolve()), None)
                except ym.Refused as e:
                    return self.send(200, dict(studio_youtube(), ok=False, msg=str(e)))
                return self.send(200, studio_youtube())
            if path == "/studio/publish":   # studio: the Publish page's own two changes: the title to use, and the switch
                b_ = body if isinstance(body, dict) else {}
                if "auto" in b_:
                    update(lambda d: d.__setitem__("autopublish", bool(b_["auto"])))
                    return self.send(200, {"ok": True, "auto": bool(b_["auto"])})
                d = Path(str(b_.get("dir") or "")).resolve()
                pk, title = studio_package(), str(b_.get("title") or "").strip()
                kit = load(d / "kit.json") if d in library.edit_dirs() and (d / "kit.json").is_file() else None
                if not pk or not isinstance(kit, dict) or title not in [str(t) for t in kit.get("titles") or []]:
                    return self.send(400, {"ok": False, "msg": "Pick one of this video's titles."})
                kit["title"] = title
                save(d / "kit.json", kit)
                if kit.get("description"):      # the kit's files follow the choice
                    import contextlib
                    import io
                    with contextlib.redirect_stdout(io.StringIO()):
                        pk.cmd_kit(d)
                return self.send(200, studio_publish(d))
            if path == "/studio/pack":   # studio: the export pack of a finished Long video: thumbnails, the publishing kit, Shorts, the video itself, in its exports folder
                d = Path(str(body.get("dir") or "")).resolve() if isinstance(body, dict) else Path("/")
                t = studio_script("long-video", "longvideo.py")
                if d not in library.edit_dirs() or not t or not (d / "render.mp4").is_file() or not (d / "shots.json").is_file():
                    return self.send(400, {"msg": "The export pack is made from a finished Long video."})
                if str(d) in _PACKS:
                    return self.send(200, {"started": True, "kit": (d / "kit.json").is_file()})
                try:
                    title = str(json.loads((d / "scenes.json").read_text(encoding="utf-8")).get("title") or d.name)
                except (OSError, ValueError):
                    title = d.name
                (d / "exports").mkdir(exist_ok=True)
                safe = re.sub(r"[^A-Za-z0-9 ,.'-]", "", title)[:80].lstrip("- ") or "video"
                run_ = [sys.executable, str(Path(__file__).with_name("run.py")), str(t)]
                steps = [run_ + ["thumbs", str(d), "--title", safe]] + ([run_ + ["kit", str(d)]] if (d / "kit.json").is_file() else []) + [run_ + ["shorts", str(d), "--reveal"]]
                studio_steps(d, "pack.log", steps, copy=(d / "render.mp4", d / "exports" / (safe + ".mp4")))   # no shell: a folder name is never read as a command
                return self.send(200, {"started": True, "kit": (d / "kit.json").is_file()})
            if path == "/studio/shorts":   # studio: Shorts from a finished Long video, rendered in the background into its exports folder
                d = Path(str(body.get("dir") or "")).resolve() if isinstance(body, dict) else Path("/")
                t = studio_script("long-video", "longvideo.py")
                if d not in library.edit_dirs() or not t or not (d / "render.mp4").is_file() or not (d / "shots.json").is_file():
                    return self.send(400, {"msg": "Shorts are made from a finished Long video."})
                if str(d) not in _PACKS:
                    studio_steps(d, "shorts.log", [[sys.executable, str(Path(__file__).with_name("run.py")), str(t), "shorts", str(d), "--reveal"]])
                return self.send(200, {"started": True})
            if path == "/studio/export":   # studio: Export all. Every finished clip of a stream into <edit>/exports/, named by its title
                d = Path(str(body.get("dir") or "")).resolve()
                t = studio_script("stream-clips", "streamclips.py")
                if d not in library.edit_dirs() or not t or not stream_clips(d):
                    return self.send(400, {"msg": "This video has no finished clips to export yet."})
                r = subprocess.run([sys.executable, str(Path(__file__).with_name("run.py")), str(t), "export", str(d)], capture_output=True, text=True, timeout=600)   # run.py: the venv, for the covers (Pillow, OpenCV)
                m = re.search(r"EXPORTED (\d+) to (.+)", r.stdout or "")
                if r.returncode or not m:
                    return self.send(500, {"msg": ((r.stderr or r.stdout or "").strip().splitlines() or ["The export did not run."])[-1][:200]})
                subprocess.Popen(library.reveal_cmd(Path(m.group(2).strip())), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send(200, {"count": int(m.group(1)), "to": m.group(2).strip()})
            if path == "/clean":   # the page asks first; without yes it only counts
                fs, n = library.clean(yes=body.get("yes") is True)
                return self.send(200, {"files": len(fs), "bytes": n, "deleted": body.get("yes") is True})
            if path in ("/style/rename", "/style/usefor"):   # the pencils on the style page and cards
                root = read()["root"]
                try:
                    sid = str(body.get("id") or "mine")
                    taste, ss = _taste()
                    sp, _, base = style_of(root, sid)
                    if path == "/style/rename":   # empty: the suggestion, so a style never ends up nameless
                        ss.rename(sp, " ".join(str(body.get("name") or "").split()) or suggest_name(sid, base))
                    else:
                        ss.set_use_for(sp, body.get("text"))
                    return self.send(200, style_page(root, sid))
                except KeyError:
                    return self.send(404, {"error": "No such style."})
                except (ValueError, OSError) as e:
                    return self.send(400, {"error": str(e)})
            if path == "/style/cutclips":   # the Cut section's "Play 5 s of your video, before and after"
                c = presets.CUT.get(str(body.get("preset")))
                ed = newest_edit(("report.json", "words.raw.json"))
                got = c and ed and presets.cut_clips(ed, c["max_pause"])
                if not got:
                    return self.send(404, {"error": "No cut to play yet. Make a video first."})
                return self.send(200, {"before": f"/style/clip?k={got[0].name}", "after": f"/style/clip?k={got[1].name}"})
            if path in ("/motion/archive", "/motion/use", "/motion/delete"):   # the motion library's menu
                mm, mid = motion_mod(), str(body.get("id") or "")
                try:
                    if path == "/motion/delete":
                        mm.lib_set(mid)   # KeyError when it is not a saved clip
                        if not trash(mm.library_dir() / mid):
                            return self.send(200, {"ok": False, "msg": "It could not be moved to the Trash."})
                    else:
                        mm.lib_set(mid, archived=bool(body.get("on", True)) if path == "/motion/archive" else None,
                                   use=True if path == "/motion/use" else None)
                except KeyError:
                    return self.send(404, {"error": "no such saved animation"})
                return self.send(200, {"ok": True, "library": motion_state({}, {})["library"]})
            if path == "/style/chain":   # a step of the style's chain on or off
                root = read()["root"]
                try:
                    sid, step = str(body.get("id") or "mine"), body.get("step")
                    sp, st, _ = style_of(root, sid)
                    if body.get("skill"):   # {id, skill, at: before|after|null}: chain a skill on, move it, or take it off
                        _taste()[1].set_chain_skill(sp, body["skill"], body.get("at"))
                    elif step == "motion" and not skill_of(st):   # a settings style's animations are its motion setting
                        set_control(root, sid, "motion.amount", 0.5 if body.get("on") else 0)
                    else:
                        _taste()[1].set_chain(sp, step, body.get("on"))
                    return self.send(200, style_page(root, sid))
                except KeyError:
                    return self.send(404, {"error": "no such style"})
                except (ValueError, TypeError) as e:
                    return self.send(400, {"error": str(e)})
            if path == "/skill/hide":   # {name, on}: off the Skills list only, the skill stays on disk
                n, on = str(body.get("name") or ""), body.get("on") is not False
                if not skill_of({"skill": n}):
                    return self.send(400, {"error": "That is not a skill name."})
                update(lambda d: d.__setitem__("hidden_skills", [x for x in d.get("hidden_skills") or [] if x != n] + ([n] if on else [])))
                return self.send(200, {"ok": True})
            if path == "/skill/delete":   # {name}: to the Trash, only from the user's own skills folder
                n = str(body.get("name") or "")
                d = deletable_skill(n)
                if d is None:
                    return self.send(400, {"error": "Only skills in your own skills folder can be deleted here."})
                if not trash(d):
                    return self.send(500, {"error": "It could not be moved to the Trash."})
                update(lambda x: (x.__setitem__("hidden_skills", [a for a in x.get("hidden_skills") or [] if a != n]),
                                  x.__setitem__("deleted_skills", [a for a in x.get("deleted_skills") or [] if a != n] + [n])))
                return self.send(200, {"ok": True})
            if path in ("/skill/open", "/skill/reveal"):   # the Skills view: its file in the text editor, or in Finder
                root = read()["root"]
                n = str(body.get("name") or "")
                f = find_skill(root, n) if skill_of({"skill": n}) else {"found": False}
                if not f["found"]:
                    return self.send(404, {"error": "That skill is not here any more."})
                cmd = library.open_cmd(f["path"]) if path == "/skill/open" else library.reveal_cmd(f["path"])
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send(200, {"ok": True})
            if path in ("/style/set", "/style/forget", "/style/reveal", "/style/reset"):
                root = read()["root"]
                try:
                    sid = str(body.get("id") or "mine")
                    if path == "/style/reset":
                        if body.get("section") not in SECTIONS:
                            return self.send(400, {"error": "not a section"})
                        reset_section(root, sid, body["section"])
                    elif path == "/style/set":
                        if body.get("key") not in CONTROLS:
                            return self.send(400, {"error": "not a setting"})
                        set_control(root, sid, body["key"], body.get("value"))
                    elif path == "/style/forget":
                        taste, ss = _taste()
                        page = style_page(root, sid)
                        if page.get("kind") == "skill":   # Remove on a skill style: the line comes out of its skill's file
                            from ai_editor import skillrules
                            md = skillrules.find_skill(page["skill"]["name"])
                            if not md or str(body.get("text") or "") not in [r["rule"] for r in page["rules"]]:
                                return self.send(400, {"error": "not a rule of this style"})
                            skillrules.remove(md, body["text"])
                            return self.send(200, style_page(root, sid))
                        if int(body.get("rule", -1)) not in [r["id"] for r in page["rules"]]:
                            return self.send(400, {"error": "not a rule of this style"})
                        taste.forget(int(body["rule"]))
                    else:
                        taste, ss = _taste()
                        sp, _, _ = style_of(root, sid)
                        md = ss.skills_dir() / ss.name(sp) / "SKILL.md"
                        if not md.exists():
                            ss.write(sp)
                        subprocess.Popen(library.reveal_cmd(md), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return self.send(200, style_page(root, sid))
                except KeyError:
                    return self.send(404, {"error": "no such style"})
                except (ValueError, TypeError) as e:
                    return self.send(400, {"error": str(e)})
            if path in ("/folder/create", "/folder/rename", "/folder/delete", "/folder/move"):
                kind, root = str(body.get("kind") or ""), read()["root"]
                listed = set()
                if path == "/folder/move":
                    listed = {str(d) for d in library.edit_dirs()} if kind == "videos" \
                        else {c["id"] for c in style_cards(root)}
                try:
                    return self.send(200, folder_change(kind, path.rsplit("/", 1)[1], body, listed))
                except ValueError as e:
                    return self.send(400, {"ok": False, "error": str(e)})
            if path == "/style/new":   # Build it yourself: a new own style, then its page
                try:
                    sk = body.get("skill")   # "Use your own skill": a skill style
                    if sk is not None and not skill_of({"skill": sk}):
                        raise ValueError("That is not a skill name.")
                    return self.send(200, {"ok": True, "id": new_own_style(read()["root"], body.get("name"), sk)})
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
            if path == "/style/from-video":   # New style, "From a video": {dir, name}, a copy of the style that video used
                import review
                d = Path(str(body.get("dir") or "")).resolve()
                if d not in library.edit_dirs() or not (d / "review.json").exists():
                    return self.send(404, {"error": "That video is gone."})
                try:
                    ns_ = review.new_style_from(d, body.get("name"))
                except ValueError as e:
                    return self.send(400, {"error": str(e) or "That name is taken. Pick another."})
                return self.send(200, {"ok": True, "id": "@" + Path(ns_["id"]).parent.name, "name": ns_["name"]})
            if path == "/style/combine":   # New style, "Combine styles": {ids: [2+], name?, text?}
                d = read()
                try:
                    nid, src = combine_styles(d["root"], body.get("ids"), " ".join(str(body.get("name") or "").split())[:40] or None)
                except KeyError:
                    return self.send(404, {"error": "No such style."})
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
                text = re.sub(r"\s+", " ", str(body.get("text") or "")).strip()[:1000]
                if text:   # the user's words decide which part comes from which style: Claude, as a style-change
                    sp, _, _ = style_of(d["root"], nid)
                    froms = "; ".join(f"{n} ({p})" for n, p in src)
                    cj = update(lambda dd: queue(dd, "style-change", {"style": nid, "path": str(sp), "text": f"Combined from {froms}. {text}"}))
                    claude_unless_idle(cj["id"])
                return self.send(200, {"ok": True, "id": nid})
            if path == "/style/skill":   # {id, skill}: a skill style runs another skill (its skill was deleted)
                try:
                    sp, st, _ = style_of(read()["root"], str(body.get("id") or ""))
                except (KeyError, OSError, ValueError):
                    return self.send(404, {"error": "No such style."})
                sk = body.get("skill")
                if not sp or not skill_of(st) or not skill_of({"skill": sk}):
                    return self.send(400, {"error": "That is not a skill style, or not a skill name."})
                raw = json.loads(sp.read_text(encoding="utf-8"))   # the file as stored, never the merged corrections
                sp.write_text(json.dumps({**raw, "skill": sk}, indent=2), encoding="utf-8")
                _taste()[1].write(str(sp))
                return self.send(200, style_page(read()["root"], str(body["id"])))
            if path == "/style/default":   # Make default: the style New video starts on
                sid = str(body.get("id") or "mine")
                if sid != "mine" and not any(c["id"] == sid for c in style_cards(read()["root"])):
                    return self.send(404, {"error": "No such style."})
                update(lambda d: d.__setitem__("default_style", sid))
                return self.send(200, {"ok": True, "default_style": sid})
            if path == "/style/archive":   # {id, on}: on (the default) archives, on=false brings it back
                sid, on, cards = str(body.get("id") or ""), body.get("on") is not False, style_cards(read()["root"])
                if not any(c["id"] == sid for c in cards):
                    return self.send(404, {"error": "No such style."})
                if on and sid == default_style(cards):
                    return self.send(400, {"error": "This is your default style. Make another style the default first."})
                update(lambda d: d.__setitem__("archived_styles", [x for x in d.get("archived_styles") or [] if x != sid] + ([sid] if on else [])))
                return self.send(200, {"ok": True})
            if path == "/style/reset-all":
                reset_mine()
                return self.send(200, {"ok": True})
            if path in ("/style/delete", "/style/cover/remove"):
                root, sid = read()["root"], str(body.get("id") or "")
                if path == "/style/cover/remove":
                    d = style_dir(root, sid)
                    if d is None:
                        return self.send(400, {"error": "not a style"})
                    (d / "cover.jpg").unlink(missing_ok=True)
                    return self.send(200, {"ok": True})
                try:
                    return self.send(200, {"ok": True, "removed": delete_style(root, sid, body.get("measured") is True)})
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
            if path == "/edit/rename":   # {dir, name}: the card's name; empty puts the folder's name back
                d, name = Path(str(body.get("dir") or "")).resolve(), " ".join(str(body.get("name") or "").split())
                if d not in library.edit_dirs() or len(name) > 80:
                    return self.send(400, {"ok": False, "msg": "That is not one of your videos." if len(name) <= 80 else "Keep it under 80 characters."})
                update(lambda x: x.__setitem__("edit_names", {**{k: v for k, v in (x.get("edit_names") or {}).items() if k != str(d)},
                                                              **({str(d): name} if name else {})}))
                return self.send(200, {"ok": True})
            if path in ("/clip/hide", "/clip/trash", "/edit/trash", "/edit/hide"):   # only what the page listed; Trash, never a delete
                st = read()
                if path in ("/edit/trash", "/edit/hide"):
                    d = Path(str(body.get("dir") or "")).resolve()
                    if d not in library.edit_dirs() or Path(st["root"]).resolve() not in d.parents:
                        return self.send(400, {"ok": False, "msg": "That is not one of your videos."})
                    if path == "/edit/hide":   # off the window only: its folder stays as it is
                        update(lambda x: x.__setitem__("hidden_edits", (x.get("hidden_edits") or []) + [str(d)]))
                        return self.send(200, {"ok": True})
                    ok = trash(d)
                    return self.send(200, {"ok": True} if ok else {"ok": False, "msg": "It could not be moved to the Trash."})
                f = Path(str(body.get("path") or "")).resolve()
                listed = next((r for r in recent_list(st) if r["path"] == str(f)), None)
                if not listed or not f.is_file() or f.suffix.lower() not in links.VIDEO_EXT:
                    return self.send(400, {"ok": False, "msg": "That clip is not on your list."})
                if path == "/clip/hide":
                    update(lambda d: d.__setitem__("hidden", (d.get("hidden") or []) + [str(f)]))
                    return self.send(200, {"ok": True})
                if not trash(f):
                    return self.send(200, {"ok": False, "msg": "It could not be moved to the Trash."})
                update(lambda d: d.__setitem__("picked", [x for x in d.get("picked") or [] if Path(x).resolve() != f]))
                return self.send(200, {"ok": True})
            if path == "/reel/fetch":   # New video's "Copy a reel": the reel into the library, as a clip the page picks
                url = str(body.get("url") or "").strip()
                it = links.classify(url) if url else {"kind": ""}
                if it["kind"] not in ("video", "own"):
                    return self.send(400, {"ok": False, "msg": "Paste a link to one reel or TikTok video."})
                d = Path(read()["root"]) / "videos" / "reels" / links._slug(urlsplit(url).path.rstrip("/").split("/")[-1] or "reel")
                d.mkdir(parents=True, exist_ok=True)
                code, msg = links.fetch(url, d, cookies="chrome" if body.get("cookies") is True else None, max_height=1920)
                if code:
                    return self.send(200, {"ok": False, "code": code, "msg": msg})
                m = library.meta(msg)
                return self.send(200, {"ok": True, "path": msg, "name": d.name, "duration": m["duration"],
                                       "thumb": f"/thumb?p={quote(msg)}"})
            if path == "/claudes/act":   # the Claude page's Show, Start and Stop
                ok, msg = claude_act(body.get("edit"), body.get("act"))
                return self.send(200 if ok else 409, {"ok": ok, "msg": msg})
            if path == "/broll/add":   # Connect a folder: a Drive folder picked in the browser, or a path typed in
                err = broll.add(body.get("name"), body.get("folder"))
                return self.send(400 if err else 200, {"ok": not err, "msg": err})
            if path == "/update/auto":   # Settings: new versions install themselves, or wait for the Update button
                update(lambda d: d.__setitem__("auto_update", body.get("on") is not False))
                return self.send(200, {})
            if path == "/support":   # the support popup: Not now asks again in 30 days, a donation in 180, Don't ask again never
                act = body.get("act")
                if act not in ("later", "gave", "never"):
                    return self.send(400, {"error": "act: later, gave or never"})

                def f(d):
                    sp = d.setdefault("support", {})
                    sp.update(never=True) if act == "never" else sp.update(until=time.time() + (180 if act == "gave" else 30) * 86400)
                    sp["last"] = act
                update(f)
                return self.send(200, {"ok": True})
            if path == "/scanhome":   # the one-time opt-in: recent clips from Movies, Desktop and Downloads
                update(lambda d: d.__setitem__("scan_home", body.get("on") is True))
                return self.send(200, {})
            if path == "/setlib":
                if os.environ.get("AI_EDITOR_LIBRARY", "").strip():
                    return self.send(409, {"msg": "AI_EDITOR_LIBRARY is set, so the folder comes from there."})
                try:
                    p = library.set_path(str(body.get("path") or ""))
                except OSError as e:
                    return self.send(400, {"msg": f"Could not use that folder: {e.strerror or e}"})
                update(lambda d: d.__setitem__("root", str(p)))
                return self.send(200, {"path": str(p)})
            if path == "/sample":   # "Try it with a sample video"
                return self.sample()
            if path == "/connect":   # "Connect Claude": a new terminal with a listening Claude, one at a time
                import launcher
                st, cmd = launcher.connect(read()["root"])
                return self.send(200, {"status": st, "command": cmd})
            if path == "/stop" and body.get("edit"):   # {edit}: Stop on a video Claude is fixing from its review page
                e = Path(str(body["edit"])).resolve()
                if e not in library.edit_dirs():
                    return self.send(400, {"ok": False, "msg": "That is not one of your videos."})
                import review
                err = review.stop_round(e)   # the same Stop as the review page's: notes open again, Claude stops
                return self.send(409 if err else 200, {"ok": not err, "stopped": not err, **({"msg": err} if err else {})})
            if path == "/stop":   # {id}: the sidebar's Stop. The job ends, and its Claude stops at its next step (toolhook)
                def st(d):
                    j = next((j for j in d["jobs"] if j["id"] == body.get("id")), None)
                    if j and j["state"] in ("queued", "taken"):
                        j["cancel"], j["state"], j["error"] = True, "cancelled", "Stopped."
                        return j.get("owner")
                    return None
                owner = update(st)
                if owner and owner != "home":
                    f = stop_file(owner)
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(str(time.time()), encoding="utf-8")
                return self.send(200, {"ok": True, "stopped": bool(owner)})
            if path == "/cancel":
                def c(d):   # {type, handle?}: the handle picks that creator's analysis when several run
                    h, kind = body.get("handle"), body.get("type") or "teardown"
                    j = next((j for j in reversed(d["jobs"]) if j["type"] == kind and (not h or j["args"].get("handle") == h)), None)
                    if j and j["state"] in ("queued", "taken"):
                        j["cancel"], j["state"] = True, "cancelled"
                update(c)
                return self.send(200, {})
            self.send(404, {})

        def lookup(self, text, platform=None):
            parts = text.split()
            if not parts:
                return self.send(200, {"kind": "empty"})
            if len(parts) == 1 and not re.search(r"[./]", parts[0]):
                parts = ["@" + parts[0].lstrip("@")]           # a bare name is a handle, never a website
            items = [links.classify(p) for p in parts]
            vids = [i for i in items if i["kind"] in ("video", "own", "long")]
            if vids and len(vids) == len(items):               # pasted video links (any app): study just those
                return self.send(200, link_set(vids))
            it = items[0]
            if it["kind"] != "creator":
                return self.send(200, {"kind": it["kind"], "note": "Paste a creator's handle or profile link, like "
                                                                   "@name or tiktok.com/@name."})
            handle, plat = re.sub(r"[^a-z0-9._-]", "", it["handle"].lower()), it.get("platform") or platform or "tiktok"
            out = {"kind": "creator", "handle": handle, "platform": plat, "note": None, "ask_platform": not it.get("platform")}
            if plat in ("tiktok", "youtube", "instagram"):
                d = read()
                if (d.get("lookup") or {}).get("handle") != handle or (d.get("lookup") or {}).get("platform") != plat \
                        or d["lookup"].get("status") == "failed":
                    update(lambda d: d.__setitem__("lookup", {"handle": handle, "platform": plat, "status": "listing"}))
                    threading.Thread(target=run_listing, args=(d["root"], handle, plat), daemon=True).start()
            return self.send(200, out)

        def job(self, b):
            kind = b.get("type")
            take = [t for t in b.get("take") or [] if t in TAKE]
            d = read()
            if kind == "teardown":
                handle = re.sub(r"[^a-z0-9._-]", "", str(b.get("handle") or "").lower())
                urls = [u for u in b.get("urls") or [] if links.classify(u)["kind"] != "unsupported"][:40]
                if urls and not handle:
                    handle = link_set([links.classify(u) for u in urls])["handle"] or "links-" + time.strftime("%m%d%H%M")
                if not handle:
                    return self.send(400, {"error": "Paste a creator or some video links first."})
                args = {"handle": handle, "platform": b.get("platform") if b.get("platform") in ("tiktok", "youtube", "instagram") else "tiktok",
                        "take": take}
                notes = str(b.get("notes") or "").strip()[:2000]   # what the user likes about these videos
                refs = Path(d["root"]).resolve() / "references"
                files = [str(f) for f in (Path(x).resolve() for x in b.get("files") or [] if isinstance(x, str))
                         if f.parent == refs and f.is_file()][:20]
                if notes or files:
                    f = Path(d["root"]) / "creator-teardowns" / handle / "likes.md"
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("# What the user likes about these videos\n\n" + (notes or "(nothing written)") + "\n"
                                 + ("\n## Their files\n\n" + "\n".join("- " + x for x in files) + "\n" if files else ""), encoding="utf-8")
                    args["notes"] = str(f)
                if urls:
                    f = Path(d["root"]) / "creator-teardowns" / handle / "picks.txt"
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("\n".join(urls) + "\n", encoding="utf-8")
                    args.update(urls=str(f), platform=link_set([links.classify(u) for u in urls])["platform"])
            elif kind == "skill":
                td = latest(d, "teardown")
                if not td or td["state"] != "done":
                    return self.send(409, {"error": "Their style is still being analysed. Try again when it is done."})
                args = {"handle": td["args"]["handle"], "take": take}
            elif kind == "video":
                return self.videos(b, d)
            elif kind == "animated":   # studio: Create from a prompt (plugins/studio, animated-video skill)
                return self.animated(b, d)
            elif kind == "streamclips":   # studio: Clip a stream (plugins/studio, stream-clips skill)
                return self.streamclips(b, d)
            elif kind == "ugc":   # studio: UGC ad (plugins/studio, ugc-ad skill)
                return self.ugc(b, d)
            elif kind == "longvideo":   # studio: Long video (plugins/studio, long-video skill)
                return self.longvideo(b, d)
            elif kind == "subtitles":   # studio: subtitles in other languages for a finished video (plugins/studio, subtitles skill)
                return self.subtitles(b, d)
            elif kind == "viewertest":   # studio: the thumbnail and title test (plugins/studio, viewer-test skill)
                return self.viewertest(b, d)
            elif kind == "publish":   # studio: the publishing package of a finished video (plugins/studio, publish skill)
                return self.publish(b, d)
            elif kind == "channel":   # studio: topics for the channel's backlog (plugins/studio, channel skill)
                return self.channel(b, d)
            elif kind == "update":   # Settings, Update: the window runs it itself (run_home), no Claude needed
                if update_info()["fork"]:
                    return self.send(409, {"error": "Your editor is your own copy (a fork). Ask Claude Code: update my editor."})
                return self.send(200, {"id": start_modal("update")["id"]})
            elif kind == "setup":   # the first run's Start setup (JOB setup, install-all --report)
                if any(j["type"] == "setup" and j["state"] in ("queued", "taken") for j in d["jobs"]):
                    return self.send(200, {"id": latest(d, "setup")["id"]})
                args = {}
                STUDIO_AUTO and studio_resources("setup")   # studio: the same press fetches the studio's downloads too; they wait for this setup where they need it
            elif kind == "style-change":   # "Tell it what to change": Claude turns the words into rules at that style's scope
                text = re.sub(r"\s+", " ", str(b.get("text") or "")).strip()[:1000]
                try:
                    sp, _, _ = style_of(d["root"], b.get("style") or "mine")
                except KeyError:
                    return self.send(400, {"error": "no such style"})
                if not text:
                    return self.send(400, {"error": "Say what to change."})
                args = {"style": b.get("style") or "mine", "path": str(sp) if sp else "", "text": text}
            elif kind == "skill-change":   # Skills, "Improve with feedback": skill-improver turns the words into learned rules
                from ai_editor import skillrules
                text = re.sub(r"\s+", " ", str(b.get("text") or "")).strip()[:400]
                n = str(b.get("skill") or "")
                md = skillrules.find_skill(n) if skill_of({"skill": n}) else None
                if not md:
                    return self.send(400, {"error": "That skill came with a plugin, so it can't be changed here."})
                if not text:
                    return self.send(400, {"error": "Say what to change."})
                args = {"skill": n, "path": str(md), "text": text}
            elif kind == "skill-new":   # Skills, "Make a new skill": skill-maker, step by step with the user
                args = {"text": re.sub(r"\s+", " ", str(b.get("text") or "")).strip()[:2000]}
            else:
                return self.send(400, {"error": "unknown job"})
            j = update(lambda d: queue(d, kind, args))
            if kind in ("style-change", "skill-change", "skill-new"):   # typed in a chat box: a Claude opens for it
                claude_unless_idle(j["id"])
            return self.send(200, {"id": j["id"], "handle": j["args"].get("handle")})

        def sample(self):
            """The sample take, downloaded once, made like any video with its decisions shipped."""
            d = read()
            try:
                src = get_sample()
            except (OSError, ValueError):
                return self.send(400, {"ok": False, "msg": "The sample video did not download. Check your internet connection, then try again."})
            library.seed_samples(Path(d["root"]))
            return self.videos({"path": str(src), "as": "@sample-card-edit", "aspect": "9:16", "sample": True}, d)

        def videos(self, b, d):
            """One clip, several joined into one video (takes), or several separate videos: one JOB each."""
            ps = [probe(x) for x in (b.get("paths") or [b.get("path") or ""])[:20]]
            bad = next((p for p in ps if not p.get("ok")), None)
            if bad:
                return self.send(400, bad)
            want, td = str(b.get("as") or "creator"), latest(d, "teardown")
            skill = None
            if want.startswith("@"):
                h = re.sub(r"[^a-z0-9._-]", "", want[1:].lower())
                studying = any(j["type"] == "teardown" and j["args"].get("handle") == h and j["state"] in ("queued", "taken")
                               for j in d["jobs"])   # the cut starts now; the styled pass waits for the study
                if not studying and not (Path(d["root"]) / "creator-teardowns" / h / "style.json").exists():
                    return self.send(400, {"ok": False, "msg": f"@{h}'s style is not analysed yet."})
                style = "@" + h
                try:   # a skill style: the edit stage is that skill (start skill, JOB video skill=)
                    skill = skill_of(json.loads((Path(d["root"]) / "creator-teardowns" / h / "style.json").read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    pass
                chain = chain_arg(Path(d["root"]) / "creator-teardowns" / h / "style.json", skill)
            elif want in ("mine", "defaults"):
                style = want
                chain = chain_arg(None, None) if want == "mine" else None
            else:   # the first-run page: its creator once the study is done
                style = f"@{td['args']['handle']}" if td and td["state"] == "done" else "defaults"
                chain = None
            aspect = "16:9" if b.get("aspect") == "16:9" else "9:16"
            script = str(b.get("script") or "").strip()
            if len(script.encode("utf-8")) > SCRIPT_MAX:
                return self.send(400, {"ok": False, "msg": "That script is over 200 KB. Paste only the lines you film."})
            adds = [x for x in b.get("assets") or [] if isinstance(x, dict)]
            if len(adds) > assets.MAX_ITEMS:
                return self.send(400, {"ok": False, "msg": f"{assets.MAX_ITEMS} videos, images or links at most."})
            picks = [str(x) for x in b.get("broll_clips") or []][:broll.MAX_CLIPS]   # B-roll's Specific clips
            reel = b.get("mode") == "broll-reel"   # a reel to copy onto the user's b-roll (broll-reel skill)
            if reel and (len(ps) != 1 or not broll.libraries()):
                return self.send(400, {"ok": False, "msg": "Connect a b-roll folder first." if len(ps) == 1 else "Copy one reel at a time."})
            groups = [ps] if b.get("join") and len(ps) > 1 else [[p] for p in ps]
            ids, edits = [], []

            def remember(d):
                d["picked"] = list(dict.fromkeys([p["path"] for p in ps] + (d.get("picked") or [])))[:60]
            sample = bool(b.get("sample"))
            if not sample:   # the sample stays off the recent takes
                update(remember)
            # the same clips in the same style while their video waits for its Claude (Make pressed again because that
            # Terminal window did not start): that video again, never a second job and a second Claude
            making = {tuple(j["args"].get("paths") or [j["args"].get("path")]): j for j in d["jobs"]
                      if j["type"] == "video" and j["state"] == "queued" and j["args"].get("as") == style
                      and j["args"].get("mode") == ("broll-reel" if reel else None)}
            again = []
            for g in groups:
                same = making.get(tuple(p["path"] for p in g))
                if same:
                    ids.append(same["id"])
                    edits.append(same["args"]["edit"])
                    again.append(same["id"])
                    extra = broll.brief(same["args"]["edit"], [str(x) for x in b.get("broll") or []], b.get("note"), b.get("broll_auto") is True,
                                        picks, staged())
                    if extra:   # the B-roll and instructions of this press, not only the first one's
                        update(lambda d, i=same["id"], x=extra: next(j for j in d["jobs"] if j["id"] == i)["args"].update(x))
                    continue
                edit = new_edit(Path(d["root"]), SAMPLE_NAME if sample else g[0]["name"])
                args = {"path": g[0]["path"], "paths": [p["path"] for p in g], "as": style, "aspect": "9:16" if reel else aspect,
                        "edit": str(edit), **({"skill": skill} if skill else {}), **({"chain": chain} if chain else {}),
                        **({"mode": "broll-reel"} if reel else {})}
                if len(g) > 1:
                    t = edit / "takes.txt"
                    t.write_text("\n".join(p["path"] for p in g) + "\n", encoding="utf-8")
                    args["takes"] = str(t)
                if script:   # the text only, in the edit folder; the cut's script_match.py reads it there
                    (edit / "script.md").write_text(script + "\n", encoding="utf-8")
                    args["script"] = str(edit / "script.md")
                assets.add(edit, adds, staged())   # "Add videos, images or links": edit/assets/ + assets.json, before the job line is read
                args.update(broll.brief(edit, [str(x) for x in b.get("broll") or []], b.get("note"), b.get("broll_auto") is True,
                                        picks, staged()))   # B-roll ticks, Specific clips + Additional instructions
                if not sample:   # the style the user picked, in the edit before any Claude takes it (the sample ships its own)
                    seed_style(args, d["root"])
                if sample:   # its transcript, cut, style and visuals, so Claude skips transcribing, deciding and judging
                    for f in SAMPLE.glob("*.json"):
                        shutil.copyfile(f, edit / f.name)
                    st = json.loads((edit / "style.json").read_text(encoding="utf-8"))   # named Card edit, as its style
                    st["source"] = [str(Path(d["root"]).resolve() / "creator-teardowns" / "sample-card-edit" / "style.json")]
                    (edit / "style.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
                    args["sample"] = 1
                ids.append(update(lambda d: queue(d, "video", args))["id"])
                edits.append(str(edit))
                # the editor opens at once on the clip (round 0, "The cut / your clip"); Claude's cut lands there
                subprocess.run([sys.executable, str(REVIEW), str(edit), "start", "--raw", "--video", g[0]["path"], "--stage", "edit" if reel else "cut"],
                               capture_output=True, timeout=60)
                if sample:   # its name in Your videos and on the editor
                    rj = edit / "review.json"
                    save(rj, {**load(rj), "name": SAMPLE_NAME, "sample": True})   # Getting started: the sample is not your first video
            # every video gets a Claude of its own in a new Terminal window, unless an idle listening Claude takes it now
            lis, d = listener(), read()
            idle = lis is not None and not busy_with(d, lis) and not any(takeable(j, lis, d) for j in d["jobs"] if j["id"] not in ids)
            # the sample before setup is done: the Claude installing takes it next, as a second one would install again
            # and the sample always stays with the listening Claude (setup, analysis and the sample are the first Claude's)
            idle = idle or sample and (lis is not None or not getting_started(d)["setup"])
            fresh = [i for i in ids if i not in again]
            for jid in fresh[1:] if idle else fresh:
                claude_for(jid)
            return self.send(200, {"id": ids[0], "ids": ids, "edits": edits})

        def animated(self, b, d):   # studio: Create from a prompt. The edit opens at once on a placeholder draft.
            """A fully animated video from a prompt (the studio plugin's animated-video skill): brief.json in a new edit,
            the editor opened on a 2 s placeholder, one JOB animated for a Claude."""
            prompt = re.sub(r"\s+", " ", str(b.get("prompt") or "")).strip()[:4000]
            like = str(b.get("like") or "").strip()   # studio: Make one like this: a liked video's link (or file) to model it on
            if like and not (like.startswith(("http://", "https://")) or Path(os.path.expanduser(like)).is_file()):
                return self.send(400, {"ok": False, "msg": "Paste the link of the video you like."})
            if len(prompt) < 8 and not like:
                return self.send(400, {"ok": False, "msg": "Say what the video is about first."})
            refs = [u.strip() for u in b.get("refs") or [] if isinstance(u, str) and u.strip().startswith("http")][:6]
            aspect = "16:9" if b.get("aspect") == "16:9" else "9:16"
            # "auto" (like only): the skill sets it from what the liked video has
            opts = {k: "auto" if like and b.get(k) == "auto" else (b.get(k) is True if k == "music" else b.get(k) is not False) for k in ("voice", "text", "music")}   # studio: music only when asked for
            length = 0 if like and not b.get("length") else max(10, min(600, int(b.get("length") or 30)))   # 0: as long as the liked video
            if like and b.get("aspect") not in ("9:16", "16:9"):
                aspect = "auto"   # the liked video's own shape; the placeholder is tall until it is measured
            edit = new_edit(Path(d["root"]), " ".join(prompt.split()[:6]) or ("like a video" if like else "animated"))
            brief = {"prompt": prompt, "refs": refs, "aspect": aspect, "length": length, **opts, **({"like": like} if like else {}), **voice_of(b), "research": True, **({"style": b["style"]} if b.get("style") in ("3d", "2d") else {}),
                     **({"sounds_by": "elevenlabs"} if b.get("sounds_by") == "elevenlabs" else {})}   # studio: researched first, a thread and sounds asked for (studio.check_scenes)
            (edit / "brief.json").write_text(json.dumps(brief, indent=1), encoding="utf-8")
            w, h = (1920, 1080) if aspect == "16:9" else (1080, 1920)
            ph = edit / "placeholder.mp4"
            card = Path(__file__).resolve().parents[3] / "studio" / "assets" / f"placeholder-{'16x9' if aspect == '16:9' else '9x16'}.png"
            src = ["-loop", "1", "-i", str(card), "-t", "2", "-r", "30"] if card.exists() else \
                ["-f", "lavfi", "-i", f"color=c=0x0B0B0D:s={w}x{h}:r=30:d=2"]   # "Making your video", else plain dark
            subprocess.run(["ffmpeg", "-v", "error", "-y", *src, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ph)],
                           capture_output=True, timeout=60)
            if ph.exists():
                subprocess.run([sys.executable, str(REVIEW), str(edit), "start", "--raw", "--video", str(ph), "--stage", "edit"],
                               capture_output=True, timeout=60)
                rj = edit / "review.json"
                if rj.exists():   # its name in Your videos and on the editor: the prompt's start
                    save(rj, {**load(rj), "name": prompt[:60] or "One like the video you picked"})
            j = update(lambda d: queue(d, "animated", {"edit": str(edit), "brief": str(edit / "brief.json"), "aspect": aspect}))
            claude_for(j["id"])   # its own Claude, reserved: a listening Claude from before the studio plugin loaded never takes it
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def placeholder(self, edit, aspect, name):   # studio: the editor opens at once on a 2 s "Making your video" card
            w, h = (1920, 1080) if aspect == "16:9" else (1080, 1920)
            ph = edit / "placeholder.mp4"
            card = Path(__file__).resolve().parents[3] / "studio" / "assets" / f"placeholder-{'16x9' if aspect == '16:9' else '9x16'}.png"
            src = ["-loop", "1", "-i", str(card), "-t", "2", "-r", "30"] if card.exists() else \
                ["-f", "lavfi", "-i", f"color=c=0x0B0B0D:s={w}x{h}:r=30:d=2"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", *src, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ph)],
                           capture_output=True, timeout=60)
            if ph.exists():
                subprocess.run([sys.executable, str(REVIEW), str(edit), "start", "--raw", "--video", str(ph), "--stage", "edit"],
                               capture_output=True, timeout=60)
                rj = edit / "review.json"
                if rj.exists():   # its name in Your videos and on the editor
                    save(rj, {**load(rj), "name": name[:60]})

        def streamclips(self, b, d):   # studio: Clip a stream
            """The best short clips from long streams or gameplay videos (the studio plugin's stream-clips skill):
            brief.json in a new edit, the editor opened on a placeholder, one JOB streamclips for its own Claude."""
            links_in = [str(u).strip() for u in b.get("links") or [] if isinstance(u, str) and str(u).strip()][:5]
            ok = [u for u in links_in if u.startswith(("http://", "https://")) or Path(os.path.expanduser(u)).is_file()]
            if not ok:
                return self.send(400, {"ok": False, "msg": "Paste a stream or video link (YouTube, Twitch, Kick), or a video file's path."})
            lengths = {"short": (20, 40), "mid": (40, 60), "long": (60, 90)}
            lo, hi = lengths.get(b.get("length"), (20, 40))
            aspect = "16:9" if b.get("aspect") == "16:9" else "9:16"
            layout = b.get("layout") if b.get("layout") in ("auto", "facecam", "follow", "fit") else "auto"
            style = str(b.get("style") or "")   # "": the gaming look; mine or @handle: each clip styled in that style
            if style.startswith("@"):
                style = "@" + re.sub(r"[^a-z0-9._-]", "", style[1:].lower())
                if not (Path(d["root"]) / "creator-teardowns" / style[1:] / "style.json").exists():
                    return self.send(400, {"ok": False, "msg": f"{style}'s style is not analysed yet."})
            elif style != "mine":
                style = ""
            brief = {"links": ok, "count": max(1, min(8, int(b.get("count") or 3))), "min": lo, "max": hi, "layout": layout,
                     "captions": b.get("captions") is not False, "titles": b.get("titles") is not False, "aspect": aspect,
                     "style": style, "latest": max(1, min(5, int(b.get("latest") or 1)))}   # latest: a channel link's newest N videos
            edit = new_edit(Path(d["root"]), "clips " + (urlsplit(ok[0]).netloc.replace("www.", "").split(".")[0] if ok[0].startswith("http") else Path(ok[0]).stem))
            (edit / "brief.json").write_text(json.dumps(brief, indent=1), encoding="utf-8")
            self.placeholder(edit, aspect, f"Clips from {len(ok)} video{'s' if len(ok) > 1 else ''}")
            j = update(lambda d: queue(d, "streamclips", {"edit": str(edit), "brief": str(edit / "brief.json"), "aspect": aspect}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def ugc(self, b, d):   # studio: UGC ad
            """A UGC-style ad (the studio plugin's ugc-ad skill): with no clips, the hooks, script and shot list to film
            from; with the filmed clips, several versions of the ad that differ in their hook."""
            product = re.sub(r"\s+", " ", str(b.get("product") or "")).strip()[:120]
            about = re.sub(r"\s+", " ", str(b.get("about") or "")).strip()[:2000]
            if len(product) < 2 or len(about) < 8:
                return self.send(400, {"ok": False, "msg": "Name the product and say what it does first."})
            def paths(key, want_dir=True):
                out = []
                for x in b.get(key) or []:
                    p = Path(os.path.expanduser(str(x).strip()))
                    if str(x).strip() and (p.is_file() or (want_dir and p.is_dir())):
                        out.append(str(p))
                return out[:24]
            clips, media = paths("clips"), paths("product_media", False)
            given = [x for x in b.get("clips") or [] if str(x).strip()]
            if given and not clips:
                return self.send(400, {"ok": False, "msg": "Those clips are not there. Give a folder, or the files' paths, one a line."})
            link = str(b.get("link") or "").strip()
            brief = {"product": product, "about": about, "audience": str(b.get("audience") or "").strip()[:300],
                     "link": link if link.startswith(("http://", "https://")) else "", "clips": clips, "product_media": media,
                     "versions": max(1, min(5, int(b.get("versions") or 3))), "captions": b.get("captions") is not False,
                     "music": b.get("music") is True, "cta": str(b.get("cta") or "").strip()[:40]}
            edit = new_edit(Path(d["root"]), "ugc " + " ".join(product.split()[:4]))
            (edit / "brief.json").write_text(json.dumps(brief, indent=1), encoding="utf-8")
            self.placeholder(edit, "9:16", f"UGC ad: {product}"[:60])
            j = update(lambda d: queue(d, "ugc", {"edit": str(edit), "brief": str(edit / "brief.json"), "aspect": "9:16"}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def longvideo(self, b, d):   # studio: Long video
            """A long video from a prompt (the studio plugin's long-video skill): researched, narrated, a new shot every
            few seconds. brief.json in a new edit, the editor opened on a placeholder, one JOB longvideo for its own Claude."""
            prompt = re.sub(r"\s+", " ", str(b.get("prompt") or "")).strip()[:4000]
            if len(prompt) < 8 and not str(b.get("voiceover") or "").strip():
                return self.send(400, {"ok": False, "msg": "Say what the video is about first."})
            aspect = "9:16" if b.get("aspect") == "9:16" else "16:9"
            own = str(b.get("own") or "").strip()
            if own and not Path(os.path.expanduser(own)).is_dir():
                return self.send(400, {"ok": False, "msg": "That folder of your own clips is not there."})
            vo = os.path.expanduser(str(b.get("voiceover") or "").strip())   # the user's own recorded voiceover: the script is what it says
            if vo and not (Path(vo).is_file() and Path(vo).suffix.lower() in (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".mp4", ".mov")):
                return self.send(400, {"ok": False, "msg": "That voiceover file is not there (a .wav, .mp3 or .m4a recording)."})
            brief = {"prompt": prompt, "minutes": max(1, min(15, int(b.get("minutes") or 3))), "aspect": aspect, "voice": True,
                     "text": b.get("text") is not False, "music": b.get("music") is True,
                     "footage": {"youtube": b.get("youtube") is not False, "photos": b.get("photos") is not False, "licensed_first": bool(b.get("licensed"))},   # fork: licensed_first
                     "own": os.path.expanduser(own) if own else None, **voice_of(b),
                     "ai": bool(b.get("ai")) and any(keys.get(n)[0] for n in ("muapi", "runway", "gemini", "higgsfield", "openai")),   # fork: muapi   # AI-generated shots: only with a connection
                     "voiceover": vo or None, "quality": "4k" if str(b.get("quality") or "").lower() == "4k" else "1080",   # fork: 4K output
                     "visuals": b.get("visuals") if b.get("visuals") in ("mixed", "real", "animated") else "auto"}   # fork: the look the user chose, else decided from the topic
            edit = new_edit(Path(d["root"]), " ".join(prompt.split()[:6]) or "my voiceover")
            (edit / "brief.json").write_text(json.dumps(brief, indent=1), encoding="utf-8")
            self.placeholder(edit, aspect, prompt[:60] or "From your voiceover")
            j = update(lambda d: queue(d, "longvideo", {"edit": str(edit), "brief": str(edit / "brief.json"), "aspect": aspect}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def publish(self, b, d):   # studio: the publishing package
            """A finished video's titles, thumbnails, description and tags: one JOB publish for its own Claude. Read back by /studio/publish."""
            edit = Path(str(b.get("dir") or "")).resolve()
            pk = studio_package()
            if edit not in library.edit_dirs() or not pk:
                return self.send(400, {"ok": False, "msg": "Pick a finished video."})
            if pk.video_of(edit) is None:
                return self.send(400, {"ok": False, "msg": "This video is not finished yet. The package is made from the finished video."})
            if any(j["type"] == "publish" and j["state"] in ("queued", "taken") and (j.get("args") or {}).get("edit") == str(edit) for j in read()["jobs"]):
                return self.send(200, {"ok": True, "running": True})
            j = update(lambda d: queue(d, "publish", {"edit": str(edit)}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def youtube_back(self):   # studio: Google's answer to the YouTube sign-in
            """The browser comes back from Google with a code. Only a sign-in this app started (its one-time state) is
            let in; the code becomes the connection, and the tab says to go back to the app."""
            import html
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            ym = studio_youtube_mod()
            host = (self.headers.get("Host") or "").split(":")[0]
            if not ym or host not in ("127.0.0.1", "localhost") or not ym.pending(q.get("state")):
                return self.send(403, b"<!doctype html><meta charset=utf-8><title>Framewise</title><body style='font:16px/24px -apple-system,system-ui,sans-serif;padding:48px;max-width:480px'>"
                                      b"<h1 style='font-size:20px'>This sign-in is no longer open</h1><p>Go back to Framewise and press Connect again.</p>", "text/html; charset=utf-8")
            try:
                st = ym.finish(q.get("state"), q.get("code"), q.get("error"))
                head_, text = "YouTube is connected", f"Framewise can now upload to {html.escape(st['channel'])} when you press Upload. You can close this tab and go back to Framewise."
            except ym.Refused as e:
                head_, text = "YouTube was not connected", html.escape(str(e))
            page = ("<!doctype html><meta charset=utf-8><title>Framewise</title><body style='font:16px/24px -apple-system,system-ui,sans-serif;padding:48px;max-width:480px;"
                    f"color:#0A0A0A;background:#FAFAFA'><h1 style='font-size:20px;line-height:28px'>{head_}</h1><p>{text}</p>")
            return self.send(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def channel(self, b, d):   # studio: the channel's topics
            """Topics for the backlog, and a first profile when there is none: one JOB channel for its own Claude. Read back by /studio/channel."""
            if not studio_channel_mod():
                return self.send(400, {"ok": False, "msg": "The channel tools are not installed with this copy."})
            if any(j["type"] == "channel" and j["state"] in ("queued", "taken") for j in read()["jobs"]):
                return self.send(200, {"ok": True, "running": True})
            j = update(lambda d: queue(d, "channel", {"want": "profile" if b.get("want") == "profile" else "topics"}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]]})

        def viewertest(self, b, d):   # studio: the thumbnail and title test
            """Which of a finished video's thumbnails and titles would be clicked: one JOB viewertest for its own Claude,
            which shows them to 50 simulated viewers. The result is read back by /studio/test."""
            edit = Path(str(b.get("dir") or "")).resolve()
            if edit not in library.edit_dirs():
                return self.send(400, {"ok": False, "msg": "Pick a finished video."})
            if not (any((edit / n).is_file() for n in ("render.mp4", "final.mp4")) or list((edit / "review").glob("v-*.mp4"))):
                return self.send(400, {"ok": False, "msg": "This video is not finished yet. The test needs the finished video."})
            if any(j["type"] == "viewertest" and j["state"] in ("queued", "taken") and (j.get("args") or {}).get("edit") == str(edit) for j in read()["jobs"]):
                return self.send(200, {"ok": True, "running": True})
            j = update(lambda d: queue(d, "viewertest", {"edit": str(edit)}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def subtitles(self, b, d):   # studio: subtitles in other languages
            """Subtitle files (.srt) for a finished video in the languages picked: one JOB subtitles for its own Claude,
            which translates what is said. The files land in the video's exports folder."""
            edit = Path(str(b.get("dir") or "")).resolve()
            langs = []
            for x in b.get("langs") or []:
                x = re.sub(r"[^A-Za-z \-()]", "", str(x)).strip()[:30]
                if x and x.lower() not in [y.lower() for y in langs]:
                    langs.append(x)
            if edit not in library.edit_dirs() or not langs:
                return self.send(400, {"ok": False, "msg": "Pick a finished video and at least one language."})
            if not (stream_clips(edit) or any((edit / n).is_file() for n in ("render.mp4", "final.mp4")) or list((edit / "review").glob("v-*.mp4"))):
                return self.send(400, {"ok": False, "msg": "This video is not finished yet. Subtitles need the finished video."})
            j = update(lambda d: queue(d, "subtitles", {"edit": str(edit), "langs": ",".join(langs[:5])}))
            claude_for(j["id"])
            return self.send(200, {"id": j["id"], "ids": [j["id"]], "edits": [str(edit)]})

        def cover(self):
            """A style's preview image: an image or a short clip, streamed to a temp file, then one 720x1280 frame."""
            sid = parse_qs(urlsplit(self.path).query).get("id", [""])[0]
            n = body_len(self.headers)
            kind = (self.headers.get("Content-Type") or "").split("/")[0]
            if kind not in ("image", "video") or not 0 < n <= COVER_MAX:
                return self.send(400, {"ok": False, "msg": "Pick an image or a short video under 50 MB."})
            tmp = home() / f"cover-{secrets.token_hex(4)}.part"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(tmp, "wb") as f:
                    left = n
                    while left > 0:
                        b = self.rfile.read(min(1 << 20, left))
                        if not b:
                            return self.send(400, {"ok": False, "msg": "The upload stopped part way. Try again."})
                        f.write(b)
                        left -= len(b)
                if not save_cover(read()["root"], sid, tmp):
                    return self.send(400, {"ok": False, "msg": "That file could not be read as an image."})
                return self.send(200, {"ok": True, "cover": cover_of(read()["root"], sid)})
            except KeyError:
                return self.send(404, {"ok": False, "msg": "No such style."})
            finally:
                tmp.unlink(missing_ok=True)

        def script(self):
            """A chosen script file: read in memory (1 MB at most), only its text goes back. Nothing is saved until
            the video is made."""
            name = Path(unquote(parse_qs(urlsplit(self.path).query).get("name", [""])[0])).name
            n = body_len(self.headers)
            if not name.lower().endswith(SCRIPT_EXT):
                return self.send(400, {"ok": False, "msg": "Add a .txt, .md, .docx or .pdf file, or paste the script."})
            if not 0 < n <= 5 * SCRIPT_MAX:
                while n > 0 and self.rfile.read(min(1 << 20, n)):   # drained, so the browser reads the answer
                    n -= 1 << 20
                return self.send(400, {"ok": False, "msg": "That file is too big. Paste the script instead."})
            text = script_text(name, self.rfile.read(n))
            if not text:
                return self.send(400, {"ok": False, "msg": "Could not read the words in that file. Paste the script instead."})
            if len(text.encode("utf-8")) > SCRIPT_MAX:
                return self.send(400, {"ok": False, "msg": "That script is over 200 KB. Paste only the lines you film."})
            return self.send(200, {"ok": True, "text": text})

        def upload(self):
            """A dropped video: streamed to <root>/videos/<name>, never held in memory. ?ref=1: a file for Analyse a
            format (a video, picture, PDF or text) to <root>/references/<name>, handed to the teardown as files=.
            ?stage=1: a video or image for "Add videos, images or links" or B-roll's Specific clips, to staged(),
            linked into the edit when the job is made (assets.add, broll.brief)."""
            q = parse_qs(urlsplit(self.path).query)
            name, ref, stage = Path(unquote(q.get("name", [""])[0])).name, q.get("ref") == ["1"], q.get("stage") == ["1"]
            n = body_len(self.headers)
            if stage:
                kind = assets.kind_of(name) or ("video" if Path(name).suffix.lower() in broll.EXTS else None)
                if not kind or n <= 0:
                    return self.send(400, {"ok": False, "msg": "Add a video (.mp4, .mov, .m4v, .webm) or an image (.png, .jpg, .gif, .webp)."})
                if n > (askhook.MAX_IMAGE if kind == "image" else assets.MAX_VIDEO):
                    return self.send(400, {"ok": False, "msg": f"{name} is over {'15 MB' if kind == 'image' else '2 GB'}."})
            elif not name.lower().endswith(REF_EXT if ref else links.VIDEO_EXT) or n <= 0:
                return self.send(400, {"ok": False, "msg": "Add a video, picture, PDF or text file." if ref else "Drop a .mov, .mp4 or .mkv video."})
            out = staged() / secrets.token_hex(6) / name if stage else Path(read()["root"]) / ("references" if ref else "videos") / name
            out.parent.mkdir(parents=True, exist_ok=True)
            k = 1
            while out.exists() and out.stat().st_size != n:   # another file with this name: never overwrite it
                k += 1
                out = out.with_name(f"{Path(name).stem}-{k}{Path(name).suffix}")
            tmp = out.with_suffix(out.suffix + ".part")
            with open(tmp, "wb") as f:
                left = n
                while left > 0:
                    b = self.rfile.read(min(1 << 20, left))
                    if not b:
                        break
                    f.write(b)
                    left -= len(b)
            if left:
                tmp.unlink(missing_ok=True)
                return self.send(400, {"ok": False, "msg": "The upload stopped part way. Drop it again."})
            os.replace(tmp, out)
            if stage:
                return self.send(200, {"ok": True, "path": str(out), "name": out.name, "kind": kind})
            return self.send(200, {"ok": True, "path": str(out), "name": out.name} if ref else added(probe(str(out))))
    return H


def get_sample():
    """$AI_EDITOR_HOME/home/sample/sample-take.mp4 (off the library, so never a recent take), downloaded from the repo's
    release once and checked against its sha256."""
    import hashlib
    from ai_editor import net
    out = home() / "sample" / "sample-take.mp4"
    if out.is_file() and out.stat().st_size > 0:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    try:
        net.retrieve(SAMPLE_URL, tmp, timeout=60)
        h = hashlib.sha256()
        with open(tmp, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != SAMPLE_SHA:
            raise ValueError("the sample video did not match its checksum")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return out


def new_edit(root, name):
    """<root>/edits/<slug of the file name>, -2, -3 ... when taken; made now and listed in the library."""
    slug = links._slug(Path(name).stem)
    edit, n = root / "edits" / slug, 1
    while edit.exists():
        n += 1
        edit = root / "edits" / f"{slug}-{n}"
    edit.mkdir(parents=True)
    library.record(edit)
    return edit


def probe(path):
    """{ok, path, name, duration, size, vertical, label} for a video file on this computer."""
    p = Path(os.path.expanduser(str(path).strip().strip('"').strip("'")))
    if not p.is_file():
        return {"ok": False, "msg": "No video at that path."}
    if not p.name.lower().endswith(links.VIDEO_EXT):
        return {"ok": False, "msg": "That is not a video file (.mov, .mp4, .mkv)."}
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:stream_tags=rotate:format=duration", "-of", "json", str(p)],
                           capture_output=True, text=True, timeout=30)
        j = json.loads(r.stdout or "{}")
        s = (j.get("streams") or [{}])[0]
        w, h, dur = s.get("width"), s.get("height"), float((j.get("format") or {}).get("duration") or 0)
        if str((s.get("tags") or {}).get("rotate", "0")) in ("90", "-90", "270"):
            w, h = h, w
    except (OSError, ValueError, subprocess.TimeoutExpired):
        w = h = None
        dur = 0
    if not w:
        return {"ok": False, "msg": "That file has no video the editor can read."}
    size = p.stat().st_size
    gb = f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"
    res = "4K" if max(w, h) >= 3840 else "1080p" if max(w, h) >= 1920 else f"{min(w, h)}p"
    return {"ok": True, "path": str(p.resolve()), "name": p.name, "duration": round(dur, 1),
            "vertical": h > w, "label": f"{int(dur // 60)}:{int(dur % 60):02d} · {'vertical' if h > w else 'wide'} {res} · {gb}"}


_spawned = []   # review servers this page started (the demo stops its own)
_warming = threading.Lock()   # one renderer warm-up at a time
_pre = threading.Lock()       # one transcription at a time: five clips added at once queue, never five Whispers


def added(p):
    """A clip added on New video (picked or dropped), before Make: when it was added (timings.json's "added"), and
    the slow first steps start now while the user still picks a style. First its transcription (transcribe.py --pre,
    free engines only; the cut after Make reuses the result or waits for it), then the renderer's bundle (edit.py
    warm: webpack's cache, so the first stills pay nothing for it). One after the other: run together, the warm-up
    slowed the transcription the user waits on from 32 s to 49 s. Nothing starts before setup made the venv or
    the renderer. Returns p, the probe."""
    if not p.get("ok"):
        return p

    def note(d):
        a = d.setdefault("added", {})
        a.setdefault(p["path"], time.time())
        d["added"] = dict(list(a.items())[-20:])
    update(note)
    threading.Thread(target=head_start, args=(p["path"],), daemon=True).start()
    return p


def head_start(path):
    import run
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "start_new_session": os.name != "nt"}
    try:
        if run.venv_python().exists():
            with _pre:
                subprocess.run([sys.executable, str(Path(run.__file__)), str(TRANSCRIBE), path, "--pre"], timeout=3600, **quiet)
        if (home().parent / "remotion" / "node_modules" / "remotion").exists() and _warming.acquire(blocking=False):
            try:
                subprocess.run([sys.executable, str(EDIT_PY), "warm"], timeout=600, **quiet)
            finally:
                _warming.release()
    except (OSError, subprocess.SubprocessError):   # a head start only: Make still does all of it
        pass


def _page_loads(url):
    """fork: the page itself comes back, not only the server's state."""
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            return r.status == 200 and len(r.read(2048)) > 500
    except (OSError, ValueError, http.client.HTTPException):
        return False


def _end_server(url):
    """fork: stop whatever listens on a dead editor page's port (macOS and Linux; elsewhere it is left to exit by itself)."""
    try:
        port = urlsplit(url).port
        out = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True, timeout=5).stdout.split()
        for pid in out:
            if pid.isdigit() and int(pid) != os.getpid():
                os.kill(int(pid), 15)
        time.sleep(0.4)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def review_url(d):
    """The URL of review.py's page for edit folder d, starting its server (detached) when none answers."""
    sys.path.insert(0, str(REVIEW.parent))
    import review
    url = review.running(d)
    if url and _page_loads(url):
        return url
    if url:   # fork: a server that answers but cannot serve its page (its files moved: the app was replaced). End it, start a new one
        _end_server(url)
    p = subprocess.Popen([sys.executable, str(REVIEW), str(d), "serve", "--no-open"], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8", start_new_session=True)
    _spawned.append(p)
    line = p.stdout.readline().strip()
    return line if line.startswith("http") else None


def running():
    try:
        url = (home() / ".server").read_text(encoding="utf-8").strip()
        urllib.request.urlopen(url.replace("/?t=", "/state?t="), timeout=2).read()
        return url
    except (OSError, ValueError, http.client.HTTPException):   # a stale port another program answers on
        return None


def stable_token():
    """One random token per install, kept 0600 beside state.json, so the address never changes."""
    p = home() / "token"
    try:
        t = p.read_text(encoding="utf-8").strip()
    except OSError:
        t = ""
    if not t:
        p.parent.mkdir(parents=True, exist_ok=True)
        t = secrets.token_urlsafe(32)
        with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(t)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return t


class Server(ThreadingHTTPServer):
    # Windows lets a second socket bind a port already in use when SO_REUSEADDR is on (Python's default for
    # HTTPServer), so two homes could share one address and answer each other's requests: bind exclusively there.
    allow_reuse_address = os.name != "nt"


def bind(handler, port=None):
    """PORT, or the port remembered from last time, else the next free one. port=0: any free port (tests)."""
    if port == 0:
        return Server(("127.0.0.1", 0), handler)
    first = port or read().get("port") or PORT
    for p in dict.fromkeys([first] + list(range(PORT, PORT + 20))):
        try:
            return Server(("127.0.0.1", p), handler)
        except OSError:
            continue
    return Server(("127.0.0.1", 0), handler)


def serve(root=None, port=None, open_browser=True):
    """(server, url). A server already running is reused: (None, its url), with the root moved to this one.
    root defaults to the library, so the page works on the same videos wherever Claude Code was started."""
    root = Path(root or library.path()).resolve()
    update(lambda d: d.__setitem__("root", str(root)))
    url = running()
    if url:
        if open_browser:
            webbrowser.open(url)
        return None, url
    token = stable_token()
    srv = bind(make_handler(token), port)
    _SRV[:] = [srv]
    if port != 0:
        update(lambda d: d.__setitem__("port", srv.server_address[1]))
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}"
    (home() / ".server").write_text(url, encoding="utf-8")
    update(drop_modal_runs)
    askhook.register(srv, url, "home", asks_for, asks_dir)
    threading.Thread(target=run_doctor, daemon=True).start()
    try:   # an update adds a new plugin folder: point nextwork-editor at this one (the installed copy only)
        import launcher
        if may_refresh(launcher.PLUGIN):
            launcher.refresh()
    except Exception:
        pass
    if open_browser:
        webbrowser.open(url)
    return srv, url


def may_refresh(plugin, home_dir=None, env=None):
    """Only the plugin Claude Code installed (under ~/.claude/plugins/cache, not a git checkout) rewrites the
    nextwork-editor launcher, and never with a test's own AI_EDITOR_HOME: a worktree or a QA run that serves the
    page must not point the user's launcher at itself."""
    env = os.environ if env is None else env
    home_dir = Path(home_dir or Path.home())
    if env.get("AI_EDITOR_HOME", "").strip() and Path(env["AI_EDITOR_HOME"]).expanduser().resolve() != (home_dir / ".ai-video-editor").resolve():
        return False
    from ai_editor import skillrules
    cd = home_dir / ".claude" if home_dir != Path.home() else skillrules.claude_dir()
    cache, p = (cd / "plugins" / "cache").resolve(), Path(plugin).resolve()
    if cache not in p.parents:
        return False
    return not any((q / ".git").exists() for q in [p, *p.parents] if q != cache and cache in q.parents)


# ---------------------------------------------------------------- demo
def demo():
    real_auto, globals()["auto_update"] = auto_update, lambda *a, **k: False   # the faked new version below must not install for real
    import contextlib
    import io
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="home_demo_"))
    import atexit
    atexit.register(lambda: [p.terminate() for p in _spawned])   # a failed check leaves no review server behind
    os.environ["AI_EDITOR_HOME"] = str(tmp / "home")
    # a Claude mid-render is still busy: an old review/.claude but a render file written a minute ago (two projects
    # used to land in one Claude); nothing written for 2 hours, it is free for the next video
    ed = tmp / "render-busy-check"
    (ed / "review").mkdir(parents=True)
    (ed / "review" / ".claude").touch()
    os.utime(ed / "review" / ".claude", (time.time() - 1800,) * 2)
    (ed / "render.mp4").write_bytes(b"x")
    real_status, library.status = library.status, lambda *a, **k: "editing"
    jb = {"args": {"edit": str(ed)}}
    assert editing(jb), "a render written a minute ago keeps its Claude busy"
    for f in (ed / "render.mp4", ed / "review" / ".claude", ed / "review", ed):
        os.utime(f, (time.time() - 7200,) * 2)
    assert not editing(jb), "two hours of nothing: free for the next video"
    library.status = real_status
    # head_start (the early transcription when a clip is added) runs to the end: transcribe --pre, no NameError
    import run as _run
    ran, real_run, real_vp = [], subprocess.run, _run.venv_python
    subprocess.run, _run.venv_python = (lambda a, **k: ran.append(a)), (lambda: Path(sys.executable))
    try:
        head_start("/x/clip.mov")
    finally:
        subprocess.run, _run.venv_python = real_run, real_vp
    assert ran and ran[0][-2:] == ["/x/clip.mov", "--pre"], ran
    # the self-check never touches the real Trash: "trashed" files are removed from the temp folder instead
    globals()["STUDIO_AUTO"] = False   # studio: no real downloads from the self-check
    globals()["trash"] = lambda p: (shutil.rmtree(p) if Path(p).is_dir() else Path(p).unlink(missing_ok=True)) or not Path(p).exists()
    for v in keys.VARS.values():
        os.environ.pop(v, None)
    root = tmp / "work"
    os.environ["AI_EDITOR_LIBRARY"] = str(root)          # never the real ~/Movies
    os.environ["AI_EDITOR_SCAN_DIRS"] = str(tmp / "Desktop")
    os.environ["AI_EDITOR_SKILLS"] = str(tmp / "skills")   # style skills land here, never in ~/.claude/skills
    td = root / "creator-teardowns" / "sample.creator"
    td.mkdir(parents=True)
    vids = [{"id": str(i), "title": f"v{i}", "view_count": v, "duration": 30, "thumbnail": f"https://x/{i}.jpg"}
            for i, v in enumerate([1600000, 820000, 410000, 302000, 188000, 151000, 97000, 76000, 49000, 47000, 1000])]
    (td / "videos.json").write_text(json.dumps({"handle": "sample.creator", "platform": "tiktok", "count": 11,
                                                "median_views": 151000, "ranked_by": "views", "videos": vids}), encoding="utf-8")
    calls = []
    globals()["run_doctor"] = lambda: update(lambda d: d.__setitem__("doctor", {"rows": doctor_rows(
        "ok   python               3.12.1 (need 3.10+)\nFIX  renderer             missing\n     run: x\n"
        "--   gemini key           Recommended"), "at": now()}))
    globals()["run_listing"] = lambda *a: calls.append(a)
    globals()["fetch_latest"] = lambda: ("99.0.0", ["Dark mode in the window"])   # never the network in a self-check
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)   # run from inside Claude Code: never that session
    real_claude_for, own = claude_for, []
    globals()["claude_for"] = own.append   # no Terminal opens here: the plain `wait` below takes each video (sessions part: the real one)
    srv, url = serve(root, 0, open_browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, tok = url.split("/?t=")

    def get(p):
        return json.loads(urllib.request.urlopen(base + p + ("&" if "?" in p else "?") + "t=" + tok).read())

    def post(p, b):
        return json.loads(urllib.request.urlopen(urllib.request.Request(
            base + p + "?t=" + tok, json.dumps(b).encode(), method="POST")).read())

    def out(fn, *a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            fn(*a)
        return o.getvalue().strip()

    # no token, or another Host name pointing here: nothing reads or writes
    for p, data, hdr in (("/state", None, {}), ("/key", b'{"name":"gemini","value":"AIzaX"}', {}),
                         ("/state?t=" + tok, None, {"Host": "evil.example"})):
        try:
            urllib.request.urlopen(urllib.request.Request(base + p, data, hdr, method="POST" if data else "GET"))
            raise AssertionError(f"{p} answered without the token")
        except urllib.error.HTTPError as e:
            assert e.code == 403, (p, e.code)
    r = urllib.request.urlopen(base + "/?t=" + tok)
    page = r.read()   # the brand: pan tile, "cooked." and the pan favicon
    assert b'class="mark"' in page and (b"<b>cooked.</b>" in page or b"<b>Framewise</b>" in page) and b'rel="icon" href="data:image/svg+xml' in page, "brand"
    assert "SameSite=Strict" in r.headers["Set-Cookie"]
    # one theme for the window and every review page: saved in $AI_EDITOR_HOME/ui.json, on <html> before first paint
    assert get("/state")["theme"] == "system" and b"<html data-theme" not in urllib.request.urlopen(base + "/?t=" + tok).read()
    assert post("/theme", {"theme": "light"})["theme"] == "light" and get("/state")["theme"] == "light"
    assert b'<html data-theme="light" lang="en">' in urllib.request.urlopen(base + "/?t=" + tok).read()
    # the Brand page (brandkit.py): the template, import / Edit > Save, the switch, Make one with Claude on a stub CLI
    assert get("/brand")["kit"] is None and b"## Colours" in urllib.request.urlopen(base + "/brand/template?t=" + tok).read()
    bs = post("/brand/save", {"md": "## Colours\n- Background: #F5F2EC\n- Accent: #E5482C\n## Fonts\n- Display: Fraunces\n- Body: IBM Plex Sans\n"})
    assert bs["use"] and [c["role"] for c in bs["kit"]["colors"]] == ["ground", "accent"] and bs["kit"]["fonts"]["body"] == "IBM Plex Sans", bs
    assert json.loads((tmp / "home" / "profile.json").read_text(encoding="utf-8"))["brand"]["font_body"] == "IBM Plex Sans"
    assert post("/brand/use", {"on": False})["use"] is False and post("/brand/use", {"on": True})["use"] is True
    try:
        post("/brand/save", {"md": "  "})
        raise AssertionError("an empty file saved")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    keep_cli = os.environ.get("AI_EDITOR_CLAUDE")
    os.environ["AI_EDITOR_CLAUDE"] = shutil.which("true") or "/usr/bin/true"
    try:
        assert post("/brand/claude", {"url": "example.com", "about": "calm"})["job"]["state"] in ("running", "failed")
        for _ in range(100):
            if get("/brand")["job"]["state"] != "running":
                break
            time.sleep(0.05)
        assert "without writing" in get("/brand")["job"]["why"], get("/brand")["job"]
        assert post("/brand/claude", {"clear": True})["job"] is None
    finally:
        os.environ.pop("AI_EDITOR_CLAUDE") if keep_cli is None else os.environ.__setitem__("AI_EDITOR_CLAUDE", keep_cli)
    (tmp / "home" / "profile.json").unlink()   # the checks below start with no profile
    shutil.rmtree(tmp / "home" / "brand")
    try:
        post("/theme", {"theme": "pink"})
        raise AssertionError("a made-up theme was saved")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    post("/theme", {"theme": "system"})
    # Settings, Auto-post your videos with no Zernio key: an empty list that says so, no request leaves the computer
    assert get("/post/accounts") == {"accounts": [], "nokey": True} and "zernio" in get("/state")["keys"]
    try:
        post("/post/connect", {"platform": "tiktok"})
        raise AssertionError("a connect link without a key")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    # the keyboard shortcuts (shortcuts.py): Settings edits the same keys.json every review page reads
    assert b'src="/shortcuts.js"' in HTML.read_bytes() and b"KM_TABLE" in urllib.request.urlopen(base + "/shortcuts.js?t=" + tok).read()
    assert get("/keys") == {"keys": {}} and post("/keys", {"action": "play", "combo": "Shift+Space"})["keys"] == {"play": ["Shift+Space"]}
    assert json.loads((Path(os.environ["AI_EDITOR_HOME"]) / "keys.json").read_text(encoding="utf-8")) == {"play": ["Shift+Space"]}
    for bad in ({"action": "nope", "combo": "K"}, {"action": "play", "combo": "Mod+W"}, {"reset": "nope"}):
        try:
            post("/keys", bad)
            raise AssertionError(f"took {bad}")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    assert post("/keys", {"reset": "play"})["keys"] == {} and post("/keys", {"reset_all": True})["keys"] == {} and get("/keys") == {"keys": {}}
    # Claude's question (askhook.py): the hook posts it, the showing page polls it and answers, the hook clears it
    assert b'src="/ask.js"' in HTML.read_bytes() and b"askq" in urllib.request.urlopen(base + "/ask.js?t=" + tok).read()
    assert askhook.live() == []   # served, but no page has polled yet
    qs = [{"question": "Tight or loose?", "header": "Cut", "options": [{"label": "Tight", "description": ""}], "multiSelect": False}]
    # no session known anywhere (Claude Code without CLAUDE_CODE_SESSION_ID): any question, as before
    post("/ask", {"id": "q-any", "questions": qs, "session": ""})
    assert get("/ask?v=1")["ask"]["id"] == "q-any"
    post("/ask/clear", {"id": "q-any"})
    (home() / ".listening").write_text("sess-A", encoding="utf-8")   # session A's `wait` is listening
    try:   # a session with no job here and not listening: its question stays in its own terminal
        post("/ask", {"id": "q0", "questions": qs, "session": "sess-Z"})
        raise AssertionError("took another session's question")
    except urllib.error.HTTPError as e:
        assert e.code == 409
    post("/ask", {"id": "q1", "questions": qs, "session": "sess-A"})
    assert get("/ask?v=1")["ask"] == {"id": "q1", "questions": qs, "about": ""} and askhook.live("home") == [url]
    post("/ask/answer", {"id": "q1", "answers": ["Tight"]})
    assert get("/ask?id=q1")["result"] == {"answers": ["Tight"]} and get("/ask")["ask"] is None
    post("/ask/clear", {"id": "q1"})
    assert not srv.asks
    (home() / ".listening").unlink()
    try:   # a POST from another site's page, even with the cookie
        urllib.request.urlopen(urllib.request.Request(base + "/theme?t=" + tok, b'{"theme":"dark"}', {"Origin": "http://evil.example"}, method="POST"))
        raise AssertionError("took a cross-site POST")
    except urllib.error.HTTPError as e:
        assert e.code == 403
    assert post("/theme", {"theme": "system"}) and urllib.request.urlopen(urllib.request.Request(
        base + "/theme?t=" + tok, b'{"theme":"system"}', {"Origin": base}, method="POST")).status == 200
    for _ in range(50):
        if read().get("doctor"):
            break
        time.sleep(0.02)
    st = get("/state")
    assert [(x["name"], x["ok"]) for x in st["doctor"]["rows"]] == [("Python 3.12", True), ("The renderer", False)], st["doctor"]
    assert st["keys"]["gemini"] == {"set": False, "env": False, "last4": None, "check": None} and not st["listening"] and st["profile"] is False
    # keys: a wrong prefix is refused before any request; a good one is verified once, saved, never echoed
    sent = []
    real = keys._get
    keys._get = lambda *a: sent.append(a) or (200, "")
    try:
        r = post("/key", {"name": "gemini", "value": "not-a-key-123"})
        assert not r["ok"] and "AIza" in r["msg"] and "nothing was sent" in r["msg"] and not sent, r
        secret = "AIza" + "s" * 35
        r = post("/key", {"name": "gemini", "value": secret})
        assert r["ok"] and len(sent) == 1 and secret not in json.dumps(r), r
        keys._get = lambda *a: (401, "bad")
        r = post("/key", {"name": "elevenlabs", "value": "x" * 32})
        assert not r["ok"] and r["msg"].startswith("Not saved. The service rejected"), r
    finally:
        keys._get = real
    st = get("/state")
    assert st["keys"]["gemini"]["set"] and not st["keys"]["elevenlabs"]["set"] and "typesafe" not in st["keys"]
    assert secret not in state_path().read_text(encoding="utf-8") and secret not in json.dumps(st), "a key reached state.json"
    assert keys.get("gemini")[0] == secret
    # Settings: the saved key shows its last 4 and its check, a recheck can fail with the reason, remove keeps the others
    assert st["keys"]["gemini"]["last4"] == "ssss" and st["keys"]["gemini"]["check"]["ok"] and "keychecks" not in st
    keys.save("elevenlabs", "sk_" + "e" * 30)
    assert get("/state")["keys"]["elevenlabs"]["check"] is None   # saved elsewhere: never checked here
    keys._get = lambda *a: (401, "bad")
    try:
        r = post("/key/check", {"name": "gemini"})
    finally:
        keys._get = real
    g = get("/state")["keys"]["gemini"]
    assert not r["ok"] and not g["check"]["ok"] and "rejected" in g["check"]["msg"] and secret not in json.dumps(r), (r, g)
    post("/key/remove", {"name": "gemini"})
    st = get("/state")
    assert not st["keys"]["gemini"]["set"] and st["keys"]["elevenlabs"]["set"] and keys.get("gemini") == (None, None)
    os.environ["GEMINI_API_KEY"] = "AIza" + "v" * 35
    try:
        post("/key/remove", {"name": "gemini"})
        raise AssertionError("removed a key that comes from the environment")
    except urllib.error.HTTPError as e:
        assert e.code == 409
    finally:
        os.environ.pop("GEMINI_API_KEY")
    u0 = main_commit_raw()   # a commit URL (never the CDN's stale branch copy), or the branch URL offline
    assert u0 == RAW or re.fullmatch(re.escape(RAW.replace("/main/", "/")) + r"[0-9a-f]{40}/", u0), u0
    keep_git, globals()["REPO_GIT"] = REPO_GIT, str(Path(tempfile.gettempdir()) / "no-such-repo")
    assert main_commit_raw() == RAW, "no repo answers: the branch URL"
    globals()["REPO_GIT"] = keep_git
    post("/update/check", {})
    for _ in range(50):
        if get("/state")["update"]["latest"]:
            break
        time.sleep(0.02)
    u = get("/state")["update"]
    assert u["latest"] == "99.0.0" and u["newer"] and u["checked"] and u["notes"] == ["Dark mode in the window"], u
    seen = []
    globals()["fetch_latest"] = lambda: seen.append(1) or ("99.0.0", ["Dark mode in the window"])
    assert get("/state")["update"]["dev"] is any((q / ".git").exists() for q in PLUGIN_JSON.resolve().parents), "a git checkout: update with git"
    for n in (1, 2, 3):   # every press asks GitHub again, however soon after the last
        post("/update/check", {})
        for _ in range(50):
            if len(seen) == n and not _UPD["busy"]:
                break
            time.sleep(0.02)
        assert len(seen) == n, (n, seen)
    _UPD["busy"] = True   # a press while a check runs waits for that check: no second request
    post("/update/check", {})
    time.sleep(0.1)
    assert len(seen) == 3, seen
    _UPD["busy"] = False
    # the paste: a profile link names the platform; a bare name is a handle; a website is not a creator
    r = post("/lookup", {"text": "https://www.tiktok.com/@sample.creator"})
    assert r["kind"] == "creator" and r["handle"] == "sample.creator" and r["platform"] == "tiktok" and calls, r
    assert post("/lookup", {"text": "someone"})["ask_platform"] is True
    assert post("/lookup", {"text": "https://example.com/pricing"})["kind"] != "creator"
    one = post("/lookup", {"text": "https://www.tiktok.com/@some.one/video/7412345678901234567"})
    assert one["urls"] and one["handle"] == "some.one" and one["platform"] == "tiktok" and "6 or more" in one["note"], one
    mix = post("/lookup", {"text": "https://youtu.be/abcDEF12345 https://www.youtube.com/shorts/xyzXYZ12345"})
    assert len(mix["urls"]) == 2 and mix["platform"] == "youtube" and mix["handle"] is None, mix
    n = len(calls)
    ig = post("/lookup", {"text": "https://www.instagram.com/someone/"})
    assert ig["platform"] == "instagram" and ig["handle"] == "someone" and len(calls) == n + 1, ig   # listed like TikTok
    post("/lookup", {"text": "@sample.creator"})
    lk = get("/state")["lookup"]["listing"]
    assert [v["role"] for v in lk["videos"]] == ["Top 1", "Top 2", "Top 3", "Top 4", "Top 5", "Top 6, spare", "Top 7, spare",
                                                 "Control, median", "Control, median"], lk["videos"]
    # one format, as fetch.py pick: a 200 s clip among 30 s videos is not studied; pasted links all are
    assert "0" not in [v["id"] for v in picks([{**vids[0], "duration": 200}] + vids[1:], 151000)]
    assert len(picks(vids, 151000, pasted=True)) == len(vids)
    small = picks(vids[:7], 151000)   # 7 listed: 5 top and 2 control, no spare
    assert [v["role"] for v in small][-2:] == ["Control, median", "Control, median"] and len(small) == 7, small
    assert lk["videos"][7]["view_count"] == 151000 and lk["videos"][0]["thumbnail"] == "https://x/0.jpg", lk
    # Start: a teardown job; `wait` prints it as one line and marks it taken
    try:   # Build my skill before the study is done: refused
        post("/job", {"type": "skill"})
        raise AssertionError("skill job before the teardown")
    except urllib.error.HTTPError as e:
        assert e.code == 409
    post("/job", {"type": "teardown", "handle": "sample.creator", "platform": "tiktok", "take": ["captions", "pace", "evil"]})
    assert out(cmd_wait, 0.01) == f"JOB teardown @sample.creator platform=tiktok take=captions,pace root={root.resolve()}"
    assert latest(read(), "teardown")["state"] == "taken"
    # Claude reports steps; the page reads measured numbers from style.json only, as they appear
    ns = argparse.Namespace
    st = lambda **k: out(cmd_status, ns(**{"job": "teardown", "step": None, "detail": None, "progress": None,
                                           "result": None, "done": False, "failed": None, **k}))
    st(step="Listed 40 videos, ranked by views")
    st(step="Reading captions and faces", detail="video 3 of 7", progress=0.4)
    st(step="Reading captions and faces", detail="video 4 of 7")   # a script's self-report, same text: in place
    S = get("/state")
    t = S["jobs"][-1]
    assert t["measured"]["tiles"] == [] and [s["done"] for s in t["steps"]] == [True, False]
    assert t["steps"][-1]["detail"] == "video 4 of 7" and S["claude_seen"] >= t["u"] - 1, "heartbeat recorded"
    assert out(cmd_status, ns(job="modal", step="x", detail=None, progress=None, result=None, done=False, failed=None,
                              if_active=True)).startswith("no modal job on the page") and latest(read(), "modal") is None, "--if-active never makes a job"
    # Connect Modal runs in this server, not through Claude: setup.py's lines become steps, the result, a failure
    fake = tmp / "fake_setup.py"
    fake.write_text("import sys\nif sys.argv[1] == 'modal-connect':\n    print('STEP Installing Modal')\n"
                    "    print('LOGIN https://modal.com/token-flow/tf-x', flush=True)\n    print('STEP Building')\n"
                    "    print('CREDIT $0.10 used this month')\n    print('Connected.')\nelse:\n    print('STEP Rendering')\n"
                    "    print('FAIL Your Modal account is out of credit.')\n", encoding="utf-8")
    real_setup, globals()["SETUP"] = SETUP, fake
    try:
        assert post("/modal/connect", {})["id"] == "modal-1"
        for _ in range(100):
            if latest(read(), "modal")["state"] != "taken":
                break
            time.sleep(0.05)
        c = latest(read(), "modal")
        assert c["state"] == "done" and c["owner"] == "home" and [x["text"] for x in c["steps"]] == ["Installing Modal", "Building"], c
        assert c["result"] == {"login": "https://modal.com/token-flow/tf-x", "credit": "$0.10 used this month"}, c["result"]
        run_home("modal-test", update(lambda d: queue(d, "modal-test", {}))["id"])
        t = latest(read(), "modal-test")
        assert t["state"] == "failed" and t["error"] == "Your Modal account is out of credit.", t
        assert get("/state")["modal"] == {"installed": False, "logged_in": False}
    finally:
        globals()["SETUP"] = real_setup
        update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["type"] not in ("modal", "modal-test")]))
    (td / "style.json").write_text(json.dumps({"videos": 7, "pace": {"wpm": 186, "median_shot_s": 1.9, "max_pause_s": 0.3},
                                               "zoom": {"kind": "punch", "per_min": 6.0, "scale": 1.12},
                                               "captions": {"present": True, "words_per_caption": 2, "y_pct": 62.4,
                                                            "case": "upper", "color": "#FFFFFF", "box": True,
                                                            "box_color": "#000000", "entrance": "pop", "highlight_color": "#EFDC33"}}), encoding="utf-8")
    m = get("/state")["jobs"][-1]["measured"]
    assert "#FFFFFF on a #000000 box, keywords #EFDC33." in m["rows"]["captions"], m["rows"]["captions"]   # both colours
    assert [x["big"] for x in m["tiles"]] == ["1.9 s", "1.12x", "186"], m["tiles"]
    assert m["rows"]["captions"].startswith("2 words at a time, 62% down") and "graphics" not in m["rows"], m["rows"]
    ns_dir = td.parent / "no.scale"   # a zoom with no scale measured: no "to Nonex"
    ns_dir.mkdir()
    (ns_dir / "style.json").write_text(json.dumps({"zoom": {"kind": "punch", "per_min": 6, "ease": "none"}}), encoding="utf-8")
    nm = measured(td.parent.parent, "no.scale")
    assert nm["rows"]["zooms"] == "Punch zooms, 6 a minute." and nm["tiles"][0]["big"] == "6", nm
    assert facts({"zoom": {"kind": "push", "per_min": 0}}) == [["Zooms", "None"]], "per_min 0: the card says No zooms"
    shutil.rmtree(ns_dir)
    st(result=json.dumps({"reject": ["The follow-for-part-2 close."]}), done=True)
    t = get("/state")["jobs"][-1]
    assert t["state"] == "done" and t["result"]["reject"] and all(s["done"] for s in t["steps"])
    # the teardown page and its files only, never outside the creator's folder
    (td / "teardown.html").write_text("<h1>t</h1>", encoding="utf-8")
    assert urllib.request.urlopen(base + "/td/sample.creator/teardown.html?t=" + tok).read() == b"<h1>t</h1>"
    for bad in ("/td/sample.creator/../videos.json", "/td/sample.creator/%2e%2e/%2e%2e/x"):
        try:
            urllib.request.urlopen(base + bad + "?t=" + tok)
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 404
    # Build my skill, then a video: the path is probed, the job names the creator
    post("/job", {"type": "skill", "take": ["captions", "graphics"]})
    assert out(cmd_wait, 0.01) == f"JOB skill @sample.creator take=captions,graphics,entrances,layout root={root.resolve()}"
    vid = tmp / "take.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=30:duration=2",
                    "-pix_fmt", "yuv420p", str(vid)], check=True)
    p = post("/probe", {"path": str(vid)})
    assert p["ok"] and p["vertical"] and p["label"].startswith("0:02 · vertical"), p
    assert not post("/probe", {"path": str(tmp / "nope.mp4")})["ok"]
    r = urllib.request.urlopen(urllib.request.Request(base + "/upload?name=drop.mp4&t=" + tok, vid.read_bytes(), method="POST"))
    assert json.loads(r.read())["ok"] and (root / "videos" / "drop.mp4").stat().st_size == vid.stat().st_size
    post("/job", {"type": "video", "path": str(vid), "aspect": "9:16"})
    ed = root.resolve() / "edits" / "take"
    assert out(cmd_wait, 0.01) == f"JOB video {vid.resolve()} as=@sample.creator aspect=9:16 edit={ed} root={root.resolve()}"
    # the picked style is the edit's style.json before Claude reads the line (QA round 3: Motion design came out default)
    assert json.loads((ed / "style.json").read_text(encoding="utf-8"))["handle"] == "sample.creator"
    (ed / "style.json").write_text('{"handle": "default"}', encoding="utf-8")
    assert seed_style({"edit": str(ed), "as": "@sample.creator"}, root) == "written"
    assert seed_style({"edit": str(ed), "as": "@sample.creator"}, root) == "kept"
    assert json.loads((ed / "style.json").read_text(encoding="utf-8"))["handle"] == "sample.creator"
    assert ed.is_dir() and str(ed) in json.loads((tmp / "home" / "library.json").read_text(encoding="utf-8"))["edits"]
    (home() / ".listening").touch()
    assert out(cmd_wait, 0.01).startswith("ALREADY")
    (home() / ".listening").unlink()
    # cancel reaches `wait` as its own line
    post("/job", {"type": "teardown", "handle": "other", "platform": "youtube"})
    out(cmd_wait, 0.01)
    post("/cancel", {"type": "teardown"})
    assert out(cmd_wait, 0.01) == "JOB cancel teardown @other" and latest(read(), "teardown")["state"] == "cancelled"
    # Analyse a format: what they like and their files go to likes.md, named on the job line; files outside references/ never
    up = lambda name, data: json.loads(urllib.request.urlopen(urllib.request.Request(
        base + "/upload?ref=1&name=" + name + "&t=" + tok, data, method="POST")).read())
    pic = up("caption-look.png", b"png")
    assert pic["ok"] and Path(pic["path"]).parent.name == "references"
    try:
        up("evil.exe", b"x")
        raise AssertionError("a .exe was taken as a reference file")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    post("/job", {"type": "teardown", "handle": "liked", "platform": "youtube", "notes": "The captions pop in word by word.",
                  "files": [pic["path"], str(vid)]})
    lk = Path(read()["root"]) / "creator-teardowns" / "liked" / "likes.md"
    lt = lk.read_text(encoding="utf-8")
    assert "word by word" in lt and pic["path"] in lt and str(vid) not in lt
    assert out(cmd_wait, 0.01).endswith(f"notes={lk} root={read()['root']}")
    post("/cancel", {"type": "teardown", "handle": "liked"}); out(cmd_wait, 0.01)
    # Stop on one analysing card stops that creator only
    post("/job", {"type": "teardown", "handle": "one", "platform": "youtube"}); out(cmd_wait, 0.01)
    post("/job", {"type": "teardown", "handle": "two", "platform": "youtube"}); out(cmd_wait, 0.01)
    post("/cancel", {"type": "teardown", "handle": "one"})
    assert out(cmd_wait, 0.01) == "JOB cancel teardown @one"
    assert {j["args"]["handle"]: j["state"] for j in read()["jobs"] if j["type"] == "teardown"}.items() >= {"one": "cancelled", "two": "taken"}.items()
    post("/cancel", {"type": "teardown", "handle": "two"}); out(cmd_wait, 0.01)
    # Try it with a sample video: the downloaded take (here already there), its decisions copied, named, off the recent list
    (home() / "sample").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(vid, home() / "sample" / "sample-take.mp4")
    picked = read().get("picked")
    r = post("/sample", {})
    se = root.resolve() / "edits" / "sample-video"
    assert r["edits"] == [str(se)] and read().get("picked") == picked, r
    assert out(cmd_wait, 0.01) == (f"JOB video {(home() / 'sample' / 'sample-take.mp4').resolve()} as=@sample-card-edit aspect=9:16 "
                                   f"edit={se} sample=1 root={root.resolve()}")
    assert sorted(f.name for f in se.glob("*.json")) == ["review.json", "spans.json", "style.json", "visuals.json", "words.raw.json"]
    assert json.loads((se / "style.json").read_text(encoding="utf-8"))["behind"] is False
    import review
    assert review.download_name(se, {"name": "Sample video", "stage": "edit"}) == "Sample video - Card edit.mp4"
    assert library.entry(se)["name"] == "Sample video" and get_sample() == home() / "sample" / "sample-take.mp4"
    assert library.entry(se)["sample"] and not library.entry(ed)["sample"]   # Getting started: the sample is not your first video
    rj = se / "review.json"
    was = load(rj)
    save(rj, {**was, "stage": "edit", "round": 2, "raw": False, "sent": False})
    gs = getting_started({**read(), "jobs": [], "doctor": {"rows": []}, "root": str(root)})
    assert gs["sample"] and not gs["video"], gs
    save(rj, was)
    assert running() == url and serve(root, 0, open_browser=False) == (None, url)
    # sessions: a job sticks to the Claude Code session that took it
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-A"
    held = update(lambda d: [j.update(state="done") or j["id"] for j in d["jobs"] if j["state"] in ("queued", "taken")])
    import launcher
    opened = []
    launcher.open_claude = lambda folder, prompt: (opened.append((folder, prompt)) or True, "claude '" + prompt + "'")
    globals()["claude_for"] = real_claude_for
    vs = lambda **k: out(cmd_status, ns(**{"job": "video", "step": None, "detail": None, "progress": None, "result": None,
                                         "done": False, "failed": None, "if_active": False, **k}))
    ja = update(lambda d: queue(d, "video", {"path": str(vid), "as": "mine", "aspect": "9:16", "edit": str(root / "edits" / "team-250k-general")}))
    assert out(cmd_wait, 0.01).startswith("JOB video ")
    ja = next(j for j in read()["jobs"] if j["id"] == ja["id"])
    assert ja["state"] == "taken" and ja["owner"] == "sess-A", ja
    (home() / ".listening").write_text("sess-A", encoding="utf-8")   # A listens again while it works: still busy
    assert get("/state")["busy"] == {"id": ja["id"], "name": "team-250k-general"}
    # Make my video while the listening Claude is busy: a Claude of its own opens for the new one at once (claude_for)
    jx = post("/job", {"type": "video", "path": str(vid), "aspect": "9:16", "as": "mine"})["id"]
    jxj = next(j for j in read()["jobs"] if j["id"] == jx)
    assert opened == [(str(root.resolve()), f"/ai-editor:start take job {jx}")] and jxj["claude"]["opened"] and jxj["reserved"], (opened, jxj)
    assert not takeable(jxj, "sess-A", read()), "the busy Claude never takes it"
    # A's cut is out (its job done) but A is still on that video's edit (the editor's wait listens): still busy, so
    # the next video gets a Claude of its own (QA round 3: one Claude took both videos)
    be = tmp / "busy-edit"
    (be / "review").mkdir(parents=True)
    (be / "review" / ".listening").touch()

    def swap(d):
        next(j for j in d["jobs"] if j["id"] == ja["id"])["state"] = "done"
        queue(d, "video", {"edit": str(be), "as": "mine"}).update(state="done", owner="sess-A")
    update(swap)
    assert busy_with(read(), "sess-A")["args"]["edit"] == str(be)
    assert takeable(dict(jxj, reserved=0, args=dict(jxj["args"], sample=1)), "sess-A", read()), "the sample: the first Claude's"
    (be / "review" / ".listening").unlink()
    assert busy_with(read(), "sess-A"), "its edit written a moment ago (a render, a round): still busy"
    for j in read()["jobs"]:   # an hour later: nothing in A's edits written since
        if j.get("owner") == "sess-A" and j["type"] == "video":
            e = Path(j["args"]["edit"])
            for f in [e, *(x for d in (e, e / "review", e / ".render", e / "stills") if d.is_dir() for x in d.iterdir())]:
                os.utime(f, (time.time() - WORK_S - 60,) * 2)
    assert busy_with(read(), "sess-A") is None, "its edit left an hour ago: free again"
    update(lambda d: next(j for j in d["jobs"] if j["id"] == ja["id"]).update(state="taken"))
    update(lambda d: next(j for j in d["jobs"] if j["id"] == jx).update(state="done"))
    opened.clear()
    (home() / ".listening").unlink()
    post("/ask", {"id": "qa", "questions": qs, "session": "sess-A"})
    assert get("/ask?v=1")["ask"]["about"] == "team-250k-general"
    # an image on the answer (over the 1 MB cap of other POSTs): saved beside A's edit, its path in the answer
    edir = root / "edits" / "team-250k-general"
    assert srv.asks["qa"]["dir"] == str((edir / "asks") if edir.is_dir() else home().parent / "asks")
    big = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + bytes(2 << 20)).decode()
    post("/ask/answer", {"id": "qa", "answers": ["like this"], "images": [[big]]})
    shot = Path(srv.asks["qa"]["dir"]) / "ask-qa-q1-img1.png"
    assert get("/ask?id=qa")["result"] == {"answers": [f"like this\nAttached images: {shot} (Read each one to see it)"]}
    assert shot.stat().st_size == (2 << 20) + 8
    post("/ask/clear", {"id": "qa"})
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-B"   # a second terminal: never writes to A's job
    assert vs(step="B was here", done=True).startswith("no video job")
    assert next(j for j in read()["jobs"] if j["id"] == ja["id"]) == ja, "A's job untouched"
    # Make my video with nobody listening: a Claude of its own opens with that one job, which no other wait takes
    opened.clear()
    jb = post("/job", {"type": "video", "path": str(vid), "aspect": "9:16", "as": "mine"})["id"]
    assert opened == [(str(root.resolve()), f"/ai-editor:start take job {jb}")], opened
    assert next(j for j in read()["jobs"] if j["id"] == jb)["claude"] == {"opened": True, "command": f"claude '/ai-editor:start take job {jb}'"}
    assert vs(step="B grabs it").startswith("no video job"), "status never takes a queued job inside Claude"
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
    vs(step="a script", if_active=True)   # nor a script's own report (it lands on the taken job, A's, outside Claude)
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-B"
    assert next(j for j in read()["jobs"] if j["id"] == jb)["state"] == "queued"
    assert not takeable(next(j for j in read()["jobs"] if j["id"] == jb), "sess-A", read()), "A makes one video at a time"
    assert not takeable(next(j for j in read()["jobs"] if j["id"] == jb), "sess-B", read()), "reserved for the new Claude"
    update(lambda d: next(j for j in d["jobs"] if j["id"] == jb).__setitem__("reserved", time.time() - RESERVE_S - 1))
    assert not takeable(next(j for j in read()["jobs"] if j["id"] == jb), "sess-B", read()), "its window opened: held longer"
    update(lambda d: next(j for j in d["jobs"] if j["id"] == jb).__setitem__("reserved", time.time()))
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-C"
    assert out(cmd_wait, 0.01, jb).startswith("JOB video ") and next(j for j in read()["jobs"] if j["id"] == jb)["owner"] == "sess-C"
    (home() / ".listening").write_text("sess-A", encoding="utf-8")   # A's wait still listens while C works
    assert get("/state")["busy"]["id"] == ja["id"], "busy follows the listening session, not the newest Claude"
    (home() / ".listening").unlink()
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-B"
    assert out(cmd_wait, 0.01, jb).startswith("GONE"), "another Claude has it"
    assert claude_for(jb) is None, "never a second Claude for a taken job"
    # "Connect Claude" (nobody listening): one terminal with the listen prompt, none while it is pending or once one listens
    opened.clear()
    assert post("/connect", {})["status"] == "opened" and opened == [(str(root.resolve()), launcher.LISTEN)], opened
    assert post("/connect", {})["status"] == "pending" and len(opened) == 1, "no second terminal while one is pending"
    assert get("/state")["connect"] > time.time() - 5, "the page knows a connect is pending"
    (home() / ".listening").touch()
    assert post("/connect", {})["status"] == "listening" and len(opened) == 1
    (home() / ".listening").unlink()
    tj = post("/job", {"type": "teardown", "handle": "listen", "platform": "youtube"})["id"]
    assert out(cmd_wait, 0.01).startswith("JOB teardown") and "connect" not in read(), "the new Claude's wait ends the pending connect"
    update(lambda d: next(j for j in d["jobs"] if j["id"] == tj).__setitem__("state", "done"))
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-A"   # A's status goes to A's job, never C's
    vs(step="Cutting out the mistakes", done=True)
    j1, j2 = (next(j for j in read()["jobs"] if j["id"] == i) for i in (ja["id"], jb))
    assert j1["state"] == "done" and j1["steps"][-1]["text"] == "Cutting out the mistakes" and j2["state"] == "taken" and not j2["steps"]
    # C stops (closed its terminal): after STALE_S with no report, another session adopts the job
    update(lambda d: next(j for j in d["jobs"] if j["id"] == jb).__setitem__("u", time.time() - STALE_S - 1))
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-B"
    assert vs(step="Picked up where it stopped").startswith("adopted " + jb)
    assert next(j for j in read()["jobs"] if j["id"] == jb)["owner"] == "sess-B"
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-C"
    assert vs(done=True).startswith("no video job"), "the stopped session's job is B's now"
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-B"
    vs(done=True)
    assert next(j for j in read()["jobs"] if j["id"] == jb)["state"] == "done" and get("/state")["busy"] is None
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
    # one Make, two separate videos: an idle listening Claude takes the first now, the second gets a Claude of its own;
    # with nobody listening, each gets its own. Images and links go with each video (assets.json, the job line)
    opened.clear()
    (home() / ".listening").write_text("sess-L", encoding="utf-8")
    png = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJ"
           "RU5ErkJggg==")
    big = "data:image/png;base64," + base64.b64encode(bytes(2 << 20)).decode()   # over the 1 MB cap of other POSTs
    adds = [{"url": "https://github.com/a/b", "say": "the repo"}, {"image": png, "name": "chart.png", "say": "the chart"},
            {"image": big, "name": "big.png"}]
    r2 = post("/job", {"type": "video", "paths": [str(vid), str(vid)], "join": False, "aspect": "9:16", "as": "mine", "assets": adds})
    assert [p for _, p in opened] == [f"/ai-editor:start take job {r2['ids'][1]}"], opened
    for jid, e in zip(r2["ids"], r2["edits"]):
        items = json.loads((Path(e) / "assets.json").read_text(encoding="utf-8"))["items"]
        assert [x.get("url") or x["name"] for x in items] == ["https://github.com/a/b", "chart.png", "big.png"], items
        assert items[0]["site"] == "github" and items[1]["say"] == "the chart" and (Path(e) / items[1]["src"]).is_file()
        assert f" assets={Path(e) / 'assets.json'} " in job_line(next(j for j in read()["jobs"] if j["id"] == jid), root)
    # B-roll: a library connected from the page, ticked (or Claude decides) and the Additional instructions, with the job
    assert get("/broll")["libraries"] == []
    assert post("/broll/add", {"name": "Desk", "folder": str(vid.parent)})["ok"]
    lib = get("/broll")["libraries"][0]
    assert lib["name"] == "Desk" and lib["clips"] >= 1 and lib["thumb"].startswith("/thumb?p="), lib
    try:
        get("/broll/browse?p=" + quote(str(vid.parent)))
        raise AssertionError("a folder outside Google Drive was browsed")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    r4 = post("/job", {"type": "video", "path": str(vid), "as": "mine", "broll": ["Desk", "Nope"], "note": "Desk for the intro."})
    e4, line = Path(r4["edits"][0]), job_line(latest(read(), "video"), root)
    assert json.loads((e4 / "broll.json").read_text(encoding="utf-8")) == {"auto": False, "libraries": [{"name": "Desk", "folder": str(vid.parent)}]}
    assert f" broll={e4 / 'broll.json'} instructions={e4 / 'instructions.md'} " in line, line
    r5 = post("/job", {"type": "video", "path": str(vid), "as": "mine", "broll_auto": True})   # Make again on the waiting job: its new picks
    assert r5["edits"] == r4["edits"] and json.loads((e4 / "broll.json").read_text(encoding="utf-8"))["auto"] is True
    # Specific clips: one dropped (?stage=1, linked in), one picked from the Desk folder (/broll/clips)
    sg = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/upload?stage=1&name=extra.mp4&t=" + tok, vid.read_bytes(), method="POST")).read())
    assert sg["ok"] and sg["kind"] == "video" and staged() in Path(sg["path"]).parents, sg
    assert vid.name in [c["name"] for c in get("/broll/clips?name=Desk")["clips"]]
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/upload?stage=1&name=x.txt&t=" + tok, b"x", method="POST"))
        raise AssertionError("a text file was staged")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    post("/job", {"type": "video", "path": str(vid), "as": "mine", "broll": ["Desk"], "broll_clips": [sg["path"], str(vid), "/etc/hosts"]})
    assert [c["name"] for c in json.loads((e4 / "broll.json").read_text(encoding="utf-8"))["clips"]] == ["extra.mp4", vid.name]
    assert (e4 / "broll" / "extra.mp4").is_file()
    # Copy a reel: the same clip as a b-roll reel is its own job, editor open at the edit stage, mode= on the line
    r6 = post("/job", {"type": "video", "path": str(vid), "as": "mine", "mode": "broll-reel", "broll_auto": True})
    assert r6["edits"] != r4["edits"] and " mode=broll-reel " in job_line(latest(read(), "video"), root)
    assert json.loads((Path(r6["edits"][0]) / "review.json").read_text(encoding="utf-8"))["stage"] == "edit"
    try:
        post("/reel/fetch", {"url": "not a link"})
        raise AssertionError("a non-link was fetched")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert takeable(next(j for j in read()["jobs"] if j["id"] == r2["ids"][0]), "sess-L", read())
    assert not takeable(next(j for j in read()["jobs"] if j["id"] == r2["ids"][1]), "sess-L", read()), "the other Claude's job"
    try:
        post("/job", {"type": "video", "path": str(vid), "as": "mine", "assets": [{"url": f"https://a.co/{i}"} for i in range(assets.MAX_ITEMS + 1)]})
        raise AssertionError("51 assets were taken")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    (home() / ".listening").unlink()
    opened.clear()
    update(lambda d: [j.update(state="done") for j in d["jobs"] if j["id"] in r2["ids"]])   # the same clip again below
    r3 = post("/job", {"type": "video", "paths": [str(vid), str(vid)], "join": False, "aspect": "9:16", "as": "mine"})
    assert [p for _, p in opened] == [f"/ai-editor:start take job {i}" for i in r3["ids"]], opened
    assert not (Path(r3["edits"][0]) / "assets.json").exists() and " assets=" not in job_line(latest(read(), "video"), root)
    # no terminal can open (Linux without x-terminal-emulator): the job keeps the command, the editor shows it to run
    rec = launcher.open_claude
    launcher.open_claude = lambda folder, prompt: (False, "claude '" + prompt + "'")
    update(lambda d: [j.update(state="done") for j in d["jobs"] if j["id"] in r3["ids"]])
    r4 = post("/job", {"type": "video", "path": str(vid), "aspect": "9:16", "as": "mine"})["id"]
    assert next(j for j in read()["jobs"] if j["id"] == r4)["claude"] == {"opened": False, "command": f"claude '/ai-editor:start take job {r4}'"}
    n4 = len(read()["jobs"])   # Make my video again on the same clip while it is made: the same job, no second Claude
    assert post("/job", {"type": "video", "path": str(vid), "aspect": "9:16", "as": "mine"})["id"] == r4 and len(read()["jobs"]) == n4
    launcher.open_claude = rec
    update(lambda d: [j.update(state="done") for j in d["jobs"] if j["id"] in r2["ids"] + r3["ids"] + [r4]])
    globals()["claude_for"] = own.append
    update(lambda d: [j.update(state="taken") for j in d["jobs"] if j["id"] in held])   # the earlier checks' jobs, as they were

    # New video: several picked clips as one video -> one JOB with the takes file, in the order picked
    (tmp / "Desktop").mkdir()
    clips = []
    for i, n in enumerate(("b.mov", "a.mov", "c.mp4")):
        c = tmp / "Desktop" / n
        shutil.copyfile(vid, c)
        os.utime(c, (1000 + i, 1000 + i))
        clips.append(c)
    rec = get("/recent")
    assert not rec["scan_home"] and [r["name"] for r in rec["videos"]] == ["drop.mp4", "take.mp4"], rec   # videos/ and picked before
    post("/scanhome", {"on": True})
    rec = get("/recent")["videos"]
    assert [r["name"] for r in rec] == ["drop.mp4", "take.mp4", "c.mp4", "a.mov", "b.mov"] and rec[2]["duration"] == 2.0 and rec[2]["vertical"], rec
    assert urllib.request.urlopen(base + rec[0]["thumb"] + "&t=" + tok).read()[:2] == b"\xff\xd8", "thumbnail is a jpeg"
    order = [str(clips[1]), str(clips[0]), str(clips[2])]
    r = post("/job", {"type": "video", "paths": order, "join": True, "as": "mine", "aspect": "16:9"})
    assert len(r["ids"]) == 1
    ea = root.resolve() / "edits" / "a"
    assert out(cmd_wait, 0.01) == f"JOB video takes={ea / 'takes.txt'} as=mine aspect=16:9 edit={ea} root={root.resolve()}"
    assert (ea / "takes.txt").read_text(encoding="utf-8").split() == [str(Path(x).resolve()) for x in order]
    # ...or separate videos: one JOB each, each with its own edit folder
    own.clear()
    r = post("/job", {"type": "video", "paths": order, "join": False, "as": "@sample.creator", "aspect": "9:16"})
    assert len(r["ids"]) == 3 and own == r["ids"], (own, r)   # nobody listening: a Claude of its own for each
    lines = [out(cmd_wait, 0.01) for _ in range(3)]
    assert [ln.split(" edit=")[1].split()[0] for ln in lines] == [str(root.resolve() / "edits" / n) for n in ("a-2", "b", "c")], lines

    # Add your script: a file's text only comes back (token, 1 MB file, 200 KB text); it is saved with the job
    def send_script(name, data, t=tok):
        try:
            r = urllib.request.urlopen(urllib.request.Request(base + "/script?name=" + quote(name) + (t and "&t=" + t), data, method="POST"))
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    sk = "MANAGER: We need to scale this.\nINTERN: We need to scale this.\n"
    assert send_script("s.txt", sk.encode(), "")[0] == 403
    assert send_script("s.txt", ("\ufeff" + sk).encode()) == (200, {"ok": True, "text": sk.strip()})
    dx = io.BytesIO()
    import zipfile
    with zipfile.ZipFile(dx, "w") as z:
        W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        z.writestr("word/document.xml", f'<w:document {W}><w:body><w:p><w:r><w:t>MANAGER:</w:t><w:tab/><w:t>Hi.</w:t></w:r></w:p>'
                                        '<w:p><w:r><w:t>INTERN: Hi.</w:t></w:r></w:p></w:body></w:document>')
    assert send_script("s.docx", dx.getvalue())[1]["text"] == "MANAGER: Hi.\nINTERN: Hi."
    pdf = b"%PDF-1.4\n1 0 obj<<>>stream\nBT /F1 12 Tf 72 700 Td (MANAGER: We need to scale.) Tj 0 -14 Td [(INTERN:) -300 (Why?)] TJ ET\nendstream"
    assert send_script("s.pdf", pdf)[1]["text"] == "MANAGER: We need to scale.\nINTERN: Why?"
    for name, data in (("s.pdf", b"%PDF-1.4\nstream\nBT <00120034> Tj ET\nendstream"), ("s.docx", b"not a zip"),
                       ("s.exe", b"MZ"), ("big.txt", b"a " * 600_000), ("long.txt", b"line\n" * 50_000)):
        code, r = send_script(name, data)
        assert code == 400 and not r["ok"] and r["msg"] and "\u2014" not in r["msg"], (name, code, r)
    # the readers stay bounded: a long kerned PDF line, a Flate bomb, a .docx unpacking past the limit, entities
    import zlib
    t0 = time.time()
    tj = b"stream\nBT " + b"[(MANAGER: I don) 20 ('t know) -300 (why.)] TJ " * 30000 + b"ET\nendstream"
    assert pdf_text(tj).startswith("MANAGER: I don't know why.") and time.time() - t0 < 2, time.time() - t0
    assert pdf_text(b"stream\n" + zlib.compress(b"BT (one two three) Tj ET" + b" " * (SCRIPT_UNPACK + 10)) + b"\nendstream") == ""

    def docx(xml):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", xml)
        return b.getvalue()
    big = docx(f'<w:document {W}><w:body><w:p><w:r><w:t>Hi there you.</w:t></w:r></w:p></w:body></w:document>'.encode()
               + b" " * (SCRIPT_UNPACK + 1))
    assert len(big) < 5 * SCRIPT_MAX and script_text("s.docx", big) == ""
    assert script_text("s.docx", docx('<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]>'
                                      f'<w:document {W}><w:body><w:p><w:r><w:t>&a;&a;</w:t></w:r></w:p></w:body></w:document>')) == ""
    c = http.client.HTTPConnection(base.split("//")[1])
    c.request("POST", "/script?name=s.txt&t=" + tok, b"hi", {"Content-Length": "nope"})
    assert c.getresponse().status == 400
    c.close()
    post("/job", {"type": "video", "path": str(vid), "aspect": "9:16", "as": "mine", "script": sk})
    got = out(cmd_wait, 0.01)
    es = Path(re.search(r" edit=(\S+) script=", got).group(1))   # the next free take-N name
    assert es.parent == root.resolve() / "edits" and got.endswith(f"edit={es} script={es / 'script.md'} root={root.resolve()}"), got
    assert (es / "script.md").read_text(encoding="utf-8") == sk and not list(home().rglob("s.*"))
    try:
        post("/job", {"type": "video", "path": str(vid), "script": "x" * (SCRIPT_MAX + 1)})
        raise AssertionError("a script over 200 KB was queued")
    except urllib.error.HTTPError as e:
        assert e.code == 400 and not (es.parent / f"take-{int(es.name.split('-')[1]) + 1}").exists()
    assert all("takes=" not in ln and "as=@sample.creator" in ln for ln in lines)
    # a script's report (progress.py) lands on the video its edit folder names, never on the newest one
    sr = lambda step, key=None: out(cmd_status, ns(job="video", step=step, detail=None, progress=None, result=None,
                                                   done=False, failed=None, if_active=True, key=key))
    ev = {n: root.resolve() / "edits" / n for n in ("a-2", "b", "c")}
    sr("Wrote down every word you said", ev["a-2"] / "transcript.json")
    sr("Cutting out the mistakes", ev["a-2"])
    sr("Wrote down every word you said", ev["a-2"])   # a step from before, said again: a new row, not the old one
    sr("Cutting out the mistakes", ev["c"])
    assert sr("Cutting out the mistakes") == "no video job on the page", "several taken, no key: skipped"
    assert sr("Cutting out the mistakes", root.resolve() / "edits" / "zzz") == "no video job on the page", "no match: skipped"
    vj = {Path(j["args"]["edit"]).name: [s["text"] for s in j["steps"]] for j in read()["jobs"] if j["type"] == "video"}
    assert vj["a-2"] == ["Wrote down every word you said", "Cutting out the mistakes", "Wrote down every word you said"], vj
    assert vj["c"] == ["Cutting out the mistakes"] and vj["b"] == [], vj
    try:   # a creator not studied is refused
        post("/job", {"type": "video", "paths": order[:1], "as": "@nobody"})
        raise AssertionError("an unstudied creator was queued")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    # Copy a creator does not block: while @newbie is studied, a video in that style can already be queued
    post("/job", {"type": "teardown", "handle": "newbie", "platform": "tiktok"})
    assert out(cmd_wait, 0.01).startswith("JOB teardown @newbie")
    assert {"id": "@newbie", "studying": True}.items() <= next(c for c in get("/library")["styles"] if c["id"] == "@newbie").items()
    post("/job", {"type": "video", "paths": order[:1], "as": "@newbie"})
    q = latest(read(), "video")
    assert sr("Wrote down every word you said", q["args"]["edit"]) == "no video job on the page"   # never takes it
    assert latest(read(), "video")["state"] == "queued" and not latest(read(), "video")["steps"]
    assert " as=@newbie " in out(cmd_wait, 0.01)
    # Getting started: from the real state, so it holds across reloads
    gs = get("/state")["getting_started"]
    assert gs["style"] and not gs["video"], gs   # @sample.creator was analysed above; no cut is ready yet
    sid0 = post("/job", {"type": "setup"})["id"]
    assert post("/job", {"type": "setup"})["id"] == sid0 and latest(read(), "setup")["state"] == "queued"   # one at a time
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["id"] != sid0]))
    post("/later", {"names": ["style"]})
    assert read()["style_skipped"] and get("/state")["getting_started"]["style"]
    assert getting_started({**read(), "style_skipped": False, "jobs": [], "doctor": {"rows": [{"ok": False}]}, "root": str(tmp)}) == \
        {"setup": False, "style": False, "video": False, "sample": False}   # a fresh library: nothing done yet
    ok_rows = {"rows": [{"ok": True}]}   # every tool passes mid-install: Set up still waits for the setup job to end
    assert not getting_started({**read(), "jobs": [{"type": "setup", "state": "taken"}], "doctor": ok_rows, "root": str(tmp)})["setup"]
    assert getting_started({**read(), "jobs": [], "doctor": ok_rows, "root": str(tmp)})["setup"]
    # a video's real step: the user's turn (cut, stills, edit), what Claude is doing, done only once the finished video exists
    pd = tmp / "phase-check"
    pd.mkdir()
    for rj, want in [({"stage": "cut", "round": 1}, "cut"), ({"stage": "edit", "stills": True}, "approve"), ({"stage": "edit"}, "edit"),
                     ({"stage": "cut", "sent": True, "events": [{"type": "approve"}]}, "stills"),
                     ({"stage": "edit", "stills": True, "sent": True, "events": [{"type": "approve", "stills": True}]}, "rendering"),
                     ({"stage": "cut", "sent": True, "events": [{"type": "edits"}]}, "notes"),
                     ({"stage": "edit", "sent": True, "events": [{"type": "approve"}]}, "done"),
                     ({"stage": "cut", "final": True, "sent": True, "events": [{"type": "approve"}]}, "done")]:
        (pd / "review.json").write_text(json.dumps(rj), encoding="utf-8")
        assert phase({"dir": str(pd), "status": library.status(rj)}) == want, (rj, want)
    shutil.rmtree(pd)
    # the launcher is rewritten by the installed plugin only: never a checkout, a git folder or a test's AI_EDITOR_HOME
    hd = tmp / "mr"
    inst = hd / ".claude" / "plugins" / "cache" / "nextwork" / "ai-editor" / "2.6.12"
    inst.mkdir(parents=True)
    assert may_refresh(inst, hd, {}) and may_refresh(inst, hd, {"AI_EDITOR_HOME": str(hd / ".ai-video-editor")})
    assert not may_refresh(inst, hd, {"AI_EDITOR_HOME": str(tmp)}) and not may_refresh(Path(__file__).resolve().parents[2], hd, {})
    (inst / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    assert not may_refresh(inst, hd, {})
    # Analyse a format: links from several creators are one job, every link in its picks.txt
    fl = ["https://www.tiktok.com/@a.one/video/7412345678901234567", "https://www.tiktok.com/@b.two/video/7412345678901234568",
          "https://www.tiktok.com/@c.three/video/7412345678901234569"]
    post("/job", {"type": "teardown", "urls": fl, "take": ["captions", "pace"]})
    ft = latest(read(), "teardown")
    assert ft["args"]["handle"].startswith("links-") and ft["args"]["platform"] == "tiktok" and ft["args"]["take"] == ["captions", "pace"], ft
    assert Path(ft["args"]["urls"]).read_text(encoding="utf-8").split() == fl
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["id"] != ft["id"]]))   # not Claude's to take here
    # Analysed from: references.json first, else the measured videos (a transcript each); http(s) only
    rd = tmp / "refs"
    (rd / "transcripts").mkdir(parents=True)
    (rd / "videos.json").write_text(json.dumps({"handle": "refs", "platform": "tiktok", "videos": [
        {"id": "1", "webpage_url": "https://www.tiktok.com/@refs/video/1", "title": "one"},
        {"id": "2", "webpage_url": "https://www.tiktok.com/@refs/video/2", "title": "not measured"},
        {"id": "3", "webpage_url": "javascript:alert(1)", "title": "bad"}]}), encoding="utf-8")
    (rd / "transcripts" / "1.txt").write_text("x", encoding="utf-8")
    (rd / "transcripts" / "3.txt").write_text("x", encoding="utf-8")
    assert references(rd) == {"videos": [{"url": "https://www.tiktok.com/@refs/video/1", "title": "one", "thumbnail": None}],
                              "profile": "https://www.tiktok.com/@refs"}, references(rd)
    write_references(rd)
    (rd / "transcripts" / "1.txt").unlink()
    assert references(rd)["videos"][0]["title"] == "one"   # kept in references.json once the analysis ended
    # Build it yourself: a second own style, listed as own, can be the default, and goes when deleted
    oid = post("/style/new", {"name": "Clean talking head"})["id"]
    # Combine styles: a new own style from two, the first giving every part; the words go to Claude as a style-change
    cid = post("/style/combine", {"ids": [oid, "mine"], "text": "captions from My style, the rest from Clean talking head"})["id"]
    cj = next(j for j in reversed(read()["jobs"]) if j["type"] == "style-change")
    assert cj["args"]["style"] == cid and "Combined from Clean talking head" in cj["args"]["text"] and "captions from My style" in cj["args"]["text"]
    assert json.loads((Path(read()["root"]) / "creator-teardowns" / cid[1:] / "style.json").read_text(encoding="utf-8"))["combined_from"] == ["Clean talking head", "My style"]
    try:
        post("/style/combine", {"ids": [oid]})
        raise AssertionError("one style combined")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    update(lambda d: [j.update(state="done") for j in d["jobs"] if j["type"] == "style-change" and j["args"]["style"] == cid])
    post("/style/delete", {"id": cid})   # later checks count the styles
    own = next(c for c in get("/library")["styles"] if c["id"] == oid)
    assert oid.startswith("@own-") and own["own"] and own["name"] == "Clean talking head" and not own.get("studying"), own
    assert next(c for c in get("/library")["styles"] if c["id"] == "mine")["own"]
    assert post("/style/default", {"id": oid})["default_style"] == oid and get("/library")["default_style"] == oid
    assert post("/style/set", {"id": oid, "key": "zoom.preset", "value": "none"})["presets"]["zoom"]["sel"] == "none"
    # Motion: amount and a kind on the style page reach the style the plan reads; the library's menu archives
    pg = post("/style/set", {"id": oid, "key": "motion.amount", "value": 0.5})
    pg = post("/style/set", {"id": oid, "key": "motion.kinds.counter", "value": False})
    assert pg["motion"]["amount"] == 0.5 and pg["motion"]["kinds"]["counter"] is False and pg["motion"]["changed"], pg["motion"]
    assert post("/style/set", {"id": oid, "key": "motion.look", "value": "mono"})["motion"]["look"] == "mono"
    lid = "likes-0123456789"
    (Path(os.environ["AI_EDITOR_HOME"]) / "motion-library" / lid).mkdir(parents=True)
    (Path(os.environ["AI_EDITOR_HOME"]) / "motion-library" / lid / "meta.json").write_text(json.dumps(
        {"id": lid, "type": "likes", "kind": "counter", "line": "over 10,000 people", "made": 1, "archived": False}), encoding="utf-8")
    assert [e["id"] for e in post("/style/set", {"id": oid, "key": "motion.amount", "value": 1})["motion"]["library"]] == [lid]
    assert post("/motion/archive", {"id": lid})["library"][0]["archived"] and motion_mod().starting_point("likes") is None
    try:
        post("/motion/use", {"id": "../etc"})
        raise AssertionError("a path for an id was accepted")
    except urllib.error.HTTPError as e:
        assert e.code == 404, e.code
    assert post("/motion/delete", {"id": lid})["ok"] and not motion_mod().lib_entries()
    assert post("/style/delete", {"id": oid})["ok"] and get("/library")["default_style"] == "mine"
    assert oid not in [c["id"] for c in get("/library")["styles"]] and not (root / "creator-teardowns" / oid[1:]).exists()
    # Archive: off the styles list (Styles, Home and Pick a style all read it), files kept; Unarchive brings it back
    aid = post("/style/new", {"name": "Old reels"})["id"]
    assert post("/style/archive", {"id": aid})["ok"]
    lib = get("/library")
    assert aid not in [c["id"] for c in lib["styles"]] and [c["id"] for c in lib["archived_styles"]] == [aid]
    assert (root / "creator-teardowns" / aid[1:] / "style.json").is_file(), "archive leaves the files alone"
    assert post("/style/archive", {"id": aid, "on": False})["ok"] and aid in [c["id"] for c in get("/library")["styles"]]
    assert get("/library")["archived_styles"] == []
    for bad, code in (("mine", 400), ("@nope", 404)):   # the default style stays until another is made default
        try:
            post("/style/archive", {"id": bad})
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == code, (bad, e.code)
    post("/style/default", {"id": aid})
    try:
        post("/style/archive", {"id": aid})
        raise AssertionError("default archived")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    post("/style/default", {"id": "mine"})
    assert post("/style/archive", {"id": aid})["ok"] and post("/style/delete", {"id": aid})["ok"]
    assert get("/library")["archived_styles"] == [] and not (root / "creator-teardowns" / aid[1:]).exists()
    # a skill style: style.json names a skill, the card and page show the skill and no controls, the job carries it
    kd, sks = root / "creator-teardowns" / "own-skilled", root / ".claude" / "skills"
    kd.mkdir()
    (kd / "style.json").write_text(json.dumps({"handle": "own-skilled", "own": True, "skill": "my-edit-style",
                                               "zoom": {"kind": "punch", "per_min": 6}}), encoding="utf-8")
    for n_, md_ in (("my-edit-style", "---\nname: my-edit-style\ndescription: >\n  Cuts a reel in my look. Then more.\n---\n"
                                      "Runs `my-captions` on the cut, then `nope-skill`.\n"), ("my-captions", "---\nname: my-captions\n---\n")):
        (sks / n_).mkdir(parents=True)
        (sks / n_ / "SKILL.md").write_text(md_, encoding="utf-8")
    kc = next(c for c in get("/library")["styles"] if c["id"] == "@own-skilled")
    assert kc["kind"] == "skill" and kc["skill"] == "my-edit-style" and kc["found"] and kc["facts"] == [] \
        and kc["description"] == "Cuts a reel in my look.", kc
    assert next(c for c in get("/library")["styles"] if c["id"] == "mine")["kind"] == "settings"
    kp = get("/style?id=@own-skilled")
    assert kp["kind"] == "skill" and not {"presets", "values", "changed"} & set(kp) and kp["skill"]["calls"] == ["my-captions"], kp
    kj = post("/job", {"type": "video", "path": str(vid), "as": "@own-skilled", "aspect": "9:16"})["id"]
    kj = next(j for j in read()["jobs"] if j["id"] == kj)
    assert kj["args"]["skill"] == "my-edit-style" and " skill=my-edit-style root=" in job_line(kj, root), kj
    assert " chain=" not in job_line(kj, root) and [x["key"] for x in kp["chain"]] == ["cut", "logos", "motion", "edit"], kp["chain"]
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["id"] != kj["id"]]))   # not Claude's to take here
    shutil.rmtree(kj["args"]["edit"])
    # the chain: logos off and animations on for this skill style; the next video's job carries it (home.md)
    assert post("/style/chain", {"id": "@own-skilled", "step": "motion", "on": True})["chain"][2]["on"] is True
    kp = post("/style/chain", {"id": "@own-skilled", "step": "logos", "on": False})
    assert [x.get("on") for x in kp["chain"]] == [None, False, True, None] and kp["chain"][3]["name"] == "/my-edit-style", kp["chain"]
    kj = post("/job", {"type": "video", "path": str(vid), "as": "@own-skilled", "aspect": "9:16"})["id"]
    kj = next(j for j in read()["jobs"] if j["id"] == kj)
    assert " skill=my-edit-style chain=motion root=" in job_line(kj, root), job_line(kj, root)
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["id"] != kj["id"]]))
    shutil.rmtree(kj["args"]["edit"])
    # chain other skills on: one before the edit, one after; they show in What runs and go to Claude with the video
    post("/style/chain", {"id": "@own-skilled", "skill": "my-broll", "at": "before"})
    kp = post("/style/chain", {"id": "@own-skilled", "skill": "/my-thumbnail", "at": "after"})
    assert [x["name"] for x in kp["chain"]] == ["Cut", "Real logos", "Animations", "/my-broll", "/my-edit-style", "/my-thumbnail"], kp["chain"]
    kj = post("/job", {"type": "video", "path": str(vid), "as": "@own-skilled", "aspect": "9:16"})["id"]
    kj = next(j for j in read()["jobs"] if j["id"] == kj)
    assert " chain=motion,before:my-broll,after:my-thumbnail root=" in job_line(kj, root), job_line(kj, root)
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["id"] != kj["id"]]))
    shutil.rmtree(kj["args"]["edit"])
    kp = post("/style/chain", {"id": "@own-skilled", "skill": "my-broll", "at": None})
    assert [x["name"] for x in kp["chain"]][3:] == ["/my-edit-style", "/my-thumbnail"]
    for bad in ({"skill": "../x", "at": "after"}, {"skill": "ok", "at": "during"}):
        try:
            post("/style/chain", {"id": "@own-skilled", **bad})
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 400, bad
    post("/style/chain", {"id": "@own-skilled", "skill": "my-thumbnail", "at": None})
    try:
        post("/style/chain", {"id": "@own-skilled", "step": "nope", "on": True})
        raise AssertionError("an unknown chain step")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    # a settings style's animations step is its motion setting
    assert post("/style/chain", {"id": "mine", "step": "motion", "on": True})["chain"][2]["on"] is True
    assert post("/style/chain", {"id": "mine", "step": "motion", "on": False})["chain"][2]["on"] is False
    # a skill in the user's own skills folder: its learned rules on the page, with the video each came from; Remove
    from ai_editor import skillrules
    own = tmp / "skills" / "own-cuts" / "SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: own-cuts\ndescription: Edits my reels with quick cuts.\n---\n\n# Own cuts\n", encoding="utf-8")
    skillrules.add(own, "Fewer zooms", "you said: always use fewer zooms", edit=str(root / "edits" / "take"), today="2026-10-13")
    (kd / "style.json").write_text(json.dumps({"own": True, "skill": "own-cuts"}), encoding="utf-8")
    kp = get("/style?id=@own-skilled")
    assert kp["rules"] == [{"id": None, "rule": "Fewer zooms", "why": "you said: always use fewer zooms", "last": "2026-10-13",
                            "video": "take", "said": 1, "removable": True}], kp["rules"]
    ki = next(x for x in get("/skills")["skills"] if x["name"] == "own-cuts")
    assert ki["own"] and ki["rules"] == 1 and ki["found"], ki
    try:
        post("/style/forget", {"id": "@own-skilled", "text": "Not a rule"})
        raise AssertionError("removed a rule that is not there")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert post("/style/forget", {"id": "@own-skilled", "text": "Fewer zooms"})["rules"] == [] and "Fewer zooms. Why" not in own.read_text(encoding="utf-8")
    # Improve with feedback and Make a new skill: jobs for Claude (skill-improver, skill-maker); a plugin's skill is refused
    j = post("/job", {"type": "skill-change", "skill": "own-cuts", "text": "never  zoom in the first second"})
    jj = next(x for x in read()["jobs"] if x["id"] == j["id"])
    assert job_line(jj, root) == f"JOB skill-change own-cuts path={own} text=never zoom in the first second", job_line(jj, root)
    for bad in ({"skill": "my-edit-style", "text": "x"}, {"skill": "own-cuts", "text": " "}, {"skill": "../x", "text": "x"}):
        try:
            post("/job", {"type": "skill-change", **bad})
            raise AssertionError(f"skill-change {bad}")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    j2 = post("/job", {"type": "skill-new", "text": "captions that pop"})
    assert job_line(next(x for x in read()["jobs"] if x["id"] == j2["id"]), root) == "JOB skill-new text=captions that pop"
    update(lambda d: d.__setitem__("jobs", [x for x in d["jobs"] if x["id"] not in (j["id"], j2["id"])]))
    assert library.open_cmd("/a/b.md", "Darwin") == ["open", "-t", "/a/b.md"]
    shutil.rmtree(own.parent)
    (kd / "style.json").write_text(json.dumps({"own": True, "skill": "gone-skill"}), encoding="utf-8")
    kc = next(c for c in get("/library")["styles"] if c["id"] == "@own-skilled")
    assert kc["kind"] == "skill" and kc["found"] is False and kc["description"] == "", kc
    (kd / "style.json").write_text(json.dumps({"own": True, "skill": "my-edit-style"}), encoding="utf-8")
    assert post("/style/delete", {"id": "@own-skilled"})["ok"] and (sks / "my-edit-style" / "SKILL.md").is_file()   # never its skill
    shutil.rmtree(kd, ignore_errors=True)
    ks = {x["name"]: x["description"] for x in get("/skills")["skills"]}
    assert ks.get("my-edit-style") == "Cuts a reel in my look." and "my-captions" in ks and "start" not in ks and "my-style" not in ks, ks   # captions counts; never the editor's own
    nid = post("/style/new", {"name": "Reel edit", "skill": "my-edit-style"})["id"]
    nc = next(c for c in get("/library")["styles"] if c["id"] == nid)
    assert nc["kind"] == "skill" and nc["own"] and nc["found"] and nc["name"] == "Reel edit", nc
    try:
        post("/style/new", {"name": "Bad", "skill": "../x"})
        raise AssertionError("a bad skill name made a style")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert post("/style/archive", {"id": nid})["ok"] and nid in [c["id"] for c in get("/library")["archived_styles"]]   # skill styles archive too
    assert post("/style/delete", {"id": nid})["ok"] and (sks / "my-edit-style" / "SKILL.md").is_file()
    assert not (root / "creator-teardowns" / nid[1:]).exists() and get("/library")["archived_styles"] == []
    # Skills: non-video skills under Other, Hide (state only), Delete (Trash, own folder only), a style losing its skill
    for n_, d_ in (("notion-editing", "Edit existing Notion pages reliably."), ("gone-cuts", "Cuts a talking video fast.")):
        (tmp / "skills" / n_).mkdir(parents=True, exist_ok=True)
        (tmp / "skills" / n_ / "SKILL.md").write_text(f"---\nname: {n_}\ndescription: {d_}\n---\n", encoding="utf-8")
    (tmp / "elsewhere" / "linked-cuts").mkdir(parents=True)
    (tmp / "elsewhere" / "linked-cuts" / "SKILL.md").write_text("---\ndescription: Cuts video.\n---\n", encoding="utf-8")
    (tmp / "skills" / "linked-cuts").symlink_to(tmp / "elsewhere" / "linked-cuts")
    sl = get("/skills")
    vsk, oth = {x["name"]: x for x in sl["skills"]}, {x["name"]: x for x in sl["other"]}
    assert "notion-editing" in oth and "notion-editing" not in vsk and oth["notion-editing"]["deletable"], sl
    assert vsk["gone-cuts"]["deletable"] and not vsk["my-captions"]["deletable"] and not vsk["linked-cuts"]["deletable"], vsk   # a project's; a link out
    # plugin skills: every installed, enabled plugin but the editor's own, named plugin:skill, sorted by the same test
    cc, old_cc = tmp / "claude-config", os.environ.get("CLAUDE_CONFIG_DIR")
    for plug, n_, d_ in (("fx", "broll-picker", "Picks b-roll for a video."), ("fx", "notion-sync", "Syncs Notion pages."),
                         ("off", "captions-x", "Captions a video."), ("ai-editor", "cut", "Cuts a video.")):
        (cc / "p" / plug / "skills" / n_).mkdir(parents=True, exist_ok=True)
        (cc / "p" / plug / "skills" / n_ / "SKILL.md").write_text(f"---\nname: {n_}\ndescription: {d_}\n---\n", encoding="utf-8")
    (cc / "plugins").mkdir()
    (cc / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        f"{q}@m": [{"version": "1.0.0", "installPath": str(cc / "p" / q)}] for q in ("fx", "off", "ai-editor")}}), encoding="utf-8")
    (cc / "settings.json").write_text(json.dumps({"enabledPlugins": {"off@m": False}}), encoding="utf-8")
    os.environ["CLAUDE_CONFIG_DIR"] = str(cc)
    try:
        sl = get("/skills")
        vsk, oth = {x["name"]: x for x in sl["skills"]}, {x["name"]: x for x in sl["other"]}
        assert vsk["fx:broll-picker"]["plugin"] == "fx" and not vsk["fx:broll-picker"]["deletable"] and "fx:notion-sync" in oth, sl
        assert not any(k.startswith(("off:", "ai-editor:")) for k in [*vsk, *oth]), sl   # turned off; the editor's own steps
        assert find_skill(root, "fx:broll-picker")["description"] == "Picks b-roll for a video."
    finally:
        os.environ.pop("CLAUDE_CONFIG_DIR") if old_cc is None else os.environ.__setitem__("CLAUDE_CONFIG_DIR", old_cc)
    assert post("/skill/hide", {"name": "notion-editing"})["ok"] and next(x for x in get("/skills")["other"] if x["name"] == "notion-editing")["hidden"]
    assert (tmp / "skills" / "notion-editing" / "SKILL.md").is_file()   # hidden, still on disk
    assert post("/skill/hide", {"name": "notion-editing", "on": False})["ok"] and not next(x for x in get("/skills")["other"] if x["name"] == "notion-editing")["hidden"]
    gid = post("/style/new", {"name": "Gone style", "skill": "gone-cuts"})["id"]
    thin = next(v["skill"] for v in _taste()[1].names().values() if v.get("skill") and v.get("skill") != "my-edit-style")
    for bad in ("my-captions", "linked-cuts", "../skills", "nope", thin, "my-style"):
        try:
            post("/skill/delete", {"name": bad})
            raise AssertionError(f"deleted {bad}")
        except urllib.error.HTTPError as e:
            assert e.code == 400, bad
    assert (sks / "my-captions" / "SKILL.md").is_file() and (tmp / "elsewhere" / "linked-cuts" / "SKILL.md").is_file()
    assert post("/skill/hide", {"name": "gone-cuts"})["ok"] and post("/skill/delete", {"name": "gone-cuts"})["ok"]
    assert not (tmp / "skills" / "gone-cuts").exists() and "gone-cuts" not in (read().get("hidden_skills") or [])
    gc = next(c for c in get("/library")["styles"] if c["id"] == gid)
    assert gc["found"] is False and gc["deleted"] is True, gc
    gp = get("/style?id=" + gid)
    assert gp["skill"]["deleted"] and not gp["skill"]["found"], gp["skill"]
    gp = post("/style/skill", {"id": gid, "skill": "notion-editing"})   # pick another skill
    assert gp["skill"]["name"] == "notion-editing" and gp["skill"]["found"], gp["skill"]
    assert "notion-editing" in [x["name"] for x in get("/skills")["skills"]]   # a style runs it now
    assert post("/style/delete", {"id": gid})["ok"] and (tmp / "skills" / "notion-editing" / "SKILL.md").is_file()
    (tmp / "skills" / "linked-cuts").unlink()
    post("/scanhome", {"on": False})   # picked files stay listed without the opt-in
    assert {r["name"] for r in get("/recent")["videos"]} == {"a.mov", "b.mov", "c.mp4", "drop.mp4", "take.mp4"}

    # the library: an edit made from another folder (A) is listed when the page serves the library (B)
    other = tmp / "folderA" / "edits" / "away"
    subprocess.run([sys.executable, str(REVIEW), str(other), "start", "--video", str(vid), "--stage", "cut"],
                   check=True, capture_output=True, cwd=tmp / "Desktop")
    lib = get("/library")
    names = {v["name"]: v for v in lib["videos"]}
    assert names["away"]["status"] == "ready" and names["away"]["dir"] == str(other.resolve()), names
    assert names["a"]["status"] == "cutting" and names["a"]["thumb"], names["a"]
    assert lib["path"] == str(root.resolve())
    # its review page: started on demand, the home page redirects to it; a folder outside the library is refused
    rq = urllib.request.Request(base + "/review?dir=" + quote(str(other)) + "&t=" + tok)
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    try:
        urllib.request.build_opener(NoRedirect).open(rq)
        raise AssertionError("no redirect")
    except urllib.error.HTTPError as e:
        assert e.code == 302 and e.headers["Location"].startswith("http://127.0.0.1:"), e.code
        rurl = e.headers["Location"]
    assert json.loads(urllib.request.urlopen(rurl.replace("/?t=", "/state?t=")).read())["folder"] == str(other.resolve())
    try:
        urllib.request.urlopen(base + "/review?dir=" + quote(str(tmp)) + "&t=" + tok)
        raise AssertionError("a folder outside the library")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    # style cards: My style (the default style until a creator is saved), then each studied creator, measured only
    st = {c["id"]: c for c in lib["styles"]}
    assert list(st) == ["mine", "@sample.creator", "@sample-50-50", "@sample-card-edit", "@sample-motion-design", "@newbie"], list(st)
    sm = st["@sample-card-edit"]   # the sample style the plugin ships: listed for every user, by its own name
    assert sm["sample"] and sm["name"] == "Card edit" and sm["line"].startswith("A sample style") and not sm["cover"], sm
    assert sm["thumb"].startswith("/style/thumb?id=") and sm["example"].startswith("/style/example?id=") and len(sm["focus"]) == 2, sm
    assert urllib.request.urlopen(base + sm["thumb"] + "&t=" + tok).read()[:2] == b"\xff\xd8", "the sample's picture is a jpeg"
    rq = urllib.request.urlopen(urllib.request.Request(base + sm["example"] + "&t=" + tok, headers={"Range": "bytes=0-99"}))
    assert rq.status == 206 and len(rq.read()) == 100 and rq.headers["Content-Type"] == "video/mp4", "the example seeks (206)"
    assert st["@sample.creator"]["thumb"] is None and st["mine"]["example"] is None, "only a style with a demo edit has one"
    s5 = st["@sample-50-50"]   # 50/50: a frame of its own edit of the public sample take, no stock photo
    assert s5["thumb"] and s5["example"] and not s5["cover"], s5
    md = st["@sample-motion-design"]   # 16:9: its drawn board stays the picture, no example from the vertical take
    assert md["cover"] and not md["example"], md
    assert sm["facts"][1] == ["Captions", "1 word at a time"] and not st["@sample.creator"]["sample"], sm["facts"]
    assert st["@sample.creator"]["facts"] == [["Cut every", "1.9 s"], ["Zooms", "Punch, 6 a minute"], ["Captions", "2 words at a time"]]
    assert st["@sample.creator"]["look"]["box_color"] == "#000000" and st["mine"]["line"].startswith("The default")
    assert st["mine"]["learned_from"] == 0, "no feedback yet: no \"Learned from N videos\""
    assert st["mine"]["facts"] == [], "a fresh My style shows nothing measured (no \"Every 2.4 s\")"
    (tmp / "home" / "profile.json").write_text(json.dumps({"creators": [{"handle": "sample.creator"}]}), encoding="utf-8")
    mine = get("/library")["styles"][0]
    assert mine["line"].startswith("Your saved style. Started from @sample.creator.") and mine["facts"][0] == ["Cut every", "1.9 s"]
    assert mine["skill"] == "my-style" and st["@sample.creator"]["skill"] == "edit-like-sample-creator"
    assert mine["base"] == "sample.creator" and st["@sample.creator"]["base"] == "sample.creator", "the style page names where My style started"
    assert mine["named"] is False and mine["suggest"] == "Like @sample.creator", "a new style offers a name from its source"
    assert st["@sample.creator"]["suggest"] == "@sample.creator style" and suggest_name("mine", None).endswith(" style")
    assert place(Path.home() / "Movies" / "AI Editor") == "Movies › AI Editor" and (lambda lb: lb["place"] == place(lb["path"]))(get("/library"))
    # My styles: a style's page; a change there is a correction at that style's scope (overrides + its skill)
    pg = get("/style?id=@sample.creator")
    assert pg["values"]["captions.words_per_caption"] == 2 and pg["changed"] == [] and pg["rules"] == [], pg
    assert any(c.startswith("pace (a cut every 1.9 s") for c in pg["copies"]), pg["copies"]
    pg = post("/style/set", {"id": "@sample.creator", "key": "captions.words_per_caption", "value": 3})
    ov = json.loads((td / "style.overrides.json").read_text(encoding="utf-8"))
    assert ov == {"captions": {"words_per_caption": 3}} and pg["values"]["captions.words_per_caption"] == 3, (ov, pg["values"])
    assert pg["changed"] == ["captions.words_per_caption"] and pg["rules"][0]["said"] == 1 and pg["skill"]["exists"]
    md = Path(pg["skill"]["path"])
    assert md == tmp / "skills" / "edit-like-sample-creator" / "SKILL.md" and "3 words a caption (set on the style page)" in md.read_text(encoding="utf-8")
    assert json.loads((td / "style.json").read_text(encoding="utf-8"))["captions"]["words_per_caption"] == 2, "measured style untouched"
    assert get("/library")["styles"][1]["facts"][2] == ["Captions", "3 words at a time"]
    try:
        post("/style/set", {"id": "@sample.creator", "key": "zoom.per_min", "value": 99})
        raise AssertionError("out of range accepted")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    pg = post("/style/set", {"id": "mine", "key": "zoom.per_min", "value": 0})   # My style: taste.json, the my-style skill
    assert json.loads((tmp / "home" / "taste.json").read_text(encoding="utf-8"))["zoom"]["per_min"] == 0 and pg["skill"]["name"] == "my-style"
    assert "No zooms (set on the style page)" in (tmp / "skills" / "my-style" / "SKILL.md").read_text(encoding="utf-8")
    # forget from the page: the rule, its override and its skill bullet go; a rule of another style is refused
    rid = get("/style?id=@sample.creator")["rules"][0]["id"]
    try:
        post("/style/forget", {"id": "mine", "rule": rid})
        raise AssertionError("forgot another style's rule")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    pg = post("/style/forget", {"id": "@sample.creator", "rule": rid})
    assert pg["rules"] == [] and json.loads((td / "style.overrides.json").read_text(encoding="utf-8")) == {"captions": {}}, (pg["rules"], (td / "style.overrides.json").read_text(encoding="utf-8"))
    assert "3 words a caption" not in md.read_text(encoding="utf-8")
    # presets: a creator's page offers its measured captions first, pre-selected, then the built-in tiles;
    # picking a tile saves captions.preset at that style's scope, Reset puts the section back
    pz = get("/style?id=@sample.creator")["presets"]
    assert [t["id"] for t in pz["captions"]["tiles"]][:5] == ["", "plain", "bold", "karaoke", "minimal"] and pz["captions"]["sel"] == ""
    assert pz["captions"]["tiles"][0]["name"] == "Theirs" and pz["captions"]["tag"] == "from @sample.creator"
    assert pz["cut"]["sel"] == "natural" and pz["cards"]["on"] and "look" not in pz["cards"] and pz["sound"]["sfx"]
    assert pz["cards"]["sel"] == "", "a creator's style has no card cap until the user picks one"
    tb = [t["block"] for t in pz["captions"]["tiles"]]
    pg = post("/style/set", {"id": "@sample.creator", "key": "captions.y_pct", "value": 50})
    assert [t["block"] for t in pg["presets"]["captions"]["tiles"]] == tb and pg["presets"]["captions"]["y"] == 50, "a drag leaves the tiles alone"
    post("/style/reset", {"id": "@sample.creator", "section": "captions"})
    pg = post("/style/set", {"id": "@sample.creator", "key": "captions.preset", "value": "karaoke"})
    assert pg["presets"]["captions"]["sel"] == "karaoke" and pg["presets"]["captions"]["tag"] == "you changed this"
    assert json.loads((td / "style.overrides.json").read_text(encoding="utf-8"))["captions"]["preset"] == "karaoke"
    # None on Captions: no captions in the edit (presets.apply), the page shows None picked; Cut None keeps the pauses
    pg = post("/style/set", {"id": "@sample.creator", "key": "captions.preset", "value": "none"})
    assert pg["presets"]["captions"]["off"] and pg["presets"]["captions"]["sel"] == "none"
    assert presets.apply({"captions": {"present": True, "size_pct": 5}}, {"captions": {"preset": "none"}})["captions"]["present"] is False
    assert post("/style/set", {"id": "@sample.creator", "key": "cut.max_pause", "value": 3.0})["presets"]["cut"]["sel"] == "none"
    post("/style/set", {"id": "@sample.creator", "key": "captions.preset", "value": "karaoke"})
    pg = post("/style/set", {"id": "@sample.creator", "key": "zoom.preset", "value": "punchy"})
    assert pg["presets"]["zoom"]["sel"] == "punchy" and "Zooms: Punchy (snaps in fast) (set on the style page)" in md.read_text(encoding="utf-8")
    for key, v in (("cards.per_min", 2), ("cards.on", False), ("music", True), ("cut.max_pause", 0.25)):
        pg = post("/style/set", {"id": "@sample.creator", "key": key, "value": v})
    c = pg["presets"]
    assert (c["cards"]["sel"], c["cards"]["on"], c["sound"]["music"], c["cut"]["sel"]) == ("rarely", False, True, "relaxed"), c
    for bad in (("captions.preset", "../x"), ("zoom.preset", "wobbly"), ("look.preset", "poster-red")):
        try:
            post("/style/set", {"id": "@sample.creator", "key": bad[0], "value": bad[1]})
            raise AssertionError(f"{bad} accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    pg = post("/style/reset", {"id": "@sample.creator", "section": "captions"})
    assert pg["presets"]["captions"]["sel"] == "" and "captions" not in [r["setting"].split(".")[0] for r in pg["rules"]]
    assert "preset" not in (json.loads((td / "style.overrides.json").read_text(encoding="utf-8")).get("captions") or {})
    for sec in ("zoom", "cut", "cards", "sound"):
        pg = post("/style/reset", {"id": "@sample.creator", "section": sec})
    assert pg["rules"] == [] and pg["presets"]["cards"]["on"] and pg["presets"]["zoom"]["tag"] != "you changed this", pg["rules"]
    pm = get("/style?id=mine")["presets"]   # My style started from the creator: the creator's captions on, zooms closest to measured
    assert pm["captions"]["sel"] == "" and pm["zoom"]["sel"] == "none", pm["zoom"]   # taste.json zoom.per_min 0 above
    # Tell it what to change: one JOB line for Claude, at that style's scope
    sc = post("/job", {"type": "style-change", "style": "@sample.creator", "text": "captions a bit bigger,\n fewer zooms"})
    assert claude_for.__self__[-1] == sc["id"], "nobody listening: a Claude opens for the style's chat"
    assert out(cmd_wait, 0.01) == f"JOB style-change @sample.creator style={(td / 'style.json').resolve()} text=captions a bit bigger, fewer zooms"
    post("/job", {"type": "style-change", "style": "mine", "text": "no whooshes"})
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-S"
    assert out(cmd_wait, 0.01) == "JOB style-change my-style text=no whooshes"
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
    out(cmd_status, argparse.Namespace(job="style-change", step="Saved: no sound effects", detail=None, progress=None,
                                       result=json.dumps({"changed": ["No sound effects"]}), done=True, failed=None))
    assert get("/style?id=mine")["job"]["result"]["changed"] == ["No sound effects"]
    # the sidebar's Stop: the job ends and its session's tool calls are denied (toolhook) until STOP_S passes
    post("/job", {"type": "style-change", "style": "mine", "text": "fewer cards"})
    os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-S"
    out(cmd_wait, 0.01)
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
    sj = latest(read(), "style-change")
    assert post("/stop", {"id": sj["id"]})["stopped"] and latest(read(), "style-change")["state"] == "cancelled"
    import toolhook
    assert toolhook.stopped("sess-S") and not toolhook.stopped("sess-T")
    stop_file("sess-S").unlink()
    assert out(cmd_wait, 0.01) == "JOB cancel style-change", "a listening Claude hears it too"
    # previews prefer raw takes: a finished render (its own captions) is never used behind a sample caption
    assert is_output(root / "edits" / "x" / "render.mp4") and is_output(tmp / "v-edit2.mp4") and is_output(root / "edits" / "x" / "review" / "a.mp4")
    assert is_output(ed / "anything.mp4", [ed]) and not is_output(root / "videos" / "drop.mp4", [ed])
    assert all("raw" in v for v in get("/recent")["videos"])
    assert get("/state")["page"] == f'{live.page_version(HTML, HTML.with_name("ask.js"), shortcuts.JS)}-{my_version()}', "the tab's reload key"
    # hide or trash a listed clip, remove an edit: only what the page listed, to the Trash (faked here), never a folder
    assert library.trash_cmd("/a b/x.mov", "Darwin")[-1] == "/a b/x.mov" and "item 1 of argv" in " ".join(library.trash_cmd("x", "Darwin"))
    assert library.trash_cmd("C:/x y.mp4", "Windows")[-1] == "C:/x y.mp4" and library.trash_cmd("/x", "Linux") == ["gio", "trash", "/x"]
    real_trash, binned = globals()["trash"], []
    globals()["trash"] = lambda p: (binned.append(Path(p).name), shutil.rmtree(p) if Path(p).is_dir() else Path(p).unlink()) and True
    try:
        desk = tmp / "Desktop"
        desk.mkdir(exist_ok=True)
        for n in ("keep.mov", "bye.mp4"):
            shutil.copyfile(vid, desk / n)
        post("/scanhome", {"on": True})
        names = lambda: [v["name"] for v in get("/recent")["videos"]]
        assert {"keep.mov", "bye.mp4"} <= set(names())
        assert post("/clip/hide", {"path": str(desk / "keep.mov")})["ok"] and "keep.mov" not in names() and (desk / "keep.mov").exists()
        assert post("/clip/trash", {"path": str(desk / "bye.mp4")})["ok"] and not (desk / "bye.mp4").exists() and "bye.mp4" not in names()
        for bad in ({"path": str(tmp / "home" / "state.json")}, {"path": str(desk)}, {"path": str(desk / "keep.mov")}, {}):
            try:   # not listed, a folder, hidden (no longer listed), nothing
                post("/clip/trash", bad)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 400, bad
        yv = root / "videos" / "yours.mp4"   # a clip in the library's videos/ ("Your videos"): hidden, never moved
        yv.parent.mkdir(exist_ok=True)
        shutil.copyfile(vid, yv)
        assert next(v for v in get("/recent")["videos"] if v["name"] == "yours.mp4")["where"] == "Your videos"
        assert post("/clip/hide", {"path": str(yv)})["ok"] and "yours.mp4" not in names() and yv.exists()
        hid = root / "edits" / "hide-me"
        hid.mkdir(parents=True)
        shutil.copyfile(vid, hid / "cut.mp4")
        assert str(hid.resolve()) in [v["dir"] for v in get("/library")["videos"]]
        assert post("/edit/rename", {"dir": str(hid), "name": "  My   first video "})["ok"]
        assert next(v for v in get("/library")["videos"] if v["dir"] == str(hid.resolve()))["name"] == "My first video"
        assert post("/edit/rename", {"dir": str(hid), "name": ""})["ok"]
        assert next(v for v in get("/library")["videos"] if v["dir"] == str(hid.resolve()))["name"] == "hide-me"
        # the sidebar's Stop on a video Claude is fixing from its review page: the round comes back, notes open again
        (hid / "review.json").write_text(json.dumps({"stage": "edit", "round": 1, "sent": True, "comments": [],
                                                     "events": [{"type": "send", "stage": "edit", "round": 1, "handled": False}]}),
                                         encoding="utf-8")
        assert next(v for v in get("/library")["videos"] if v["dir"] == str(hid.resolve()))["status"] == "making"
        assert post("/stop", {"edit": str(hid)})["stopped"]
        rv = json.loads((hid / "review.json").read_text(encoding="utf-8"))
        assert not rv["sent"] and rv["stopped"] and rv["events"][-1]["type"] == "stop", rv
        # Rules to review: a video whose learn panel waits lists first with its rule count; one stuck reading gets the learn job
        os.environ.setdefault("AI_EDITOR_CLAUDE", shutil.which("true") or "true")   # never the real Claude Code here
        rv["learn"] = {"state": "proposed", "rules": [{"rule": "a", "section": "cut"}, {"rule": "b", "section": "cut"}]}
        (hid / "review.json").write_text(json.dumps(rv), encoding="utf-8")
        assert get("/library")["to_review"] == [{"slug": "hide-me", "title": "hide-me", "count": 2,
                                                 "url": "/review?dir=" + quote(str(hid.resolve()))}], get("/library")["to_review"]
        rv["learn"] = {"state": "reading", "at": time.time() - 3600}
        (hid / "review.json").write_text(json.dumps(rv), encoding="utf-8")
        assert get("/library")["to_review"] == [] and json.loads((hid / "review.json").read_text(encoding="utf-8"))["learn"]["job"]
        for _ in range(200):   # the stub CLI posts nothing: the page says Claude could not read the notes
            if json.loads((hid / "review.json").read_text(encoding="utf-8"))["learn"]["state"] == "failed":
                break
            time.sleep(0.05)
        assert json.loads((hid / "review.json").read_text(encoding="utf-8"))["learn"]["state"] == "failed"
        # New style, From a video: a copy of the style that video used, named, listed at once
        fv = post("/style/from-video", {"dir": str(hid), "name": "From hide"})
        assert fv == {"ok": True, "id": "@own-from-hide", "name": "From hide"} and "@own-from-hide" in [c["id"] for c in get("/library")["styles"]], fv
        for bad, code in (({"dir": str(tmp), "name": "x"}, 404), ({"dir": str(hid), "name": " "}, 400)):
            try:
                post("/style/from-video", bad)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == code, (bad, e.code)
        try:
            post("/stop", {"edit": str(tmp)})
            raise AssertionError("a folder that is not a video")
        except urllib.error.HTTPError as e:
            assert e.code == 400
        for bad in ({"dir": str(tmp), "name": "x"}, {"dir": str(hid), "name": "x" * 81}):
            try:
                post("/edit/rename", bad)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 400, bad
        assert post("/edit/hide", {"dir": str(hid)})["ok"] and (hid / "cut.mp4").exists() and str(hid.resolve()) not in [v["dir"] for v in get("/library")["videos"]]
        gone = root / "edits" / "old-edit"
        gone.mkdir(parents=True)
        shutil.copyfile(vid, gone / "cut.mp4")
        assert post("/edit/trash", {"dir": str(gone)})["ok"] and not gone.exists() and binned == ["bye.mp4", "old-edit"]
        for bad in (str(tmp), str(root), str(root / "edits" / "nope")):
            try:
                post("/edit/trash", {"dir": bad})
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 400, bad
        post("/scanhome", {"on": False})
    finally:
        globals()["trash"] = real_trash
    # studio: the publishing package. A finished video's page reads it, the user picks a title, and an own-footage edit
    # that just finished gets one job (never two, never for a video that has a kit, never with the switch off)
    pe = Path(read()["root"]) / "edits" / "pub-test"
    (pe / "exports").mkdir(parents=True)
    (pe / "render.mp4").write_bytes(b"x")
    save(pe / "review.json", {"folder": str(pe), "name": "Pub test", "comments": [], "events": [], "stage": "edit", "round": 1})
    assert pe.resolve() in [Path(x).resolve() for x in library.edit_dirs()], "the test video is not in the library"
    q0 = "/studio/publish?dir=" + quote(str(pe))
    st0 = get(q0)
    assert st0["ok"] and not st0["has"] and st0["video"] and st0["auto"] is True and not st0["running"] and st0["gaps"]["titles"], st0
    was_cf, pubs = globals()["claude_for"], []
    globals()["claude_for"] = pubs.append
    n0 = len(pubs)
    r = post("/job", {"type": "publish", "dir": str(pe)})
    assert r.get("id") and len(pubs) == n0 + 1 and get(q0)["running"], r
    assert post("/job", {"type": "publish", "dir": str(pe)}).get("running") and len(pubs) == n0 + 1      # not twice
    assert job_line(next(j for j in read()["jobs"] if j["id"] == r["id"]), read()["root"]).startswith(f"JOB publish edit={pe.resolve()} root=")
    update(lambda d: [j.update(state="done", finished=time.time()) for j in d["jobs"] if j["type"] == "publish"])
    # studio: YouTube. The user's own client, a sign-in that only its one-time state lets back in, an upload only when connected
    y0 = get("/studio/youtube")
    assert y0["ok"] and not y0["client"] and not y0["connected"] and y0["categories"][0] == ["27", "Education"], y0
    assert post("/studio/youtube", {"client": {"id": "nope", "secret": "x"}})["msg"].startswith("That is not a client ID")
    assert post("/studio/youtube", {"client": {"id": "123456-abcdef.apps.googleusercontent.com", "secret": "GOCSPX-" + "a" * 28}})["client"]
    yc = post("/studio/youtube", {"connect": True, "quiet": True})
    assert yc["started"] and "accounts.google.com" in yc["url"] and "%2Fstudio%2Fyoutube%2Fcallback" in yc["url"], yc
    for bad in ("/studio/youtube/callback?state=nope&code=x", "/studio/youtube/callback"):
        try:
            urllib.request.urlopen(base + bad, timeout=10)   # no cookie, no token: only a known state gets in
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 403 and b"no longer open" in e.read(), bad
    yst = parse_qs(urlsplit(yc["url"]).query)["state"][0]
    back = urllib.request.urlopen(base + f"/studio/youtube/callback?state={yst}&error=access_denied", timeout=10).read()
    assert b"YouTube was not connected" in back and b"access_denied" in back and not get("/studio/youtube")["connected"]
    yp = get("/studio/youtube?dir=" + quote(str(pe)))
    assert yp["plan"]["name"] and yp["up"] is None and yp["record"] is None, yp
    yu = post("/studio/youtube", {"upload": {"dir": str(pe)}})
    assert yu["ok"] is False and "not connected" in yu["msg"], yu
    ran = []
    studio_youtube_upload(pe.resolve(), {"privacy": "unlisted"}, run=lambda d, *a, progress=None: (progress(sent=5, total=5, step="Uploading the video"), ran.append(a)))
    for _ in range(50):
        if (_YT_UP.get(str(pe.resolve())) or {}).get("state") == "done":
            break
        time.sleep(0.05)
    assert ran and ran[0][0] == "unlisted" and get("/studio/youtube?dir=" + quote(str(pe)))["up"]["state"] == "done"
    assert post("/studio/youtube", {"clear": str(pe)})["ok"] and get("/studio/youtube?dir=" + quote(str(pe)))["up"] is None
    assert not post("/studio/youtube", {"disconnect": True, "forget": True})["client"]
    # studio: the Radar page. Empty until refreshed; a refresh runs in the background; one item is kept and let go
    r0 = get("/studio/radar")
    assert r0["ok"] and not r0["running"] and r0["rows"] == [] and r0["at"] == 0, r0
    rmod = studio_radar_mod()
    rrow = {"id": "gh:maker/shot-cards", "kind": "repo", "topic": "motion", "name": "maker/shot-cards", "what": "Shot recipes for video", "url": "https://github.com/maker/shot-cards",
            "n": 90, "unit": "stars", "licence": "MIT", "use": "Free to use", "born": "2026-12-01", "new": False}
    studio_radar_refresh(run=lambda force=False, say=None: (say("Asking GitHub"), rmod.save({**rmod.load(), "at": 5, "rows": [rrow]})))
    for _ in range(50):
        if _RADAR["state"] == "done":
            break
        time.sleep(0.05)
    r1 = get("/studio/radar")
    assert r1["at"] == 5 and r1["rows"][0]["name"] == "maker/shot-cards" and not r1["rows"][0]["kept"] and not r1["running"], r1
    assert post("/studio/radar", {"keep": "gh:maker/shot-cards"})["rows"][0]["kept"] and "no longer" in post("/studio/radar", {"keep": "gh:no/one"})["msg"]
    assert not post("/studio/radar", {"drop": "gh:maker/shot-cards"})["rows"][0]["kept"]
    # studio: the Trends page. No key, no search; with one, a search runs in the background and a found video becomes a topic
    t0 = get("/studio/trends")
    assert t0["ok"] and not t0["key"] and not t0["running"] and t0["result"] is None and t0["regions"]["US"], t0
    assert "YouTube key" in post("/studio/trends", {"find": {"q": "old lighthouses"}})["msg"]
    keys.save("youtube", "AIza" + "y" * 30)
    assert get("/studio/trends")["key"] and "subject" in post("/studio/trends", {"find": {"q": " "}})["msg"]
    trow = {"id": "abcdefghijk", "title": "Why this lighthouse was built on a rock nobody could land on, and who paid for it in the end", "channel": "Sea Stories",
            "views": 2400000, "times": 8.0, "usual": 300000, "secs": 600, "days": 9, "per_day": 266667}
    seen_k = []
    studio_trends_find({"q": "old lighthouses", "days": 30}, run=lambda q, days, kind, region, k=None, fresh=False, say=None: (say("Searching YouTube"), seen_k.append(k), {"q": q, "days": days, "kind": kind, "region": region, "at": 1, "units": 104, "rows": [dict(trow)]})[-1])
    for _ in range(50):
        if _TRENDS["state"] == "done":
            break
        time.sleep(0.05)
    t1 = get("/studio/trends")
    assert seen_k == ["AIza" + "y" * 30] and t1["result"]["rows"][0]["id"] == "abcdefghijk" and not t1["running"] and "AIza" not in json.dumps(t1), t1
    t2 = post("/studio/trends", {"topic": "abcdefghijk"})
    ct = get("/studio/channel")["topics"]
    assert not t2["msg"] and t2["result"]["rows"][0]["kept"] and len(ct) == 1 and len(ct[0]["title"]) <= 70 and "2.4M views, 8x its usual" in ct[0]["seen"][0], (t2, ct)
    assert "backlog already has" in post("/studio/trends", {"topic": "abcdefghijk"})["msg"] and "no longer" in post("/studio/trends", {"topic": "zzz"})["msg"]
    post("/studio/channel", {"drop": ct[0]["id"]})
    keys.remove("youtube")
    Path(studio_channel_mod().file_of(library.path())).unlink(missing_ok=True)
    _TRENDS.update(state=None, result=None)
    # studio: the Channel page. A profile field, a topic of the user's own, a lesson; Find topics is one JOB channel
    c0 = get("/studio/channel")
    assert c0["ok"] and not c0["has"] and not c0["running"] and c0["gaps"] and c0["topics"] == [], c0
    c1 = post("/studio/channel", {"set": {"name": "Lens and Light", "nope": "x"}})
    assert c1["profile"]["name"] == "Lens and Light" and c1["has"] and "nope" not in c1["profile"], c1
    assert post("/studio/channel", {"add": {"title": "Fog"}})["msg"].startswith("A working title")
    c2 = post("/studio/channel", {"add": {"title": "Why foghorns sound so low"}})
    assert not c2["msg"] and [t["title"] for t in c2["topics"]] == ["Why foghorns sound so low"] and c2["topics"][0]["state"] == "idea", c2
    assert post("/studio/channel", {"note": "Titles with a number tested better than questions"})["notes"] and post("/studio/channel", {"unnote": 0})["notes"] == []
    assert post("/studio/channel", {"drop": c2["topics"][0]["id"]})["topics"] == []
    rc = post("/job", {"type": "channel"})
    assert rc.get("id") and get("/studio/channel")["running"] and post("/job", {"type": "channel"}).get("running"), rc
    assert job_line(next(j for j in read()["jobs"] if j["id"] == rc["id"]), read()["root"]).startswith("JOB channel want=topics root=")
    update(lambda d: [j.update(state="done", finished=time.time()) for j in d["jobs"] if j["type"] == "channel"])
    save(pe / "kit.json", {"titles": ["How a lighthouse lens works", "Why one small lamp reaches 30 km", "The lens that saved ships"],
                           "title": "How a lighthouse lens works", "description": "One line.\nA second line.\nWhat it covers.",
                           "tags": ["lighthouse", "fresnel lens", "optics", "ships", "history"], "pinned": "Have you been inside one?"})
    st1 = post("/studio/publish", {"dir": str(pe), "title": "The lens that saved ships"})
    assert st1["title"] == "The lens that saved ships" and st1["has"] and "What it covers." in st1["description"], st1
    assert "## Title\nThe lens that saved ships" in (pe / "exports" / "publish.md").read_text(encoding="utf-8")
    try:
        post("/studio/publish", {"dir": str(pe), "title": "Not one of them"})
        raise AssertionError("a title that is not the video's was taken")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert next(v for v in get("/library")["videos"] if v["dir"] == str(pe.resolve()) or v["dir"] == str(pe))["pack"] is True
    pa = Path(read()["root"]) / "edits" / "pub-auto"
    pa.mkdir()
    (pa / "final.mp4").write_bytes(b"x")
    update(lambda d: queue(d, "video", {"edit": str(pa), "as": "mine"}).update(state="done", finished=time.time()))
    update(lambda d: queue(d, "video", {"edit": str(pe), "as": "mine"}).update(state="done", finished=time.time()))      # has a kit: left alone
    update(lambda d: queue(d, "video", {"edit": str(pa.with_name("gone")), "as": "mine"}).update(state="done", finished=time.time()))
    assert post("/studio/publish", {"auto": False}) == {"ok": True, "auto": False} and studio_autopublish(force=True, launch=pubs.append) == []
    assert post("/studio/publish", {"auto": True})["auto"] is True
    assert get("/studio/publish?auto=1") == {"auto": True}
    got = studio_autopublish(force=True, launch=pubs.append)
    assert len(got) == 1 and next(j for j in read()["jobs"] if j["id"] == got[0])["args"]["edit"] == str(pa), got
    assert studio_autopublish(force=True, launch=pubs.append) == []      # one job a video
    update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if (j.get("args") or {}).get("edit") not in (str(pe), str(pa), str(pe.resolve()), str(pa.with_name("gone")))]))
    globals()["claude_for"] = was_cf
    shutil.rmtree(pe)
    shutil.rmtree(pa)

    # studio: the folder-access check answers at once while a listing is stuck, then says how it went
    def settle(want):
        for _ in range(150):
            if _ACCESS["state"] == want:
                return True
            time.sleep(0.02)
        return False
    gate = threading.Event()
    assert studio_access(again=True, listdir=lambda p: gate.wait(5))["state"] == "wait" and get("/studio/access")["state"] == "wait"
    gate.set()
    assert settle("ok") and get("/studio/access")["state"] == "ok"

    def no(p):
        raise PermissionError(1, "Operation not permitted")
    studio_access(again=True, listdir=no)
    assert settle("denied"), _ACCESS   # refused at once
    clock = [0.0]

    def slow(p):   # macOS gave up on an unanswered question: the error took a minute, so it is still a wait
        clock[0] += 60
        raise PermissionError(1, "Operation not permitted")
    assert studio_access(again=True, listdir=slow, now=lambda: clock[0])["state"] == "wait"
    time.sleep(0.1)
    assert _ACCESS["state"] == "wait" and "after 60" in _ACCESS["err"], _ACCESS
    studio_access(again=True, listdir=lambda p: [])
    assert settle("ok")
    _STUCK["x"] = time.time() - 10   # a video list that has not come back for ten seconds
    assert get("/studio/access")["state"] == "wait"
    _STUCK.clear()
    assert get("/studio/access")["state"] == "ok" and not _STUCK, _STUCK   # and the requests above all left the list
    # no stock photos: the old /demo/ path serves nothing; the plain tile is a real PNG
    assert plain_tile().read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for bad, code in (("/demo/person-1.jpg?t=" + tok, 404), ("/demo/person-1.jpg", 403)):
        try:
            urllib.request.urlopen(base + bad)
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == code, (bad, e.code)
    # a creator's card shows the creator: a bright frame of their top downloaded video (black first second skipped)
    (td / "video").mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", "color=black:size=320x568:duration=1.5", "-f", "lavfi",
                    "-i", "color=white:size=320x568:duration=4", "-filter_complex", "[0][1]concat=n=2:v=1", "-pix_fmt", "yuv420p",
                    str(td / "video" / "1.mp4")], check=True)   # "0" has no download: the next one in videos.json order
    fc = next(c for c in get("/library")["styles"] if c["id"] == "@sample.creator")["face"]
    m = library.meta(td / "face.jpg")
    assert fc.startswith("/style/face?id=%40sample.creator") and (m["w"], m["h"]) == (720, 1280), (fc, m)
    px = subprocess.run(["ffmpeg", "-v", "error", "-i", str(td / "face.jpg"), "-vf", "scale=4:4,format=gray", "-f", "rawvideo", "-"],
                        capture_output=True, check=True).stdout
    assert min(px) > 200, "the face frame is the bright one"
    assert urllib.request.urlopen(base + fc + "&t=" + tok).read()[:2] == b"\xff\xd8"
    # their account picture (fetch.py list's avatar.jpg) wins over the frame wherever the creator shows; gone, the frame is back
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", "color=red:size=720x1280", "-frames:v", "1",
                    str(td / "avatar.jpg")], check=True)
    fa = next(c for c in get("/library")["styles"] if c["id"] == "@sample.creator")["face"]
    assert fa.endswith("&a=1") and fa == face_of(root, "sample.creator"), fa
    assert urllib.request.urlopen(base + fa + "&t=" + tok).read() == (td / "avatar.jpg").read_bytes()
    (td / "avatar.jpg").unlink()
    fb = next(c for c in get("/library")["styles"] if c["id"] == "@sample.creator")["face"]
    assert "&a=1" not in fb and urllib.request.urlopen(base + fb + "&t=" + tok).read() == (td / "face.jpg").read_bytes(), fb
    # a style's own preview image: an image (or a clip's frame) cropped to 720x1280 in the style's folder
    img = tmp / "pick.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:size=400x300", "-frames:v", "1", str(img)], check=True)

    def put_cover(sid, data, ctype):
        return json.loads(urllib.request.urlopen(urllib.request.Request(
            base + "/style/cover?id=" + quote(sid) + "&t=" + tok, data, {"Content-Type": ctype}, method="POST")).read())
    for sid, f in (("@sample.creator", td / "cover.jpg"), ("mine", root / "my-style" / "cover.jpg")):
        r = put_cover(sid, img.read_bytes(), "image/png")
        m = library.meta(f)
        assert r["ok"] and r["cover"].startswith("/style/cover?id=") and (m["w"], m["h"]) == (720, 1280), (r, m)
        assert next(c for c in get("/library")["styles"] if c["id"] == sid)["cover"] == r["cover"] == get("/style?id=" + quote(sid))["cover"]
        assert urllib.request.urlopen(base + r["cover"] + "&t=" + tok).read()[:2] == b"\xff\xd8"
    for data, ctype in ((b"not an image", "image/png"), (img.read_bytes(), "text/plain")):
        try:
            put_cover("@sample.creator", data, ctype)
            raise AssertionError(ctype)
        except urllib.error.HTTPError as e:
            assert e.code == 400
    assert post("/style/cover/remove", {"id": "mine"})["ok"] and get("/style?id=mine")["cover"] is None
    # naming My style right away: empty falls back to the suggestion; the skill moves and its description
    # (what Claude matches on) carries the new name; keeping "My style" on purpose is a name too
    pg = post("/style/rename", {"id": "mine", "name": "  "})
    assert pg["name"] == "Like @sample.creator" and pg["named"] and pg["skill"]["name"] == "like-sample-creator", pg["name"]
    t = (tmp / "skills" / "like-sample-creator" / "SKILL.md").read_text(encoding="utf-8")
    assert t.startswith("---\nname: like-sample-creator\n") and '"/like-sample-creator"' in t and "# Like @sample.creator\n" in t, t[:600]
    assert not (tmp / "skills" / "my-style").exists() and "Like @sample.creator (/like-sample-creator)" in \
        (tmp / "skills" / "edit-like-sample-creator" / "SKILL.md").read_text(encoding="utf-8"), "the other styles' Not for names it"
    assert get("/library")["styles"][0]["name"] == "Like @sample.creator" and get("/style?id=mine")["named"]
    pg = post("/style/rename", {"id": "mine", "name": "My style"})
    assert pg["name"] == "My style" and pg["named"] and pg["skill"]["name"] == "my-style" and (tmp / "skills" / "my-style" / "SKILL.md").exists()
    # rename from the page: the name and the skill; a taken name or bad characters are refused in plain words
    pg = post("/style/rename", {"id": "@sample.creator", "name": "Fast cuts"})
    assert pg["name"] == "Fast cuts" and pg["skill"]["name"] == "fast-cuts" and pg["skill"]["exists"], pg["skill"]
    assert (tmp / "skills" / "fast-cuts" / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: fast-cuts\n")
    assert next(c for c in get("/library")["styles"] if c["id"] == "@sample.creator")["name"] == "Fast cuts"
    assert handle_name("sample.creator") == "Fast cuts" and handle_name("links-01011200") == "New format"   # jobs and questions
    for bad in ("my style", "a/b", "x"):
        try:
            post("/style/rename", {"id": "@sample.creator", "name": bad})
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 400 and json.loads(e.read())["error"], bad
    assert post("/style/usefor", {"id": "@sample.creator", "text": "talking-head reels about AI tools"})["use_for"] == "talking-head reels about AI tools"
    assert "Use for: talking-head reels about AI tools." in (tmp / "skills" / "fast-cuts" / "SKILL.md").read_text(encoding="utf-8")
    # delete a studied creator's style: its picks, style.json, skill and profile entry go; the measured videos
    # stay unless asked; deleting again is a no-op; My style and anything that is not a handle are refused
    cts = root / "creator-teardowns"
    for f in ("gone.creator/style.json", "gone.creator/videos.json", "gone.creator-mine/style.json"):
        (cts / f).parent.mkdir(exist_ok=True)
        (cts / f).write_text("{}", encoding="utf-8")
    gsk = tmp / "skills" / "edit-like-gone-creator"
    gsk.mkdir(parents=True)
    (gsk / "SKILL.md").write_text("x", encoding="utf-8")
    pf = tmp / "home" / "profile.json"
    pf.write_text(json.dumps({"creators": [{"handle": "gone.creator"}, {"handle": "sample.creator"}]}), encoding="utf-8")
    assert get("/style?id=@gone.creator")["delete_note"].startswith("My style started from @gone.creator.")
    r = post("/style/delete", {"id": "@gone.creator"})
    assert r["ok"] and not gsk.exists() and not (cts / "gone.creator-mine").exists() and not (cts / "gone.creator/style.json").exists(), r
    assert (cts / "gone.creator/videos.json").exists(), "measured videos kept"
    assert "@gone.creator" not in [c["id"] for c in get("/library")["styles"]]
    assert json.loads(pf.read_text(encoding="utf-8"))["creators"] == [{"handle": "sample.creator"}]
    assert post("/style/delete", {"id": "@gone.creator"})["removed"] == []
    post("/style/delete", {"id": "@gone.creator", "measured": True})
    assert not (cts / "gone.creator").exists() and td.exists() and (root / "my-style").exists()
    for bad in ("mine", "@../work", "@a/b", "sample.creator", "@sample.creator-mine", "@sample-card-edit", ""):
        try:
            post("/style/delete", {"id": bad})
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 400, bad
    # the sample style cannot be deleted (above), stays listed with its file, and is pickable for a video
    assert (cts / "sample-card-edit" / "style.json").is_file() and "@sample-card-edit" in [c["id"] for c in get("/library")["styles"]]
    assert get("/style?id=@sample-card-edit")["sample"]
    post("/job", {"type": "video", "path": str(vid), "as": "@sample-card-edit", "aspect": "9:16"})
    _w = out(cmd_wait, 0.01); assert " as=@sample-card-edit aspect=9:16 " in _w, _w
    # folders: create, move an edit and a style in, rename, delete (items go back to All, files untouched); bad ids refused
    reels = post("/folder/create", {"kind": "videos", "name": "  Reels  "})["id"]
    assert get("/library")["folders"]["videos"]["folders"] == [{"id": reels, "name": "Reels"}]
    edir = get("/library")["videos"][0]["dir"]
    assert post("/folder/move", {"kind": "videos", "item": edir, "folder": reels})["ok"]
    assert get("/library")["folders"]["videos"]["items"] == {edir: reels}
    sf = post("/folder/create", {"kind": "styles", "name": "Fast"})["id"]
    post("/folder/move", {"kind": "styles", "item": "@sample.creator", "folder": sf})
    assert post("/folder/rename", {"kind": "videos", "id": reels, "name": "Shorts"})["folders"]["videos"]["folders"][0]["name"] == "Shorts"
    for path_, bad in (("/folder/create", {"kind": "videos", "name": "shorts"}), ("/folder/create", {"kind": "videos", "name": " "}),
                       ("/folder/create", {"kind": "videos", "name": "x" * 41}), ("/folder/create", {"kind": "nope", "name": "a"}),
                       ("/folder/rename", {"kind": "videos", "id": "nope", "name": "a"}), ("/folder/delete", {"kind": "videos", "id": "nope"}),
                       ("/folder/move", {"kind": "videos", "item": str(tmp), "folder": reels}), ("/folder/move", {"kind": "videos", "item": edir, "folder": "nope"}),
                       ("/folder/move", {"kind": "styles", "item": "@nobody", "folder": sf})):
        try:
            post(path_, bad)
            raise AssertionError(bad)
        except urllib.error.HTTPError as e:
            assert e.code == 400, bad
    post("/folder/delete", {"kind": "videos", "id": reels})
    f = get("/library")["folders"]
    assert f["videos"] == {"folders": [], "items": {}} and Path(edir).is_dir() and edir in [v["dir"] for v in get("/library")["videos"]]
    assert f["styles"]["items"] == {"@sample.creator": sf}
    post("/folder/move", {"kind": "styles", "item": "@sample.creator", "folder": None})
    assert get("/library")["folders"]["styles"]["items"] == {}
    # My style can't be deleted, only reset: feedback rules, taste.json and taste.md go, the style stays
    assert json.loads((tmp / "home" / "taste.json").read_text(encoding="utf-8")), "set above: zoom.per_min 0"
    assert post("/style/reset-all", {})["ok"]
    assert json.loads((tmp / "home" / "taste.json").read_text(encoding="utf-8")) == {} and get("/style?id=mine")["rules"] == []
    assert "No zooms" not in (tmp / "skills" / "my-style" / "SKILL.md").read_text(encoding="utf-8")
    assert "mine" in [c["id"] for c in get("/library")["styles"]]
    # updates: the version on GitHub (faked here) against plugin.json; Update queues one JOB line
    t0 = time.time()
    while not get("/state")["update"]["latest"] and time.time() - t0 < 5:
        time.sleep(0.05)
    u = get("/state")["update"]
    assert u["newer"] and u["latest"] == "99.0.0" and u["installed"] == json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["version"], u
    assert u["notes"] == ["Dark mode in the window"] and vtuple("2.10.0") > vtuple("2.9.1")
    # a new version installs itself: only while nothing is being made, one try per version, never a checkout, a fork or switched off
    fresh, tried = {"newer": True, "latest": "99.0.0", "dev": False, "fork": False}, []

    def try_auto(d, u=fresh):
        _UPD.pop("auto_at", None)
        return real_auto(d, u, start=tried.append)
    update(lambda d: d.pop("auto_tried", None))
    assert not any([try_auto({"auto_update": False}), try_auto({}, {**fresh, "dev": True}), try_auto({}, {**fresh, "fork": True}),
                    try_auto({}, {**fresh, "newer": False}), try_auto({"jobs": [{"state": "taken"}]}), try_auto({"auto_tried": "99.0.0"})]) and not tried
    import review as rv
    keep = library.entries, rv.claude_state
    library.entries, rv.claude_state = (lambda: [{"dir": "x"}]), (lambda f: {"state": "working"})
    assert not try_auto({}) and not tried, "a video's Claude is working"
    library.entries, rv.claude_state = keep[0], (lambda f: {"state": "open"})
    assert try_auto({}) and tried == ["update"] and read()["auto_tried"] == "99.0.0"
    assert not real_auto({}, fresh, start=tried.append) and tried == ["update"], "the library is read once a minute at most"
    rv.claude_state = keep[1]
    update(lambda d: d.pop("auto_tried", None))
    post("/update/auto", {"on": False})
    assert get("/state")["auto_update"] is False
    post("/update/auto", {"on": True})
    assert get("/state")["auto_update"] is True
    # the support popup: Not now waits 30 days, a donation 180, Don't ask again for good
    post("/support", {"act": "later"})
    sp = get("/state")["support"]
    assert 29 * 86400 < sp["until"] - time.time() < 31 * 86400 and sp["last"] == "later", sp
    post("/support", {"act": "gave"})
    assert 179 * 86400 < get("/state")["support"]["until"] - time.time() < 181 * 86400
    post("/support", {"act": "never"})
    assert get("/state")["support"]["never"] is True
    try:
        post("/support", {"act": "spam"})
        raise AssertionError("an unknown act")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    update(lambda d: d.pop("support", None))
    # Update runs in the window itself (no Claude): a fork is refused (the update skill merges it with the user); any
    # other install runs update.py window, shows its steps, keeps the new version and restarts from its folder
    real_info = update_info
    globals()["update_info"] = lambda: {**real_info(), "fork": True}
    try:
        post("/job", {"type": "update"})
        raise AssertionError("a fork must not update from the button")
    except urllib.error.HTTPError as e:
        assert e.code == 409
    globals()["update_info"] = real_info
    real_update, real_restart, restarted = UPDATE, globals()["restart_on"], []
    fake = tmp / "fake_update.py"
    fake.write_text("print('STEP Getting the list of new versions', flush=True)\nprint('STEP Updating ai-editor', flush=True)\n"
                    f"print('VERSION 99.0.0')\nprint('PATH {(tmp / 'v99').as_posix()}')\nprint('Updated. Type /reload-plugins.')\n", encoding="utf-8")
    globals().update(UPDATE=fake, restart_on=lambda p: restarted.append(p))
    try:
        update(lambda d: d["jobs"].append({"id": "update-old", "type": "update", "args": {}, "state": "taken", "owner": "sess-gone",
                                           "at": now(), "steps": [], "result": {}}))
        update(drop_modal_runs)   # a server start closes an Update a Claude session took and never finished
        assert next(j for j in read()["jobs"] if j["id"] == "update-old")["state"] == "failed"
        j = start_modal("update")
        assert start_modal("update")["id"] == j["id"] or latest(read(), "update")["state"] == "done", "one at a time"
        for _ in range(100):
            if latest(read(), "update")["state"] == "done":
                break
            time.sleep(0.05)
        j = latest(read(), "update")
        assert j["state"] == "done" and j["owner"] == "home" and j["result"] == {"version": "99.0.0", "path": (tmp / "v99").as_posix()}, j
        assert [s["text"] for s in j["steps"]] == ["Getting the list of new versions", "Updating ai-editor"] and restarted == [(tmp / "v99").as_posix()]
        assert not any(x["type"] == "update" and x["state"] == "queued" for x in read()["jobs"]), "nothing queued for Claude"
        assert read()["just_updated"]["version"] == "99.0.0" and read()["just_updated"]["notes"] == ["Dark mode in the window"], "What's new survives the restart"
    finally:
        globals().update(UPDATE=real_update, restart_on=real_restart)
        update(lambda d: d.__setitem__("jobs", [j for j in d["jobs"] if j["type"] != "update"]))
    assert restart_on(str(tmp / "no-such-version")) is False and restart_on(None) is False
    # clear working files: counted first, then deleted; the cut, the render and review.json stay
    (other / "chunks").mkdir()
    (other / "chunks" / "chunk-0.mkv").write_bytes(b"x" * 2000)
    shutil.copyfile(vid, other / "cut.mp4")
    c = post("/clean", {})
    assert c["files"] == 1 and c["bytes"] == 2000 and not c["deleted"] and (other / "chunks" / "chunk-0.mkv").exists()
    c = post("/clean", {"yes": True})
    assert c["deleted"] and not (other / "chunks").exists()
    assert (other / "cut.mp4").exists() and (other / "review.json").exists() and vid.exists()
    assert get("/disk")["library"] > 0
    assert urllib.request.urlopen(base + "/media?p=" + quote(str(other / "cut.mp4")) + "&t=" + tok).read() == vid.read_bytes()
    try:
        urllib.request.urlopen(base + "/media?p=" + quote(str(vid)) + "&t=" + tok)
        raise AssertionError("served a file outside the library's videos")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    assert get("/library")["custom"] == str(custom.path(False)) and not custom.path(False).exists()   # made on first open
    try:   # Show in Finder only opens the library or one of its videos
        post("/reveal", {"dir": str(tmp)})
        raise AssertionError("revealed a folder outside the library")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    for pr in _spawned:
        pr.terminate()
        pr.wait()
    srv.shutdown()
    srv.server_close()

    # same address every time: the fixed port (the next one when taken, then remembered) and a stable token
    import socket
    global PORT
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        PORT = sk.getsockname()[1]
    (home() / ".server").unlink()
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", PORT))
        busy.listen()
        s1, u1 = serve(root, open_browser=False)
    assert s1.server_address[1] != PORT and read()["port"] == s1.server_address[1], (PORT, s1.server_address)
    s1.server_close()
    s2, u2 = serve(tmp / "Desktop", open_browser=False)   # started from another folder: same address
    assert u2 == u1 and u1.split("?t=")[1] == (home() / "token").read_text(encoding="utf-8").strip()
    if os.name != "nt":
        assert (home() / "token").stat().st_mode & 0o777 == 0o600
    s2.server_close()
    # the Claude page: only videos that had a Claude; an edit outside the library is refused
    assert claude_act(str(tmp / "elsewhere"), "stop") == (False, "That video is not in your library.")
    ed = Path(library.entries()[0]["dir"])
    (ed / "review").mkdir(exist_ok=True)
    (ed / "review" / ".claude").write_text(json.dumps({"pid": 999999}), encoding="utf-8")
    cl = [c for c in claudes() if c["dir"] == str(ed)]
    assert cl and cl[0]["state"] == "off" and cl[0]["last"], cl
    assert claude_act(str(ed), "stop") == (False, "That Claude was not running.") and claude_act(str(ed), "jump")[0] is False
    # fork: an interrupted build is started again twice, told to resume, then marked failed; a live session is left alone
    old = time.time() - 600
    mk = lambda i, **k: {"id": i, "type": "longvideo", "args": {"edit": "e", "brief": "b", "aspect": "16:9"}, "state": "taken", "owner": "s", "u": old, "steps": [], "result": {}, **k}   # noqa: E731
    update(lambda d: d["jobs"].extend([mk("lv-dead", claude={"screen": "1.cooked-1-1"}), mk("lv-live", claude={"screen": "2.cooked-2-2"}),
                                       mk("lv-new", u=time.time()), mk("lv-third", revived=2)]))
    started = []
    assert studio_bundled("/Applications/Framewise.app/Contents/Resources/plugins/ai-editor/lib/ai_editor/home.py") and not studio_bundled(), "the app is not updated by the original's updater"
    assert studio_revive() == []                                              # the self-check never restarts anything by itself
    assert studio_revive(True, started.append, {"2.cooked-2-2"}) == ["lv-dead"] and started == ["lv-dead"]
    by = {j["id"]: j for j in read()["jobs"]}
    assert by["lv-dead"]["state"] == "queued" and by["lv-dead"]["revived"] == 1 and "owner" not in by["lv-dead"] and "RESUME:" in job_line(by["lv-dead"], "r")
    assert by["lv-live"]["state"] == "taken" and by["lv-new"]["state"] == "taken" and "RESUME" not in job_line(by["lv-live"], "r")
    assert studio_revive(True, started.append, set()) == ["lv-live"]            # nothing running at all: every old one is picked up
    by = {j["id"]: j for j in read()["jobs"]}
    assert by["lv-third"]["state"] == "failed" and "three times" in by["lv-third"]["error"] and by["lv-new"]["state"] == "taken"
    shutil.rmtree(tmp, ignore_errors=True)
    print("home demo ok")


def main():
    if sys.argv[1:2] == ["demo"]:
        return demo()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("serve")
    s.add_argument("--root", help="the folder creator-teardowns/ and edits/ live in (default: the library)")
    s.add_argument("--port", type=int, help=f"default {PORT}, or the port it had last time")
    s.add_argument("--no-open", action="store_true")
    s = sp.add_parser("wait")
    s.add_argument("--job", help="take this job only (the page opened a new Claude for it)")
    s = sp.add_parser("status")
    s.add_argument("job", choices=JOBS)
    s.add_argument("--step")
    s.add_argument("--detail")
    s.add_argument("--progress", type=float)
    s.add_argument("--result", help="JSON, or @file.json")
    s.add_argument("--done", action="store_true")
    s.add_argument("--failed", help="a plain sentence for the page")
    s.add_argument("--if-active", action="store_true", help="only onto a taken job, never taking one (progress.py)")
    s.add_argument("--key", help="with --if-active: the edit folder or handle the job is for")
    s = sp.add_parser("chain")
    s.add_argument("style", help="mine, @handle or @own-...")
    s.add_argument("skill")
    s.add_argument("--at", choices=("before", "after"))
    s.add_argument("--off", action="store_true")
    a = ap.parse_args()
    if a.cmd == "chain":
        sp_, _, _ = style_of(read()["root"], a.style)
        xs = _taste()[1].set_chain_skill(sp_, a.skill, None if a.off else a.at or "after")
        print("What runs: " + (", ".join(f"/{x['skill']} ({x['at']} the edit)" for x in xs) or "no added skills"))
        return
    if a.cmd == "serve":
        srv, url = serve(a.root, a.port, open_browser=not a.no_open)
        print(url, flush=True)
        if srv:
            threading.Thread(target=live.reexec_on_change, args=(srv,), daemon=True).start()   # newest code, same port
            try:
                srv.serve_forever()
            except KeyboardInterrupt:
                pass
        else:
            print("already serving" + ("" if a.no_open else "; opened it"))
    elif a.cmd == "wait":
        cmd_wait(job=a.job)
    elif a.cmd == "status":
        sys.exit(cmd_status(a))


if __name__ == "__main__":
    main()
