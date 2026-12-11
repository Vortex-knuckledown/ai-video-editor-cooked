---
name: viewer-test
description: Tests which of a finished video's thumbnails and titles would be clicked. Shows the video's thumbnails at phone size and its title options to 50 simulated viewers (ten at a time, each group seeing a different order), counts which each would tap, and gives the click share of every option with the viewers' reasons, in the app and in the publishing kit. Use when a home page job says `JOB viewertest`, or the user says "test my thumbnails", "which thumbnail is best", "test the titles", "thumbnail test", "title test", "which title should I use". Not for making thumbnails (the long-video skill makes them), not for real click data (that is YouTube's own Test & compare after upload).
license: MIT
compatibility: Python 3.10+, and the ai-editor plugin installed beside it with its venv (Pillow; the ai-editor setup skill installs it).
---

# Thumbnail and title test

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md.

This skill lives in the studio plugin, kept apart from the editor. It calls the editor's code and never edits it.
Find the editor first: `python3 "${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py" root` prints its folder; call it `E`.
Read `$E/PRINCIPLES.md`: every rule there holds here too.

Run the scripts with `python3` on Mac and Linux, `py` on Windows.
`PY="$E/lib/ai_editor/run.py"`, `T="${CLAUDE_SKILL_DIR}/scripts/viewertest.py"`, `H="$E/lib/ai_editor/home.py"`,
`L="${CLAUDE_SKILL_DIR}/../long-video/scripts/longvideo.py"`, `EDIT` the job's `edit=` folder.

Asked in chat instead of the page: find the video's folder (`python3 "$E/lib/ai_editor/library.py" path`, then
`edits/<name>/`). No video named and more than one finished: one question box call (AskUserQuestion),
"Which video?", the newest first (recommended).

Report each step on the page: `python3 "$H" status viewertest --step "Showing the thumbnails to 50 viewers"`, and at
the end `python3 "$H" status viewertest --result '{"edit": "<EDIT>"}' --done`. On a failure: `--failed "<one line why>"`.

## 1. Something to compare

The test needs two or more thumbnails (`EDIT/exports/thumbnail-N.jpg`) or two or more titles (`EDIT/kit.json`
`"titles"`). Both are tested when both are there.

- No thumbnails and the video is a Long video (`EDIT/shots.json` exists): `python3 "$PY" "$L" thumbs EDIT --title "<its title>"`.
- No titles: write `EDIT/test/titles.json`, a JSON list of 3 titles under 60 characters, each a different promise
  (what someone would search for; a curiosity gap; a bold claim the video proves). Read `EDIT/scenes.json` first: a
  title may only promise what the video delivers.
- Still fewer than two of both: mark the job failed with "This video has no thumbnails or titles to compare yet."

## 2. Prepare, then the viewers

```bash
python3 "$PY" "$T" prepare EDIT
```

Writes `EDIT/test/feed-N.jpg` (the thumbnails at phone size, in a different order under different letters for each
group), `EDIT/test/group-N.md` (ten viewers, the titles in that group's order, what to answer) and `plan.json` (which
letter is which file: for the count only).

Launch one agent per group, all five in one message (Agent tool, general-purpose). Each prompt is one line:
`Read <EDIT>/test/group-N.md and do exactly what it says.` Do not add the video's file names, your own opinion or
which option you expect to win: the viewers judge what they see. Do not answer for a group yourself, and do not open
`plan.json` before the count: you would know which letter is which.

## 3. Count

```bash
python3 "$PY" "$T" tally EDIT
```

A `FIX` line names a votes file that is missing, short or has a letter that is not on its sheet: send that one group
again (the same one-line prompt), then `tally` again. It prints every option's share and writes
`EDIT/test/result.json`; the publishing kit (`EDIT/exports/publish.md`) gets a "Thumbnail and title test" section.

Mark the job done and say in two lines: the winning thumbnail and title with their shares, and how far to trust it in
the script's own words ("a clear lead", "a small lead", "too close to call"). Always say these are simulated viewers,
not click data. "Too close to call" is a result: say that either will do, never crown one.

## Rules

- Nothing is uploaded anywhere: the thumbnails and titles are looked at on this computer's own Claude.
- Never change a thumbnail or a title because of the test without being asked: the test reports, the user decides.
- The viewers are simulated. Never call the shares click-through rates or predictions of views.

## Self-check

```bash
python3 "$PY" "$T" demo
```
