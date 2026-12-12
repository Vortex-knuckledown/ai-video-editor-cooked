---
name: trends
description: Finds what people are watching on YouTube in a subject, with real numbers from YouTube's own Data API and the user's free key. Ranks videos by how far each beat its own channel's usual views (outliers), lists YouTube's most-popular chart for a country, and reads a video's captions so its hook and structure can be studied. Use when another studio skill needs evidence of what is being watched (channel topics, a video's idea, research), or the user says "what is trending in X", "find outlier videos about X", "what are people watching about X", "which videos about X did best", "check the trend for X", "watch this video and tell me why it worked". Not for the user's own channel analytics, not for facts about the topic itself (research), and not for a creator's editing style (creator-teardown).
license: MIT
compatibility: Python 3.10+. A YouTube Data API v3 key saved in the app (Settings, Connections). yt-dlp only for captions.
---

# What people are watching

Paths: `${CLAUDE_SKILL_DIR}` means the folder containing this SKILL.md. `T="${CLAUDE_SKILL_DIR}/scripts/trends.py"`.
Run the scripts with `python3` on Mac and Linux, `py` on Windows.

A view count alone says how big a channel is. A video with eight times the views its own channel usually gets says
the idea worked, whoever made it. That ratio is the evidence every topic and angle here rests on.

## 1. Is there a key

```bash
python3 "$T" status          # "YouTube key: saved", or that there is none
```

With none, do not ask for the key in chat and never have it pasted into a message: say in one line that a free
YouTube key goes in Settings, Connections, Research (the card lists the three steps), and carry on from WebSearch,
marking view counts as read from the page rather than counted. If the user must choose between waiting to add a
key and going on without, ask in the question box (AskUserQuestion), going on without first.

## 2. Find the outliers

```bash
python3 "$T" find "history explained" --days 30 --kind long      # any | long | short (3 minutes or under)
python3 "$T" find "history explained" --days 90 --region GB --json
python3 "$T" popular --region US                                 # YouTube's own chart, fastest first
```

- The subject is how a viewer would search it, two to four words, not the channel's name. Try two or three
  wordings of the same subject (one run each) before saying nothing is there.
- Each line reads `Channel: Title (2.4M views, 8x its usual)`. "Its usual" is the median of that channel's other
  recent videos of the same kind. 3x or more is an outlier worth studying; under 1.5x is that channel's ordinary day.
- "no usual to compare" means the channel is new or hides its uploads. Do not treat it as an outlier.
- The same search is free for a day. A new one costs about one percent of the day's free allowance, so five or six
  searches a session is plenty. Do not pass `--fresh` unless the user asks for today's numbers again.
- `FAIL:` lines are for the user as written (allowance used up, the API not turned on for the key). Do not retry.

## 3. Why it worked

For the two or three strongest outliers, read what was said:

```bash
python3 "$T" words https://youtu.be/VIDEO_ID       # the captions as plain text
```

From the first 150 words, name the hook's kind (a question, a contradiction, a number, a stake) and what the video
promises; from the rest, where it re-hooks and how it ends. Write that in your own words, two or three lines a
video. Never copy a sentence of the script, never reuse a title word for word, and never the thumbnail.

If `words` fails (no captions, or YouTube refuses), say so and work from the title alone. Never retry it, never
try another downloader, cookie or address to get round a refusal.

## 4. Hand it on

- To the channel skill: each topic's `seen` line is a `find` line copied exactly as printed.
- To the idea and research skills: the "What people are watching and asking" lines, each naming the video and its
  ratio, and one line on the angle nobody has taken.
- To the user: at most five videos, each with its ratio and one line on why it worked. The full list is on the
  app's Trends page; do not paste it into the chat.

## Rules

- Every number comes from a run in this session. No view count from memory, none rounded up.
- Results are kept for a day and deleted after 30. Do not save them anywhere else.
- Only YouTube is covered. For Instagram Reels and TikTok there is no official way to search what is trending:
  work from links the user pastes and from WebSearch, and say that is what was done.
