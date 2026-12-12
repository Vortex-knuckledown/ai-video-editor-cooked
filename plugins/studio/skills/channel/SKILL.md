---
name: channel
description: Keeps the channel every Framewise video belongs to. Holds who the videos are for, what every video promises, the lessons learned, what has already been made, and a backlog of topics to make next, each with an angle and a video people watched as evidence. Finds new topics for the backlog and drafts the channel's profile from the videos already made. Use when a home page job says `JOB channel`, or the user says "find topics for my channel", "what should I make next", "fill my backlog", "set up my channel", "remember this about my channel", "what have I made so far". Not for deciding one video's idea (idea), not for the facts of one topic (research), not for the look of the videos (brand).
license: MIT
compatibility: Python 3.10+. WebSearch for what people are watching.
---

# The channel

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `C="${CLAUDE_SKILL_DIR}/scripts/channel.py"`.
`ROOT` is the videos folder, the job's `root=` (the folder holding `edits/`). Run the scripts with `python3` on Mac
and Linux, `py` on Windows.

A channel is a promise kept many times to one kind of viewer. Videos that are each fine but belong to nobody's
channel do not get recommended together. Everything about the channel lives in `ROOT/channel.json`; what has been
made is read from the videos themselves, never written down twice.

Find the editor for status lines: `python3 "${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py" root` prints
its folder; `H="<that>/lib/ai_editor/home.py"`. Report each step on the page: `python3 "$H" status channel --step
"Reading your videos"`, at the end `python3 "$H" status channel --result '{"topics": N}' --done`, on a failure
`--failed "<one line why>"`.

## 1. Read the channel

```bash
python3 "$C" memory ROOT        # the profile, the lessons, what has been made, what is in the backlog
python3 "$C" check ROOT         # what the profile lacks
```

## 2. The profile, only where it is empty

The profile is the user's. Never change a field they wrote. Where a field is empty and at least one video has been
made, draft it from those videos (their `idea.json` viewer and promise are the evidence) and mark it as a draft:

```bash
python3 "$C" set ROOT viewer "someone who liked history at school and wants the part the textbook left out" --draft
```

Fields: `name`, `about` (what the channel is about, one line), `viewer` (one person you could describe to a
friend), `promise` (what a viewer gets from every video), `voice` (how it talks), `avoid`, `length`. Do not draft
`name`: a name is the user's to pick. With no videos made and an empty profile, do not invent a channel: find
topics from the job's own words if it has any, else end the job with `--failed "Say what your channel is about on
the Channel page first."` Asked in chat instead of by a job, ask in the question box (AskUserQuestion) what the
channel is about, once, with two or three likely subjects from what they have said, and save the answer with `set`.

`JOB channel want=profile` stops here.

## 3. Find topics (`want=topics`)

Eight topics, each a video this channel could make next. For each, in this order:

1. **What people are watching.** First the trends skill's finder, which counts with YouTube's own numbers
   (`T="${CLAUDE_SKILL_DIR}/../trends/scripts/trends.py"`):
   `python3 "$T" find "<the channel's subject as a viewer would search it>" --days 90 --kind long` (`short` for a
   channel of shorts), two or three wordings. Each line it prints, such as `Fern: Why the... (2.4M views, 8x its
   usual)`, is a `seen` line as it stands; 3x or more is the evidence to build a topic on. If it prints
   `FAIL:` (no key saved, or the day's allowance is used), do not ask for a key in chat: WebSearch the subject with
   "youtube", "explained", "documentary" and the last year's news on it instead, and read the results, never guess
   view counts. Either way a video with far more views than its channel usually gets is the best evidence: its
   angle worked.
2. **The angle**, by the idea skill's rule (`../idea/SKILL.md`): a question people ask, a contradiction, one case
   that stands for the whole, a number that surprises, a comparison. Never the topic's name.
3. **Why this channel**: how it keeps the channel's promise to its viewer, and which lesson learned it uses.

Write them to a file and add them:

```json
[{"title": "The London Beer Flood of 1814",
  "angle": "a vat burst and a wave of porter knocked down two houses in St Giles",
  "why": "one strange event told through its numbers, like the Great Fire video",
  "seen": ["Qxir: The London Beer Flood (2.4M views)"]}]
```

```bash
python3 "$C" add ROOT /path/to/topics.json     # FIX lines name each refused topic and why
```

A topic is refused when it repeats a video already made or a topic already in the backlog, has no angle, or names
no video people watched with its views. Replace a refused topic with a different one; do not reword it to slip
past the check. Two rounds at most, then stop with what was added.

- `angle` is the angle itself ("a vat burst and..."), never the name of its kind ("a contradiction: ...").
- `title` is a working title, 70 characters or fewer, written as a person would say the video to a friend.
- `seen` is real: a video you found in this run, with the channel's name and its views as the page showed them.
  No evidence found for a topic means the topic is dropped, not that a number is made up.
- Spread them: no more than three topics of one kind (three histories of fires is a series, not a backlog).

## 4. Lessons

When a video in `memory` has a viewer test, or the user says what worked, keep it as one sentence the next video
can act on:

```bash
python3 "$C" note ROOT "Titles with a number in them tested better than questions"
```

Only what the evidence shows. One test of 50 simulated viewers is a hint; say "tested better", never "works".

## 5. Hand over

One or two lines: how many topics were added and the strongest one, and any profile fields drafted. The topics are
on the app's Channel page; do not paste them into the chat.

## Rules

- Nothing here makes a video. Making one from a topic is the user's click on the Channel page.
- The user's own words in the profile and their own topics are never rewritten or dropped.
- No topic that needs facts the channel cannot check, and none about a private person.
