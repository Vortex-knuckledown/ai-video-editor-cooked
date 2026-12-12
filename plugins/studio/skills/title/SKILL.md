---
name: title
description: Writes the titles of a video, for every video Framewise makes. Drafts ten, keeps three that are three different promises (one for search, one that opens a question, one claim the video proves), checks them against YouTube's limits and against the thumbnail's words, and saves them to the video's kit.json. Use when another studio skill says to write the titles, or the user says "write titles for this video", "give me title options", "better title for my video", "rewrite this title". Not for testing which title wins (viewer-test), not for the thumbnail (thumbnail), not for the description and tags (publish).
license: MIT
compatibility: Python 3.10+. The idea skill's idea.json.
---

# Titles

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `P="${CLAUDE_SKILL_DIR}/../publish/scripts/package.py"`.
`EDIT` is the video's folder. Run the scripts with `python3` on Mac and Linux, `py` on Windows.

The title and the thumbnail are decided before the script, because the first 30 seconds of the video have to confirm
them. A title written after the video describes it; a title written before it shapes it.

## 1. Draft ten, on scratch

Read `EDIT/idea.json` (the idea skill writes it; run it first when it is missing). When the trends skill has a key
(`python3 "${CLAUDE_SKILL_DIR}/../trends/scripts/trends.py" status`), run its `find "<the topic as a viewer would
search it>" --days 365` once and read the titles at 3x their channel's usual or more: note which way in each uses
(the table below) and how long it is. Take the shape that is working in this subject, never the words: a title
that shares four words in a row with one of theirs is theirs. Write ten titles, each from a
different one of these, and do not show them:

| Way in | Shape | Example |
|---|---|---|
| Search | the words people type, plainly | How close to failure should you train |
| Question | the question the video answers | Why do the last two reps matter most? |
| Claim | what the video proves | The last two reps do most of the work |
| Number | the one figure that surprises | 15 studies agree on when to stop a set |
| Contradiction | what people believe, turned | Training to failure is not the point |
| Case | one person, place or object | The set that built the most muscle |
| Stakes | what is lost or won | You are wasting half your sets |

## 2. Keep three

Three titles that are three different promises: the **search** one (found by people who already want this), a
**browse** one (stops someone who was not looking: the question, the contradiction or the stakes), and one
**between**. Then:

- The words that matter come first. A phone shows about 50 to 60 characters; YouTube refuses more than 100.
- 5 to 10 words. No word in capitals unless it is one word and it earns it. No "you won't believe", no "!!".
- Concrete: a number, a name, a thing you could photograph. "Things" and "stuff" are never the subject.
- True: the title may only promise what the video delivers by its end. YouTube's own guidance is the same.
- It leaves one exact question in the reader's head, and you can write that question down. "The bridge that fell
  in four months" leaves "why did it fall?". A title that leaves none ("A history of bridges") or several is
  rewritten. The script's opening then says that question, and its ending answers it.
- The title and the thumbnail's words say two different things that complete each other. If the thumbnail says
  "TIME STOPS HERE", the title does not say it again.

## 3. Save and check

In `EDIT/kit.json` (keep what else is there): `"titles": [search, browse, between]` and `"title"`: the one you
would publish, which the script's opening is then written to.

```bash
python3 "$P" check EDIT --stage titles     # FIX lines until it prints PACKAGE ok
```

A video made from a prompt shows its titles to the user with the script (the calling skill's one approval), never
as a question of their own. Asked directly for titles: one question box call (AskUserQuestion), "Which title?", the
three as options, your pick first, with one line under each on who it is for.

## Rules

- Never three rewordings of one title: the check refuses them, and a test between them teaches nothing.
- On a short vertical video the title is the caption's first line: the same rules, 40 characters where you can.
- A title changed after the script is written means the opening is read again against it (the hook skill).
