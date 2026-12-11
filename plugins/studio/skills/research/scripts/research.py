#!/usr/bin/env python3
"""The research behind a video, checked: enough pages from enough sites, the sections a script is written from, and
every number the script says traced back to the research.

  research.py need EDIT        how many pages and sites this video's length asks for
  research.py check EDIT       FIX lines (exit 1) until EDIT/research.md is enough to write from
  research.py claims EDIT      every number in EDIT/scenes.json that research.md does not hold (exit 1 when any)
  research.py demo             self-check
"""
import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path

SECTIONS = [("watching", r"what people are (watching|asking)|trending", "## What people are watching and asking",
             "what is searched, watched and reported on this topic now, then one line: the angle this video takes"),
            ("facts", r"facts?\b|what is true|findings", "## Facts",
             "one fact a line, each ending in its source number like [2]; numbers with their unit and year"),
            ("wrong", r"what people get wrong|myths?|misconceptions?|disputed|not sure", "## What people get wrong",
             "what is often said and is not true, and what the sources disagree on (write \"nothing found\" if so)"),
            ("sources", r"sources?\b|references?\b", "## Sources", "a numbered list: [1] title, who published it, the year, the link")]
ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
        "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALE = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
SMALL = 3          # "three reasons", "two parts": counting words, not facts


def seconds_of(edit):
    try:
        b = json.loads((Path(edit) / "brief.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        b = {}
    return float(b.get("minutes") or 0) * 60 or float(b.get("length") or 0) or 30.0


def need(seconds):
    """(pages, sites): a short video still rests on more than one page."""
    return (10, 5) if seconds >= 240 else (7, 4) if seconds >= 120 else (5, 3) if seconds >= 60 else (4, 3)


def links(text):
    urls = set(u.rstrip(".,;") for u in re.findall(r"https?://[^\s)>\]]+", text))
    return urls, {re.sub(r"^www\.", "", urllib.parse.urlsplit(u).netloc) for u in urls}


def gaps(edit):
    edit = Path(edit)
    try:
        r = (edit / "research.md").read_text(encoding="utf-8")
    except OSError:
        return [f"no {edit / 'research.md'}: research the topic first (the research skill), then write the script from it"]
    out = []
    pages, sites = need(seconds_of(edit))
    urls, hosts = links(r)
    if len(urls) < pages or len(hosts) < sites:
        out.append(f"research.md rests on {len(urls)} page(s) from {len(hosts)} site(s): this video needs {pages} or more pages from at least {sites} sites "
                   "(the primary source, a reference work, the body that counts the numbers, recent news)")
    heads = [re.sub(r"^#+\s*", "", ln).strip() for ln in r.splitlines() if re.match(r"#{1,4}\s+\S", ln)]
    for key, pat, title, what in SECTIONS:
        if not any(re.match(pat, h, re.I) for h in heads):
            out.append(f"research.md has no \"{title}\" section: {what}")
    body = section(r, SECTIONS[1][1])
    facts = [ln for ln in body.splitlines() if re.match(r"\s*([-*]|\d+[.)])\s+\S", ln)]
    cited = [ln for ln in facts if re.search(r"\[\d+\]", ln)]
    if body and len(facts) < 5:
        out.append(f"\"## Facts\" holds {len(facts)} fact(s): a script needs at least 5 to choose from, one a line")
    elif facts and len(cited) < len(facts):
        out.append(f"{len(facts) - len(cited)} fact(s) name no source: end each with its number in \"## Sources\", like [2]")
    if re.search(r"^[#\s]*the angle", r, re.I | re.M) is None and not re.search(r"\bangle\b.{0,40}:", r, re.I):
        out.append("research.md never says the angle this video takes: one line, \"The angle: ...\", chosen because of what was found")
    return out


def section(text, pat):
    out, on = [], False
    for ln in text.splitlines():
        m = re.match(r"#{1,4}\s+(.*)", ln)
        if m:
            on = bool(re.match(pat, m.group(1).strip(), re.I))
            continue
        if on:
            out.append(ln)
    return "\n".join(out)


def spoken(words):
    """A number said in words ("seventy-six thousand") as a number, else None."""
    total = cur = 0
    seen = False
    for w in words:
        if w in ONES:
            cur += ONES[w]
        elif w in TENS:
            cur += TENS[w]
        elif w == "hundred":
            cur = (cur or 1) * 100
        elif w in SCALE:
            total += (cur or 1) * SCALE[w]
            cur = 0
        elif w in ("and", "a"):
            continue
        else:
            return None
        seen = True
    return total + cur if seen else None


def numbers(text):
    """Every number a text states, as floats: digits (10,000  7%  $76.1k  1.5 million) and words (seventy-six thousand)."""
    out = set()
    t = str(text).lower().replace("−", "-")
    for m in re.finditer(r"(\d[\d,]*\.?\d*)\s*(k|m|bn|b|thousand|million|billion|trillion|percent|%)?", t):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        v *= {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9, "trillion": 1e12}.get(m.group(2) or "", 1)
        out.add(v)
    run = []
    for w in re.findall(r"[a-z]+|[^a-z\s]", t.replace("-", " ")) + ["."]:
        if w in ONES or w in TENS or w in SCALE or (run and w == "and"):
            run.append(w)
            continue
        while run and run[-1] == "and":
            run.pop()
        v = spoken(run) if run else None
        if v is not None:
            out.add(float(v))
        run = []
    return out


def near(v, have):
    """Is this number in the research? The same value, or the research's value rounded the way a voice says it
    (76,123 said as "seventy-six thousand"; 19.67 shown as 19.7)."""
    for h in have:
        if h == v:
            return True
        if h and abs(v - h) / abs(h) <= 0.03 and v != 0:
            return True
    return False


def claims(edit):
    """Numbers the script states that the research does not hold."""
    edit = Path(edit)
    try:
        r = (edit / "research.md").read_text(encoding="utf-8")
        sc = json.loads((edit / "scenes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"cannot read the research or the script: {e}"]
    have = numbers(r)
    out = []
    for s in sc.get("scenes") or []:
        said = numbers(" ".join(str(s.get(k) or "") for k in ("say", "text")))
        for v in sorted(said):
            if abs(v) <= SMALL or near(v, have):
                continue
            out.append(f"scene {s.get('id')}: {v:g} is in the script and nowhere in research.md "
                       "(find it in a source and add the fact, or take it out of the script; a number worked out from others is written in Facts with its working)")
    return out


def demo():
    import tempfile
    assert numbers("Put $10,000 away at 7 percent for thirty years: seventy-six thousand, or $76.1k") >= {10000.0, 7.0, 30.0, 76000.0, 76100.0}
    assert numbers("one hundred and twenty-three million") == {123000000.0} and numbers("no numbers here") == set()
    assert near(76000, {76123.0}) and near(19.7, {19.67}) and not near(50, {76.0}) and need(30) == (4, 3) and need(300) == (10, 5)
    with tempfile.TemporaryDirectory() as t:
        e = Path(t)
        assert gaps(e) and "no " in gaps(e)[0]
        (e / "brief.json").write_text(json.dumps({"length": 30}), encoding="utf-8")
        src = "\n".join(f"[{i}] Page {i}, 2025, https://site{i % 3}.org/p{i}" for i in range(1, 5))
        good = ("# Research\n\n## What people are watching and asking\n- Searches for it doubled.\nThe angle: the last decade does the work.\n\n"
                "## Facts\n" + "\n".join(f"- Fact {i} about 7% and $10,000 growing to $76,123 over 30 years [{i % 4 + 1}]" for i in range(5)) +
                "\n\n## What people get wrong\n- That growth is even.\n\n## Sources\n" + src + "\n")
        (e / "research.md").write_text(good, encoding="utf-8")
        assert gaps(e) == [], gaps(e)
        (e / "research.md").write_text(good.replace("## What people get wrong", "## Other").replace(" [1]", ""), encoding="utf-8")
        g = gaps(e)
        assert any("get wrong" in x for x in g) and any("name no source" in x for x in g), g
        (e / "research.md").write_text(good.replace("https://site1.org", "https://site0.org").replace("https://site2.org", "https://site0.org"), encoding="utf-8")
        assert any("site(s)" in x for x in gaps(e))
        (e / "research.md").write_text(good, encoding="utf-8")
        (e / "scenes.json").write_text(json.dumps({"scenes": [
            {"id": "a", "say": "Put ten thousand dollars away at seven percent for thirty years."},
            {"id": "b", "say": "It becomes seventy-six thousand, in three steps."},
            {"id": "c", "say": "Most people quit after year twelve.", "text": "92% quit"}]}), encoding="utf-8")
        c = claims(e)
        assert len(c) == 2 and all("scene c" in x for x in c), c
    print("research demo ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("need", "check", "claims"):
        sp.add_parser(n).add_argument("edit")
    sp.add_parser("demo")
    a = ap.parse_args()
    if a.cmd == "demo":
        return demo()
    if a.cmd == "need":
        p, s = need(seconds_of(a.edit))
        print(f"{p} or more pages from at least {s} sites")
        return 0
    errs = gaps(a.edit) if a.cmd == "check" else claims(a.edit)
    for e in errs:
        print("FIX  " + e)
    if not errs:
        print("research ok" if a.cmd == "check" else "every number in the script is in the research")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
