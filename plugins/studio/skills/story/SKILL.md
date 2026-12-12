---
name: story
description: Shapes a video's script so people watch to the end, for every video Framewise writes. Turns the idea and the research into beats (hook, intro, story, ending), joins them so each causes or contradicts the next, plants a question early and pays it late, and places something new every 30 to 60 seconds. Use when another studio skill says to structure the script, or the user says "structure my script", "make this script more engaging", "write a script outline", "why is my retention dropping", "storyboard the script". Not for the wording of each line (copywriting), not for the first 30 seconds alone (hook), not for facts (research).
license: MIT
compatibility: Python 3.10+. The idea skill's idea.json and the research skill's research.md.
---

# The story

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.

Facts in a row are a list, and people leave lists. A story is the same facts with a reason to hear the next one.
This skill decides the order and the joins; the copywriting skill then writes each line. Read
`${CLAUDE_SKILL_DIR}/references/shapes.md` for the five shapes and when each fits.

## 1. The spine, in three sentences

From `EDIT/idea.json` and `EDIT/research.md`: what the viewer believes at the start, what happens to that belief,
what they believe at the end. If the three sentences are the same belief, there is no story yet: go back to the
idea's angle.

## 2. The beats: `EDIT/beats.md`

One line a beat, 6 to 14 beats for a video of 1 to 10 minutes, each tagged with its part:

- `hook`, `intro`: the first 30 seconds (the hook skill).
- `story`: every beat is **setup, tension, payoff** in small: it raises something, complicates it, settles it,
  and the settling raises the next. Join each beat to the one before with *but*, *so*, *because* or *until*. A join
  that can only be "and then" marks a beat that is in the wrong place or should be cut.
- `ending`: the payoff of the question the opening left open, then one thing to do or watch next. No summary of
  what was just said, no goodbye.

Then mark on the beats:

- **The open question** planted in the first 30 seconds and the beat that answers it (late, never in the middle).
- **A turn every 30 to 60 seconds**: a new fact that changes the picture, a new place, a number, an example, a
  reversal. Two beats in a row of the same kind (two examples, two statistics) is where viewers leave.
- **The strongest material**: if the best beat is in the last third, move a taste of it into the first minute.
  YouTube's own advice when a video's most-watched moments sit late is the same.
- **A re-hook** at about the third minute and the sixth on a long video: one line that says what is still to come.

## 3. Check the shape before any line is written

Read the beats aloud as one paragraph using only the joins. It should make sense as an argument. Then:

- Could any beat be removed without the ending changing? Remove it.
- Does every number in a beat have a line in research.md? If not, the research skill's `claims` step will refuse it.
- Does the ending deliver exactly the idea's `promise`? If it delivers something else, change the promise and the
  title, or change the ending.

## 4. Three passes over the draft, in this order

After the script exists (`EDIT/scenes.json`, each line with its `part`), read it three times, each time for one
thing only. Doing all three at once misses all three.

1. **Cut.** Every line the next one makes unnecessary, every example after the first that makes the same point,
   every section whose start and end leave the subject where it was. A script that loses nothing here was not read.
2. **Clear.** For each line: would someone who knows nothing of the subject follow it on one hearing? A term is
   explained the first time it is said, in the same sentence. Each line names what is on screen while it is said;
   a line with nothing to show is rewritten or cut.
3. **Kept.** A minute at a time (about 150 words): what is still owed at the end of this minute? If nothing, move
   a question forward or a payoff back until something is. Then check the two strongest moments: one belongs in
   the first minute, the other last. The second-best moment opens the story; the best one ends it.

Then:

```bash
python3 "$P" check EDIT --stage copy       # also counts the joins: a script with too few lists facts
```

## Rules

- One story a video. A second thread that never meets the first is another video.
- The user's own footage has its story already: this skill then only says the order of what was said (which part
  opens, what can go), for the cut to follow. It never invents lines for a person to have said.
- The beats are shown to the user only as part of the script they approve. Ask in the question box
  (AskUserQuestion) only when two shapes fit and they lead to different videos: one question, the likelier first.
