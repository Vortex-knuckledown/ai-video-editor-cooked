---
name: research
description: Researches a video's topic before anything is written, for every video Framewise makes from a prompt (animated, long, UGC). Finds what is true, what is new and what people are asking, from several kinds of source, writes it to the video's research.md with numbered sources, and checks that every number the script later says is in that research. Use when another studio skill says to research first, or the user says "research this topic", "check the facts in this script", "where does this number come from", "is this video accurate". Not for writing the script itself (animated-video, long-video) and not for studying a creator's style (creator-teardown).
license: MIT
compatibility: Python 3.10+. WebSearch and WebFetch (or the deep-research skill when it is in the skills list).
---

# Research before the script

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `Q="${CLAUDE_SKILL_DIR}/scripts/research.py"`.
`EDIT` is the video's folder (the one holding `brief.json`).
Run the scripts with `python3` on Mac and Linux, `py` on Windows.

A video that reads as generated is one nobody researched: round numbers from memory, the angle everyone has already
seen, nothing the viewer could check. This step is done before a single line of script, for every video, however
short. A 30 second video rests on four pages; a ten minute one on ten or more.

## 1. How much

```bash
python3 "$Q" need EDIT        # "4 or more pages from at least 3 sites"
```

Say on the page what you are doing (`python3 "$R" EDIT status "Researching the topic"` when the calling skill gave
you `$R`). Never ask the user to supply sources; if the topic itself is unclear (two things share the name), ask
which they mean in the question box (AskUserQuestion), once, with the likeliest first.

## 2. Find out

Use the `deep-research` skill when it is in your skills list. Otherwise do these yourself with WebSearch and
WebFetch, and read the pages, never only the search snippets:

1. **What people are watching and asking.** When `python3 "${CLAUDE_SKILL_DIR}/../trends/scripts/trends.py" status`
   says a key is saved, run its `find "<topic>" --days 365` once and note the videos at 3x their channel's usual or
   more (the trends skill, `../trends/SKILL.md`, says how to read them). Then search the topic with "explained",
   "why", "reddit", and the news of the last year. Note what is trending, which angle the most-watched videos took, and what nobody answered well.
2. **Split the topic into 3 to 5 parts that do not overlap** and research each (one general-purpose agent a part,
   all launched in one message, when the topic is big enough to need it; each returns facts with their links).
3. **Every kind of source the topic has**: the primary source (the paper, the filing, the company's own page, the
   person's own words), a reference work, the body that counts the numbers, and recent reporting. One site is one
   voice however many of its pages you read.
4. **Numbers get the most care.** Each with its unit, its year and who counted it. A number you work out yourself
   (compound growth, a percentage change) is written with its working, from numbers that have a source.
5. **What people get wrong**, and where good sources disagree. This is often the video's best line.
6. Stop when two more searches bring nothing new, not when the count is reached.

## 3. Write `EDIT/research.md`

```markdown
# Research: <topic>

## What people are watching and asking
- <4 to 8 lines>
The angle: <the one this video takes, and why, from the lines above>

## Facts
- <one fact, with its number, unit and year> [1]
- <worked out: $10,000 at 7% a year for 30 years = 10000 x 1.07^30 = $76,123> [2]

## What people get wrong
- <what is often said and is not true, or where sources disagree> [3]

## Sources
[1] <title>, <who published it>, <year>, <link>
```

Facts are your own short sentences, never a copied paragraph. Then:

```bash
python3 "$Q" check EDIT       # FIX lines until it is enough to write from
```

Fix every FIX line by researching more, never by padding the file.

## 4. After the script is written

The skill that writes the script comes back here once `EDIT/scenes.json` exists:

```bash
python3 "$Q" claims EDIT      # every number the script says that the research does not hold
```

For each line: find the number in a source and add the fact, or change the script to what the research says. Never
keep a number because it sounds right. When it prints nothing to fix, tell the user in one line what the video rests
on ("Researched from 6 pages: the Fed's own data, Vanguard, two papers, Investopedia"), and put the sources list in
the publishing kit when the video has one.

## Rules

- No fact in a script that is not in research.md. No source invented, no link guessed: every link was opened.
- The research is shown to the user only as that one line and the kit's sources, never as a wall of text.
- If the web cannot be reached, say so plainly and ask in the question box whether to go on from what you know
  (marked as unchecked in the kit) or stop. Never pretend it was researched.
