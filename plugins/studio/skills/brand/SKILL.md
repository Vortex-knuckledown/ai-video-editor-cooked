---
name: brand
description: Applies the user's brand kit to every video Framewise makes from a prompt (animated, long, UGC), and makes or updates the kit. The kit (the Brand page's BRAND.md) sets the colours and font of every scene, the logo, how the script sounds, the words it uses and never uses, and what every video must and must not do. Use when another studio skill says to read the brand first, or the user says "use my brand", "make it on brand", "set up my brand kit", "change my brand colours", "why is the video not in my colours". Not for copying a creator's look (creator-teardown) and not for one video's own colours (that video's script).
license: MIT
compatibility: Python 3.10+, and the ai-editor plugin installed beside it (its Brand page and brandkit.py).
---

# The brand kit in every video

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `B="${CLAUDE_SKILL_DIR}/scripts/brand.py"`.
`EDIT` is the video's folder.
Run the scripts with `python3` on Mac and Linux, `py` on Windows.

One kit, kept on the Brand page as `BRAND.md`: colours with their roles (background, text, accent), fonts, a logo,
the voice, words to use and to avoid, do and don't, captions, sounds, notes. With "Use for every video" on, a video
made from a prompt follows it without being asked.

## 1. Before a script is written

```bash
python3 "$B" show             # what the kit asks of this video, or that none is in use
```

Read what it prints and write the script to it: the voice it describes, its words, never a word it avoids. The
colours and font are put on every scene by the video's own tools (`studio.py briefs` reads the kit), so leave
`"look"` out of scenes.json, or name a preset for the shapes; never write colours of your own over a kit.

When it says no kit is in use, carry on with the script's own look. Do not ask the user to make one in the middle
of a video. Once the video is delivered, one line is enough: "Add your colours, font and logo on the Brand page and
every video uses them."

## 2. After the script is written

```bash
python3 "$B" check EDIT       # FIX lines where the script breaks the kit
```

Fix each line in the script. A word to avoid is replaced, never excused.

## 3. Making or changing the kit

The user does this on the Brand page: drop a BRAND.md, paste one, or "Make one with Claude" from their site's link.
When they ask you in words ("make my brand kit from example.com", "my accent is #0A66FF now"):

- Ask what is missing in the question box (AskUserQuestion), one question at a time, the likeliest answer first:
  the site or a description, and whether every video should use it.
- Read the site yourself (WebFetch) for its colours, fonts, logo file and how it writes. Take only what is there;
  a role you could not find is left out, never guessed.
- Write the kit in the template's headings (`## Colours`, `## Fonts`, `## Logo`, `## Voice`, `## Words to use`,
  `## Words to avoid`, `## Do`, `## Don't`, `## Captions`, `## Sounds`, `## Notes`) and save it through the Brand
  page's own route, so the page shows it: POST `/brand/save` with `{"md": "<the markdown>"}` to the home page's
  address, or tell the user to paste it under Brand > Paste markdown when you cannot reach the page.
- Then `python3 "$B" show` and tell the user in two lines what every video will now take from it.

## Rules

- The kit wins over a preset look and over a reference video's colours. A reference still sets pace and structure.
- The logo is used as the file is: never redrawn, recoloured or animated apart, and only where a scene calls for it
  (usually the last scene).
- Nothing from the kit is sent anywhere. It stays in the user's library folder.
