#!/usr/bin/env python3
"""Uploads a finished video to the user's own YouTube channel, with its package: title, description, tags, thumbnail.

The user's own Google project signs them in (an OAuth client of type "Desktop app", made by them in Google Cloud),
so nothing passes through anyone else's server. The app opens Google's sign-in page in the browser; Google sends
the answer back to this computer. What is kept, in the editor's own folder with the user's other keys, readable
only by them: the client's id and secret and one refresh token. Nothing is uploaded without the user's click.

    python3 youtube.py status                     connected or not, and to which channel
    python3 youtube.py plan EDIT                  exactly what an upload would send, and anything in the way
    python3 youtube.py demo                       the self-check (no network)

The app's server calls connect, finish and upload itself (home.py, /studio/youtube). Plain Python, no packages.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UP = "https://www.googleapis.com/upload/youtube/v3"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
CHUNK = 8 * 1024 * 1024      # a multiple of 256 KB, as the resumable upload asks
PRIVACY = ("private", "unlisted", "public")
CATEGORIES = [("27", "Education"), ("28", "Science and technology"), ("24", "Entertainment"), ("26", "How-to and style"),
              ("22", "People and blogs"), ("25", "News and politics"), ("20", "Gaming"), ("1", "Film and animation"),
              ("17", "Sports"), ("10", "Music"), ("23", "Comedy"), ("19", "Travel and events")]
TITLE_MAX, DESC_MAX, TAGS_MAX = 100, 5000, 500
THUMB_MAX = 2 * 1024 * 1024
_PENDING = {}                # state -> (code verifier, redirect, when): sign-ins that have left for Google


class Refused(Exception):
    """Something the user can act on, in words for the page."""


def store():
    return Path(os.environ.get("AI_EDITOR_HOME", "").strip() or Path.home() / ".ai-video-editor") / "youtube.json"


def load():
    try:
        d = json.loads(store().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d):
    f = store()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # the user's alone from the first byte
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        json.dump(d, h, indent=1)
    os.replace(tmp, f)


def http(method, url, headers=None, data=None, timeout=120):
    """(status, headers, body bytes). Never raises for an HTTP status: the caller reads it."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers.items()), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read()
    except (urllib.error.URLError, OSError) as e:
        raise Refused(f"Google could not be reached: {getattr(e, 'reason', e)}") from None


def why(body, fallback):
    """Google's own reason for a refusal, in one line."""
    try:
        e = json.loads(body.decode("utf-8", "replace"))
        if isinstance(e.get("error"), dict):
            reason = ((e["error"].get("errors") or [{}])[0].get("reason") or "")
            return (e["error"].get("message") or fallback) + (f" ({reason})" if reason else "")
        return e.get("error_description") or e.get("error") or fallback
    except (ValueError, AttributeError):
        return fallback


def head(h, name):
    return next((v for k, v in (h or {}).items() if k.lower() == name.lower()), None)


# ---------------------------------------------------------------- the connection
def status():
    d = load()
    return {"client": bool(d.get("client_id") and d.get("client_secret")), "connected": bool(d.get("refresh_token")),
            "channel": (d.get("channel") or {}).get("title") or "", "channel_id": (d.get("channel") or {}).get("id") or "",
            "client_hint": (d.get("client_id") or "")[:12]}


def set_client(cid, secret):
    cid, secret = str(cid or "").strip(), str(secret or "").strip()
    if not re.fullmatch(r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", cid):
        raise Refused("That is not a client ID. It ends in .apps.googleusercontent.com.")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,80}", secret):
        raise Refused("That is not a client secret. Copy it from the same page as the client ID.")
    save({"client_id": cid, "client_secret": secret})      # a new client: an old sign-in does not belong to it
    return status()


def connect(redirect):
    """The address of Google's sign-in page for this user's client. The answer comes back to `redirect`."""
    d = load()
    if not (d.get("client_id") and d.get("client_secret")):
        raise Refused("Add your Google client ID and secret first.")
    for k in [k for k, v in _PENDING.items() if time.time() - v[2] > 900]:
        _PENDING.pop(k, None)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    _PENDING[state] = (verifier, redirect, time.time())
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    q = {"client_id": d["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES, "access_type": "offline",
         "prompt": "consent", "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    return AUTH + "?" + urllib.parse.urlencode(q)


def pending(state):
    v = _PENDING.get(str(state or ""))
    return bool(v and time.time() - v[2] <= 900)


def finish(state, code, error=None, http=http):
    """Google's answer: the code becomes a refresh token, kept on this computer, and the channel is read once."""
    v = _PENDING.pop(str(state or ""), None)
    if not v or time.time() - v[2] > 900:
        raise Refused("That sign-in is no longer open. Press Connect again.")
    if error or not code:
        raise Refused("Google did not give access" + (f": {error}" if error else "") + ". Press Connect to try again.")
    d = load()
    body = urllib.parse.urlencode({"client_id": d.get("client_id", ""), "client_secret": d.get("client_secret", ""), "code": code,
                                   "code_verifier": v[0], "grant_type": "authorization_code", "redirect_uri": v[1]}).encode()
    st, _, raw = http("POST", TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, body)
    if st != 200:
        raise Refused("Google refused the sign-in: " + why(raw, f"error {st}"))
    tok = json.loads(raw)
    if not tok.get("refresh_token"):
        raise Refused("Google sent no lasting access. Remove Framewise at myaccount.google.com/permissions, then connect again.")
    d.update(refresh_token=tok["refresh_token"], access_token=tok.get("access_token"), expires=time.time() + int(tok.get("expires_in") or 0) - 60)
    save(d)
    d["channel"] = channel(http=http)
    save(d)
    return status()


def token(http=http):
    d = load()
    if not d.get("refresh_token"):
        raise Refused("YouTube is not connected. Connect it in Settings, Publishing.")
    if d.get("access_token") and time.time() < float(d.get("expires") or 0):
        return d["access_token"]
    body = urllib.parse.urlencode({"client_id": d["client_id"], "client_secret": d["client_secret"], "refresh_token": d["refresh_token"],
                                   "grant_type": "refresh_token"}).encode()
    st, _, raw = http("POST", TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, body)
    if st != 200:
        if st in (400, 401):      # revoked, or a test project's week ran out
            d.pop("refresh_token", None)
            d.pop("access_token", None)
            save(d)
            raise Refused("YouTube asks you to sign in again. Connect it in Settings, Publishing.")
        raise Refused("Google refused: " + why(raw, f"error {st}"))
    tok = json.loads(raw)
    d.update(access_token=tok["access_token"], expires=time.time() + int(tok.get("expires_in") or 0) - 60)
    save(d)
    return d["access_token"]


def channel(http=http):
    st, _, raw = http("GET", API + "/channels?part=snippet&mine=true", {"Authorization": "Bearer " + token(http=http)})
    if st != 200:
        raise Refused("YouTube would not name the channel: " + why(raw, f"error {st}"))
    items = json.loads(raw).get("items") or []
    if not items:
        raise Refused("This Google account has no YouTube channel yet. Make one at youtube.com, then connect again.")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


def disconnect(forget=False, http=http):
    """Takes the access back at Google and forgets it here. forget: the client's id and secret go too."""
    d = load()
    if d.get("refresh_token"):
        try:
            http("POST", REVOKE + "?" + urllib.parse.urlencode({"token": d["refresh_token"]}), {"Content-Type": "application/x-www-form-urlencoded"}, b"")
        except Refused:
            pass      # offline: it is still forgotten here
    keep = {} if forget else {k: d[k] for k in ("client_id", "client_secret") if d.get(k)}
    if keep:
        save(keep)
    else:
        try:
            store().unlink()
        except OSError:
            pass
    return status()


# ---------------------------------------------------------------- what an upload sends
def package():
    sys.path.insert(0, str(HERE))
    import package as pk
    return pk


def record(edit):
    try:
        r = json.loads((Path(edit) / "exports" / "youtube.json").read_text(encoding="utf-8"))
        return r if isinstance(r, dict) and r.get("id") else None
    except (OSError, ValueError):
        return None


def plan(edit, privacy="private", thumb=None, category=None, kids=False, synthetic=False):
    """Exactly what an upload would send for this video, and what is in the way of it."""
    pk, edit = package(), Path(edit).resolve()
    st = pk.state(edit)
    video = pk.video_of(edit)
    title = st["title"] or (st["titles"][0] if st["titles"] else "")
    desc = st["description"].strip()
    tags, used = [], 0
    for t in st["tags"]:      # YouTube counts 500 characters across the tags, a tag with a space also its quotes
        cost = len(t) + (2 if " " in t else 0) + (1 if tags else 0)
        if used + cost > TAGS_MAX:
            break
        tags.append(t)
        used += cost
    names = [t["name"] for t in st["thumbnails"]]
    best = next((t.get("name") for t in ((st.get("test") or {}).get("thumbs") or []) if t.get("name") in names), None)
    pick = thumb if thumb in names else best or (names[0] if names else None)
    stop = []
    if not video:
        stop.append("This video has no finished file yet.")
    if not title:
        stop.append("It has no title yet. Make the package first.")
    elif len(title) > TITLE_MAX:
        stop.append(f"The title is {len(title)} characters; YouTube takes {TITLE_MAX}.")
    if re.search(r"[<>]", title + desc):
        stop.append("YouTube does not take < or > in a title or description.")
    if len(desc.encode("utf-8")) > DESC_MAX:
        stop.append(f"The description is too long for YouTube ({len(desc.encode('utf-8'))} of {DESC_MAX}).")
    if privacy not in PRIVACY:
        stop.append("Pick who can see it: private, unlisted or public.")
    note = []
    if pick and (edit / "exports" / pick).stat().st_size > THUMB_MAX:
        note.append("The thumbnail is over 2 MB, so it is left off. Add it in YouTube Studio.")
        pick = None
    if not desc:
        note.append("It has no description yet.")
    cat = category if category in dict(CATEGORIES) else "27"
    return {"edit": str(edit), "file": str(video) if video else "", "name": video.name if video else "", "bytes": video.stat().st_size if video else 0,
            "title": title, "description": desc, "tags": tags, "thumb": pick, "thumbs": names, "privacy": privacy if privacy in PRIVACY else "private",
            "category": cat, "kids": bool(kids), "synthetic": bool(synthetic), "vertical": st["vertical"], "length": st["length"],
            "stop": stop, "note": note, "left": st["left"]}


def upload(edit, privacy="private", thumb=None, category=None, kids=False, synthetic=False, progress=None, http=http):
    """Sends the video in pieces, then its thumbnail. What happened is kept in EDIT/exports/youtube.json."""
    p = plan(edit, privacy, thumb, category, kids, synthetic)
    if p["stop"]:
        raise Refused(p["stop"][0])
    say = progress or (lambda **k: None)
    tok = token(http=http)
    status_part = {"privacyStatus": p["privacy"], "selfDeclaredMadeForKids": p["kids"], "embeddable": True}
    if p["synthetic"]:
        status_part["containsSyntheticMedia"] = True
    meta = json.dumps({"snippet": {"title": p["title"], "description": p["description"], "tags": p["tags"], "categoryId": p["category"]},
                       "status": status_part}).encode("utf-8")
    total = p["bytes"]
    st, h, raw = http("POST", UP + "/videos?uploadType=resumable&part=snippet,status",
                      {"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8",
                       "X-Upload-Content-Type": "video/*", "X-Upload-Content-Length": str(total)}, meta)
    where = head(h, "Location")
    if st != 200 or not where:
        raise Refused("YouTube did not take the upload: " + why(raw, f"error {st}"))
    sent, vid, tries = 0, None, 0
    real = http is globals()["http"]
    say(sent=0, total=total, step="Uploading the video")
    with open(p["file"], "rb") as f:
        while vid is None:
            f.seek(sent)
            piece = f.read(CHUNK)
            raw = b""
            try:
                st, h, raw = http("PUT", where, {"Content-Length": str(len(piece)), "Content-Type": "video/*",
                                                 "Content-Range": f"bytes {sent}-{sent + len(piece) - 1}/{total}"}, piece, timeout=600)
            except Refused:
                st = 503
            if st in (200, 201):
                vid = json.loads(raw)["id"]
                sent = total
            elif st == 308:      # more wanted: Range says how much arrived
                rng = head(h, "Range")
                sent = int(rng.rsplit("-", 1)[1]) + 1 if rng else sent + len(piece)
                tries = 0
            elif st in (500, 502, 503, 504) and tries < 5:      # ask where it stands, then go on from there
                tries += 1
                time.sleep(min(2 ** tries, 30) if real else 0)
                try:
                    st2, h2, _ = http("PUT", where, {"Content-Length": "0", "Content-Range": f"bytes */{total}"}, b"")
                except Refused:
                    continue
                if st2 == 308:
                    rng = head(h2, "Range")
                    sent = int(rng.rsplit("-", 1)[1]) + 1 if rng else 0
                continue
            else:
                raise Refused("The upload stopped: " + why(raw, f"error {st}"))
            say(sent=sent, total=total, step="Uploading the video")
    out = {"id": vid, "url": f"https://youtu.be/{vid}", "studio": f"https://studio.youtube.com/video/{vid}/edit", "at": int(time.time()),
           "privacy": p["privacy"], "title": p["title"], "channel": status()["channel"], "thumb": None, "thumb_note": ""}
    if p["thumb"]:
        say(sent=total, total=total, step="Adding the thumbnail")
        try:
            st, _, raw = http("POST", UP + f"/thumbnails/set?videoId={vid}&uploadType=media",
                              {"Authorization": "Bearer " + tok, "Content-Type": "image/jpeg"}, (Path(p["edit"]) / "exports" / p["thumb"]).read_bytes())
            if st == 200:
                out["thumb"] = p["thumb"]
            else:
                out["thumb_note"] = ("YouTube asks you to verify your phone number before it takes a custom thumbnail. Add it in YouTube Studio."
                                     if st == 403 else "The thumbnail was not taken: " + why(raw, f"error {st}"))
        except Refused as e:
            out["thumb_note"] = f"The thumbnail was not sent: {e}"
    ex = Path(p["edit"]) / "exports"
    ex.mkdir(exist_ok=True)
    (ex / "youtube.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    say(sent=total, total=total, step="Done")
    return out


# ---------------------------------------------------------------- the self-check
def demo():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AI_EDITOR_HOME"] = str(Path(tmp) / "home")
        assert status() == {"client": False, "connected": False, "channel": "", "channel_id": "", "client_hint": ""}
        for bad in (("abc", "x" * 30), ("123-abc.apps.googleusercontent.com", "short")):
            try:
                set_client(*bad)
                raise AssertionError(bad)
            except Refused:
                pass
        try:
            connect("http://127.0.0.1:1/cb")
            raise AssertionError("no client yet")
        except Refused:
            pass
        assert set_client(" 123456-abcdef.apps.googleusercontent.com ", "GOCSPX-" + "a" * 28)["client"]
        assert store().stat().st_mode & 0o777 == 0o600
        url = connect("http://127.0.0.1:47821/studio/youtube/callback")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert url.startswith(AUTH) and q["access_type"] == "offline" and q["code_challenge_method"] == "S256" and "youtube.upload" in q["scope"]
        assert pending(q["state"]) and not pending("nope")

        calls = []

        def fake(method, url, headers=None, data=None, timeout=120):
            calls.append((method, url.split("?")[0], dict(headers or {}), data))
            if url == TOKEN:
                f = dict(urllib.parse.parse_qsl((data or b"").decode()))
                if f["grant_type"] == "authorization_code":
                    assert f["code"] == "the-code" and f["redirect_uri"].endswith("/callback") and len(f["code_verifier"]) > 40
                    return 200, {}, json.dumps({"access_token": "at1", "refresh_token": "rt1", "expires_in": 3600}).encode()
                return 200, {}, json.dumps({"access_token": "at2", "expires_in": 3600}).encode()
            if url.startswith(API + "/channels"):
                return 200, {}, json.dumps({"items": [{"id": "UC1", "snippet": {"title": "Small Histories"}}]}).encode()
            if url.startswith(UP + "/videos"):
                return 200, {"location": "https://upload.example/session"}, b""
            if url == "https://upload.example/session":
                rng = headers["Content-Range"]
                if rng.startswith("bytes */"):
                    return 308, ({"Range": f"bytes=0-{fake.got - 1}"} if fake.got else {}), b""
                a, b = (int(x) for x in rng.split(" ")[1].split("/")[0].split("-"))
                assert a == fake.got and len(data) == b - a + 1, (rng, fake.got)
                if fake.fail:
                    fake.fail -= 1
                    return 503, {}, b""
                fake.got = b + 1
                total = int(rng.split("/")[1])
                return (200, {}, json.dumps({"id": "vid123"}).encode()) if fake.got == total else (308, {"Range": f"bytes=0-{b}"}, b"")
            if url.startswith(UP + "/thumbnails/set"):
                return (403, {}, json.dumps({"error": {"message": "forbidden", "errors": [{"reason": "forbidden"}]}}).encode()) if fake.nothumb else (200, {}, b"{}")
            if url.startswith(REVOKE):
                return 200, {}, b""
            raise AssertionError(url)
        fake.got, fake.fail, fake.nothumb = 0, 0, False

        try:
            finish("wrong", "the-code", http=fake)
            raise AssertionError("a state nobody asked for")
        except Refused:
            pass
        st = finish(q["state"], "the-code", http=fake)
        assert st["connected"] and st["channel"] == "Small Histories" and not pending(q["state"]), st

        edit = Path(tmp) / "edits" / "fire"
        (edit / "exports").mkdir(parents=True)
        (edit / "kit.json").write_text(json.dumps({"titles": ["A fire left 70,000 homeless. Why did only six die?", "b title here", "c title here"],
                                                   "title": "A fire left 70,000 homeless. Why did only six die?",
                                                   "description": "How a fire that burned most of London left only six recorded deaths.\nSecond line.\n\nWhat it covers.",
                                                   "tags": ["great fire of london"] + [f"tag number {i} with words" for i in range(40)], "hashtags": ["History"]}), encoding="utf-8")
        p0 = plan(edit)
        assert p0["stop"] == ["This video has no finished file yet."] and p0["thumb"] is None
        global CHUNK
        was, CHUNK = CHUNK, 256 * 1024
        (edit / "render.mp4").write_bytes(os.urandom(CHUNK * 2 + 1000))
        for n in (1, 2):
            (edit / "exports" / f"thumbnail-{n}.jpg").write_bytes(b"\xff\xd8" + bytes(1000 * n))
        p1 = plan(edit, "unlisted", "thumbnail-2.jpg", "28")
        assert not p1["stop"] and p1["thumb"] == "thumbnail-2.jpg" and p1["category"] == "28" and p1["privacy"] == "unlisted" and p1["bytes"] == CHUNK * 2 + 1000
        assert 0 < len(p1["tags"]) < 41 and sum(len(t) + 3 for t in p1["tags"]) <= TAGS_MAX + 3 and "#History" in p1["description"]
        assert plan(edit, "everyone")["stop"] and plan(edit, thumb="nope.jpg")["thumb"] == "thumbnail-1.jpg" and plan(edit, category="999")["category"] == "27"

        seen = []
        fake.fail = 1      # one piece is refused once: the upload asks where it stands and goes on
        out = upload(edit, "private", "thumbnail-2.jpg", progress=lambda **k: seen.append(k), http=fake)
        assert out["id"] == "vid123" and out["url"] == "https://youtu.be/vid123" and out["thumb"] == "thumbnail-2.jpg" and fake.got == CHUNK * 2 + 1000
        assert seen[0]["sent"] == 0 and seen[-1]["step"] == "Done" and any(k["step"] == "Adding the thumbnail" for k in seen)
        start = next(c for c in calls if c[1] == UP + "/videos")
        body = json.loads(start[3])
        assert body["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "embeddable": True} and body["snippet"]["categoryId"] == "27"
        assert start[2]["Authorization"] == "Bearer at1" and start[2]["X-Upload-Content-Length"] == str(CHUNK * 2 + 1000)
        assert record(edit)["id"] == "vid123" and record(edit)["channel"] == "Small Histories"

        fake.got, fake.nothumb = 0, True      # an account that may not set thumbnails: the video still goes up, and says so
        out = upload(edit, "public", synthetic=True, http=fake)
        assert out["thumb"] is None and "verify your phone" in out["thumb_note"]
        assert json.loads([c for c in calls if c[1] == UP + "/videos"][-1][3])["status"]["containsSyntheticMedia"] is True
        CHUNK = was

        d = load()      # an access token past its time is renewed
        d["expires"] = 0
        save(d)
        assert token(http=fake) == "at2"
        assert disconnect(http=fake) == {"client": True, "connected": False, "channel": "", "channel_id": "", "client_hint": "123456-abcde"}
        try:
            upload(edit, http=fake)
            raise AssertionError("not connected")
        except Refused as e:
            assert "not connected" in str(e)
        assert not disconnect(forget=True, http=fake)["client"] and not store().exists()
    print("youtube demo ok")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if a[0] == "demo":
        demo()
    elif a[0] == "status":
        s = status()
        print("YOUTUBE " + (f"connected to {s['channel']}" if s["connected"] else "client saved, not signed in" if s["client"] else "not set up"))
    elif a[0] == "plan" and len(a) > 1:
        p = plan(a[1])
        for s in p["stop"]:
            print("FIX  " + s)
        for s in p["note"]:
            print("NOTE " + s)
        print(json.dumps({k: p[k] for k in ("name", "bytes", "title", "tags", "thumb", "privacy", "category")}, indent=1, ensure_ascii=False))
        return 1 if p["stop"] else 0
    else:
        raise SystemExit("FAIL: see youtube.py --help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
