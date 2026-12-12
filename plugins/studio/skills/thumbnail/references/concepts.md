# Eight kinds of thumbnail, and the layout that draws each

Sources: YouTube Help "Thumbnail and title tips" (rule of thirds, easy-to-read type, avoid visual complexity) and
"Test & compare" (up to three options, the winner chosen by watch time, pictures under 1280x720 lower the whole
test to 854x480). The kinds below are common practice across channels, not one author's list. The "three elements,
two to four words" rule is practitioners' advice, not a YouTube limit.

| Kind | What it shows | Layout here | Words |
|---|---|---|---|
| Subject and words | one person or object, the stakes beside it | `right` or `left` | 2 to 4 |
| Before and after | the same thing at two moments | `split` | none, or 1 to 2 |
| One against another | two subjects compared | `split` | none, or "VS" |
| Big number | the one figure of the video | `type`, or `band` | the number and its unit |
| The whole scene | a moment of peak action, kept whole | `band` or `frame` | 2 to 4 |
| Object at huge scale | one thing filling the picture | `frame` | 0 to 2 |
| The document | a page, a receipt, a screen, one line of it readable | `frame` | 1 to 3 |
| The detail | one small thing the viewer must find | `frame` | 1 to 2 |

Layouts (`thumbs.py`): `right`, `left` cut the subject out of its frame and set it on a dark ground with a glow;
they need one thing that stands clear of its background and fall back to `frame` when there is none. `frame` keeps
the picture and darkens the left under the words. `band` keeps the whole picture and sets the words in a solid band
along the foot. `type` is the words alone, very large, over the picture blurred. `split` is two pictures with a
white line between.

Choosing three for a test: each from a different row where the video allows it. A good set for most explainers is
one `right` or `left` (the subject and the stakes), one `type` or `band` (the number), one `split` or wordless
`frame` (the picture alone). What must stay the same across all three is the promise: each is the same video.

What to keep out: more than three things; more than five words; type smaller than a tenth of the picture's height;
anything in the foot's right corner; a second accent colour; a frame taken from a title card or a chart.
