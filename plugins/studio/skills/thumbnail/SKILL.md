---
name: thumbnail
description: Designs and makes the thumbnails of a video, for every video Framewise makes. Plans three concepts that differ in layout, subject or words (never one picture three times), picks the moment of the video each is built on, composes them at 1280x720 (or a tall cover for a vertical video) and saves them in the video's exports folder. Use when another studio skill says to make the thumbnails, or the user says "make a thumbnail", "make thumbnails for this video", "new thumbnail", "redo the thumbnail", "thumbnail ideas". Not for testing which one wins (viewer-test), not for titles (title), not for a style's own cover picture.
license: MIT
compatibility: Python 3.10+, and the ai-editor plugin installed beside it with its venv (OpenCV, Pillow, onnxruntime; the ai-editor setup skill installs them).
---

# Thumbnails

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.
Find the editor: `python3 "${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py" root` prints its folder; call
it `E`. `PY="$E/lib/ai_editor/run.py"` runs a script with the editor's own Python.

A thumbnail is read in under a second, at the size of a postage stamp, beside nine others. One subject, at most
three things in the picture, few words, strong contrast. Read `${CLAUDE_SKILL_DIR}/references/concepts.md` for the
eight kinds of picture and which layout draws each.

## 1. Plan three concepts: `EDIT/thumb.json`

Written with the titles, before the script (the concept may name its picture later, once the video exists).

```json
{"concepts": [
  {"layout": "right", "words": "NO WAY HOME", "mark": "HOME", "at": 30, "why": "the stakes in three words, the broken ship beside them"},
  {"layout": "band",  "words": "87 HOURS TO LIVE", "mark": "87", "at": 31, "why": "one number, the whole frame kept"},
  {"layout": "split", "words": "", "at": 30, "second_at": 98, "why": "before and after, no words needed"}]}
```

- **Three concepts that each change one big thing**: the layout, the subject, or words against no words. Three
  colour tweaks of one picture is one concept. YouTube tests up to three against each other, by watch time.
- **words**: 0 to 5, 2 to 4 read best. They add to the title, never repeat it. `mark` is the one word drawn in the
  accent colour: the number or the word that carries the feeling.
- **at**: the second of the video the picture is taken from (`second_at`: the other half of a split). The frame
  comes from the video before captions were drawn on it. Choose the moment of most tension or the clearest single
  subject, never a title card or a chart full of small type.
- **why**: what makes one viewer tap this one. If you cannot say it in a line, it is not a concept yet.
- A vertical video gets tall covers (1080x1920): only `frame`, `band` and `type` fit, and the words stay in
  the middle third, clear of the app's buttons.

```bash
python3 "$P" check EDIT --stage thumb      # FIX lines until it prints PACKAGE ok
```

## 2. Make them, once the video exists

```bash
python3 "$PY" "$P" thumbs EDIT           # EDIT/exports/thumbnail-1..3.jpg
```

Then Read each picture and judge it at a glance, the way a viewer would:

- Is there one clear subject, and can the words be read with the picture shrunk to a few centimetres?
- Is the foot's right corner clear (the video's length is drawn there)?
- Does it show what the title promises, and does it look different from the other two?
- A cut-out with a ragged edge, a face cropped at the eyes, a frame mid-blur, type over a busy area: change that
  concept's `at` or `layout` and run `thumbs` again. Three rounds at most, then keep the best three.

A `FIX` line saying every thumbnail came out as one layout means the cut-out found no clear subject: move `at` to
a moment where one thing stands apart from its background, or choose `band` or `type`.

## 3. Hand over

Say in one line what the three are ("three thumbnails: the ship beside NO WAY HOME, the number 87, and a before and
after"). Do not ask which the user likes; the viewer-test skill answers that, and the app's Publish page shows them.
Asked directly to change one: one question box call (AskUserQuestion) only if the request fits two of them.

## Rules

- Never a picture the video does not contain, never a face of a real person who is not in the video.
- No arrows, circles or emoji unless the concept is about one small detail the viewer must find.
- The thumbnail never repeats the title, never uses more than one accent colour, and never puts small type on a
  picture: a number or a few words, large.
