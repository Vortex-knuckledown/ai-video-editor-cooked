---
name: copywriting
description: Writes and tightens the words of a video, for every video Framewise writes, the lines a voice says, the words on screen, the description's opening. Makes each line one idea said the way a person talks, with a concrete noun or a number in every claim, and removes the phrases that mark a script as generated. Use when another studio skill says to write or tighten the lines, or the user says "tighten this script", "make this sound less like AI", "rewrite this line", "punch up the script", "this sounds robotic". Not for the order of the beats (story), not for the opening alone (hook), not for titles (title).
license: MIT
compatibility: Python 3.10+.
---

# The words

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.

A script is heard once, at the speaker's pace, with no way to look back. Everything here follows from that. Read
`${CLAUDE_SKILL_DIR}/references/lines.md` for the list of phrases to cut and worked before-and-after lines.

## 1. Each line

- **One idea a sentence.** If a sentence needs "which" twice, it is two sentences. 20 words or fewer on average,
  never over 30.
- **Said, not written.** Contractions, short words, the order a person speaks in: the subject first, then what it
  does. Read every line aloud in your head; where you would run out of breath, cut.
- **Concrete.** Every claim has a number, a name or a thing you could photograph. "Many people" becomes "four in
  ten adults"; "a long time ago" becomes "in 1970". The number comes from research.md, with its unit.
- **Numbers for the ear.** One number a sentence. Round what does not need to be exact ("almost 400,000 km");
  keep exact what the story turns on. Give a comparison the viewer already knows ("the width of a hand").
- **You, and now.** Speak to one viewer, in the present tense where the story allows.
- **The strong word last.** A sentence lands on its final word: "They had air for two days, and the trip took
  four."

## 2. Cut

- Throat-clearing: every phrase that announces instead of says ("let's dive in", "it's important to note", "in
  today's video", "without further ado", "have you ever wondered"). The check lists the ones it finds.
- Hedges with nothing behind them ("arguably", "in many ways", "somewhat"). Keep a real doubt, and say whose.
- Pairs that mean one thing ("each and every", "first and foremost") and triples made for rhythm.
- Any sentence the next one makes unnecessary. Any adjective the picture already shows.
- The reveal that is not one: "it's not X, it's Y" where nobody thought it was X.
- The line any channel could have said: "it changed everything", "experts were stunned", "nobody saw it coming".
  Put the specific thing from research.md in its place (who, how many, on what day), or cut the line.
- A number with no source behind it, a superlative nobody measured ("the most", "the first", "the only") and a
  quote nobody said. The research skill's claims step refuses them; do not write them in the first place.

## 3. Words on screen

2 to 4 words, the one fact or name the viewer should keep, never the sentence the voice is saying at that moment.
A number on screen carries its unit. Sentence case; capitals only on a thumbnail.

## 4. Check

```bash
python3 "$P" check EDIT --stage copy       # sentence length, filler, joins, pace, a wind-down ending
```

Fix every `FIX` line in the script itself (`EDIT/scenes.json`, the `say` of each line), then run it again until
it prints `PACKAGE ok`. A change to a line that carries a number goes back through the research skill's claims step.

## Rules

- The user's own spoken words are never rewritten: for filmed footage this skill writes only the on-screen words and
  the description.
- Never trade a true plain line for a striking false one.
- Asked to rewrite a script the user wrote, keep their voice: fix what the check finds and what the list in
  `lines.md` names, and leave the rest. When their meaning is unclear, one question box call (AskUserQuestion).
