# The kit: what each field is for, and the limits

Limits marked YouTube are from YouTube Help or its Data API reference. The rest are house rules.

## Description

- YouTube: 5000 bytes in all (the API counts bytes, so accents and emoji cost more than one). The page shows the
  first lines before "more"; how many characters depends on the screen, so each of the first two lines stands alone
  and stays under 150 characters.
- Line 1: what the viewer gets, in their words, with the words people search. Not the title again.
- Line 2: the reason to watch now: the surprising fact, the stakes, who it is for.
- Then a short paragraph on what it covers. No keyword lists, no "in this video".
- No link in the first two lines. Links the user wants (their site, their product) go after the paragraph; ask for
  them only if the brief named them.
- `package.py kit` adds, in this order: chapters, sources, footage and picture credits, the music and voice credit
  their licences ask for, the hashtags. Do not write those by hand.

## Chapters

YouTube: the first at 0:00, three or more, in rising order, each 10 seconds or longer. Otherwise the list is shown as
plain text and the progress bar has no chapters. A script with `section`s gets them from its own timing. A name says
what the viewer gets ("Why the tank exploded"), in 2 to 5 words.

## Tags

YouTube: 500 characters together; a tag over 100 characters, of one character, or repeated is dropped. They matter
little, mostly for misspellings. 5 to 15: the exact topic first, then the names people use for it, common
misspellings, the broader subject last. Never a tag for something the video does not cover.

## Hashtags

YouTube: no spaces; the first three in the description are shown above the title; more than 60 and all are ignored.
Three, at most five: the subject, the format, the audience. One word each.

## First comment

No YouTube rule. One question the viewer can answer in a line, tied to the video's ending ("How close to failure do
you usually stop?"). Not "what did you think", not a link.

## Titles

YouTube: 100 characters, long videos and Shorts alike; keep the words that matter first; limit capitals and emoji;
the title must represent the video. Up to three titles and three thumbnails can be tested against each other in
YouTube Studio's Test & compare (desktop, advanced features on; not for Shorts). The winner is chosen by watch time,
and editing the title or thumbnail during a test stops it.

## Thumbnails

YouTube: 16:9, at least 640 wide; 1280x720 is the least Test & compare takes without lowering every option. A
vertical video shown on Home with a 16:9 thumbnail is cropped to 4:5 by YouTube.

## Short vertical videos

YouTube: up to 3 minutes; the title is 100 characters and doubles as the caption. No chapters, no Test & compare.
The cover is a frame of the video: `package.py thumbs` makes tall covers (1080x1920) with the words in the middle
third. Elsewhere (TikTok, Instagram) the caption's first line is the title and the hashtags follow it.

## End screen

YouTube: a video of 25 seconds or more; the end screen sits in its last 5 to 20 seconds, up to four elements. The
script's last line should leave that time free of new information.
