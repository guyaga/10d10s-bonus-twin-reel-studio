# Twin Reel Studio: a Claude Code skill

**Vertical reels (9:16, 15–100 s) for TikTok, Instagram and Shorts, presented by your digital twin, inside a full
motion-design look, with word-by-word captions and sound design. Hebrew first-class, any language works.**

![cover](assets/cover.jpg)
*A 16-second test reel in the Feed look, presented by an invented AI presenter. Your reels star your own twin, in your colours.*

| Look | The reel is… | Best for |
|---|---|---|
| **Signal** | A live news broadcast: studio monitor, banner, ticker, HUD charts, glitch cuts, typed captions | News, warnings, tech and security stories |
| **Panels** | A comic book: a cover, the camera moving panel to panel, inked art, drawn sound effects, speech bubbles | Opinions, "N signs of", lists, myths, humour |
| **Feed** | A phone screen: a video call, notifications, a live counter, a group chat, a chart that shoots up | Trends, money, numbers, tips, social stories |

Script → narration in your cloned voice → **a pronunciation check** (every word heard and compared with the script, before
anything is paid) → your twin lip-synced on a transparent background → hand tracking
(graphics fly out of the twin's real hand moves) → images in the look's style → a HyperFrames composition with
word-by-word captions → a mix balanced against the voice → a ready-to-post MP4.

## At a glance

- **What it makes:** a ready-to-post vertical MP4 reel (9:16, 15-100 s) presented by your HeyGen twin or a talking picture, inside one of three motion-design looks (Signal, Panels, Feed), with word-by-word captions and a sound mix.
- **Good for:** a weekly tech or news reel; "N signs of" and myth-busting reels; tips and numbers for TikTok, Instagram and Shorts; Hebrew reels that need a pronunciation check before the paid render.
- **Models and tools:** HeyGen (your avatar, or Avatar 6 from a picture), Nano Banana 3 images, HyperFrames for the composition, MediaPipe hand tracking, ffmpeg. Recommended: ElevenLabs Eleven v4 voice and Scribe v3 for the pronunciation check (Gemini can be the ear without it). Optional: an image-to-video tool (Dreamina, Kling, fal or Higgsfield) for short clips.
- **What you need:** a HeyGen account with `HEYGEN_API_KEY` and money in the API wallet ($10-15 to start); `GEMINI_API_KEY` with billing on; recommended `ELEVENLABS_API_KEY` (or the CLI: `npm i -g @elevenlabs/cli`, then `elevenlabs auth login`). On Mac/Linux the HeyGen CLI can hold the key: `curl -fsSL https://static.heygen.ai/cli/install.sh | bash`, then `heygen auth login`. Python 3.10-3.12, git, ffmpeg and Node 22+ are installed for you; setup downloads about 1.7 GB of models once. The selftest runs free with no keys.
- **Cost:** a 30 s reel is about $1.50-4 of HeyGen (twin $0.12/s, photo avatar $0.04/s, Avatar 6 from a picture $0.10/s, Turbo $0.05/s), plus about $0.05 per image (5-10 images), a few cents of ElevenLabs and about 1.5 cents per pronunciation check. The skill shows the plan and price and waits for your OK.
- **Time:** about 5-10 minutes of rendering on your computer for a 30 s reel, after the HeyGen render.
- **Works with:** twin-studio (shares the same profile and keys), ai-voice-audio, nano-banano-pro, motion-studio.
- **Install:** Members: copy the install prompt from the skill's page at guyaga.club. Or by hand: `git clone https://github.com/guyaga/10d10s-bonus-twin-reel-studio ~/.claude/skills/twin-reel-studio`

## What you need

| | Needed | Notes |
|---|---|---|
| A HeyGen account + `HEYGEN_API_KEY` + money in the **API wallet** | Required | HeyGen → Settings → API. The API wallet is separate from the HeyGen plan: Add funds, $10–15 to start. |
| Your presenter | Required | Either your own HeyGen avatar (Avatars → Create avatar; a twin from a short video looks best), **or just a picture** of you: HeyGen Avatar 6 makes it talk, no avatar setup. |
| `GEMINI_API_KEY` | Required | aistudio.google.com/apikey. Billing on. Images use Nano Banana 3. |
| `ELEVENLABS_API_KEY` + a voice | Recommended | ElevenLabs → Developers → API Keys. Your own clone needs Starter or higher; stock voices work on any plan. Much better Hebrew than HeyGen's voice. (`ELEVEN_API_KEY` from older setups still works.) Also the ear of the pronunciation check (Scribe v3). Optional official CLI: `npm i -g @elevenlabs/cli`, then `elevenlabs auth login`. |
| Python 3.10–3.12, git, ffmpeg, Node 22+ | Installed for you | Claude installs them (winget on Windows, Homebrew on Mac). `setup.py` downloads the models (about 1.7 GB, once). |
| An image-to-video tool | Optional | Dreamina / Kling / fal / Higgsfield for short animated clips. Without one, the reel skips clips. |

Keys go in `~/.twin-studio/.env` (`creator.py keys` opens it in a text editor, so a key never passes through the chat)
or in environment variables. On Mac/Linux the official HeyGen CLI can hold the HeyGen key instead:
`curl -fsSL https://static.heygen.ai/cli/install.sh | bash`, then `heygen auth login` (paste the API key).
`creator.py check` tests every key for free and shows your HeyGen API wallet.

**What it costs** (HeyGen list prices, late 2026, per second of presenter): your digital twin $0.12, a photo avatar
$0.04, a picture with Avatar 6 $0.10 (Turbo $0.05). So a 30 s reel is about $1.50–4 of HeyGen, plus about $0.05 per
image (5–10 images) and a few cents of ElevenLabs. The pronunciation check costs about 1.5 cents per check (Scribe v3
plus one Gemini call that listens to the risky words), and a fix re-voices only the sentences it touches. The skill writes a plan with the price and waits for your OK.
Rendering runs on your computer: a 30 s reel takes about 5–10 minutes.

## Install

Paste into Claude Code:

```
Install the Twin Reel Studio skill: clone https://github.com/guyaga/10d10s-bonus-twin-reel-studio into ~/.claude/skills/twin-reel-studio (git pull there if it already exists). Install any free tool that is missing on this computer (git, Python 3.12, ffmpeg, Node 22) yourself. Then run python -I -X utf8 ~/.claude/skills/twin-reel-studio/scripts/setup.py and follow the skill's "Install and first run" section step by step: talk to me in Hebrew, in plain words, and wait for me after each step. Never ask me to paste an API key into this chat: run creator.py keys so I can paste them into the key file. Don't spend anything (HeyGen, Gemini, ElevenLabs) without asking me first. When setup says READY, run the free selftest and show me the snapshots.
```

Already installed? `git pull` in `~/.claude/skills/twin-reel-studio`. Your profile and keys stay where they are.

## First requests to try

- *"Make me a 20-second Feed reel with a quick AI tip: give the chatbot context before you ask."*
- *"A 40-second Signal reel about this week's Chrome security update."*
- *"A Panels reel: 3 signs your website is losing customers."*
- *"I have no HeyGen avatar yet. Use this photo of me as the presenter."*
- *"Check how the narration pronounces Qwen and the numbers before you make the video."*

## The pronunciation check

The avatar render is the slow, paid step, so the narration is checked first. A speech-to-text model (ElevenLabs Scribe
v3, or Gemini when you have no ElevenLabs key) writes down every word with its time, and the skill compares it with the
script, ignoring nikud, punctuation, final letters, numbers in digits or words, and English names in Latin or Hebrew
letters. Words a transcript can't prove (homographs like ספר or בוקר, English names, numbers, acronyms) are also heard
by a second ear in their sentence. You get a short table: the word, what was heard, the time and a suggested fix
(nikud, a phonetic spelling, a number in words). Fixes are saved for this reel (and, if you like, for every reel), only
the affected sentences are re-voiced, and it checks again: two rounds at most, then it asks you. The render script
refuses to start until the check passed or you accepted the audio.

## Privacy

Use only your own face and voice, or an invented presenter. Never clone someone else, and don't use the logos or names
of real news outlets in a Signal reel.

## The scripts

| Script | What it does |
|---|---|
| `scripts/setup.py` | one-time install and check: packages, ffmpeg, Node, the models, the profile, the keys; ends with READY or what to fix |
| `scripts/selftest.py` | a free test: a real project with a stand-in figure, built, linted and snapshotted in headless Chrome |
| `scripts/creator.py` | the profile and keys: `keys`, `check`, `looks`, `voices [--stock]`, `set`, `show` |
| `scripts/new_reel.py` | starts a reel project in a look |
| `scripts/pron_check.py` | the pronunciation check before the render: `check`, `fix`, `confirm`, `accept`, `status`, `selftest` (free) |
| `scripts/twin.py` | the HeyGen render: your avatar look, or a picture with Avatar 6 (`--image`, or profile `heygen.image`); only after a passed pronunciation check |
| `scripts/cutout.py` | cuts a talking clip out of its background into a transparent WebM (used for Avatar 6 clips) |

The profile (`~/.twin-studio/profile.json`) is shared with the `twin-studio` skill: set up once, use both.

---

Made by Guy Aga for **Sparta by Guyaga**, the Hebrew-first AI club at https://guyaga.club. Members get the step-by-step video for this skill, the courses, hourly AI news and the community.
