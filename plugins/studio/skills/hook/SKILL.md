---
name: hook
description: Writes and checks the first 30 seconds of a video, for every video Framewise makes. The opening confirms what the title and thumbnail promised, says what the viewer will have by the end and why it matters now, and starts within two seconds with no greeting. Measures a written script or a finished video's real words against that. Use when another studio skill says to write or check the opening, or the user says "write a hook", "fix my hook", "my intro is weak", "the first 30 seconds", "rewrite the opening". Not for the whole script (story), not for several hook versions of one ad (ugc-ad), not for trial reels (the ai-editor trial-reels skill).
license: MIT
compatibility: Python 3.10+. The title skill's kit.json and the idea skill's idea.json.
---

# The first 30 seconds

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.

YouTube's own measure of an opening is the share of viewers still watching at 0:30. The viewer tapped a title and a
picture; the opening has 30 seconds to prove the video is the one they tapped. (The production handbook attributed
to MrBeast puts it as: the first minute loses the most viewers and has to confirm the title and thumbnail.)

## 1. What the opening holds, in order

1. **0 to 5 s: the tap, confirmed.** The first sentence is the question, the fact or the moment the title named,
   in 24 words or fewer, with the picture the thumbnail showed (or its payoff) on screen. No greeting, no logo, no
   "in this video".
2. **5 to 15 s: the stakes.** Why this matters to this viewer now: what is at risk, what is strange, what they have
   been getting wrong. One concrete thing, not a list.
3. **15 to 30 s: the promise and the open question.** What they will have by the end (the idea's `promise`, in the
   viewer's words), and one question left open that only the rest of the video answers. Then the video starts; it
   does not explain what it is about to do.

A short vertical video compresses this to 3 seconds, and its opening is three things at once, each doing its own
work. None repeats another:

- **What is seen**: the strongest picture of the whole video, already moving at the first frame. Never a title
  card, a logo or a face waiting to speak.
- **What is said**: one sentence of 12 words or fewer that is all of 1 and 2, with no line of setup before it.
- **What is written on screen**: 2 to 5 words that say what the voice does not: the stake, the number or the
  question. Someone watching with the sound off must be stopped by the picture and these words alone.

A short ends where it began. The last line hands back to the first (the answer is the opening's question, or the
last picture is the first one seen new), so a second viewing starts without a seam. It never ends on a sign-off:
the viewer has swiped before "follow for more" is finished.

## 2. Write or rewrite it

- A video made from a prompt: the opening is the script's `hook` and `intro` lines (the story skill names the
  parts). Write them after the title is chosen, to that title.
- The user's own footage: the words are already said. Find the strongest sentence of the take (a claim, a number, a
  result) and say where it is; the cut can open on it (tell the calling skill the time, do not re-cut yourself).
- Write three openings on scratch, keep the one that would still make sense to someone who has never seen the
  channel. A second strong one is worth keeping as an alternative for a test; say so in one line.

## 3. Check

```bash
python3 "$P" check EDIT --stage hook       # reads the script, or the real timed words once the voice exists
```

It refuses: silence past two seconds, a greeting or an announcement as the first words, a first sentence over 24
words (12 on a short vertical video), an opening that never says a word of the chosen title, a first minute that never touches the promise. Fix the
words (or the title, if the opening is right and the title is not) until it prints `PACKAGE ok`. Run it again after
the voice is recorded: a slow start shows only then.

## Rules

- The opening never promises what the video does not deliver; a hook the ending cannot pay is cut.
- Do not start on the best moment and then go back to the beginning unless that moment is the title's promise.
- Never ask the user to approve the opening alone. It is part of the script they approve. Asked directly to fix a
  hook and two readings fit, one question box call (AskUserQuestion), the stronger first.
