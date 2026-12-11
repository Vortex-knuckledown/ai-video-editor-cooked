"""A scene written in Remotion (React) or in Manim (Python), beside the scenes written in HTML and GSAP.

The video's final render already goes through Remotion (the editor's Scene composition). This lets one scene's own
picture be a Remotion component too: springs, interpolate, sequences, transitions, shapes, Lottie, the things the
Remotion skill sets in the craft library teach. The scene is `EDIT/motion/<id>/remotion/Scene.tsx`; it is rendered with
the Remotion the editor already installed (no second copy), under the same render budget as every other clip, and
lands at `EDIT/motion/<id>/renders/clip.mp4` with a `gates.json`, which is where `studio.py build` looks.

A Manim scene is `EDIT/motion/<id>/manim/scene.py` with a class `SceneClip`: the engine the 3Blue1Brown channel
built for maths and diagrams (shapes that morph, graphs that draw, things that are built step by step). It runs in its
own Python (`~/.ai-video-editor/manim`, installed by `manim-setup`), one scene at a time under the same budget.

    python3 rscene.py new EDIT ID [manim]   the starter scene and this scene's brief (studio.py briefs calls it)
    python3 rscene.py check EDIT ID         render, look, gates.json, renders/sheet.png
    python3 rscene.py manim-setup           Manim into its own Python (about 300 MB; needs Homebrew for cairo and pango)
    python3 rscene.py demo
"""
import json
import os
import subprocess
import sys
from pathlib import Path

FPS = 30
HERE = Path(__file__).resolve().parent
PACKAGES = ("remotion", "@remotion/transitions", "@remotion/shapes", "@remotion/motion-blur", "@remotion/layout-utils",
            "@remotion/google-fonts", "@remotion/lottie", "@remotion/gsap", "gsap", "react")
STARTER = '''import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

// One scene of the video. The frame is the clock: nothing here may use time, random numbers or CSS animations.
// props: line (what is said), words ([{w, t}]: each word and the second it is said, from the scene's start), look ({ground, ink, accent}), dur.
export type SceneProps = { line: string; words: { w: string; t: number }[]; look: Record<string, string>; dur: number };

const Scene: React.FC<SceneProps> = ({ line, look }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width } = useVideoConfig();
  const rise = spring({ frame, fps, config: { damping: 200 } });
  const out = interpolate(frame, [durationInFrames - 12, durationInFrames - 1], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: look.ground || "#0B0D12", justifyContent: "center", alignItems: "center" }}>
      <div style={{ width: width * 0.12 * rise, height: 6, background: look.accent || "#FF5A1F", marginBottom: 36, opacity: out }} />
      <div style={{ color: look.ink || "#FFFFFF", fontFamily: "Helvetica Neue, Arial, sans-serif", fontWeight: 700, fontSize: width * 0.05,
        maxWidth: "76%", textAlign: "center", lineHeight: 1.12, opacity: rise * out, transform: `translateY(${(1 - rise) * 40}px)` }}>
        {line}
      </div>
    </AbsoluteFill>
  );
};

export default Scene;
'''
MANIM_STARTER = '''import json
from pathlib import Path

from manim import *

# One scene of the video, in Manim. props.json beside this file: line (what is said), words ([{w, t}]: each word and
# the second it is said), look ({ground, ink, accent}), dur (seconds: the animations and waits must add up to it).
P = json.loads((Path(__file__).parent / "props.json").read_text(encoding="utf-8"))
LOOK = P.get("look") or {}
INK, ACCENT = LOOK.get("ink") or "#FFFFFF", LOOK.get("accent") or "#FF5A1F"


class SceneClip(Scene):
    def construct(self):
        self.camera.background_color = LOOK.get("ground") or "#0B0D12"
        ring = Circle(radius=2.2, color=INK, stroke_width=6)
        dot = Dot(ring.point_from_proportion(0), color=ACCENT, radius=0.14)
        self.add(dot)                                             # the first frame is never empty
        self.play(Create(ring), MoveAlongPath(dot, ring), run_time=min(2.0, P["dur"] * 0.5), rate_func=smooth)
        left = P["dur"] - min(2.0, P["dur"] * 0.5)
        self.play(ring.animate.set_stroke(ACCENT), dot.animate.scale(1.6), run_time=max(0.1, left * 0.5))
        self.wait(max(0.01, left - max(0.1, left * 0.5)))         # hold to the end: the cut comes on the last frame
'''
MANIM_BRIEF = """# Scene {id}: a Manim scene ({n} of {total})

This scene is written in Manim (Python), not HTML. Do not write `index.html` and do not run `motion.py` for it.

- The file to write: `{dir}/manim/scene.py`. It defines `class SceneClip(Scene)` (or `ThreeDScene`, `MovingCameraScene`).
  A starter is there: replace its `construct`. `props.json` beside it holds the line, the words, the look and `dur`.
- The frame: {w} x {h}, {fps} frames a second. The scene's animations and waits must add up to {dur} s, to the tenth:
  give every `self.play` a `run_time` and close with a `self.wait` for what is left.
- Video: {title}. What the user asked for: {prompt}
- This scene shows: {visual}
- What is said over it: "{say}"   (before: "{before}"   after: "{after}")
- The words and the second each is said (`t`, from this scene's start; a thing arrives with its word, never before): {words}
- The look (use these colours; no others for type and ground): {look}
{first}{last}
Rules:
- {latex} Text is `Text("...", font="Helvetica Neue")` or `MarkupText`; numbers that change are `DecimalNumber` or `Integer`
  with a `ValueTracker`.
- Manim's frame is 8 units high and {fw:.2f} wide, the origin in the middle. Keep everything inside it, and out of the
  bottom fifth, where the video's own captions sit. No caption of the spoken line.
- Something is moving in every second, the first frame is not empty (`self.add` something before the first `play`),
  and the last frame holds.
- No internet, no files outside `{dir}`, no `subprocess` or `os.system`, no `random` without a fixed seed.
- How to write good Manim: `{craft}/adithya-s-k__manim_skill` and `{craft}/awesome-skills__manim-skill`, if they are
  there. Reference only: never run a script from the craft library.
{picks}
Check it, at most {rounds} rounds:

```bash
{env}python3 "{run}" "{me}" check "{edit}" {id}
```

It renders `{dir}/renders/clip.mp4`, prints each gate, and makes `{dir}/renders/sheet.png` (five frames). Look at the
sheet (Read it) every round: gates passing is not the scene looking right. A `FAIL` line says what to fix.
- Notes on this clip, if any: `notes.md` beside this brief. Do what they say.

Return one JSON object: {{"clip": "{id}", "pass": true|false, "render": "<clip.mp4>", "what": "<one line>", "failing": []}}
"""
BRIEF = """# Scene {id}: a Remotion scene ({n} of {total})

This scene is written in Remotion (React), not HTML. Do not write `index.html` and do not run `motion.py` for it.

- The file to write: `{dir}/remotion/Scene.tsx`. Its default export is the scene's component. A starter is there: replace it.
- The frame: {w} x {h}, {fps} frames a second, {dur} s ({frames} frames). The frame number is the only clock.
- Video: {title}. What the user asked for: {prompt}
- This scene shows: {visual}
- What is said over it: "{say}"   (before: "{before}"   after: "{after}")
- The words and the second each is said (`t`, from this scene's start; a thing arrives with its word, never before): {words}
- The look (use these colours; no others for type and ground): {look}
{first}{last}
Rules:
- Motion comes from `useCurrentFrame()` through `interpolate` and `spring`. No CSS transitions or keyframes, no
  `Date`, no `Math.random()` (use `random("seed")` from remotion), no `setTimeout`, no fetch from the internet.
- Import only what is installed: {packages}. Pictures and fonts go in `{dir}/assets` and are read with
  `staticFile("name")`.
- The scene fills the frame. No captions of the spoken line (the video adds its own), nothing in the bottom fifth
  where they sit, no title card that only repeats the line.
- Something is moving in every second, the first frame is not empty, and the last frame holds (the cut comes on it).
- How to write good Remotion: `{craft}/remotion-dev__skills` holds the Remotion project's own skill set, if it is
  there. Reference only: never run a script from the craft library.
{picks}
Check it, at most {rounds} rounds:

```bash
{env}python3 "{run}" "{me}" check "{edit}" {id}
```

It renders `{dir}/renders/clip.mp4`, prints each gate, and makes `{dir}/renders/sheet.png` (five frames). Look at the
sheet (Read it) every round: gates passing is not the scene looking right. A `FAIL` line says what to fix.
- Notes on this clip, if any: `notes.md` beside this brief. Do what they say.

Return one JSON object: {{"clip": "{id}", "pass": true|false, "render": "<clip.mp4>", "what": "<one line>", "failing": []}}
"""


def home():
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    return Path(h) if h else Path.home() / ".ai-video-editor"


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def remotion_dir():
    """The editor's installed Remotion project (setup puts it in the editor's home), else None."""
    d = home() / "remotion"
    return d if (d / "node_modules" / "@remotion" / "renderer").is_dir() and (d / "node_modules" / "@remotion" / "bundler").is_dir() else None


def manim_bin():
    """Manim in its own Python, or None when it is not installed."""
    for f in (home() / "manim" / "bin" / "manim", home() / "manim" / "Scripts" / "manim.exe"):
        if f.is_file():
            return f
    return None


def manim_setup():
    """Manim into `~/.ai-video-editor/manim`. Its drawing library (pycairo) is built on the computer, so cairo and pango
    come first, from Homebrew on a Mac."""
    import shutil
    d = home() / "manim"
    if manim_bin():
        print("manim ready")
        return 0
    brew = shutil.which("brew") or ("/opt/homebrew/bin/brew" if Path("/opt/homebrew/bin/brew").is_file() else None)
    if sys.platform == "darwin" and brew:
        subprocess.run([brew, "install", "-q", "cairo", "pango", "pkgconf"], env={**os.environ, "HOMEBREW_NO_AUTO_UPDATE": "1"}, timeout=1800)
    subprocess.run([sys.executable, "-m", "venv", str(d)], check=True)
    py = d / "bin" / "python" if (d / "bin").is_dir() else d / "Scripts" / "python.exe"
    env = {**os.environ, "PATH": (str(Path(brew).parent) + os.pathsep if brew else "") + os.environ.get("PATH", "")}
    r = subprocess.run([str(py), "-m", "pip", "install", "-q", "manim"], env=env, timeout=3600)
    if r.returncode or not manim_bin():
        print("ERROR: Manim did not install. On a Mac it needs Homebrew (for cairo and pango).")
        return 1
    print("manim ready")
    return 0


def engine_at(d):
    """Which engine a scene folder is written for: what `new` recorded, else what is there."""
    d = Path(d)
    try:
        e = (d / "engine").read_text(encoding="utf-8").strip()
    except OSError:
        e = ""
    return e if e in ("remotion", "manim") else "manim" if (d / "manim" / "scene.py").exists() and not (d / "remotion" / "Scene.tsx").exists() else "remotion"


def frames_of(dur):
    return max(2, round(float(dur) * FPS))


def write_entry(d, beat, look):
    """The small file Remotion starts from: the scene registered at this video's size and this line's length."""
    w, h = beat.get("size") or [1920, 1080]
    props = {"line": beat.get("line") or "", "words": beat.get("words") or [], "look": look or {}, "dur": beat["dur"]}
    (d / "remotion" / "index.tsx").write_text(
        'import React from "react";\nimport { Composition, registerRoot } from "remotion";\nimport Scene from "./Scene";\n\n'
        f"const PROPS = {json.dumps(props, ensure_ascii=False)};\n\n"
        "registerRoot(() => (\n"
        f'  <Composition id="RScene" component={{Scene as React.FC<any>}} width={{{int(w)}}} height={{{int(h)}}} fps={{{FPS}}} '
        f"durationInFrames={{{frames_of(beat['dur'])}}} defaultProps={{PROPS}} />\n));\n", encoding="utf-8")


def write_props(d, beat, look):
    (Path(d) / "manim" / "props.json").write_text(json.dumps(
        {"line": beat.get("line") or "", "words": beat.get("words") or [], "look": look or {}, "dur": beat["dur"]}, ensure_ascii=False), encoding="utf-8")


def new(d, beat, look, ctx=None, engine="remotion"):
    """The starter scene (kept if the scene is already written), what it is given, and this scene's brief. ctx: what the
    brief says about the video ({title, prompt, visual, before, after, n, total, run, edit, rounds, craft})."""
    import shutil
    d = Path(d)
    (d / "assets").mkdir(parents=True, exist_ok=True)
    (d / "beat.json").write_text(json.dumps(beat, ensure_ascii=False), encoding="utf-8")
    (d / "look.json").write_text(json.dumps(look or {}), encoding="utf-8")
    (d / "engine").write_text(engine, encoding="utf-8")
    c = ctx or {}
    w, h = beat.get("size") or [1920, 1080]
    n, total = c.get("n", 1), c.get("total", 1)
    if engine == "manim":
        (d / "manim").mkdir(exist_ok=True)
        if not (d / "manim" / "scene.py").exists():
            (d / "manim" / "scene.py").write_text(MANIM_STARTER, encoding="utf-8")
        write_props(d, beat, look)
        (d / "brief.md").write_text(MANIM_BRIEF.format(
            id=beat["id"], n=n, total=total, dir=d, w=w, h=h, fps=FPS, dur=beat["dur"], fw=8 * w / h,
            title=c.get("title", ""), prompt=c.get("prompt", ""), visual=c.get("visual", ""), say=beat.get("line", ""),
            before=c.get("before", ""), after=c.get("after", ""), words=json.dumps(beat.get("words") or [], ensure_ascii=False),
            look=json.dumps(look or {}), craft=home() / "craft-ext", rounds=c.get("rounds", 3), picks=c.get("craft", ""),
            latex="LaTeX is installed: `MathTex` and `Tex` work." if shutil.which("latex") else "LaTeX is not installed: never use `MathTex`, `Tex` or `Title`. A formula is built from `Text` pieces.",
            first="- The first scene: it hooks in the first second.\n" if n == 1 else "",
            last="- The last scene: it lands the idea and holds its final state.\n" if n == total else "",
            env=f'AI_EDITOR_HOME="{os.environ["AI_EDITOR_HOME"]}" ' if os.environ.get("AI_EDITOR_HOME") else "",
            run=c.get("run", "run.py"), me=Path(__file__).resolve(), edit=c.get("edit", d.parent.parent)), encoding="utf-8")
        return d / "brief.md"
    (d / "remotion").mkdir(parents=True, exist_ok=True)
    if not (d / "remotion" / "Scene.tsx").exists():
        (d / "remotion" / "Scene.tsx").write_text(STARTER, encoding="utf-8")
    write_entry(d, beat, look)
    (d / "brief.md").write_text(BRIEF.format(
        id=beat["id"], n=n, total=total, dir=d, w=w, h=h, fps=FPS, dur=beat["dur"], frames=frames_of(beat["dur"]),
        title=c.get("title", ""), prompt=c.get("prompt", ""), visual=c.get("visual", ""), say=beat.get("line", ""),
        before=c.get("before", ""), after=c.get("after", ""), words=json.dumps(beat.get("words") or [], ensure_ascii=False),
        look=json.dumps(look or {}), packages=", ".join(PACKAGES), craft=home() / "craft-ext", rounds=c.get("rounds", 3), picks=c.get("craft", ""),
        first="- The first scene: it hooks in the first second.\n" if n == 1 else "",
        last="- The last scene: it lands the idea and holds its final state.\n" if n == total else "",
        env=f'AI_EDITOR_HOME="{os.environ["AI_EDITOR_HOME"]}" ' if os.environ.get("AI_EDITOR_HOME") else "",
        run=c.get("run", "run.py"), me=Path(__file__).resolve(), edit=c.get("edit", d.parent.parent)), encoding="utf-8")
    return d / "brief.md"


def source_problems(src):
    """What a Remotion scene must not do, read from its source: anything that makes a frame differ between two renders."""
    import re
    bad = []
    for pat, why in ((r"\bMath\.random\s*\(", "Math.random(): use random(\"seed\") from remotion"),
                     (r"\bDate\.now\s*\(|\bnew Date\s*\(", "the clock (Date): the frame number is the only clock"),
                     (r"\bsetTimeout\s*\(|\bsetInterval\s*\(|requestAnimationFrame\s*\(", "a timer: drive motion from useCurrentFrame()"),
                     (r"https?://(?!www\.w3\.org)", "an internet address: put the file in assets and use staticFile()"),
                     (r"@keyframes|transition\s*:|animation\s*:", "a CSS animation or transition: it does not follow the frame")):
        if re.search(pat, src):
            bad.append(why)
    if "export default" not in src:
        bad.append("no default export: the scene's component must be the file's default export")
    if "useCurrentFrame" not in src:
        bad.append("useCurrentFrame() is never used: nothing would move")
    return bad


def manim_problems(src):
    import re
    bad = []
    for pat, why in ((r"\bsubprocess\b|os\.system|os\.popen", "it starts another program"),
                     (r"https?://|\burllib\b|\brequests\b|\bsocket\b", "it reaches for the internet: everything a scene needs is on this computer"),
                     (r"\brandom\.(?!seed)\w+\(|np\.random\.(?!seed|default_rng)\w+\(", None)):
        if re.search(pat, src):
            if why is None:
                if not re.search(r"random\.seed\(|default_rng\(\s*\d|np\.random\.seed\(", src):
                    bad.append("random numbers without a fixed seed: two renders would differ")
            else:
                bad.append(why)
    if not re.search(r"^class SceneClip\(", src, re.M):
        bad.append("no `class SceneClip(...)`: the scene's class must have that name")
    if not __import__("shutil").which("latex") and re.search(r"\b(MathTex|Tex|Title|SingleStringMathTex)\(", src):
        bad.append("MathTex / Tex need LaTeX, which is not installed: build the formula from Text")
    return bad


def render_manim(d, beat, look, out):
    """(ok, detail): the scene rendered by Manim in its own Python, at the video's size, moved to renders/clip.mp4."""
    import shutil
    mb = manim_bin()
    if not mb:
        return False, "Manim is not installed. Run: rscene.py manim-setup (or Settings > Downloads in the app)."
    w, h = beat.get("size") or [1920, 1080]
    write_props(d, beat, look)
    media = d / "manim" / "media"
    shutil.rmtree(media, ignore_errors=True)
    env = {**os.environ, "PATH": "/opt/homebrew/bin" + os.pathsep + os.environ.get("PATH", "")}       # ffmpeg, and the libraries Manim's text uses
    r = subprocess.run([str(mb), "render", "--resolution", f"{int(w)},{int(h)}", "--frame_rate", str(FPS), "--format", "mp4", "--media_dir", str(media),
                        "--output_file", "clip", "--disable_caching", "-v", "WARNING", "--progress_bar", "none", "scene.py", "SceneClip"],
                       cwd=d / "manim", capture_output=True, text=True, timeout=1800, env=env)
    made = sorted(media.rglob("clip.mp4"))
    if r.returncode or not made:
        return False, "\n".join(x for x in (r.stdout + "\n" + r.stderr).splitlines() if x.strip())[-1200:] or "the render did not finish"
    out.parent.mkdir(exist_ok=True)
    shutil.move(str(made[0]), str(out))
    shutil.rmtree(media, ignore_errors=True)
    return True, str(out)


def look_at(clip, dur, w, h):
    """({gate: [ok, detail]}, five frames) from the rendered file: its length, that it is not black or one flat
    colour, that it moves, that the first frame is not empty."""
    import cv2
    import numpy as np
    g = {}
    cap = cv2.VideoCapture(str(clip))
    n, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS) or FPS
    got = n / fps if fps else 0
    g["length"] = [abs(got - dur) <= 0.12, f"{got:.2f} s, wanted {dur:.2f} s"]
    size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    g["size"] = [size == (w, h), f"{size[0]} x {size[1]}, wanted {w} x {h}"]
    frames = []
    for k in range(5):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(n - 1, round(k * (n - 1) / 4)))
        ok, fr = cap.read()
        if ok:
            frames.append(fr)
    cap.release()
    if len(frames) < 5:
        g["frames"] = [False, "the file could not be read"]
        return g, frames
    small = [cv2.cvtColor(cv2.resize(f, (320, 180)), cv2.COLOR_BGR2GRAY).astype(np.float32) for f in frames]
    mid = small[2]
    g["picture"] = [mid.mean() >= 8 and mid.std() >= 4, f"middle frame brightness {mid.mean():.0f} of 255, variation {mid.std():.1f}" +
                    ("" if mid.mean() >= 8 and mid.std() >= 4 else ": black or one flat colour")]
    moved = [float(np.abs(a - b).mean()) for a, b in zip(small, small[1:])]
    g["motion"] = [max(moved) >= 0.6 and sum(1 for m in moved if m >= 0.15) >= 2,
                   "change between the five frames: " + " ".join(f"{m:.2f}" for m in moved) + ("" if max(moved) >= 0.6 else ": it barely moves")]
    g["first frame"] = [small[0].std() >= 2 or dur <= 2, f"variation {small[0].std():.1f}" + ("" if small[0].std() >= 2 or dur <= 2 else ": the first frame is empty")]
    return {k: [bool(v[0]), v[1]] for k, v in g.items()}, frames      # numpy's own true and false do not go into JSON


def check_now(d, workers=2):
    import cv2
    import numpy as np
    d = Path(d).resolve()
    beat, look = jload(d / "beat.json"), jload(d / "look.json", {}) or {}
    engine = engine_at(d)
    src_f = d / "manim" / "scene.py" if engine == "manim" else d / "remotion" / "Scene.tsx"
    if not beat or not src_f.exists():
        sys.exit("ERROR: no Remotion or Manim scene here. Run `rscene.py new EDIT ID` first.")
    rem = remotion_dir()
    if engine == "remotion" and not rem:
        sys.exit("ERROR: Remotion is not installed. Run the setup skill (it installs the renderer).")
    import shutil
    node = shutil.which("node")
    if not node:
        sys.exit("ERROR: Node is not on the PATH. The setup skill installs it.")
    prev = jload(d / "gates.json", {}) or {}
    w, h = beat.get("size") or [1920, 1080]
    g, out = {}, d / "renders" / "clip.mp4"
    bad = (manim_problems if engine == "manim" else source_problems)(src_f.read_text(encoding="utf-8"))
    g["source"] = [not bad, "; ".join(bad) or "ok"]
    frames = []
    if not bad and engine == "manim":
        ok, detail = render_manim(d, beat, look, out)
        g["render"] = [ok, detail]
        if ok:
            more, frames = look_at(out, float(beat["dur"]), int(w), int(h))
            g.update(more)
    elif not bad:
        write_entry(d, beat, look)
        out.parent.mkdir(exist_ok=True)
        out.unlink(missing_ok=True)
        r = subprocess.run([node, str(HERE / "rscene.mjs"), str(rem), str(d / "remotion" / "index.tsx"), str(d / "assets"), str(out), str(workers)],
                           cwd=rem, capture_output=True, text=True, timeout=1800)
        ok = r.returncode == 0 and out.exists()
        tail = "\n".join(x for x in (r.stdout + "\n" + r.stderr).splitlines() if x.strip() and not x.startswith("Rendered "))[-900:]
        g["render"] = [ok, str(out) if ok else tail or "the render did not finish"]
        if ok:
            more, frames = look_at(out, float(beat["dur"]), int(w), int(h))
            g.update(more)
    if len(frames) == 5:
        tiles = [cv2.resize(f, (480, round(480 * f.shape[0] / f.shape[1]))) for f in frames]
        cv2.imwrite(str(d / "renders" / "sheet.png"), np.hstack(tiles))
    res = {"pass": all(v[0] for v in g.values()), "round": int(prev.get("round", 0)) + 1, "engine": engine, "gates": g,
           "render": str(out), "sheet": str(d / "renders" / "sheet.png")}
    (d / "gates.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in g.items():
        print(f"{'ok  ' if v[0] else 'FAIL'} {k}: {v[1]}")
    print(("PASS " if res["pass"] else "NOT PASSED ") + f"round {res['round']}   sheet: {res['sheet']}")
    return 0 if res["pass"] else 1


def check(d):
    """One render at a time per slot, the budget every clip shares (motion.py render_budget), so Remotion scenes and
    HTML scenes rendering together never start more Chromes than the computer has memory for."""
    slots, workers = 1, 2
    try:
        import motion                                         # the editor's: on the path when studio.py called us
        slots, workers = motion.render_budget()
    except Exception:   # noqa: BLE001
        pass
    try:
        import fcntl
    except ImportError:
        return check_now(d, workers)
    import time
    sd = home() / "render-slots"
    sd.mkdir(parents=True, exist_ok=True)
    said = False
    while True:
        for i in range(slots):
            f = open(sd / f"{i}.lock", "w", encoding="utf-8")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                f.close()
                continue
            try:
                return check_now(d, workers)
            finally:
                f.close()
        if not said:
            print("waiting for a free render slot (other clips are rendering; this wait is normal, not a failure)", flush=True)
            said = True
        time.sleep(3)


def demo():
    import tempfile
    assert not source_problems(STARTER), source_problems(STARTER)
    assert any("Math.random" in b for b in source_problems(STARTER + "\nconst x = Math.random();"))
    assert any("CSS" in b for b in source_problems(STARTER.replace("opacity: out", "opacity: out, transition: 'all 1s'")))
    assert any("default export" in b for b in source_problems("import {useCurrentFrame} from 'remotion';"))
    assert frames_of(2.5) == 75
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "edit" / "motion" / "s1"
        beat = {"id": "s1", "dur": 2.0, "size": [1280, 720], "line": "Honey never spoils.", "words": [{"w": "Honey", "t": 0.1}]}
        b = new(d, beat, {"ground": "#0B0D12", "ink": "#FFFFFF", "accent": "#FF5A1F"}, {"n": 1, "total": 1})
        t = b.read_text(encoding="utf-8")
        assert "Scene.tsx" in t and "1280 x 720" in t and "60 frames" in t and "first scene" in t and "{" + "id}" not in t
        e = (d / "remotion" / "index.tsx").read_text(encoding="utf-8")
        assert 'id="RScene"' in e and "durationInFrames={60}" in e and "width={1280}" in e and "Honey never spoils." in e
        (d / "remotion" / "Scene.tsx").write_text("// mine\n" + STARTER, encoding="utf-8")
        new(d, beat, {}, {})
        assert (d / "remotion" / "Scene.tsx").read_text(encoding="utf-8").startswith("// mine"), "a written scene is kept"
        assert engine_at(d) == "remotion"
        if remotion_dir() and "--render" in sys.argv:          # the real thing: about 20 s
            assert check_now(d) == 0 and (d / "renders" / "clip.mp4").exists() and (d / "renders" / "sheet.png").exists()
            print("rendered", d / "renders" / "clip.mp4")
        m = Path(td) / "edit" / "motion" / "m1"
        bm = new(m, {**beat, "id": "m1"}, {"ground": "#0B0D12", "ink": "#FFFFFF", "accent": "#FF5A1F"}, {"n": 2, "total": 2}, engine="manim")
        tm = bm.read_text(encoding="utf-8")
        assert "manim/scene.py" in tm and "SceneClip" in tm and "14.22 wide" in tm and "last scene" in tm and engine_at(m) == "manim"
        assert json.loads((m / "manim" / "props.json").read_text(encoding="utf-8"))["dur"] == 2.0
        assert not [b for b in manim_problems(MANIM_STARTER) if "LaTeX" not in b], manim_problems(MANIM_STARTER)
        assert any("SceneClip" in b for b in manim_problems("from manim import *\nclass Other(Scene): pass"))
        assert any("another program" in b for b in manim_problems(MANIM_STARTER + "\nimport subprocess"))
        assert any("seed" in b for b in manim_problems(MANIM_STARTER + "\nimport random\nx = random.random()"))
        if manim_bin() and "--render" in sys.argv:
            assert check_now(m) == 0 and (m / "renders" / "clip.mp4").exists()
            print("rendered", m / "renders" / "clip.mp4")
    print("rscene demo ok")
    return 0


def main(argv):
    cmd = argv[0] if argv else "demo"
    if cmd == "demo":
        return demo()
    if cmd == "manim-setup":
        return manim_setup()
    if cmd in ("new", "check") and len(argv) >= 3:
        d = Path(argv[1]).resolve() / "motion" / argv[2]
        if cmd == "check":
            return check(d)
        beat = jload(d / "beat.json")
        if not beat:
            sys.exit("ERROR: no beat.json for this scene. Run studio.py briefs first.")
        look = (jload(d.parent / "beats.json", {}) or {}).get("look") or jload(d / "look.json", {}) or {}
        print(new(d, beat, look, {"edit": Path(argv[1]).resolve()}, engine="manim" if "manim" in argv[3:] else "remotion"))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
