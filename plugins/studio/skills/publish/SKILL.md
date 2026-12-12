---
name: publish
description: Makes the publishing package of a video, for every video Framewise makes or edits (a long video, an animated one, a UGC ad, a stream clip, the user's own edited footage). Gives a finished video its idea, three titles, three thumbnails, a description with chapters, sources and credits, tags, hashtags and a first comment, checks each against YouTube's limits, and saves them in the video's exports folder for the app's Publish page. Use when a home page job says `JOB publish`, when another studio skill says to make the package, or the user says "make the publishing package", "get this video ready to publish", "write the description and tags", "what do I need to upload this", "package this video". Not for uploading or scheduling (the ai-editor post skill), not for testing thumbnails and titles (viewer-test), not for subtitles (subtitles).
license: MIT
compatibility: Python 3.10+, and the ai-editor plugin installed beside it with its venv (OpenCV, Pillow; the ai-editor setup skill installs them).
---

# The publishing package

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md.

This skill lives in the studio plugin, kept apart from the editor. It calls the editor's code and never edits it.
Find the editor first: `python3 "${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py" root` prints its folder; call it `E`.
Read `$E/PRINCIPLES.md`: every rule there holds here too.

Run the scripts with `python3` on Mac and Linux, `py` on Windows.
`PY="$E/lib/ai_editor/run.py"`, `P="${CLAUDE_SKILL_DIR}/scripts/package.py"`, `H="$E/lib/ai_editor/home.py"`,
`EDIT` the job's `edit=` folder.

Every video ends with the same package, whatever made it. One file set, one set of checks:

| File in EDIT | Holds | Written by |
|---|---|---|
| `idea.json` | the viewer, the angle, the promise | the idea skill |
| `kit.json` | 3 titles and the chosen one, description, tags, hashtags, first comment | the title skill, then this one |
| `thumb.json` | 3 thumbnail concepts | the thumbnail skill |
| `exports/thumbnail-1..3.jpg` | the thumbnails | `package.py thumbs` |
| `exports/publish.md`, `publish.json` | everything, ready to paste; what the app's Publish page shows | `package.py kit` |

## The order, for a video made from a prompt

The skill that makes the video (long-video, animated-video, ugc-ad) calls the stages in this order, so the package
shapes the video instead of describing it afterwards:

1. research, then **idea** (`check --stage idea`)
2. **title** and the **thumbnail** concepts (`check --stage titles`, `--stage thumb`), before any script
3. **story**, **copywriting**, **hook** while the script is written (`check --stage copy`, `--stage hook`)
4. the video is made
5. this skill, from step 2 below: the thumbnails, the kit, the last check

## The order, for a finished video (`JOB publish`, or asked in chat)

Asked in chat with no video named and more than one finished: one question box call (AskUserQuestion), "Which
video?", the newest first (recommended). Report each step on the page: `python3 "$H" status publish --step "Writing
the titles"`, and at the end `python3 "$H" status publish --result '{"edit": "<EDIT>"}' --done`. On a failure:
`--failed "<one line why>"`.

### 1. Read the video

`python3 "$P" state EDIT` prints what the package already holds and lacks. Read what the video says:
`EDIT/scenes.json` (a written script), else `EDIT/words.json` or the transcript `EDIT/review.json` names (filmed
speech), and `EDIT/research.md` when it is there. Nothing spoken and no script (a silent clip): work from the brief
and from frames; say in the kit's description only what is shown.

Then, for whatever is missing, follow the idea skill, the title skill and the thumbnail skill's step 1 (their
SKILL.md files are beside this one: `../idea`, `../title`, `../thumbnail`). For a finished video the idea is found
in what was said, never invented, and nothing in the video is changed.

### 2. The thumbnails

Always run `thumbs`, also when the thumbnails are already there (asked to make the package again, or the check says
they came from an older tool): it is free and each is then looked at as it now is.

```bash
python3 "$PY" "$P" thumbs EDIT          # the three, and thumbnails-sheet.jpg: fix its FIX lines, Read the sheet, `seen` each (thumbnail skill, step 2)
```

### 3. The kit: finish `EDIT/kit.json`

Read `${CLAUDE_SKILL_DIR}/references/kit.md` first: what each field is for and YouTube's limits.

```json
{"titles": ["...", "...", "..."], "title": "the chosen one",
 "description": "A first line that stands alone, under 150 characters.\nA second.\n\nWhat the video covers, in the viewer's words.",
 "tags": ["the exact topic", "..."], "hashtags": ["one", "two", "three"],
 "pinned": "One question a viewer can answer in a line.",
 "chapters": [[0, "Name"], [42, "Name"], [95, "Name"]]}
```

`chapters` only when the script has no sections of its own and the video is 3 minutes or longer: read the timed
words and name each part by what the viewer gets in it, not "Part 2".

```bash
python3 "$P" kit EDIT                   # writes exports/publish.md and publish.json; FIX lines until none
python3 "$P" check EDIT                 # the whole package; PACKAGE ok ends the job
```

A `[hook]` or `[copy]` line on a finished video cannot be fixed by rewriting: change the title to one the opening
does confirm, or leave the line and say it in the hand-over ("the video starts on a greeting; the cut could open on
0:14 instead"). Never report the package as complete while `check` prints a FIX you did not name.

### 4. Hand over

One line: the chosen title, that three thumbnails and the kit are on the video's Publish page, and anything `check`
still names. When `python3 "${CLAUDE_SKILL_DIR}/scripts/youtube.py" status` says YouTube is connected, add that
the video can be uploaded from that page. Do not paste the description into the chat.

## Rules

- The package only promises what the video delivers. A title or thumbnail the video cannot pay is rewritten.
- Sources and credits are never dropped to save space: shorten "what it covers" instead.
- Other people's footage in the video is listed in the credits, and the hand-over says publishing it is the user's
  call.
- Nothing is uploaded or posted by this skill. Uploading to YouTube is the user's own press on the video's Publish
  page (`scripts/youtube.py`, their own Google sign-in); never start an upload for them, and never ask for their
  Google client secret in chat: it is typed into Settings, Publishing.
