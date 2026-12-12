# What Framewise is missing: research of 12 Dec 2026

Web research by five agents; four finds opened again in Chrome (marked "seen"). Stars, prices and
licences are as read on the day. "Unverified" means nobody opened the primary page. Nothing was
installed. Outside skills stay reference only: we rewrite what we take, we never run their scripts.

## 1. Research and trends (YouTube, Shorts, Reels)

| Find | What it gives | Licence / key |
|---|---|---|
| YouTube Data API v3 | search, video and channel stats, `chart=mostPopular`; no bot blocks | free key, 10,000 units a day; search quota unclear (100 calls a day or 100 units a call), check in the console |
| bradautomates/claude-video (`/watch`), seen | a URL becomes timestamped frames plus transcript | MIT, no key for captions |
| Gemini API video understanding | reads a public YouTube URL directly, no download | free tier, second key |
| kirbah/mcp-youtube | 9 tools incl. transcripts, trending, outlier channels | MIT; outliers need MongoDB |
| mutube | outlier score against a channel's last 9 videos | licence not stated |
| bradautomates/head-of-content | outlier, Instagram, TikTok, X research skills | MIT, but needs TubeLab and Apify (paid, scrapers) |
| vidIQ MCP | 62 hosted tools: outliers, trending formats, keyword volume | vidIQ account, credits |

Not usable: pytrends (archived April 2025), Google Trends API (alpha, by application), TikTok
Research API (academics only), Instagram hashtag search (business account plus app review).
There is no compliant keyless way to discover Reels or TikToks; only links the user pastes,
WebSearch, or a paid scraper the user opts into.

Design: one free YouTube key. Search a niche by views and by date (7, 30, 90 days, short and long),
pull stats in batches, take each channel's last 20 to 30 uploads as a baseline, score
outlier = views / channel median (plus views per day and views / subscribers), keep the top 10,
watch the top few with the `/watch` method, cache for 24 hours. A small service of our own would
add daily snapshots (what is rising), which the API cannot give; YouTube's rules on storing API
data (30 days) must be read first.

## 2. Writing

| Find | Take |
|---|---|
| cdeistopened/skill-stack `youtube-scriptwriting` (MIT) | 7 checkpoints, rehook every 30 to 60 s, value loops, 3 editing audits |
| vyralcontent/content-skills (MIT) | Shorts: three-layer hook (picture, voice, on-screen text), loop endings |
| moh4696/cinematic-skill (MIT, already fetched) | one idea per line, each line says what the camera shows, beat table, chronology lint |
| srstomp/copyskills (MIT) | 7-dimension scored critique, 50+ banned patterns, "could a competitor sign this" test |
| AgriciDaniel/claude-youtube (MIT) | channel-type templates, hook drop-off risk rating; its statistics are unsourced, do not copy |
| mohitagw15856/pm-claude-skills (MIT) | two-column script (picture, sound) |
| kenneth-liao creator-stack (no licence) | hook and title verification checklists, rewrite only |
| miqdadbadjuber/anti-slop (MIT) | fake-stat and hype rules for descriptions |

Craft sources: George Blackman (setup, tension, payoff per segment), the MrBeast production memo,
Parker and Stone's "but / therefore", and the four hook errors (delay, confusion, irrelevance, disinterest). All but
Blackman are unverified.
Already on this Mac: copywriting, copy-editing, humanizer, stop-slop, short-video-scripter.

## 3. Thumbnails

Possible breakage: OpenAI's deprecations page is reported to list `gpt-image-1` as shut down on
23 Oct 2026. Our paid picture path uses it. Unverified, check before anything else.

Rules, with who said them: decide title and thumbnail before making the video and drop ideas
that cannot get both (Galloway, Altizer); understood in 1 to 2 seconds (Galloway); 0 to 4 words,
never repeating the title (Galloway, Alter; Eden's study finds verbatim repeats in about 6%);
one focal element with a clear size order (Alter, Venture); three different concepts, not
recolours (Galloway); no screenshots, a dedicated picture mid-action (Altizer); remove every
distracting object (Altizer); a face is not required (Chucky, 1of10 data).

Channel recipes to replace our six layouts: Fern (render, one glowing subject, 1 to 2 word
label, drawn arrow), Johnny Harris (face right third, painterly place, red arrow, one word),
Wendover (collage of real signs, caps on black bars), Kurzgesagt (flat illustration, caps on
top), MagnatesMedia (painted portrait, no text), LEMMiNO (one minimal object, no text),
Veritasium (dark photo, serif phrase, one word underlined red), Real Engineering (render, curved
arrow to a circular zoom), PolyMatter (label bars and tags), Aperture (surreal photoreal scene),
Vox (yellow highlighter caps).

Tools: jqaisystems/thumbnail-studio (MIT, no key: pairwise duels, in-feed check, 168 px
legibility, title-overlap score); rembg with BiRefNet for cut-outs; mflux (MIT) for free local
pictures with FLUX.2 klein 4B. Paid, per picture: FLUX 3 Klein about $0.009, Seedream 5.5 $0.03,
Nano Banana 2.1 $0.034, GPT Image 2.5 about $0.05. Text in pictures is now solved on all of
them; likeness still drifts, so keep the real subject as a cut-out and generate only the
background.

## 4. Claude-only motion, animation, 3D

| Find | What it adds | Licence |
|---|---|---|
| Vincentwei1021/video-shotcraft, seen | 124 shot recipe cards for Remotion, 2.5D camera, beat sync, SFX, frame QA; sibling video-talkcraft locks motion to narration | Apache-2.0 |
| calesthio/OpenMontage | documentary montage, slideshow-risk score, self-review, free footage sources | AGPL, reference only |
| Vincentwei1021/anything2explainer | 9 stages, 4 human checkpoints, QC and fix agents, frame metrics | non-commercial, reference only |
| cth9191/animate | seven procedural looks (cut paper, riso, crosshatch, isometric), built-in synth | MIT |
| iart-ai/explainer-video-skills | whiteboard, diagram, isometric | MIT |
| Remotion maps (MapLibre + Turf) | animated maps, no token | n/a |
| odu33104/rive-mcp | 2D character rigs without the Rive editor | freeware, source-available |
| Blaizzy/mlx-audio, ACE-Step 1.5 | local voice, SFX and music on Apple Silicon | MIT code |
| zhuyansen/awesome-claude-video-skills, seen | 662 video skills, 16 tested end to end | list |

What the best work does that ours does not: voice locked before any picture; one line per shot
(frames, beat, hero element, motion) from a fixed shot vocabulary; one design system per video;
a 30-second pilot approved before the full build; critic agents on rendered frames per chapter;
a slideshow-risk score before rendering; cuts on the music's beats with a sound on each.
Local video generation on 16 GB is not practical (minutes per short clip); local stills are.

## 5. Staying current

Sources that can be polled for free: GitHub search (`topic:remotion claude`, `topic:claude-skills`
plus video words, `created:>7d`), the awesome-claude-video-skills and anthropics/skills commit
feeds, skills.sh search JSON (install counts; seen: trending board), the official MCP registry
JSON, Hugging Face trending (text-to-video, text-to-speech, text-to-image), Artificial Analysis
media boards (free key), Product Hunt feed, TLDR AI / Ben's Bites / The Rundown feeds, Hacker
News search. Score: fit to a stage 40, growth in 7 days 30, seen in two sources 15, adoptable
(SKILL.md, permissive licence, recent) 15. One free GitHub token, about 60 requests a week.

## Order to build

1. Research and trends: YouTube key in Settings, outlier finder, watch-and-break-down, feeding
   Channel topics.
2. Writing: rebuild story, hook and title on the checkpoint workflow with a scored critique gate.
3. Thumbnails: concept before the edit, channel recipes, real cut-out plus generated background,
   duels in a mock feed.
4. Motion: shot library, per-shot storyboard, pilot, frame critics, slideshow-risk gate, maps,
   sound on cuts.
5. Radar page: weekly list of new skills, repos and models, each with what it would replace.
