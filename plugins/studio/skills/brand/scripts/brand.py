#!/usr/bin/env python3
"""The user's brand kit (the Brand page's BRAND.md), as the videos Framewise makes from a prompt use it: the colours
and fonts of every scene, the logo, how the script sounds, the words it uses and never uses.

  brand.py show            what the kit gives a video, or that there is none / it is switched off
  brand.py check EDIT      FIX lines (exit 1) where EDIT/scenes.json breaks the kit (a word to avoid, a missing must)
  brand.py demo            self-check
"""
import argparse
import json
import re
import sys
from pathlib import Path


def editor_lib():
    p = Path(__file__).resolve().parents[4] / "ai-editor" / "lib"
    for x in (p, p / "ai_editor"):
        if str(x) not in sys.path:
            sys.path.insert(0, str(x))


def kit(brand=None):
    """The kit as a video uses it, or None (no kit saved, or the Brand page's "Use for every video" is off).
    {look: {ground, ink, accent, font}, logo, voice, use, avoid, do, dont, captions, sounds, notes}."""
    editor_lib()
    try:
        import brandkit
        import profile as prof
        b = brand if brand is not None else (brandkit.read_profile().get("brand") or {})
        if not b or not (b.get("kit") or brand is not None) or b.get("use_creator"):
            return None
        raw = prof.brand_look(b)
        look = {x: raw[x] for x in ("ground", "ink", "accent") if raw.get(x)}
        if raw.get("font_display") or raw.get("font"):
            look["font"] = raw.get("font_display") or raw.get("font")
    except Exception:
        return None
    if b.get("font"):
        look["font"] = b["font"]
    logo = b.get("logo")
    if logo and not re.match(r"^(https?:)?//", str(logo)) and not Path(str(logo)).is_file():
        logo = None
    lst = lambda v: [str(x).strip() for x in (v if isinstance(v, list) else [v] if v else []) if str(x).strip()]      # noqa: E731
    out = {"look": look, "logo": logo, "voice": " ".join(lst(b.get("voice"))), "use": lst(b.get("use")), "avoid": lst(b.get("avoid")),
           "do": lst(b.get("do")), "dont": lst(b.get("dont")), "captions": " ".join(lst(b.get("captions"))),
           "sounds": " ".join(lst(b.get("sounds"))), "notes": " ".join(lst(b.get("notes")))}
    return out if any(v for v in out.values()) else None


def look_onto(look, k=None):
    """The video's look with the kit's colours and font over it. The kit wins: that is what "Use for every video" means."""
    k = kit() if k is None else k
    if not k:
        return look
    out = dict(look)
    for key in ("ground", "ink", "accent", "font"):
        if k["look"].get(key):
            out[key] = k["look"][key]
    if k["look"].get("ground") and "paper" in out and not k["look"].get("paper"):
        out["paper"] = k["look"].get("ink") or out["paper"]            # a card on the ground is the ink's colour, never the old preset's cream
    out["name"] = "brand"
    return out


def note(k=None):
    """What a scene builder is told about the brand: one paragraph, no braces."""
    k = kit() if k is None else k
    if not k:
        return ""
    bits = ["its colours and font are already this scene's look: use those and no others"]
    if k["logo"]:
        bits.append(f"the logo is `{k['logo']}` (use the file as it is, never redraw it; only where a scene calls for it)")
    if k["do"]:
        bits.append("always: " + "; ".join(k["do"][:4]))
    if k["dont"]:
        bits.append("never: " + "; ".join(k["dont"][:4]))
    if k["notes"]:
        bits.append(k["notes"][:240])
    return ("The user's brand kit applies to this video: " + ". ".join(bits) + ".").replace("{", "(").replace("}", ")")


def script_note(k=None):
    """What whoever writes the script is told."""
    k = kit() if k is None else k
    if not k:
        return "No brand kit is in use: the look comes from the script's own \"look\"."
    out = ["A brand kit is in use (the Brand page). The script follows it:"]
    for label, key in (("How it sounds", "voice"), ("Words to use", "use"), ("Words never to use", "avoid"), ("Always", "do"), ("Never", "dont"),
                       ("Captions", "captions"), ("Sounds", "sounds"), ("Notes", "notes")):
        v = k[key]
        if v:
            out.append(f"- {label}: " + ("; ".join(v) if isinstance(v, list) else v))
    out.append("- Colours and font: " + json.dumps(k["look"]) + " (applied to every scene by itself; leave \"look\" out of scenes.json or set it to a preset)")
    if k["logo"]:
        out.append(f"- Logo: {k['logo']} (the last scene may end on it)")
    return "\n".join(out)


def problems(edit, k=None):
    k = kit() if k is None else k
    if not k:
        return []
    try:
        sc = json.loads((Path(edit) / "scenes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"cannot read the script: {e}"]
    out = []
    for s in sc.get("scenes") or []:
        text = " ".join(str(s.get(x) or "") for x in ("say", "text")).lower()
        for w in k["avoid"]:
            if re.search(r"(?<![a-z0-9])" + re.escape(w.lower()) + r"(?![a-z0-9])", text):
                out.append(f"scene {s.get('id')}: says \"{w}\", which the brand kit lists under words to avoid")
    if isinstance(sc.get("look"), dict):
        out.append("scenes.json sets its own \"look\" colours while a brand kit is in use: leave \"look\" out (or a preset name); the kit's colours and font are applied")
    return out


def demo():
    b = {"kit": "x", "colors": ["#FFFFFF", "#111111", "#0A66FF"], "roles": {"ground": "#FFFFFF", "ink": "#111111", "accent": "#0A66FF"},
         "font": "Inter", "voice": "plain and dry", "avoid": ["game-changer", "AI"], "do": ["end on the logo"], "use_creator": False}
    k = kit(b)
    assert k and k["look"] == {"ground": "#FFFFFF", "ink": "#111111", "accent": "#0A66FF", "font": "Inter"}, k
    assert kit({**b, "use_creator": True}) is None and kit({}) is None
    lk = look_onto({"ground": "#000000", "ink": "#EEEEEE", "accent": None, "font": "X", "paper": "#FDF8EC", "radius": 28}, k)
    assert lk["ground"] == "#FFFFFF" and lk["font"] == "Inter" and lk["radius"] == 28 and lk["paper"] == "#111111" and lk["name"] == "brand"
    assert look_onto({"ground": "#000"}, False) == {"ground": "#000"} and "{" not in note(k) and "end on the logo" in note(k)
    assert "plain and dry" in script_note(k) and "No brand kit" in script_note(False)
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "scenes.json").write_text(json.dumps({"look": {"ground": "#123456"}, "scenes": [
            {"id": "a", "say": "This is a game-changer."}, {"id": "b", "say": "Paint the wall, said the maid."}]}), encoding="utf-8")
        p = problems(t, k)
        assert len(p) == 2 and "game-changer" in p[0] and "look" in p[1], p      # "AI" is not found inside "said" or "maid"
        assert problems(t, False) == []
    print("brand demo ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("show")
    sp.add_parser("check").add_argument("edit")
    sp.add_parser("demo")
    a = ap.parse_args()
    if a.cmd == "demo":
        return demo()
    if a.cmd == "show":
        print(script_note())
        return 0
    errs = problems(a.edit)
    for e in errs:
        print("FIX  " + e)
    if not errs:
        print("the script keeps to the brand kit" if kit() else "no brand kit in use")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
