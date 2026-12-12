# The pilot: two scenes before forty

Building forty scenes in a look the user then rejects costs an
hour. So build two first: the opening scene and the one the direction calls most typical of the film (two
`ai-editor:clip-builder` agents, in one message, each given its `EDIT/motion/<id>/brief.md`). Say "Building a
pilot: the first two scenes, about 6 minutes" on the page. When both are back and you have looked at their
`renders/sheet.png` and fixed what you would have noted anyway, show the opening scene's own render in the editor:

```bash
python3 "$R" EDIT round --video EDIT/motion/<opening id>/renders/<its render> --stage edit --note "Pilot: the first scene only, to check the look and the motion before the other N scenes are built (about M minutes). Approve it, or say what to change."
python3 "$R" EDIT wait
```

On approval, launch the rest as below. On notes, change `direction/` (the design system, the motion habits) so every
later scene inherits the fix, rebuild the two, and show the pilot once more; twice at most, then go on with what
was said. A note that is about one scene only is that scene's note and does not hold the rest up. Skip the pilot
when the video has 6 scenes or fewer, or its look is a saved style or library world the user has already approved
on an earlier video.

## What to look for in the pilot before showing it

Read both sheets as a viewer who has not seen the script:

- **Is it a film or a slide?** Something arrives, changes or moves in every second, and the camera has one habit.
  A scene that is a still picture with a slow zoom is a slide: give it the next event (`../long-video/references/motion.md`).
- **One look.** The two scenes share the ground, the type, the accent and the way a line is drawn. If they look like
  two films, the design system in `direction/` is too loose: tighten it there, not in the scenes.
- **The subject is large.** At least half the frame's height, and readable with the sound off.
- **The cut has a sound.** The whoosh, hit or tick lands on the change of picture, not near it.

Shot ideas for the scenes that follow: the craft library on this computer has shot recipe cards (search
`~/.ai-video-editor/craft-ext/INDEX.md` for "shot", "recipe", "camera", "parallax"). Read two or three that fit the
film and name them in the direction, so every scene's builder draws from the same set.
