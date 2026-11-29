#!/usr/bin/env python3
"""AI-generated shots through Muapi (muapi.ai), one key for many video models (Seedance, Kling, Veo, Wan).

The user connects their own Muapi key in Settings; every generation is charged to their balance there. This file
knows three things: which model to use for a quality (`pick`), what a shot will cost before it is made (`estimate`,
a free call that needs no key), and how to make it (`generate`: submit, wait, download).

The request shapes were read from the MIT-licensed Open Generative AI studio (github.com/Anil-matcha/
Open-Generative-AI, packages/studio/src/muapi.js): POST /api/v1/<model>, then GET /api/v1/predictions/<id>/result.
No code of theirs is copied.

  genshot.py models            the models each quality uses and what a 5 s shot costs today
  genshot.py demo              self-check with a stand-in server, no network, nothing spent
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://api.muapi.ai"
UA = "framewise"
HOME = Path(os.environ.get("AI_EDITOR_HOME") or Path.home() / ".ai-video-editor")
CACHE_S = 24 * 3600
MAX_BYTES = 300 * 1024 * 1024      # a generated clip larger than this is refused
MAX_COST = 3.0                     # dollars: one shot priced above this is never sent
# Each quality's models, best first; the first one the catalogue still lists is used.
TIERS = {"draft": ("seedance-pro-t2v-fast", "wan2.2-5b-fast-t2v", "hunyuan-fast-text-to-video"),
         "good": ("seedance-pro-t2v", "seedance-v1.5-pro-t2v-fast", "wan2.7-text-to-video", "seedance-pro-t2v-fast"),
         "best": ("veo3.1-fast-text-to-video", "kling-v3.0-standard-text-to-video", "seedance-pro-t2v")}
# How the camera moves, in the words video models follow. A shot's "camera" names one; with none, the prompt's own
# words decide.
CAMERA = {"static": "Locked-off camera on a tripod, no camera movement.",
          "push": "Slow, steady dolly push in toward the subject.",
          "pull": "Slow dolly pull back, revealing the surroundings.",
          "orbit": "Smooth slow orbit around the subject, the subject kept in the centre.",
          "track": "Tracking shot moving alongside the subject at its speed.",
          "crane": "Crane shot rising slowly from low to high.",
          "drone": "High aerial drone shot gliding slowly forward.",
          "handheld": "Handheld camera with a slight natural sway, documentary feel.",
          "macro": "Extreme close-up macro shot, shallow depth of field, slow drift."}
OK = ("completed", "succeeded", "success", "done")
BAD = ("failed", "error", "cancelled", "canceled")


def call(path, key=None, body=None, timeout=60):
    """One JSON request to Muapi. `path` starts with /. Raises urllib.error.HTTPError with the server's status."""
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"User-Agent": UA, "Content-Type": "application/json", **({"x-api-key": key} if key else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def catalogue(fresh=False):
    """Muapi's public model list (name, price, the fields each model takes), kept for a day on this computer."""
    f = HOME / "muapi-models.json"
    try:
        if not fresh and time.time() - f.stat().st_mtime < CACHE_S:
            return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        models = [m for m in call("/api/v1/models").get("models") or [] if m.get("category") == "Text to Video"
                  and m.get("is_enabled") and not m.get("is_coming_soon") and "spicy" not in str(m.get("endpoint_url"))]
        slim = {m["endpoint_url"]: {"cost": m.get("cost"), "fields": m.get("input_fields") or []} for m in models if m.get("endpoint_url")}
        if slim:
            HOME.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(slim), encoding="utf-8")
            return slim
    except (urllib.error.URLError, OSError, ValueError):
        pass
    try:
        return json.loads(f.read_text(encoding="utf-8"))      # an older copy is better than none
    except (OSError, ValueError):
        return {}


def pick(quality="good", cat=None):
    """(model id, its fields) for a quality, from what the catalogue lists today. None when nothing fits."""
    cat = catalogue() if cat is None else cat
    for m in TIERS.get(quality) or TIERS["good"]:
        if m in cat:
            return m, cat[m]["fields"]
    return None


def payload(fields, prompt, wide=True, seconds=5, camera=""):
    """The request for one shot: only the fields this model takes. No sound is asked for; the film has its own."""
    text = (str(prompt).strip() + " " + CAMERA.get(str(camera).lower(), "")).strip()[:1500]
    want = {"prompt": text, "aspect_ratio": "16:9" if wide else "9:16", "duration": int(seconds), "resolution": "720p",
            "generate_audio": False, "audio": False, "enable_audio": False, "generate_audio_switch": False, "bgm": False,
            "camera_fixed": str(camera).lower() == "static"}
    return {k: v for k, v in want.items() if k == "prompt" or k in fields}


def estimate(model, body):
    """What Muapi will charge for this exact request, in dollars. Free, no key. None when it would not say."""
    for b in (body, {k: body[k] for k in ("prompt", "aspect_ratio") if k in body}):
        try:
            c = call(f"/api/v1/models/{urllib.parse.quote(model, safe='')}/estimate-cost", None, b, 30).get("cost")
            if isinstance(c, (int, float)) and c >= 0:
                return float(c)
        except (urllib.error.URLError, OSError, ValueError):
            continue
    return None


def balance(key):
    """The dollars left on the user's Muapi account, or None when the answer has no number we recognise."""
    try:
        d = call("/api/v1/account/balance", key, None, 20)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    for k in ("balance", "credits", "available_balance", "amount"):
        if isinstance(d.get(k), (int, float)):
            return float(d[k])
    return None


def save(url, out):
    """Downloads the finished clip: https only, not from this computer or a private network, and not past MAX_BYTES."""
    u = urllib.parse.urlparse(str(url))
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or host == "localhost" or host.endswith((".local", ".internal")) or host.replace(".", "").isdigit() or ":" in host:
        raise RuntimeError("the clip's address is not a public https one")
    n = 0
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, open(out, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            n += len(chunk)
            if n > MAX_BYTES:
                raise RuntimeError("the clip is larger than 300 MB")
            f.write(chunk)
    if n < 20000:
        raise RuntimeError("the clip came back empty")


def generate(key, prompt, out, wide=True, seconds=5, quality="good", camera="", wait=5, tries=180):
    """Makes one shot and saves it at `out`. Returns {"model", "cost"}. Raises RuntimeError with a short reason."""
    got = pick(quality)
    if not got:
        raise RuntimeError("Muapi lists no model for this quality")
    model, fields = got
    body = payload(fields, prompt, wide, seconds, camera)
    cost = estimate(model, body)
    if cost is not None and cost > MAX_COST:
        raise RuntimeError(f"{model} would cost ${cost:.2f}, over the ${MAX_COST:.0f} limit a shot")
    path = f"/api/v1/{urllib.parse.quote(model, safe='')}"
    try:
        job = call(path, key, body)
    except urllib.error.HTTPError as e:
        if e.code not in (400, 422):
            raise RuntimeError({401: "Muapi refused the key", 403: "Muapi refused the key", 402: "the Muapi balance is too low"}.get(e.code, f"Muapi answered HTTP {e.code}")) from None
        job = call(path, key, {k: body[k] for k in ("prompt", "aspect_ratio") if k in body})     # a setting it no longer takes
    rid = job.get("request_id") or job.get("id")
    if not rid:
        raise RuntimeError("Muapi did not start the generation")
    for _ in range(tries):
        time.sleep(wait)
        try:
            t = call(f"/api/v1/predictions/{urllib.parse.quote(str(rid), safe='')}/result", key, None, 40)
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                continue
            raise RuntimeError(f"Muapi answered HTTP {e.code} while it worked") from None
        except (urllib.error.URLError, OSError):
            continue
        st = str(t.get("status") or "").lower()
        if st in OK:
            o = t.get("output")
            url = (t.get("outputs") or [None])[0] or t.get("url") or (o.get("url") if isinstance(o, dict) else o)
            if not url:
                raise RuntimeError("Muapi finished with no clip")
            save(url, out)
            return {"model": model, "cost": cost}
        if st in BAD:
            err = t.get("error")
            raise RuntimeError("Muapi: " + str((err.get("message") if isinstance(err, dict) else err) or st)[:120])
    raise RuntimeError("Muapi took over 15 minutes")


def cmd_models():
    cat = catalogue(fresh=True)
    if not cat:
        print("ERROR: Muapi's model list could not be read (no connection?).")
        return 1
    for q in TIERS:
        got = pick(q, cat)
        if not got:
            print(f"{q:6} no model listed")
            continue
        c = estimate(got[0], payload(got[1], "a ship at night", True, 5))
        print(f"{q:6} {got[0]:36} " + (f"${c:.2f} for 5 s, wide, 720p" if c is not None else "price not given"))
    return 0


def cmd_demo():
    """Stand-in server: the request shapes, the fallbacks and the refusals, with nothing sent anywhere."""
    import tempfile
    global call, save, HOME
    real = (call, save, HOME)
    sent = []
    cat = {"seedance-pro-t2v": {"cost": 0.18, "fields": ["prompt", "aspect_ratio", "resolution", "duration", "camera_fixed"]},
           "veo3.1-fast-text-to-video": {"cost": 0.6, "fields": ["prompt", "aspect_ratio", "duration", "resolution"]}}
    state = {"polls": 0, "reject": False, "status": "completed", "cost": 0.36}

    def fake(path, key=None, body=None, timeout=60):
        sent.append((path, key, body))
        if path.endswith("/estimate-cost"):
            return {"cost": state["cost"]}
        if "/predictions/" in path:
            state["polls"] += 1
            return {"status": "processing"} if state["polls"] < 2 else {"status": state["status"], "outputs": ["https://cdn.example.com/a.mp4"], "error": "refused"}
        if state["reject"] and "duration" in (body or {}):
            raise urllib.error.HTTPError(path, 422, "bad", None, None)
        return {"request_id": "r1"}
    try:
        with tempfile.TemporaryDirectory() as td:
            HOME = Path(td)
            (HOME / "muapi-models.json").write_text(json.dumps(cat), encoding="utf-8")
            call = fake
            save = lambda url, out: Path(out).write_bytes(b"x")      # noqa: E731
            assert pick("good")[0] == "seedance-pro-t2v" and pick("best")[0] == "veo3.1-fast-text-to-video" and pick("draft") is None
            p = payload(cat["seedance-pro-t2v"]["fields"], "a ship", False, 5, "static")
            assert p == {"prompt": "a ship " + CAMERA["static"], "aspect_ratio": "9:16", "duration": 5, "resolution": "720p", "camera_fixed": True}, p
            assert "generate_audio" not in p
            out = HOME / "o.mp4"
            r = generate("k", "a ship", out, wait=0)
            assert r == {"model": "seedance-pro-t2v", "cost": 0.36} and out.exists()
            assert sent[1][0] == "/api/v1/seedance-pro-t2v" and sent[1][1] == "k" and sent[0][1] is None      # the estimate carries no key
            state.update(polls=0, reject=True)
            sent.clear()
            generate("k", "a ship", out, wait=0)
            assert [set(b) for pth, _, b in sent if pth == "/api/v1/seedance-pro-t2v"] == [{"prompt", "aspect_ratio", "duration", "resolution", "camera_fixed"}, {"prompt", "aspect_ratio"}]
            state.update(polls=0, reject=False, status="failed")
            try:
                generate("k", "a ship", out, wait=0)
                raise AssertionError("a failed generation must raise")
            except RuntimeError as e:
                assert "refused" in str(e)
            state.update(cost=9.0)
            try:
                generate("k", "a ship", out, wait=0)
                raise AssertionError("a shot over the limit must not be sent")
            except RuntimeError as e:
                assert "limit" in str(e)
            save = real[1]
            for bad in ("http://cdn.example.com/a.mp4", "https://localhost/a.mp4", "https://127.0.0.1/a.mp4", "https://[::1]/a.mp4", "file:///etc/passwd"):
                try:
                    save(bad, out)
                    raise AssertionError(bad)
                except RuntimeError:
                    pass
    finally:
        call, save, HOME = real
    print("genshot demo ok")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit({"models": cmd_models, "demo": cmd_demo}.get(a[0] if a else "", lambda: print(__doc__) or 1)())
