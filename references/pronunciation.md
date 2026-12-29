# Pronunciation check: details

`scripts/pron_check.py` runs between the narration (`gen_beats.mjs`) and the avatar render (`twin.py`).

## What it costs

| Part | Price (list, Dec 2026) | 20 s of narration |
|---|---|---|
| ElevenLabs Scribe v3 (transcript with word times) | $0.20 an hour of audio | about $0.001 |
| Gemini Helium second ear (one call, only when there are risky words) | $1.50 / $7.50 per million tokens | about $0.014 |
| Gemini Helium as the transcriber (no ElevenLabs key) | same | about $0.012 |
| A fix round: re-voicing only the touched sentences, Eleven v4 | $0.08 per 1,000 characters | about $0.005 per sentence |

So a check is about 1.5 cents, and a reel with two fix rounds stays under 10 cents. The script prints the estimate
before it starts, and `audio/pron_check.json` keeps what was spent (`spent_total_usd`).

## Transcriber

1. **ElevenLabs Scribe v3**, the most accurate for Hebrew. The official CLI first:
   `npm i -g @elevenlabs/cli`, then `elevenlabs auth login` (browser sign-in). The CLI also reads `ELEVENLABS_API_KEY`.
   Without the CLI the script calls `POST /v1/speech-to-text` with the key (`ELEVEN_API_KEY` still works).
   Settings: `model_id=scribe_v3`, `language_code` from the reel, `timestamps_granularity=word`,
   `numbers_format=words` (so the table shows how a number was really said, e.g. "שתי" or "שתיים").
   No keyterms: biasing the transcriber toward the script would hide real mistakes.
2. **Gemini Helium** (`gemini-helium`, `GEMINI_API_KEY`) when there is no ElevenLabs access: asked for a verbatim
   transcript with word times and told not to "fix" wrong readings.

## How words are compared

Both the script and the transcript go through the same normal form before they are aligned:

- nikud and punctuation (geresh, gershayim, maqaf, quotes) removed; final letters mapped to regular ones;
- numbers: digits, and runs of number words, become one value (`3` = `שלוש` = `שלושה`, `2026` = `אלפיים עשרים ושש`).
  A run follows Hebrew order from big to small, so `תשע שלושים` (9:30) is two numbers, not 39. Clock times split the same way;
- English names and acronyms are compared by how they are said: a built-in list (`ChatGPT` = `צ'אט ג'י פי טי`,
  `Claude` = `קלוד` ...), every rule in the pronunciation files, and Latin acronyms by letter names (`API` = `איי פי איי`);
- spelling variants count as the same: with or without vav and yod (`מילה` = `מלה`), and the near-silent ה after a
  prefix (`שהמנכ"ל` = `שמנכ"ל`);
- a word that has a rule is compared by the rule's spoken form.

Then the two word lists are aligned. A block that still differs is a row: `mismatch` (heard differently), `missing`
(the voice skipped it), `extra` (a word the script doesn't have).

## Risky words

A transcriber writes the likely word, so it can hide a wrong reading. These are flagged even when they match:

| Kind | Found by | Usual fix |
|---|---|---|
| homograph | a list of common pairs (ספר, בוקר, מספר, חלב, דבר, עבר, שמן, ערב, מפתח, מחשב, חדש, אוכל ...) | nikud on that word |
| English term | Latin letters | Hebrew letters as said, or keep Latin if it sounds right |
| acronym | Latin capitals, or Hebrew with gershayim (מנכ"ל) | spell it as said |
| number | digits | words, in the gender of the noun |

A word is not risky when the script already has nikud on it, when a rule covers it, or when it is in the `ok` list.
With `GEMINI_API_KEY`, one Gemini call hears every risky word in its sentence and answers "said right for this
meaning?" plus the sounds it heard. Right: `ok by ear`. Wrong: a `mismatch` row with the reason. Without Gemini the rows
stay `listen`: fix them or have the user listen at those times and run `pron_check.py confirm`.

## The pronunciation files

```json
{"say": {"Qwen": "צ'וֶן", "9:30": "תשע וחצי", "ספר": "סֵפֶר"}, "ok": ["Claude"]}
```

- `pronunciation.json` in the project: this reel. `~/.twin-studio/pronunciation.json`: every reel (`fix --user`).
  The project file wins when both have a word.
- `gen_beats.mjs` replaces each `say` word before it speaks. A Hebrew word is replaced only as written (so `ספר` never
  touches `מספר`); a Latin word or a number may carry a Hebrew prefix (`ל-Qwen`, `ב-9:30`).
- `ok`: words the user heard and approved (`confirm` adds them).

## ElevenLabs pronunciation dictionaries and Eleven v4

ElevenLabs has server-side pronunciation dictionaries (`/v1/pronunciation-dictionaries`, alias and phoneme rules,
`pronunciation_dictionary_locators` on text-to-speech, up to 3 per request). Phoneme rules and SSML tags work only on
older models, and the Eleven v4 docs say SSML is not supported. Eleven v4 instead reads IPA written between slashes
in the text (`/tʃwɛn/`). So the skill applies its own rules to the text before speaking: it works the same on every
model and on HeyGen's voice too. An IPA rule (`"Qwen": "/tʃwɛn/"`) is allowed; such a word can't be matched by
spelling, so it is left to the ear.

## The gate

`audio/pron_check.json` holds `status` (`pass`, `listen`, `fail`, `accepted`), the round, the SHA-256 of the checked
file (and of its .wav/.mp3 twin from the same run), the transcript, the rows and the cost. `twin.py --audio X`
hashes X and starts only when the hash matches and the status is `pass` or `accepted`; any change to the audio needs
a new check. `--resume` (an already paid job) is not gated. `--skip-check` overrides it, only on the user's word.

## Commands

| Command | Does |
|---|---|
| `pron_check.py` | check `audio/narration.mp3` (exit 0 pass, 2 needs work) |
| `pron_check.py fix "W=say" ... [--user] [--redo 2.1] [--again]` | save rules, re-voice touched sentences, check again (2 rounds, then ask) |
| `pron_check.py confirm [WORD ...]` | the user listened: these risky words are fine |
| `pron_check.py accept` | the user accepts this audio as it is |
| `pron_check.py status` | the last result and whether it still matches the audio |
| `pron_check.py selftest` | offline test of the matcher, free |
| `--engine helium`, `--no-ear` | force the Gemini transcriber, skip the second ear |
