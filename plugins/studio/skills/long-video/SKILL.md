---
name: long-video
description: Makes a long video (2 to 10 minutes, wide for YouTube or tall) from one prompt, edited like a documentary or explainer channel. Researches the topic with sources, writes a script the user approves, records an AI voiceover, then gives every spoken line a new shot every few seconds (seconds of footage found on YouTube, free pictures, the user's own clips, and motion graphics from the script's own numbers: stats, bar charts, lists, quotes, a highlighted source), with captions, music and a sound on the cuts. Hands over the video in the editor with thumbnails and a publishing kit. Use when a home page job says `JOB longvideo`, or the user says "make a 5 minute video about X", "a documentary about X", "a YouTube explainer on X", "a faceless video about X". Not for an animated explainer under 90 seconds (animated-video), a stream (stream-clips), or the user's own talking take (start).
license: MIT
compatibility: Python 3.10+, ffmpeg, Node, and the ai-editor plugin installed beside it with its venv (yt-dlp, Whisper, Pillow, OpenCV, numpy) and renderer (the ai-editor setup skill installs them). macOS `say` for the free voice. Web search for the research.
---

# Long video

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md.

This skill lives in the studio plugin, kept apart from the editor. It calls the editor's code and never edits it.
Find the editor first: `python3 "${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py" root` prints its folder; call it `E`.
Read `$E/PRINCIPLES.md` (asking, looking real, privacy, cost): every rule there holds here too.

Every question to the user goes in the question box: call the AskUserQuestion tool (2-4 options, the recommended
one first). The editor window shows it as a card on the open page.

Run the scripts with `python3` on Mac and Linux, `py` on Windows.
`PY="$E/lib/ai_editor/run.py"`, `L="${CLAUDE_SKILL_DIR}/scripts/longvideo.py"`,
`T="${CLAUDE_SKILL_DIR}/../animated-video/scripts/studio.py"`, `H="$E/lib/ai_editor/home.py"`,
`R="$E/lib/ai_editor/review.py"`, `EDIT` the job's `edit=` folder.

```
brief.json -> research (sources) -> scenes.json (lines and their shots) -> the user approves the script
  -> studio.py voice, words -> at once: longvideo.py briefs + one clip-builder agent per animated graphic,
     and longvideo.py find (footage, pictures) -> sheet (look, replace the wrong ones)
  -> sound -> build -> studio.py render -> the editor -> thumbs, kit -> notes -> fix the shots named -> again
```

Report each step on the page: `python3 "$H" status longvideo --step "Researching"` (then "Writing the script",
"Recording the voice", "Finding footage for N shots", "Building the edit", "Rendering"), and at the end
`python3 "$H" status longvideo --result '{"edit": "<EDIT>"}' --done`. On a failure: `--failed "<one line why>"`.
Say every step in the editor too: `python3 "$R" EDIT status "Researching"`. The user never needs the Terminal.

## 0. The brief

`EDIT/brief.json`: `{"prompt", "minutes", "aspect": "16:9"|"9:16", "voice": true, "text", "music",
"footage": {"youtube": true|false, "photos": true|false}, "own": "<a folder of the user's clips>"|null,
"voice_engine": "narrator"|"kokoro"|"eleven"|"edge"|"pocket", "voice_id", "ai": true|false, "voiceover": "<the user's own recording>"|null}`.
`voice_engine` and `voice_id` are the narrator the user picked on the page: `voice` reads them itself. `visuals`:
`auto` (you decide from the topic: write `direction/mode.json` BEFORE the script, by direction.md step 1), or the
user's choice. `check` enforces it: `animated` (no footage or photos: one `motion` shot a line), `real` (only
footage and photographs, numbers as `over`), `mixed`.
Asked in chat instead of the page: make the edit folder (`python3 "$E/lib/ai_editor/library.py" path`, then
`edits/<name>/`), write brief.json (3 minutes, 16:9, everything on), and
`python3 "$R" EDIT start --raw --video <any 2 s clip> --stage edit` so the editor has the video.

`footage.youtube` on: say once on the page, in one line, that the video uses a few seconds each from other people's
YouTube videos, that every one is listed in the publishing kit, and that publishing them is the user's call (fair use
depends on how they are used). Off: no `clip` shots at all, only pictures, the user's own clips and graphics.

## 0c. The user's own voiceover (only when brief.json has `voiceover`)

The recording is the script: nothing is written or approved, no AI voice is made, and `voice` and `words` are never
run. Read `${CLAUDE_SKILL_DIR}/references/voiceover.md` and follow it, then go on at step 4.

## 1. Research, then the story (read `${CLAUDE_SKILL_DIR}/references/story.md` and `~/.ai-video-editor/taste.md` first)

WebSearch, then WebFetch 5 to 8 pages from at least 3 sites. `EDIT/research.md`: the angle, the one question the
video answers, every fact as `- <fact> [Source](url)`. Then `subjects EDIT` (who it is about: their real photos and
videos, `subjects.md`), `models EDIT "<topic>"` (the most-watched videos measured, `models.md`), `EDIT/beats.md`, the
script, and a fresh agent's `critique.md` (story.md, step 3a). Before the script, in this order, the shared skills
beside this one: `../idea` (`idea.json`), `../title` (3 titles in `kit.json`), `../thumbnail` step 1 (`thumb.json`);
while writing it `../story`, `../copywriting`, `../hook`. `check` refuses a script without them and prints their
`[idea] [titles] [thumb] [hook] [copy]` lines; after approval `claims EDIT`, a fresh agent verifies it, `claims EDIT
--gate` must pass.

## 2. The script: `EDIT/scenes.json`

```json
{"title": "Why honey never spoils", "look": {"ground": "#0A0C12", "ink": "#FFFFFF", "accent": "#4D8DFF"},
 "scenes": [{"id": "hook", "section": "The tomb", "say": "one spoken line", "visual": "-",
             "source": "https://... (only on a line that states a researched fact)", "source_label": "Smithsonian",
             "shots": [{"kind": "photo", "query": "Egyptian tomb wall painting"}, {"kind": "stat", "value": "3,000", "label": "years old, and still edible"}]}]}
```

- **Length**: about 150 words a minute of `minutes`. One scene is one spoken line of one or two sentences, 12 to 32
  words, told the way a person talks. 4 to 7 `section`s, each a few words: they become the chapters. `id`: a-z, 0-9, `-`.
- **Structure**: every line has `"part"`: `hook` (a question or surprising fact said to the viewer), `intro` (why it
  matters, what they will know by the end), `story` (3 to 5 parts that build), `ending` (returns to the opening and
  answers it). story.md step 3 is the rule; `check` refuses less. One continuous take: lines lead into each other.
- **Shots**: every line has 2 to 5 (a fully animated video: ONE `motion` shot a line, words on it with `over`), so a new picture every 1.5 to 3 seconds (`check` refuses slower than one every
  3.4 s). That pace is what makes a video read as edited: measured on channels cut this way, the picture changes
  every 1.3 to 2.3 seconds. Pick what a viewer would want to see while hearing that line, and prefer the specific
  to the generic: the named person talking in an interview, the actual event, the actual place, the actual object,
  before any scenery. A video about a person is mostly that person on screen.
- **Type goes on the footage, not on a slide.** Any `clip`, `stock`, `photo`, `own` or `ai` shot can carry
  `"over"`: `{"label": "PORT SAID, 1869"}` (a place and year, a chapter word, the name of the thing: 1 to 4 words,
  big, centred), `{"name": "Ferdinand de Lesseps", "role": "French diplomat"}` (every recognisable person, the first
  time they are seen), or `{"stat": "$9.6B", "note": "of trade held up a day"}` (a number on a small card beside
  the footage). Use one on about a third of the footage shots. A full-frame `stat`, `title` or `quote` is for the few
  moments that should stop the viewer; it is drawn over the nearest footage, darkened, never on an empty ground.
  - `clip` (`query`, `see`): moving footage of the thing itself. `query` is typed into YouTube: 3 to 6 plain words
    that find the right video ("Steve Jobs iPhone 2007 keynote"). `see` is what must be in the frame, as one plain
    description ("a man on stage holding up a phone"): the video's preview frames are scored against it and the
    best moment is taken, so two shots can share a `query` and show different moments. Always give `see`.
  - `stock` (`query`): generic footage with no logo and nothing to credit ("city traffic at night", "hands typing
    laptop"): the mood and texture between the specific shots. It comes from Pexels when the user has connected a
    key; with none, the same words are searched on YouTube.
  - `photo` (`query`): a named person, place, object, painting or historical moment ("Marie Curie laboratory 1911").
  - `own` (`file`, `in`): a clip from the brief's `own` folder, when the line is about what it shows.
  - `stat` (`value`, `label`): one number that carries the line. `bars` (`title`, `items` [["name", number]],
    `unit`, `source`): a comparison of 2 to 6 numbers. `list` (`title`, `items`): 2 to 6 points, each a few
    words. `quote` (`text`, `by`): someone's own words. `source` (`title`, `by`, `highlight`): the paper or article
    a claim comes from, with the sentence that matters, in its own words. `title` (`text`, `sub`): a section's
    opening, or the close. More in `${CLAUDE_SKILL_DIR}/references/graphics.md` (read it): `tier`, `paper`, `chart3d`,
    `word`, `versus`, `timeline`, `place`, `line`, a `stamp` on footage, a photo's `make` (an AI image), and 4K.
  - `ai` (`prompt`, `fallback`): a shot generated on the user's own Muapi, Runway, Higgsfield or Google account,
    only when brief.json `ai` is true: for what nobody filmed and no photo shows (before cameras, too small, too
    far). `prompt`: one sentence of what is in the frame, no text in it, no real person by name. On Muapi also
    `camera` (static, push, pull, orbit, track, crane, drone, handheld, macro) and `quality` (draft, good, best).
    `fallback`: a `clip`, `stock` or `photo` shot fetched if it fails. 6 at most. `check` prints the price. Before `find`, ask in the
    question box "Generate N AI shots for about $X on your <vendor> account?" with "Yes, generate them"
    (recommended) and "Use footage instead" (then change them to their fallbacks). Never generate without that yes.
  - `motion` (`visual`, `data`, `fallback`): an animated graphic built for this video by its own agent, with depth,
    light and a moving camera: a map with a route drawn across it, a 3D bar chart, a timeline, a cutaway of how a
    thing works, a ranked list of cards, a document with a line lighting up. Real 3D (three.js) is there for a
    thing in space: say "in 3D" in `visual` for a globe, an object turning, blocks or bars with depth, a fly-through. `visual`: two or three sentences on
    what is seen and how it moves. `data`: every number, name and label it may show (from research.md). `fallback`:
    a whole simple graphic (`stat`, `bars`, `list`, `quote`, `title`) shown if the animation does not pass. One for
    each section's main idea and one in the hook: 1 in every 20 to 30 seconds, 12 at most. It takes twice a
    clip's share of its line (`"weight"` on any shot changes its share), and wants 4 seconds or more.
  Footage and pictures carry the video; graphics make the points (at most 6 in 10 shots). At most 20 `photo` shots
  in a video (the picture sites are slow to a caller with no key): a clip for anything that moves or still exists
  today, a photo only for a named person, document, map or moment in the past. Every number, name and
  quote in a graphic is in research.md. A section opens on footage or a `title`, never on a `list`.
- **Sound bites**: in a video about people, 2 to 4 scenes are the person's own words from an interview or talk
  instead of the narrator's. How to write one: `${CLAUDE_SKILL_DIR}/references/bites.md`.
- `look`: a dark ground and one accent that fit the topic. `captions`: leave out for the default.

```bash
python3 "$PY" "$L" bites EDIT        # only with bite scenes: finds each one, with its sound, and writes what is said
python3 "$PY" "$L" check EDIT        # fix every FIX line: the fields, the length against the brief, the pace
```

`bites` writes each found bite's words into its `say` (read them: a bite that does not make the point becomes a
narrated line, delete its `bite`) and turns one it cannot find into its `fallback_say` by itself. In the script the
user approves, a bite reads as `[Steve Jobs, in his own words:] "..."`.

Show the script on the page: one AskUserQuestion call. The question is the script itself: the title, then each
section's name and its lines as one paragraph (over 700 words: each section's name and first line only, and write
the whole script to `EDIT/script.md`), then "N shots, about M minutes". Options "Looks good, make it"
(recommended), "Change it" (the user types what). On a change, edit scenes.json, `check`, ask again. Never record a
script the user has not approved.

## 3. Voice and words

```bash
python3 "$PY" "$T" voice EDIT --fit <minutes x 60>     # ElevenLabs with a saved key, else Kokoro, else the macOS voice
python3 "$PY" "$T" words EDIT
```

The voice, best first: ElevenLabs (the user's key and plan), Edge (free; the words go to Microsoft: say so once),
the Studio and Kokoro voices (free, on this computer), the robotic macOS voice (then run `kokoro-setup`, 350 MB,
once, and `voice` again). brief.json `voice_engine` and `voice_id` are the user's pick, used as given. Write every
`say` line for the ear: numbers as spoken ("twenty-one thousand"), no brackets, a comma where a breath falls.

`--fit` brings a voice that reads fast up to the length asked: it slows a little (never under 80%) and each line
gets a short pause. A `FIT` line that says it is still more than a tenth short or long: add or cut that many words
(the user approved the script, so only lengthen or trim lines, never change what they say), then `voice` again.

Say which voice it used. The Mac voice: tell the user once that an ElevenLabs key (setup skill, "add my elevenlabs
key") sounds like a person and bills their own ElevenLabs plan. Before the first ElevenLabs voice on a video over
2 minutes, say that it will use about `words x 6` characters of their plan.

## 4. Direct the film, then animated graphics, footage and pictures

**The director's pass: read `${CLAUDE_SKILL_DIR}/references/direction.md`, do all of it** (design system, style frames,
review). Start it once the script is approved, WHILE claims and voice run (it needs only scenes.json): 15 min saved.

```bash
python3 "$PY" "$L" frames EDIT         # the style frames rendered: direction/frames.jpg
python3 "$PY" "$L" briefs EDIT         # EDIT/motion/<key>/brief.md for every motion shot, each carrying the direction
```

Launch one `ai-editor:clip-builder` agent per brief, all in one message, in the background, each given only the
full path of its brief.md. When they are back: `python3 "$PY" "$L" filmsheet EDIT`, and the film review of
direction.md step 5 (a fresh agent, notes to the weak scenes, their builders again, two rounds at most). A scene
that does not pass shows its `fallback` graphic; say which. No clip-builder agent here: say so once and go on.

```bash
python3 "$PY" "$L" find EDIT           # every clip and photo into EDIT/shots/, 4 at a time; about 10 s a clip
python3 "$PY" "$L" sheet EDIT          # EDIT/sheets/sheet-N.jpg, 20 shots a sheet, each labelled with its key
```

The free picture sites are slow (about 5 s a picture, sometimes minutes). Say "Finding N clips and M pictures" on the
page. A picture still `MISSING`: run `find` again once, then make what is left a clip or a graphic.

`find` takes each clip's best-matching moment, passes over a result that carries a channel's logo or someone
else's subtitles (it tries the next two) and prints `LOGO <key>` when every one it tried has one: change that
shot's words, or make it `stock` or a photo. The first time it prints nothing about matching, run
`python3 "$PY" "$L" tools` (two small helpers, once) and `find` again.

Look at every sheet (Read the image). A shot is wrong when it does not show what its line says, shows a talking
presenter or a title card, carries big burned-in text or a watermark across the frame, or is blurry. For each wrong
or `MISSING` one, change its shot in scenes.json and fetch it alone:

- another result of the same search: `"pick": 1` (0 to 5; shots.json lists the results under `others`);
- another moment of the same video: `"at": 0.6` (how far in, 0.05 to 0.9);
- other words in `query`; or another `kind` (a photo for a clip nobody filmed, a graphic for an idea).

```bash
python3 "$PY" "$L" find EDIT --only hook-2 water-1
```

Two rounds at most, then make what is still wrong a graphic or a photo. No `MISSING` shot may be left: the frame
would be empty.

## 5. Sound, build, render

```bash
python3 "$PY" "$L" sfx-setup; python3 "$PY" "$L" music EDIT --feel "Mysterious"   # lists real tracks; then --use "<title>"
python3 "$PY" "$L" sound EDIT [--mood linear]      # the voice, a quiet bed that rests, a sound where something lands
python3 "$PY" "$L" build EDIT
python3 "$PY" "$L" graphics EDIT && python3 "$PY" "$L" charts EDIT && python3 "$PY" "$L" build EDIT   # the graphics drawn with depth, glass and light (the motion kit), then build again
python3 "$PY" "$T" render EDIT   # EDIT/render.mp4, about 2 min a minute of video; 4K (brief "quality") four times that
```

Render a preview first (`render EDIT --draft`, a third of the time) and show it in the editor with the note "Preview:
check the pictures and the sound, then approve for the final render" (story.md, step 5). Then `python3 "$PY" "$L" qa
EDIT`: `FIX` for a black or empty frame, `EDIT/sheets/qa-N.jpg` with every shot's first frame. Look at every sheet.

## 6. The editor, thumbnails, the kit

```bash
python3 "$R" EDIT round --video EDIT/render.mp4 --stage edit
```

The package is made by the `../publish` skill from its step 2 as soon as the first render (the preview) is in the
editor, thumbnails included, never left for the final render. Then `status longvideo --result ... --done`, `python3 "$R" EDIT wait` in the
background, and one line on the page: the video is in the editor, its titles, thumbnails and kit on its Publish page.

On notes (`SEND`): each note has a time; `EDIT/timing.json` says which line it falls in, and that line's shots share
its time in order. A shot: change it in scenes.json, `find --only <key>`, build, render. The words: change `say`,
then voice, words, find (lengths change), sound, build, render. The music: `sound --mood <m>`. Then `round` again.
On `APPROVE` the video is done: `EDIT/render.mp4`. Shorts: the video's card in Your videos has Make Shorts (each
section as a vertical clip, into exports); `python3 "$PY" "$L" shorts EDIT` does the same when the user asks in words.

## Rules

- Every fact said or shown has a source in research.md; the user's approval of the script is the second check.
- A found clip is a few seconds, with its own sound off, under the user's narration, and credited in the kit. Never
  a whole video, never a clip as the point of the video.
- Pictures come only from Wikimedia Commons, Openverse and Pexels (free to reuse, credited in the kit).
- Pexels, Muapi, Runway, Higgsfield and ElevenLabs are connected by the user in the app's Settings (Connections for new
  videos), never in the chat. A generated shot is credited in the kit as AI-generated.
- Nothing is uploaded or posted, and no API key is ever pasted or asked for in the chat.

Self-check: `python3 "$PY" "$L" demo`.
