"""Free 3D models, type and icons for animated scenes, fetched onto THIS computer from where they are published, into
~/.ai-video-editor/assets3d (models), fonts and icons. Nothing of them is in this repository or in the app's download.

    people      Mesh2Motion: a rigged human with 29 looks and 250 animations (walk, talk, sit, carry, fall...), and
                animals (fox, horse, bird, shark, snake, spider, dragon, kaiju), each with its clips. CC0.
    kaykit      KayKit by Kay Lousberg: ten kits in one chunky style (adventurers, skeletons, a city, a dungeon,
                furniture, a restaurant, a space base, medieval tiles, prototype pieces). CC0.
    quaternius  Quaternius: 1,500 low-poly models (animals, dinosaurs, people, buildings, streets, interiors, nature,
                ships, spaceships, vehicles), from a mirror of his CC0 packs (trebeljahr/quaternius-showcase).
    fonts       Ten open titling families from Google Fonts (SIL Open Font Licence).
    icons       Phosphor icons, six weights (MIT).

    python3 assets3d.py setup [pack ...]     fetch what is missing, then write assets3d/INDEX.md
    python3 assets3d.py index                write INDEX.md again
    python3 assets3d.py status
    python3 assets3d.py find <word> [...]    the models whose pack, folder or name has every word

Everything is data (models, fonts, pictures): nothing fetched is run. Archives are read as streams, only the wanted
members are written, and nothing is written outside its own folder.
"""
import json
import os
import re
import sys
import tarfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = {"User-Agent": "cooked-studio/1.0"}
M2M = "https://raw.githubusercontent.com/Mesh2Motion/mesh2motion-app/main/static/assets/"
KAYKIT = ("Character-Pack-Adventures", "Character-Pack-Skeletons", "City-Builder-Bits", "Dungeon-Remastered", "Furniture-Bits", "Halloween-Bits",
          "Medieval-Hexagon-Pack", "Prototype-Bits", "Restaurant-Bits", "Space-Base-Bits")
FONTS = {"Inter.ttf": "inter/Inter%5Bopsz,wght%5D.ttf", "BricolageGrotesque.ttf": "bricolagegrotesque/BricolageGrotesque%5Bopsz,wdth,wght%5D.ttf",
         "SpaceGrotesk.ttf": "spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf", "Fraunces.ttf": "fraunces/Fraunces%5BSOFT,WONK,opsz,wght%5D.ttf",
         "BebasNeue.ttf": "bebasneue/BebasNeue-Regular.ttf", "PlayfairDisplay.ttf": "playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf",
         "JetBrainsMono.ttf": "jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf", "InstrumentSerif.ttf": "instrumentserif/InstrumentSerif-Regular.ttf",
         "Archivo.ttf": "archivo/Archivo%5Bwdth,wght%5D.ttf"}
GFONT = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
PHOSPHOR = "https://registry.npmjs.org/@phosphor-icons/core/-/core-2.1.1.tgz"
MAX_FILE = 60_000_000
PACKS = ("people", "kaykit", "quaternius", "fonts", "icons")
NOTE = """# 3D models on this computer

Free models fetched from their publishers. In a scene they are at `./assets/models/<the path below>`.

- **Pick one family for a film and stay in it** (people + kaykit are chunky and friendly; quaternius is clean low-poly):
  two styles in one frame look like two videos.
- Load with `GLTFLoader` (`three/addons/loaders/GLTFLoader.js`), after `loader.setMeshoptDecoder(MeshoptDecoder)` (from
  `three/addons/libs/meshopt_decoder.module.js`: some files are packed). Wait for every load before the first frame is drawn.
- `people/<rig>/model.glb` (or a look in `variations/`) is the body; each file in `animations/` holds ONE clip on the
  same skeleton: load it, take `gltf.animations[0]`, play it on the body's `AnimationMixer`, and set the pose from the
  timeline with `mixer.setTime(t)`. Never `mixer.update(clock)`.
- Models come in different sizes: measure each with `new THREE.Box3().setFromObject(obj)` and scale it to the size the
  scene needs (a person about 1.75 units tall), then stand it on the ground.
- Give models the film's own light and materials (tint to the palette, one roughness) so they belong to the design.
- Find one: `python3 assets3d.py find ship` (or grep this file).

"""


def home():
    h = os.environ.get("AI_EDITOR_HOME", "").strip()
    return Path(h) if h else Path.home() / ".ai-video-editor"


def root():
    return home() / "assets3d"


def get(url, timeout=120, most=MAX_FILE):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:   # noqa: S310
        data = r.read(most + 1)
    if len(data) > most:
        raise OSError("too large")
    return data


def save(dest, data):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.part{os.getpid()}")
    part.write_bytes(data)
    part.replace(dest)


def inside(base, parts):
    """base/<parts> when that stays inside base, else None. parts: path pieces from an archive or a manifest."""
    parts = [p for p in parts if p not in ("", ".", "..")]
    if not parts or any("\x00" in p or p.startswith("/") for p in parts):
        return None
    out = Path(base).joinpath(*parts)
    return out if Path(base).resolve() in out.resolve().parents else None


def from_tar(url, base, keep, strip=1, most=4000):
    """Members of a .tar.gz written under base when keep(path) returns the path to write (or None). Regular files only."""
    n = 0
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r, tarfile.open(fileobj=r, mode="r|gz") as tar:   # noqa: S310
        for m in tar:
            if not m.isfile() or m.size > MAX_FILE or n >= most:
                continue
            path = "/".join(m.name.split("/")[strip:])
            rel = keep(path)
            out = inside(base, rel.split("/")) if rel else None
            f = tar.extractfile(m) if out else None
            if f is None:
                continue
            save(out, f.read())
            n += 1
    return n


def fetch_people():
    d = root() / "people"
    man = json.loads(get(M2M + "manifest.json").decode("utf-8"))
    files = []
    for rig in (man.get("rigs") or {}).values():
        for x in [rig.get("model") or {}] + list(rig.get("variations") or []) + list(rig.get("animations") or []):
            f = str(x.get("file") or "")
            if re.fullmatch(r"[\w .()+-]+(/[\w .()+-]+)*\.glb", f):
                files.append(f)

    def one(f):
        out = inside(d, f.split("/"))
        if out is None or (out.is_file() and out.stat().st_size > 500):
            return 0
        try:
            save(out, get(M2M + urllib.parse.quote(f)))
            return 1
        except OSError:
            return 0
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, files))
    have = sum(1 for f in files if (d / f).is_file())
    save(d / "manifest.json", json.dumps({k: {"animations": [{"name": a.get("name"), "file": a.get("file"), "loop": a.get("loop"), "seconds": a.get("duration")} for a in r.get("animations") or []],
                                              "looks": [v.get("file") for v in r.get("variations") or []], "model": (r.get("model") or {}).get("file")}
                                          for k, r in (man.get("rigs") or {}).items()}, indent=1).encode("utf-8"))
    if have >= len(files) * 0.97 and files:
        save(d / ".fetched", json.dumps({"from": "github.com/Mesh2Motion/mesh2motion-app", "licence": "CC0-1.0", "files": have}).encode("utf-8"))
    return have


def fetch_kaykit():
    d, n = root() / "kaykit", 0
    for name in KAYKIT:
        sub = d / name.lower()
        if (sub / ".fetched").is_file():
            continue

        def keep(path):
            low = path.lower()
            if low.endswith((".gltf", ".glb", ".bin", ".png", ".jpg")) and "/gltf/" in "/" + low:
                return path.split("/gltf/", 1)[1] if "/gltf/" in path else path.rsplit("/", 1)[-1]
            return "LICENSE.txt" if low.endswith("license.txt") and path.count("/") == 0 else None
        try:
            got = from_tar(f"https://codeload.github.com/KayKit-Game-Assets/KayKit-{name}-1.0/tar.gz/HEAD", sub, keep)
        except (OSError, tarfile.TarError):
            got = 0
        if got > 3:
            save(sub / ".fetched", json.dumps({"from": f"github.com/KayKit-Game-Assets/KayKit-{name}-1.0", "licence": "CC0-1.0", "files": got}).encode("utf-8"))
        n += got
    if all((d / k.lower() / ".fetched").is_file() for k in KAYKIT):
        save(d / ".fetched", b"{}")
    return n


def fetch_quaternius():
    d = root() / "quaternius"

    def keep(path):
        if path.startswith("public/glb/") and path.lower().endswith(".glb"):
            return path[len("public/glb/"):]
        return "LICENSES.md" if path == "LICENSES.md" else None
    n = from_tar("https://codeload.github.com/trebeljahr/quaternius-showcase/tar.gz/HEAD", d, keep)
    if n > 200:
        save(d / ".fetched", json.dumps({"from": "quaternius.com packs, mirrored at github.com/trebeljahr/quaternius-showcase", "licence": "CC0-1.0", "files": n}).encode("utf-8"))
    return n


def fetch_fonts():
    d, n = home() / "fonts", 0
    for name, path in FONTS.items():
        if (d / name).is_file() and (d / name).stat().st_size > 20000:
            n += 1
            continue
        try:
            save(d / name, get(GFONT + path, most=12_000_000))
            n += 1
        except OSError:
            pass
    if n == len(FONTS):
        save(d / ".open-fonts", json.dumps({"from": "github.com/google/fonts (ofl/)", "licence": "OFL-1.1", "files": sorted(FONTS)}).encode("utf-8"))
    return n


def fetch_icons():
    d = home() / "icons" / "phosphor"
    n = from_tar(PHOSPHOR, d, lambda p: p[len("assets/"):] if p.startswith("assets/") and p.endswith(".svg") else ("LICENSE" if p == "LICENSE" else None), most=12000)
    if n > 1000:
        save(d / ".fetched", json.dumps({"from": "npm @phosphor-icons/core 2.1.1", "licence": "MIT", "files": n}).encode("utf-8"))
    return n


FETCH = {"people": fetch_people, "kaykit": fetch_kaykit, "quaternius": fetch_quaternius, "fonts": fetch_fonts, "icons": fetch_icons}


def ready(pack):
    return {"people": root() / "people" / ".fetched", "kaykit": root() / "kaykit" / ".fetched", "quaternius": root() / "quaternius" / ".fetched",
            "fonts": home() / "fonts" / ".open-fonts", "icons": home() / "icons" / "phosphor" / ".fetched"}[pack].is_file()


def models():
    """[(pack, path under assets3d, name)] of every model on this computer."""
    out = []
    for f in sorted(root().rglob("*")) if root().is_dir() else []:
        if f.suffix.lower() in (".glb", ".gltf") and "/animations/" not in f.as_posix():
            rel = f.relative_to(root()).as_posix()
            out.append((rel.split("/")[0], rel, re.sub(r"[_-]+", " ", f.stem)))
    return out


def index():
    ms = models()
    out = [NOTE]
    try:
        man = json.loads((root() / "people" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        man = {}
    if man:
        out.append("## people (Mesh2Motion, CC0): bodies and their animation clips\n")
        for rig, r in man.items():
            clips = ", ".join(str(a.get("name")) for a in r.get("animations") or [])
            looks = ", ".join(Path(str(v)).stem for v in r.get("looks") or [])
            out.append(f"- **{rig}**: `people/{r.get('model')}`" + (f"; looks in `people/{rig}/variations/`: {looks}" if looks else "") + f"\n  clips in `people/{rig}/animations/<name>.glb` (file names lower case, as in `people/manifest.json`): {clips}")
        out.append("")
    by = {}
    for pack, rel, _ in ms:
        if pack == "people":
            continue
        parts = rel.split("/")
        by.setdefault((pack, "/".join(parts[1:-1])), []).append(parts[-1])
    last = None
    for (pack, folder), names in sorted(by.items()):
        if pack != last:
            out.append(f"\n## {pack} (CC0)\n")
            last = pack
        out.append(f"- `{pack}/{folder + '/' if folder else ''}`: " + ", ".join(sorted(names)))
    root().mkdir(parents=True, exist_ok=True)
    (root() / "INDEX.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    return len(ms)


def status():
    return {"packs": {p: ready(p) for p in PACKS}, "models": len(models()), "index": str(root() / "INDEX.md"), "folder": str(root())}


def note():
    """The line a brief carries when models are on this computer, else nothing."""
    if not (root() / "INDEX.md").is_file() or not any(ready(p) for p in ("people", "kaykit", "quaternius")):
        return ""
    return (f"- **3D models on this computer.** `{root() / 'INDEX.md'}` lists free models (a rigged human with 250 animations and 29 looks, animals, "
            "buildings, streets, interiors, nature, ships, vehicles, props). When the scene shows a person, an animal or a place, grep it and use a "
            "real model instead of boxes and cylinders; in the scene they are under `./assets/models/`. One model family for the whole film (the "
            "direction says which), tinted to the film's palette. Poses come from `mixer.setTime(t)`; every load finishes before frame 0.\n")


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "setup":
        want = [a for a in argv[1:] if a in PACKS] or list(PACKS)
        bad = 0
        for p in want:
            if ready(p):
                print(f"{p}: ready", flush=True)
                continue
            try:
                n = FETCH[p]()
            except Exception as e:   # noqa: BLE001
                n = f"not fetched ({type(e).__name__})"
            ok = ready(p)
            bad += not ok
            print(f"{p}: {'ready' if ok else 'incomplete'} ({n})", flush=True)
        print(f"MODELS {index()} models in {root() / 'INDEX.md'}")
        return 1 if bad else 0
    if cmd == "index":
        print(f"MODELS {index()} models in {root() / 'INDEX.md'}")
        return 0
    if cmd == "find":
        words = [w.lower() for w in argv[1:]]
        for pack, rel, name in models():
            if all(w in (rel + " " + name).lower() for w in words):
                print(rel)
        return 0
    if cmd == "demo":
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            os.environ["AI_EDITOR_HOME"] = td
            assert inside(td, ["a", "..", "b.glb"]) == Path(td) / "a" / "b.glb" and inside(td, ["..", ".."]) is None and inside(td, ["/etc", "x"]) is None
            (root() / "kaykit" / "city").mkdir(parents=True)
            (root() / "kaykit" / "city" / "house_A.gltf").write_text("{}", encoding="utf-8")
            (root() / "people" / "human" / "animations").mkdir(parents=True)
            (root() / "people" / "human" / "model.glb").write_bytes(b"x")
            (root() / "people" / "human" / "animations" / "walk.glb").write_bytes(b"x")
            save(root() / "people" / "manifest.json", json.dumps({"human": {"model": "human/model.glb", "looks": [], "animations": [{"name": "Walk"}]}}).encode("utf-8"))
            assert index() == 2 and "house_A.gltf" in (root() / "INDEX.md").read_text(encoding="utf-8") and "Walk" in (root() / "INDEX.md").read_text(encoding="utf-8")
            assert not note() and not any(status()["packs"].values())
            save(root() / "kaykit" / ".fetched", b"{}")
            assert "assets/models" in note()
        print("assets3d demo ok")
        return 0
    print(json.dumps(status(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
