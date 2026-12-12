# Designed thumbnails: the rules, eleven recipes and the kit

A frame of the video with words laid on it is a screenshot, and viewers pass screenshots. The thumbnails people tap
are pictures made for the purpose: one thing to look at, drawn or photographed so it reads at the size of a stamp.
A designed page is that picture, written as one HTML file and drawn by the tool.

## The rules (who says them)

1. **What is shown matters more than how it is drawn.** Decide the picture and the question it raises before any
   styling. (Paddy Galloway: a thumbnail is mostly the psychology of the click, a little design.)
2. **Understood in one to two seconds.** If it needs a second look, it is two pictures. (Galloway)
3. **One focal element, with a clear order of size.** The eye lands on one thing first; say which in `focus`.
   Everything else is smaller, darker or behind it. (Aprilynne Alter; Venture)
4. **Zero to four words. They never repeat the title**; they complete it. Title "Why the Great Fire killed so few",
   picture "ONLY 6?". (Galloway; Alter. Studies of breakout videos find the picture repeats the title in about one
   in sixteen.)
5. **Three concepts that are three different pictures**, not three colours of one. (Galloway)
6. **Not a screenshot.** A picture built for the thumbnail, at a moment mid-action. (David Altizer)
7. **Take out everything that is not the point**: small type, logos, a second bright colour, clutter in the
   corners. (Altizer)
8. **A face is not required.** For a channel with no presenter the subject is an object, a place, a number or a
   document. Never invent a real person's face.
9. **If no strong picture exists for the idea, the idea is weak.** Go back to the idea and title skills rather than
   decorate. (Galloway; Altizer)

## Eleven recipes

Each is a way of arranging one picture, seen across the documentary and explainer channels people watch most. Take
the arrangement; draw it in this video's own colours, type and subject. Never copy a channel's artwork, logo, mascot
or a recognisable thumbnail of theirs.

| `recipe` | The picture | Words | Devices from the kit |
|---|---|---|---|
| `label` | a rendered or photographed scene, one subject lit or glowing against the rest | 1 to 3, white on a black bar or black on white, a little tilted | `.bar`, `.tilt`, `.arrow`, `.glow` |
| `face-arrow` | a person from the video on the right third (a real cut-out, serious not shouting) over a painterly place | 1, beside a red arrow to the thing that matters | `.cut`, `.arrow`, `.shade-l` |
| `collage-bars` | three or four real objects, signs or documents overlapping | 3 to 5 in capitals on black bars, bottom left | `.bar`, `.stripe` |
| `flat` | one flat illustration filling the frame, few colours, thick shapes | 2 to 3 in capitals across the top, or none | `.words`, `.arrow` |
| `portrait` | one painted or strongly lit figure or object, saturated, with one thing that glows | none | `.glow`, `.vignette` |
| `object` | a single object or symbol, small detail, a great deal of empty dark space | none, or the object is a number | `.vignette`, `.grain` |
| `serif-underline` | a dark, calm photograph or scene | 2 to 4 in a serif face, lower case, one word underlined in red | `.serif`, `.under`, `.shade-l` |
| `inset` | a large view of the whole thing, and a circle that enlarges one detail of it | 1 to 3 in white and one accent | `.inset`, `.arrow`, `.ring` |
| `tags` | a photograph or map with two or three short labels pinned to parts of it | each tag 1 to 2 words, large | `.bar`, `.bar.light` |
| `surreal` | one impossible but photographic scene (a scale that is wrong, two places joined) | none, or 2 to 3 | `.vignette`, `.grain` |
| `highlighter` | a photograph, or two halves set against each other | a headline on a bright highlighter bar | `.bar.hi`, a hard split |

Choosing three: each from a different row. For most explainers one that is a scene with a short label (`label`,
`inset`, `tags`), one that is the number or the claim as type (`serif-underline`, `highlighter`), and one that is the
picture alone (`object`, `portrait`, `surreal`, `flat`).

## Writing a page

```bash
python3 "$PY" "$P" thumbkit EDIT            # EDIT/thumb/kit.css: the faces on this computer and the devices above
python3 "$PY" "$P" frame EDIT 41.5 --cut    # thumb/frame-41.5.jpg, and its subject alone: thumb/cut-41.5.png
```

`EDIT/thumb/1.html` (and `2`, `3`), each a whole picture at the kit's size:

```html
<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="kit.css">
<style>
  body { --accent: #FF6A1A; background: #120604; }
  .words { left: 56px; top: 64px; font-size: 172px; }
</style></head><body class="grain">
  <img class="fill" src="frame-41.5.jpg" alt="">            <!-- or a scene drawn in SVG or canvas -->
  <div class="shade-l"></div>
  <img class="cut rim" src="cut-41.5.png" style="right:40px;bottom:0;height:660px" alt="">
  <h1 class="words tilt" data-words><span class="bar light">ONLY <span class="mark">6</span></span></h1>
  <svg class="arrow" style="left:470px;top:300px;width:330px;height:250px" viewBox="0 0 330 250">
    <path d="M12 20 C 120 30, 210 90, 262 196"/><path d="M196 172 L 266 204 L 284 128"/></svg>
</body></html>
```

- **`data-words`** goes on the element that holds the headline. The tool measures it: 84 px or taller on a 1280
  picture, inside the frame, not cut off by its box, clear of the bottom right corner where the length is drawn.
- **Where the picture comes from**, best first: a real cut-out of the video's own subject (`frame --cut`) set on a
  ground drawn for it; a scene drawn in SVG, canvas or CSS in the video's own look (`direction/system.css` when the
  video has one); a clean frame of the video (`frame`) only when that frame is itself a striking picture with no
  type in it. A generated picture is the paid route in SKILL.md.
- **Draw big.** Shapes a few pixels wide vanish at 168 px. Flat fills, thick strokes (12 px and up), three or four
  colours, one of them the accent.
- **No small type anywhere.** No captions, dates, credits or labels under 30 px: the tool refuses them.
- **Scripts are fine** (a skyline or flames made in a loop), as long as the picture is the same every time it is
  drawn: seed any randomness, and use no animation and no network.
- Only files in `EDIT/thumb/` and the kit. No picture from the web, no font from the web.

## Looking at it

`thumbs` draws every page and prints a `FIX` for each fault it measures. Then two looks, in this order:

1. `exports/thumbnails-sheet.jpg`: the three at a phone's sizes. At the smallest row, can you say what the focal
   thing is and read the words? Is anything on it that you would not miss if it were gone? Take it out.
2. `thumb/feed.jpg` (`python3 "$PY" "$P" feed EDIT`, when the user has a YouTube key): yours among the thumbnails
   of the videos people watched on the subject. Does the eye go to yours before its neighbours? If it looks like
   them, it disappears among them: change the recipe, not the colour.
