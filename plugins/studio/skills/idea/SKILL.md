---
name: idea
description: Decides what a video is before anything is written, for every video Framewise makes. Names the one viewer, the one angle, the promise the video keeps and what it does that the videos people already watched do not, writes them to the video's idea.json, and refuses a topic that cannot carry a title and a thumbnail. Use when another studio skill says to fix the idea first, or the user says "find the angle for this video", "is this a good video idea", "what should this video be about", "sharpen this idea". Not for the facts (research), not for writing titles (title), not for the script (story).
license: MIT
compatibility: Python 3.10+. The research skill's research.md when the video has one.
---

# The idea, before the title

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.

A topic is not an idea. "Apollo 13" is a topic; "three men kept alive by a part built from a sock and a book cover"
is an idea: one viewer can picture it, one title can carry it, and one picture can show it. Most videos that fail were
decided here, by starting to write from the topic. (Paddy Galloway's rule, from his interview with Creator Science: if
you cannot write a title and thumbnail someone would tap, do not make the video.)

## 1. Read what is already there

`EDIT/brief.json` (what the user asked for) and `EDIT/research.md` when it exists: its "What people are watching
and asking" lines are the evidence. With no research yet, run the research skill first when the video is made from a
prompt. For the user's own footage, read the transcript instead: the idea is found in what was said, not invented.

Then the channel this video belongs to:

```bash
python3 "${CLAUDE_SKILL_DIR}/../channel/scripts/channel.py" for EDIT
```

It prints who the channel is for, what every video promises, the lessons learned, what has already been made, and,
when the video was started from the Channel page, its topic with the angle and evidence already found. Keep the
channel's viewer and promise unless the brief plainly says otherwise, start from the topic's angle when there is
one, and never repeat an angle under "Already made". With no profile yet it says so: decide from the brief alone.

## 2. Write `EDIT/idea.json`

```json
{"viewer": "someone who lifts twice a week and wonders if they train hard enough",
 "angle": "the last two reps of a set do most of the work",
 "promise": "you will know how close to failure to stop",
 "seen": ["Jeff Nippard: How hard should you train (2.1M)", "Renaissance Periodization: RIR explained (640K)"],
 "different": "it shows the fifteen studies' own numbers instead of one coach's opinion"}
```

- **viewer**: one person you could describe to a friend. Then check the idea still makes sense to someone who has
  never seen the channel: a good idea works for the core viewer, the casual one and the new one.
- **angle**: one of a question people actually ask, a contradiction ("everyone says X, the data says Y"), a single
  case that stands for the whole, a number that surprises, or a comparison. Never the topic's name.
- **promise**: what the viewer has at the end that they did not have at the start, in one sentence of 25 words or
  fewer. The first 30 seconds of the video must repeat it and the last 30 must deliver it.
- **seen**: two or more videos on the topic that people watched, with their views, from the research. A video with
  three times its channel's usual views or more is an outlier: its angle worked, so learn from it.
- **different**: what this video does that those do not: newer facts, a primary source, a clearer picture, the
  opposite conclusion. "Better edited" is not a difference.

## 3. The test

```bash
python3 "$P" check EDIT --stage idea      # FIX lines until it prints PACKAGE ok
```

Run `channel.py for EDIT` once more: a `FIX  [idea] this repeats` line means the idea is one the channel already
made. Take another angle or name what this one adds in `different`.

Then say the idea as a working title in your head. If no title of under 60 characters carries it, the idea is two
ideas: cut one. Do not ask the user to approve the idea on its own; it is shown with the titles (the title skill).
Ask in the question box (AskUserQuestion) only when the brief names two different videos and you cannot tell which
is meant: one question, the likelier first.

## Rules

- Never widen the viewer to make the video "for everyone". Narrow is what gets recommended.
- The idea never promises what the research cannot support. A promise with no fact under it is changed, not kept.
- One idea a video. A second good idea goes in the last line of your hand-over as a next video, not into this one.
