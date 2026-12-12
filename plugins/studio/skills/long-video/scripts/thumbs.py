"""Thumbnails composed the way the ones that get clicked are: one subject cut out of its frame, one to five words in
heavy capitals, a dark ground, white type and one accent colour, readable at phone size.

The pattern is measured from a channel that uses it (ten thumbnails, November 2026): 1 to 5 words, one subject, dark
background, one accent; arrows almost never. The cut-out is the IS-Net general model (DIS, Apache-2.0, 178 MB) run with
the onnxruntime the editor already has; the type is Anton (SIL Open Font Licence). Both are fetched once.

Six layouts, so three options of one video are three different pictures, not one picture three times:
    right, left   the subject cut out on one side with a glow behind it, the words on the other
    frame         the whole frame, darkened under the words on the left
    band          the whole frame untouched, the words in a solid band along the foot
    type          the words alone, as large as the picture holds, over the frame blurred and darkened
    split         two frames side by side with a white line between them (before and after, one against another)
The foot's right corner is kept clear in every layout: YouTube draws the video's length there.

A cut-out is cleaned before it is used (specks dropped, the edge smoothed) and measured: one that comes out in
pieces or with a torn edge is not used, and the thumbnail keeps the whole frame instead. `LAST` says what the last
make() did: the layout, why it fell back, the size of the type, the cut-out's measure.

    make(frame, words, out, layout="right", accent="#4D8DFF", mark=None, second=None, size=(1280, 720))
    sheet(files, title, out, length="8:42")     every thumbnail at the sizes a phone shows it, on dark and on light
"""
import os
import urllib.request
from pathlib import Path

W, H = 1280, 720
MODEL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
FONT = "https://github.com/google/fonts/raw/main/ofl/anton/Anton-Regular.ttf"
GROUND = (10, 12, 18)
LAYOUTS = ("right", "left", "frame", "band", "type", "split")
STAMP = (0.80, 0.84)   # right of and below this share of the picture is where the length is drawn
TYPE_MIN = 84          # the type's size on a 1280 picture under which it cannot be read in a phone's feed (about 21 px there)
SOLID_MIN, RAG_MAX = 0.62, 9.0   # a cut-out fills at least this share of its own outline's hull, and its edge is at most this many times a circle's
_SESS = {}
LAST = {}


def home():
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    return Path(h) if h else Path.home() / ".ai-video-editor"


def fetch(url, dest, least):
    dest = Path(dest)
    if dest.is_file() and dest.stat().st_size >= least:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.part{os.getpid()}")      # two runs at once never write the same file
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cooked-studio/1.0"}), timeout=600) as r, open(part, "wb") as f:   # noqa: S310
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            if f.tell() > 600_000_000:      # nothing fetched here is near this size
                raise OSError("too large")
    part.rename(dest)
    return dest


def font(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(str(fetch(FONT, home() / "fonts" / "Anton-Regular.ttf", 50000)), size)
    except Exception:   # noqa: BLE001  (no network the first time: a system heavy face)
        for f in ("/System/Library/Fonts/Supplemental/Impact.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf", "C:/Windows/Fonts/impact.ttf"):
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
        return ImageFont.load_default()


def cutout(img):
    """The picture's subject on a clear ground (RGBA), or None when the model cannot be had. img: a PIL image."""
    import numpy as np
    from PIL import Image
    try:
        if "s" not in _SESS:
            import onnxruntime as ort
            _SESS["s"] = ort.InferenceSession(str(fetch(MODEL, home() / "models" / "isnet-general-use.onnx", 100_000_000)), providers=["CPUExecutionProvider"])
        s = _SESS["s"]
        x = np.asarray(img.convert("RGB").resize((1024, 1024), Image.LANCZOS), dtype=np.float32) / 255.0
        x = ((x - 0.5) / 1.0).transpose(2, 0, 1)[None]
        m = s.run(None, {s.get_inputs()[0].name: x})[0][0][0]
        m = (m - m.min()) / max(1e-6, float(m.max() - m.min()))
        m = np.clip(m * 1.25, 0, 1) ** 0.75          # thin parts (an antenna, a wing tip, hair) come out faint: lift them, keep the ground at nothing
        a = Image.fromarray((m * 255).astype("uint8")).resize(img.size, Image.LANCZOS)
        a, q = clean_mask(np.asarray(a))
        out = img.convert("RGBA")
        out.putalpha(Image.fromarray(a))
        out.info["cut"] = q
        return out
    except Exception:   # noqa: BLE001
        return None


def clean_mask(a):
    """A cut-out's mask (uint8, 0 to 255) with its specks dropped and its edge smoothed, and how good it is:
    {"solid": the share of its outline's hull it fills, "rag": its edge against a circle's of the same area (1 is a
    circle), "parts": how many separate pieces}. A subject in pieces or with a torn edge scores badly on all three."""
    import numpy as np
    try:
        import cv2
    except ImportError:
        return a, {"solid": 1.0, "rag": 1.0, "parts": 1}
    b = (a > 110).astype("uint8")
    k = max(3, (min(a.shape) // 160) | 1)
    b = cv2.morphologyEx(cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((k, k), np.uint8)), cv2.MORPH_CLOSE, np.ones((k * 2 + 1, k * 2 + 1), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(b, 8)
    if n < 2:
        return np.zeros_like(a), {"solid": 0.0, "rag": 99.0, "parts": 0}
    areas = st[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, ar in enumerate(areas) if ar >= 0.06 * areas.max()]
    kept = np.isin(lab, keep).astype("uint8")
    cs, _ = cv2.findContours(kept, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    big = max(cs, key=cv2.contourArea)                                                # measured on the largest piece: two clean things side by side are not a torn one
    area = float(cv2.contourArea(big)) or 1.0
    hull = float(cv2.contourArea(cv2.convexHull(big))) or 1.0
    per = float(cv2.arcLength(big, True))
    whole = float(sum(cv2.contourArea(c) for c in cs)) or 1.0
    q = {"solid": round(min(1.0, area / hull), 3), "rag": round(per * per / (4 * 3.14159 * area), 2), "parts": len(keep),
         "main": round(area / whole, 3)}             # how much of what is kept is the one largest piece: scraps beside it lower this
    near = cv2.dilate(kept, np.ones((k * 2 + 1, k * 2 + 1), np.uint8))               # the soft edge of what is kept stays, nothing else
    soft = np.clip((a.astype("float32") - 70) / 120.0, 0, 1) * near                   # a harder shoulder: no grey haze round the subject
    soft = cv2.GaussianBlur(soft, (0, 0), max(0.8, k / 3))
    return (soft * 255).astype("uint8"), q


def subject_box(rgba):
    """Where the subject is in a cut-out, and how much of the frame it fills (0 to 1)."""
    import numpy as np
    a = np.asarray(rgba.split()[3]) > 110
    if a.sum() < 400:
        return None, 0.0
    ys, xs = np.where(a)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), float(a.mean())


def hexrgb(h):
    h = str(h).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def draw_words(im, words, box, accent, mark=None, align="left"):
    """1 to 5 words stacked in heavy capitals inside box (x0, y0, x1, y1), as large as fits. `mark`: the word drawn in the accent."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    ws = [w for w in str(words).upper().split() if w][:5]
    if not ws:
        return 0
    bw, bh = box[2] - box[0], box[3] - box[1]
    # every way of breaking the words into 1 to 4 lines, in order; the one that lets the type be largest wins
    ways = [[" ".join(ws)]]
    for k in range(2, min(4, len(ws)) + 1):
        def cuts(rest, left):
            if left == 1:
                return [[" ".join(rest)]]
            return [[" ".join(rest[:i])] + t for i in range(1, len(rest) - left + 2) for t in cuts(rest[i:], left - 1)]
        ways += cuts(ws, k)
    f0 = font(100)
    def fits(lines):
        return min(bw / max(d.textlength(ln, font=f0) for ln in lines) * 100, bh / (0.98 * len(lines)))
    lines = max(ways, key=fits)
    size = int(max(40, min(330, fits(lines) * 0.97)))
    f = font(size)
    lh = int(size * 0.98)
    y = box[1] + (bh - lh * len(lines)) // 2
    mk = str(mark or "").upper()
    for ln in lines:
        wline = d.textlength(ln, font=f)
        x = box[0] if align == "left" else box[2] - wline if align == "right" else box[0] + (bw - wline) // 2
        for word in ln.split(" "):
            col = accent if mk and word.strip(".,!?") == mk.strip(".,!?") else (255, 255, 255)
            d.text((x + 5, y + 6), word, font=f, fill=(0, 0, 0))                      # a hard shadow keeps it readable on any frame
            d.text((x, y), word, font=f, fill=col, stroke_width=max(2, size // 60), stroke_fill=(0, 0, 0))
            x += d.textlength(word + " ", font=f)
        y += lh
    return size


def cover(src, size, dim=1.0, blur=0):
    """src scaled to fill size, cropped about its centre."""
    from PIL import Image, ImageFilter, ImageEnhance
    w, h = size
    s = max(w / src.width, h / src.height)
    bg = src.resize((int(src.width * s) + 1, int(src.height * s) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - w) // 2, (bg.height - h) // 2, (bg.width - w) // 2 + w, (bg.height - h) // 2 + h))
    if blur:
        bg = bg.filter(ImageFilter.GaussianBlur(blur))
    return ImageEnhance.Brightness(bg).enhance(dim) if dim != 1.0 else bg


def calm_side(im):
    """"left" or "right": the half of a picture with less detail in it (fewer edges), where words cover least. Left
    unless the right is clearly calmer: the eye starts on the left and the video's length sits bottom right."""
    from PIL import ImageFilter, ImageStat
    g = im.convert("L").resize((320, 180)).filter(ImageFilter.FIND_EDGES)
    lf = ImageStat.Stat(g.crop((6, 6, 150, 174))).mean[0]
    rt = ImageStat.Stat(g.crop((170, 6, 314, 174))).mean[0]
    return "right" if rt < lf * 0.6 else "left"


def make(frame, words, out, layout="right", accent="#4D8DFF", mark=None, second=None, size=None):
    """One thumbnail (1280x720 unless size says otherwise) from a frame (path or PIL image). See the layouts above.
    A cut-out layout falls back to "frame" when there is no clear subject, "split" to "frame" with no second frame,
    and a layout that needs words to "frame" when there are none. Returns the layout used."""
    global W, H
    from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
    keep = (W, H)
    if size:
        W, H = size
    LAST.clear()
    LAST.update({"asked": layout, "fell": "", "type": 0, "cut": None})
    try:
        acc = hexrgb(accent)
        src = (Image.open(frame) if not hasattr(frame, "size") else frame).convert("RGB")
        has = bool(str(words or "").split())
        if layout not in LAYOUTS or (layout in ("band", "type") and not has) or (layout == "split" and second is None):
            LAST["fell"] = "no words" if layout in ("band", "type") else "no second picture" if layout == "split" else "unknown layout"
            layout = "frame"
        cut = cutout(src) if layout in ("right", "left") else None
        box, fill = subject_box(cut) if cut is not None else (None, 0.0)
        q = (cut.info.get("cut") if cut is not None else None) or {}
        LAST["cut"] = {**q, "fill": round(fill, 3)} if cut is not None else None
        if layout in ("right", "left"):
            why = ("the cut-out model is not here" if cut is None else
                   "nothing stands apart from its background" if not box or fill < 0.04 else
                   "the subject is most of the picture" if fill > 0.72 else
                   "the subject comes out in pieces" if q.get("parts", 1) > 3 or q.get("main", 1) < 0.8 or q.get("solid", 1) < SOLID_MIN else
                   "the subject's edge comes out torn" if q.get("rag", 1) > RAG_MAX else "")
            if why:
                LAST["fell"] = why
                layout = "frame"
        im = Image.new("RGB", (W, H), GROUND)
        if layout == "frame":
            bg = ImageEnhance.Contrast(cover(src, (W, H), 0.86)).enhance(1.1)
            im = bg
            if has:      # one side is darkened only to carry words: a picture with none is kept whole
                side = calm_side(bg)                 # the words go on the side with less in it, so they do not cover the subject
                LAST["side"] = side
                shade = Image.new("L", (W, H), 0)
                ImageDraw.Draw(shade).rectangle((0, 0, int(W * 0.62), H) if side == "left" else (int(W * 0.38), 0, W, H), fill=205)
                shade = shade.filter(ImageFilter.GaussianBlur(170))
                im = Image.composite(Image.new("RGB", (W, H), GROUND), bg, shade)
                tb = (56, 70, int(W * 0.6), H - 70) if side == "left" else (int(W * 0.4), 60, W - 56, int(H * STAMP[1]) - 10)
                LAST["type"] = draw_words(im, words, tb, acc, mark, side)
        elif layout == "band":
            im = ImageEnhance.Contrast(cover(src, (W, H))).enhance(1.08)
            top = int(H * 0.72)
            ImageDraw.Draw(im).rectangle((0, top, W, H), fill=GROUND)
            ImageDraw.Draw(im).rectangle((0, top, W, top + 6), fill=acc)
            LAST["type"] = draw_words(im, words, (48, top + 22, int(W * STAMP[0]) - 24, H - 16), acc, mark)
        elif layout == "type":
            im = Image.blend(cover(src, (W, H), 0.5, 26), Image.new("RGB", (W, H), GROUND), 0.35)
            LAST["type"] = draw_words(im, words, (70, 60, W - 70, int(H * STAMP[1])), acc, mark, "center")
        elif layout == "split":
            two = (Image.open(second) if not hasattr(second, "size") else second).convert("RGB")
            half = (W // 2, H)
            im.paste(ImageEnhance.Contrast(cover(src, half)).enhance(1.08), (0, 0))
            im.paste(ImageEnhance.Contrast(cover(two, half)).enhance(1.08), (W // 2, 0))
            ImageDraw.Draw(im).rectangle((W // 2 - 5, 0, W // 2 + 5, H), fill=(255, 255, 255))
            if has:
                shade = Image.new("L", (W, H), 0)
                ImageDraw.Draw(shade).rectangle((0, 0, W, int(H * 0.34)), fill=190)
                im = Image.composite(Image.new("RGB", (W, H), GROUND), im, shade.filter(ImageFilter.GaussianBlur(60)))
                LAST["type"] = draw_words(im, words, (60, 24, W - 60, int(H * 0.3)), acc, mark, "center")
        else:
            sub = cut.crop(box)
            s = min(H * 0.96 / sub.height, W * 0.47 / sub.width)
            sub = sub.resize((max(1, int(sub.width * s)), max(1, int(sub.height * s))), Image.LANCZOS)
            x = W - sub.width - 30 if layout == "right" else 30
            y = (H - sub.height) // 2 if sub.height < H * 0.8 else H - sub.height
            glow = Image.new("RGB", (W, H), GROUND)                                   # the accent as a soft light behind the subject
            gd = ImageDraw.Draw(glow)
            cx, cy, r = x + sub.width // 2, y + sub.height // 2, int(max(sub.width, sub.height) * 0.42)
            gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=tuple(int(c * 0.55) for c in acc))
            im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(120)), 0.85)
            al = sub.split()[3]
            drop = Image.new("L", (W, H), 0)                                          # a soft shadow under it, then a thin light edge: it lifts off the ground
            drop.paste(al, (x + 10, y + 14))
            im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, drop.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.6)))
            rim = Image.new("L", (W, H), 0)
            rim.paste(al.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MaxFilter(7)), (x, y))
            im = Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), im, rim.filter(ImageFilter.GaussianBlur(1.2)).point(lambda v: int(v * 0.86)))
            sub = Image.merge("RGBA", (*ImageEnhance.Contrast(sub.convert("RGB")).enhance(1.12).split(), sub.split()[3]))
            im.paste(sub, (x, y), sub)
            tb = (56, 60, x - 36, H - 60) if layout == "right" else (x + sub.width + 36, 60, W - 56, int(H * STAMP[1]))
            LAST["type"] = draw_words(im, words, tb, acc, mark, "left" if layout == "right" else "right")
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        q = 93
        im.save(out, quality=q)
        while Path(out).stat().st_size > 2_000_000 and q > 60:      # small enough for every platform (2 MB was YouTube's limit for years)
            q -= 8
            im.save(out, quality=q)
        LAST["layout"] = layout
        return layout
    finally:
        W, H = keep


def ui_font(size, bold=False):
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size, index=1 if bold and f.endswith(".ttc") else 0)
        except OSError:
            continue
    return ImageFont.load_default()


def sheet(files, title, out, length="8:42"):
    """Every thumbnail the way a phone shows it: in the feed on dark and on light (320 wide, the title under it, the
    video's length in its corner) and small beside a title (168 wide, the "up next" list). One picture to look at
    instead of three full-size ones: what cannot be read here is not read by a viewer. Returns the file."""
    from PIL import Image, ImageDraw
    files = [Path(f) for f in files]
    ims = [Image.open(f).convert("RGB") for f in files]
    tall = bool(ims) and ims[0].height > ims[0].width
    bw = 200 if tall else 320
    bh = int(bw * ims[0].height / ims[0].width) if ims else 180
    sw = 100 if tall else 168
    sh = int(sw * bh / bw)
    pad, col = 24, bw + 24
    Wd = pad + col * len(ims)
    rows = [((15, 15, 15), (241, 241, 241), (170, 170, 170)), ((255, 255, 255), (15, 15, 15), (96, 96, 96))]
    feed_h = 30 + bh + 62
    Hd = feed_h * 2 + 30 + sh + 30
    im = Image.new("RGB", (Wd, Hd), (15, 15, 15))
    d = ImageDraw.Draw(im)
    f13, f12, f11 = ui_font(14, True), ui_font(12), ui_font(11, True)

    def stamp(x, y, w, h, f=f11):
        tw = d.textlength(length, font=f)
        d.rounded_rectangle((x + w - tw - 14, y + h - 22, x + w - 5, y + h - 5), 4, fill=(0, 0, 0))
        d.text((x + w - tw - 9, y + h - 20), length, font=f, fill=(255, 255, 255))

    def wrap(text, f, w, lines=2):
        out_, cur = [], ""
        for word in str(text).split():
            if d.textlength((cur + " " + word).strip(), font=f) <= w:
                cur = (cur + " " + word).strip()
            else:
                out_.append(cur)
                cur = word
        out_.append(cur)
        if len(out_) > lines:
            out_ = out_[:lines]
            while out_[-1] and d.textlength(out_[-1] + "...", font=f) > w:
                out_[-1] = out_[-1][:-1]
            out_[-1] += "..."
        return out_
    y = 0
    for ground, ink, dimc in rows:
        d.rectangle((0, y, Wd, y + feed_h), fill=ground)
        for i, t in enumerate(ims):
            x = pad + col * i
            d.text((x, y + 8), f"{i + 1}", font=f12, fill=dimc)
            im.paste(t.resize((bw, bh), Image.LANCZOS), (x, y + 26))
            stamp(x, y + 26, bw, bh)
            for k, ln in enumerate(wrap(title, f13, bw)):
                d.text((x, y + 26 + bh + 8 + k * 18), ln, font=f13, fill=ink)
        y += feed_h
    d.rectangle((0, y, Wd, Hd), fill=(15, 15, 15))
    for i, t in enumerate(ims):
        x = pad + col * i
        im.paste(t.resize((sw, sh), Image.LANCZOS), (x, y + 20))
        stamp(x, y + 20, sw, sh)
        for k, ln in enumerate(wrap(title, f12, bw - sw - 12, 3)):
            d.text((x + sw + 10, y + 20 + k * 16), ln, font=f12, fill=(241, 241, 241))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out, quality=92)
    return Path(out)


def dhash(path):
    """64 bits of a picture's light and dark: two thumbnails within a few bits of each other are one picture."""
    from PIL import Image
    g = Image.open(path).convert("L").resize((9, 8), Image.LANCZOS)
    px = list(g.getdata())
    return sum(1 << (r * 8 + c) for r in range(8) for c in range(8) if px[r * 9 + c] > px[r * 9 + c + 1])


def demo():
    from PIL import Image, ImageDraw
    import tempfile
    im = Image.new("RGB", (640, 360), (40, 60, 90))
    ImageDraw.Draw(im).ellipse((220, 60, 420, 330), fill=(230, 200, 170))
    with tempfile.TemporaryDirectory() as t:
        got = make(im, "time stops now", Path(t) / "a.jpg", layout="frame", mark="STOPS")
        assert got == "frame" and Image.open(Path(t) / "a.jpg").size == (W, H)
        two = Image.new("RGB", (640, 360), (90, 40, 40))
        for lay, want in (("band", "band"), ("type", "type"), ("split", "split"), ("nope", "frame")):
            assert make(im, "time stops now", Path(t) / f"{lay}.jpg", layout=lay, mark="STOPS", second=two) == want, lay
            assert Image.open(Path(t) / f"{lay}.jpg").size == (W, H) and (Path(t) / f"{lay}.jpg").stat().st_size < 2_000_000
        make(im, "", Path(t) / "plain.jpg", layout="frame")      # no words: the left of the picture is not darkened
        assert sum(Image.open(Path(t) / "plain.jpg").convert("RGB").getpixel((40, 180))) > sum(Image.open(Path(t) / "a.jpg").convert("RGB").getpixel((40, 180))) + 60
        assert make(im, "", Path(t) / "b.jpg", layout="band") == "frame" and make(im, "x", Path(t) / "s.jpg", layout="split") == "frame"
        assert make(im, "tall one", Path(t) / "v.jpg", layout="type", size=(1080, 1920)) == "type"
        assert Image.open(Path(t) / "v.jpg").size == (1080, 1920) and (W, H) == (1280, 720)
        band = Image.open(Path(t) / "band.jpg").convert("RGB")      # the length's corner holds no type: it is the plain ground
        px = [band.getpixel((x, y)) for x in range(int(W * 0.84), W - 8, 12) for y in range(int(H * 0.8), H - 8, 12)]
        assert all(max(abs(c - g) for c, g in zip(p_, GROUND)) < 30 for p_ in px), "type in the length's corner"
        assert LAST["layout"] == "type" and LAST["type"] >= TYPE_MIN, LAST
        busy = Image.new("RGB", (640, 360), (30, 30, 40))
        bd = ImageDraw.Draw(busy)
        for k in range(0, 300, 6):                  # everything in the left half: the words go right
            bd.line((10 + k, 20, 10 + k, 340), fill=(240, 240, 240))
        assert calm_side(busy) == "right" and calm_side(busy.transpose(Image.FLIP_LEFT_RIGHT)) == "left" and calm_side(im) == "left"
        make(busy, "over here", Path(t) / "side.jpg", layout="frame")
        assert LAST["side"] == "right"
        make(im, "one two three four five", Path(t) / "small.jpg", layout="band")
        assert 0 < LAST["type"] < 200, LAST
        assert make(im, "x", Path(t) / "s2.jpg", layout="split") == "frame" and LAST["fell"] == "no second picture"
        sh = sheet([Path(t) / "a.jpg", Path(t) / "band.jpg", Path(t) / "type.jpg"], "A title long enough to need a second line under the picture", Path(t) / "sheet.jpg", "2:09")
        assert Image.open(sh).size[0] == 24 + 344 * 3
        assert sheet([Path(t) / "v.jpg"], "Tall", Path(t) / "sheet-v.jpg").is_file()
        assert dhash(Path(t) / "a.jpg") == dhash(Path(t) / "a.jpg") and bin(dhash(Path(t) / "a.jpg") ^ dhash(Path(t) / "split.jpg")).count("1") > 6
        import numpy as np
        m = np.zeros((360, 640), np.uint8)
        m[80:300, 220:420] = 255
        m[10:16, 10:16] = 255                       # a speck
        a2, q = clean_mask(m)
        assert q["parts"] == 1 and q["solid"] > 0.9 and q["rag"] < 2 and a2[12, 12] == 0 and a2[180, 320] == 255, q
        m[200:270, 500:570] = 255                   # a scrap beside it, too large to be a speck
        m[40:110, 480:550] = 255
        assert clean_mask(m)[1]["main"] < 0.9 and clean_mask(m)[1]["parts"] == 3
        torn = np.zeros((360, 640), np.uint8)
        for x0 in range(40, 600, 44):               # a comb: one piece, a long torn edge
            torn[60:300, x0:x0 + 16] = 255
        torn[280:300, 40:600] = 255
        assert clean_mask(torn)[1]["rag"] > RAG_MAX, clean_mask(torn)[1]
    assert hexrgb("#4D8DFF") == (77, 141, 255)
    return 0
