"""Pronunciation check: listen to the narration with a speech-to-text model BEFORE the paid avatar render.

Run it inside the reel project, after gen_beats.mjs:
  python -I -X utf8 S/scripts/pron_check.py                 check audio/narration.mp3 against the script
  python -I -X utf8 S/scripts/pron_check.py fix "GPT=ג'י פי טי" "ספר=סֵפֶר" [--user]
                                                             save the fixes, re-voice only the sentences they touch, check again
  python -I -X utf8 S/scripts/pron_check.py fix --redo 2.1   retake a sentence as it is (a one-off slip), check again
  python -I -X utf8 S/scripts/pron_check.py confirm [WORD..] the user listened: these risky words sound right
  python -I -X utf8 S/scripts/pron_check.py accept           the user accepts this audio as it is
  python -I -X utf8 S/scripts/pron_check.py status
  python -I -X utf8 S/scripts/pron_check.py selftest         offline test of the word matching (free)

Transcriber: ElevenLabs Scribe v3 (the official `elevenlabs` CLI when it is installed, else the API with
ELEVENLABS_API_KEY), about $0.20 an hour of audio. Without ElevenLabs: Gemini Helium with GEMINI_API_KEY.
Fixes live in pronunciation.json in the project (this reel) and, with --user, in ~/.twin-studio/pronunciation.json
(every reel). gen_beats.mjs applies them before it speaks.
The result goes to audio/pron_check.json with the audio's SHA-256. twin.py renders only audio with status pass or
accepted for that exact hash. Exit code: 0 pass/accepted, 2 needs work.
"""
import argparse, base64, difflib, hashlib, json, os, pathlib, re, shutil, subprocess, sys, time, unicodedata
import urllib.error, urllib.request, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HOME, api_fail, fail, key

SCRIBE_PER_HOUR = 0.20          # ElevenLabs Scribe v3, list price Dec 2026
HELIUM_IN, HELIUM_OUT = 1.5, 7.5  # Gemini Helium, $ per million tokens
TTS_PER_1K = 0.08               # ElevenLabs Eleven v4, $ per 1,000 characters
MAX_ROUNDS = 2

# ---------------------------------------------------------------- Hebrew text
NIKUD = re.compile(r"[\u0591-\u05BD\u05BF\u05C1\u05C2\u05C4\u05C5\u05C7]")
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
SPLIT = re.compile(r"[^\s\-\u05BE\u2013\u2014/]+")
HEB = re.compile(r"[\u05D0-\u05EA]")
LAT = re.compile(r"[A-Za-z]")
PREFIX = "והבלמשכ"

LETTERS = {"a": "איי", "b": "בי", "c": "סי", "d": "די", "e": "אי", "f": "אף", "g": "ג'י", "h": "אייץ'", "i": "איי",
           "j": "ג'יי", "k": "קיי", "l": "אל", "m": "אם", "n": "אן", "o": "או", "p": "פי", "q": "קיו", "r": "אר",
           "s": "אס", "t": "טי", "u": "יו", "v": "וי", "w": "דאבליו", "x": "אקס", "y": "וואי", "z": "זי"}

# English terms as they are said in Hebrew: the suggested respelling, and how a transcript may write them
TERMS = {
    "chatgpt": "צ'אט ג'י פי טי", "gpt": "ג'י פי טי", "openai": "אופן איי איי", "claude": "קלוד", "anthropic": "אנתרופיק",
    "gemini": "ג'מיני", "google": "גוגל", "ai": "איי איי", "api": "איי פי איי", "iphone": "אייפון", "apple": "אפל",
    "microsoft": "מייקרוסופט", "copilot": "קופיילוט", "nvidia": "אנבידיה", "python": "פייתון", "github": "גיטהאב",
    "whatsapp": "וואטסאפ", "instagram": "אינסטגרם", "tiktok": "טיקטוק", "youtube": "יוטיוב", "facebook": "פייסבוק",
    "linkedin": "לינקדאין", "excel": "אקסל", "zoom": "זום", "prompt": "פרומפט", "prompts": "פרומפטים", "heygen": "הייג'ן",
    "elevenlabs": "אילבן לאבס", "midjourney": "מידג'רני", "canva": "קנבה", "notion": "נושן", "figma": "פיגמה",
    "netflix": "נטפליקס", "tesla": "טסלה", "amazon": "אמזון", "meta": "מטא", "grok": "גרוק", "perplexity": "פרפלקסיטי",
    "cursor": "קרסר", "codex": "קודקס", "sora": "סורה", "veo": "ויאו", "llm": "אל אל אם", "saas": "סאס", "seo": "אס אי או",
    "ceo": "סי אי או", "pdf": "פי די אף", "usb": "יו אס בי", "wifi": "וויי פיי", "app": "אפ", "email": "אימייל",
    "online": "אונליין", "startup": "סטארטאפ", "gmail": "ג'ימייל", "chrome": "כרום", "windows": "ווינדוס", "mac": "מק",
    "android": "אנדרואיד", "chatbot": "צ'אטבוט", "bot": "בוט", "code": "קוד", "agent": "אייג'נט", "agents": "אייג'נטים",
}
# Hebrew acronyms: how they are said
HE_ACRONYMS = {'מנכ"ל': "מַנְכָּל", 'צה"ל': "צַהַל", 'ארה"ב': "אַרְצוֹת הַבְּרִית", 'בע"מ': "בְּעֵרָבוֹן מֻגְבָּל",
               'עו"ד': "עוֹרֵךְ דִּין", 'ת"א': "תֵּל אָבִיב", 'ד"ר': "דּוֹקְטוֹר", 'סמנכ"ל': "סַמַנְכָּל", 'רו"ח': "רוֹאֵה חֶשְׁבּוֹן"}
# words a voice often reads the wrong way: written the same, said differently
HOMOGRAPHS = {
    "ספר": "סֵפֶר (book) / סַפָּר (barber) / סִפֵּר (told)", "בוקר": "בֹּקֶר (morning) / בּוֹקֵר (cowboy)",
    "מספר": "מִסְפָּר (number) / מְסַפֵּר (tells)", "חלב": "חָלָב (milk) / חֵלֶב (fat)",
    "דבר": "דָּבָר (thing) / דִּבֵּר (spoke)", "עבר": "עָבַר (passed) / עָבָר (past)", "שמן": "שֶׁמֶן (oil) / שָׁמֵן (fat)",
    "ערב": "עֶרֶב (evening) / עָרֵב (guarantor)", "שבע": "שֶׁבַע (seven) / שָׂבֵעַ (full)", "קרב": "קְרָב (battle) / קָרַב (came near)",
    "זמן": "זְמַן (time) / זִמֵּן (summoned)", "מלך": "מֶלֶךְ (king) / מָלַךְ (reigned)",
    "כתב": "כָּתַב (wrote) / כְּתָב (writing) / כַּתָּב (reporter)", "חשב": "חָשַׁב (thought) / חַשָּׁב (accountant)",
    "אוכל": "אֹכֶל (food) / אוֹכֵל (eats) / אוּכַל (I can)", "חדש": "חָדָשׁ (new) / חֹדֶשׁ (month)",
    "מדבר": "מִדְבָּר (desert) / מְדַבֵּר (talks)", "מחשב": "מַחְשֵׁב (computer) / מְחַשֵּׁב (calculates)",
    "מפתח": "מַפְתֵּחַ (key) / מְפַתֵּחַ (developer)", "מורה": "מוֹרֶה (teacher) / מוֹרָה (teacher, f.)",
    "שמונה": "שְׁמוֹנֶה / שְׁמוֹנָה (eight, by gender)", "תכנית": "תָּכְנִית (plan) / תָּכְנִית", "יפה": "יָפֶה / יָפָה (by gender)",
}

UNITS = {"אפס": 0, "אחד": 1, "אחת": 1, "שתיים": 2, "שניים": 2, "שתי": 2, "שני": 2, "שלוש": 3, "שלושה": 3, "שלושת": 3,
         "ארבע": 4, "ארבעה": 4, "ארבעת": 4, "חמש": 5, "חמישה": 5, "חמשת": 5, "שש": 6, "שישה": 6, "ששת": 6, "שבע": 7,
         "שבעה": 7, "שבעת": 7, "שמונה": 8, "שמונת": 8, "תשע": 9, "תשעה": 9, "תשעת": 9}
TENS = {"עשר": 10, "עשרה": 10, "עשרת": 10, "עשרים": 20, "שלושים": 30, "ארבעים": 40, "חמישים": 50, "שישים": 60,
        "שבעים": 70, "שמונים": 80, "תשעים": 90, "מאה": 100, "מאת": 100, "מאתיים": 200, "אלף": 1000, "אלפיים": 2000}
MULT = {"מאות": 100, "אלפים": 1000, "אלפי": 1000, "מיליון": 10 ** 6, "מיליונים": 10 ** 6, "מיליארד": 10 ** 9}


def norm(tok):
    """Strip nikud and punctuation, map final letters, lower-case Latin."""
    t = NIKUD.sub("", unicodedata.normalize("NFC", tok))
    t = "".join(c for c in t if c.isalnum()).lower()
    return t.translate(FINALS)


# the number tables are compared in the same normal form as the words (final letters mapped: שלושים -> שלושימ)
UNITS = {norm(k): v for k, v in UNITS.items()}
TENS = {norm(k): v for k, v in TENS.items()}
MULT = {norm(k): v for k, v in MULT.items()}
N_TEN, N_THOU = {norm("עשר"), norm("עשרה")}, {norm("אלף"), norm("אלפיים")}


def skel(s):
    """Spelling variants: without vav and yod (מילה = מלה, ווטסאפ = וואטסאפ), and the near-silent ה after a prefix
    (שהמנכל = שמנכל, בהבוקר = בבוקר)."""
    return re.sub("[וי]", "", re.sub(f"^([{PREFIX}])ה", r"\1", s))


def num_word(t):
    """'ובשלושים' -> ('וב', 'שלושים'); None when it is not a number word."""
    t = norm(t)
    for i in range(3):
        pre, w = t[:i], t[i:]
        if all(c in PREFIX for c in pre) and (w in UNITS or w in TENS or w in MULT):
            return pre, w
    return None


TENS20 = {norm(w) for w in ("עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים")}


def continues(prev, nxt):
    """Hebrew numbers run from big to small: does nxt still belong to the number prev is part of?"""
    if prev in UNITS:
        return nxt in MULT or nxt in N_TEN
    if prev in TENS20:
        return nxt in UNITS
    if prev in N_TEN or prev == "עשרת":
        return nxt in MULT
    return True   # hundreds, thousands, millions: anything smaller may follow


def num_value(words):
    total = cur = 0
    for i, w in enumerate(words):
        if w in MULT:
            if MULT[w] == 100:
                cur = (cur or 1) * 100
            else:
                total += (cur or 1) * MULT[w]; cur = 0
        elif w in N_TEN and i and 0 < cur % 10 < 10 and words[i - 1] in UNITS:
            cur += 10
        elif w in N_THOU:
            total += cur * 1000 if cur else TENS[w]; cur = 0
        else:
            cur += UNITS.get(w, TENS.get(w, 0))
    return total + cur


HE_ONES = ["", "אחת", "שתיים", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע"]
HE_TEENS = ["עשר", "אחת עשרה", "שתים עשרה", "שלוש עשרה", "ארבע עשרה", "חמש עשרה", "שש עשרה", "שבע עשרה", "שמונה עשרה", "תשע עשרה"]
HE_TENS = ["", "", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
HE_HUND = ["", "מאה", "מאתיים"] + [f"{w} מאות" for w in ("שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע")]
HE_THOU = {1: "אלף", 2: "אלפיים", 3: "שלושת אלפים", 4: "ארבעת אלפים", 5: "חמשת אלפים", 6: "ששת אלפים", 7: "שבעת אלפים",
           8: "שמונת אלפים", 9: "תשעת אלפים", 10: "עשרת אלפים"}


def he_number(n):
    """A number in words (feminine counting form, as for a bare number or a year). Check the gender for counted nouns."""
    if n == 0:
        return "אפס"
    parts = []
    if n >= 1000:
        th = n // 1000
        parts.append(HE_THOU.get(th) or f"{he_number(th)} אלף"); n %= 1000
    if n >= 100:
        parts.append(HE_HUND[n // 100]); n %= 100
    if 10 <= n < 20:
        parts.append(HE_TEENS[n - 10])
    elif n:
        if n >= 20:
            parts.append(HE_TENS[n // 10])
        if n % 10:
            parts.append(HE_ONES[n % 10])
    if len(parts) > 1:
        parts[-1] = "ו" + parts[-1]
    return " ".join(parts)


def tokens(text):
    return [t for t in SPLIT.findall(text) if norm(t)]


def strip_prefix(t):
    """'בChatGPT' -> ('ב', 'chatgpt'); Hebrew words keep their letters (מספר is not מ + ספר)."""
    n = norm(t)
    m = re.match(f"^([{PREFIX}]{{1,2}})([a-z0-9].*)$", n)
    return (m.group(1), m.group(2)) if m else ("", n)


class Lexicon:
    """Built-in terms plus the user's and this project's pronunciation files."""

    def __init__(self, project):
        self.files = [HOME / "pronunciation.json", pathlib.Path(project) / "pronunciation.json"]
        self.say, self.ok = {}, set()
        for f in self.files:
            d = read_json(f, {})
            self.say.update(d.get("say") or {})
            self.ok |= {norm(w) for w in d.get("ok") or []}
        self.say_n = {norm(k): v for k, v in self.say.items()}
        self.equiv = {k: norm("".join(tokens(v))) for k, v in TERMS.items()}
        for k, v in self.say.items():   # a rule also tells the matcher how the word sounds
            if not v.strip().startswith("/") and LAT.search(k) or k.isdigit():
                self.equiv[norm(k)] = norm("".join(tokens(v)))

    def key(self, tok, rules=True):
        """The sound key a word is compared by: Hebrew as written, English terms and acronyms as said, numbers as #value.
        A word with a pronunciation rule is compared by the rule's spoken form."""
        pre, n = strip_prefix(tok)
        say = self.say_n.get(n) or self.say_n.get(norm(tok)) if rules else None
        if say and not say.strip().startswith("/"):
            return (pre if n in self.say_n else "") + "".join(k for k, _, _ in canon([(t,) for t in tokens(say)], self, rules=False))
        clock = re.search(r"(\d{1,2}):(\d{2})", tok)
        if clock:   # 9:30 is said as two numbers
            return pre + "#" + str(int(clock.group(1))) + ("#" + str(int(clock.group(2))) if int(clock.group(2)) else "")
        if n.isdigit():
            return pre + "#" + str(int(n))
        if LAT.search(n) and not HEB.search(n):
            if n in self.equiv:
                return pre + self.equiv[n]
            raw = re.sub(r"[^A-Za-z]", "", tok)
            if raw.isupper() and 2 <= len(raw) <= 6 or len(n) == 1:
                return pre + norm("".join(LETTERS[c] for c in n if c in LETTERS))
        return n

    def handled(self, tok):
        """True when a rule already says how to speak this word, or the user confirmed it sounds right."""
        pre, n = strip_prefix(tok)
        return n in self.say_n or norm(tok) in self.say_n or n in self.ok or norm(tok) in self.ok


def canon(words, lex, loose=False, rules=True):
    """[(display, ...)] -> list of [key, first_index, last_index]; runs of number words become one #value token."""
    out, i = [], 0
    while i < len(words):
        run = []
        while i + len(run) < len(words) and num_word(words[i + len(run)][0]):
            nxt = num_word(words[i + len(run)][0])
            if run and not continues(run[-1][1], nxt[1]):
                break   # "תשע שלושים" (9:30) is two numbers, not 39
            run.append(nxt)
        if run and (loose or not (len(run) == 1 and run[0][1] in ("שני", "שתי", "אחד", "אחת", "שש", "שבע"))):
            pre = run[0][0].lstrip("ו") if len(run[0][0]) > 1 else run[0][0]
            out.append([pre + "#" + str(num_value([w for _, w in run])), i, i + len(run) - 1]); i += len(run); continue
        out.append([lex.key(words[i][0], rules), i, i]); i += 1
    return out


def risk(tok, lex):
    """Why a word is risky even when the transcript matches (a speech-to-text model can 'correct' a wrong reading)."""
    if lex.handled(tok) or NIKUD.search(tok):
        return None
    pre, n = strip_prefix(tok)
    raw = re.sub(r"[^A-Za-z]", "", tok)
    if re.search(r"\d", tok):
        clock = re.search(r"(\d{1,2}):(\d{2})", tok)
        if clock:
            h, m = int(clock.group(1)), int(clock.group(2))
            return "number", f"write it in words: {he_number(h)}" + (f" ו{he_number(m)}" if m else "")
        v = re.sub(r"\D", "", tok)
        return "number", (f"write it in words, in the gender of the noun: {he_number(int(v))}" if v and len(v) <= 7 else "write it in words")
    if raw and raw.isupper() and len(raw) >= 2:
        return "acronym", f"write it as said: {TERMS.get(raw.lower()) or ' '.join(LETTERS[c] for c in raw.lower())}"
    if raw:
        said = TERMS.get(n)
        return "English term", (f"write it in Hebrew letters: {said}" if said else "write it in Hebrew letters as it is said, or keep it in Latin if it sounds right")
    if re.search(r'[\u05D0-\u05EA]["\u05F4][\u05D0-\u05EA]', tok):
        clean = tok.replace("\u05F4", '"').strip(".,!?:;")
        pre = next((clean[:i] for i in range(3) if clean[i:] in HE_ACRONYMS and all(c in PREFIX for c in clean[:i])), None)
        said = HE_ACRONYMS[clean[len(pre):]] if pre is not None else None
        return "acronym", f"write it as said: {pre + said}" if said else "write it as said: with nikud, or in full words"
    for w in (norm(tok), norm(tok)[1:] if norm(tok)[:1] in PREFIX else None):
        if w and w in HOMOGRAPHS:
            return "homograph", f"add nikud for the reading you mean: {HOMOGRAPHS[w]}"
    return None


def compare(sentences, heard, lex):
    """sentences: [{id, text}]; heard: [{text, start, end}]. Returns flag rows."""
    sw = [(t, s["id"]) for s in sentences for t in tokens(s["text"])]
    hw = [(w["text"], w["start"], w["end"]) for w in heard if norm(w["text"])]
    S, H = canon(sw, lex), canon(hw, lex)
    sm = difflib.SequenceMatcher(None, [k for k, _, _ in S], [k for k, _, _ in H], autojunk=False)
    rows = []

    matched = set()
    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == "equal":
            for k in range(a2 - a1):
                for i in range(S[a1 + k][1], S[a1 + k][2] + 1):
                    matched.add(i)
                    r = risk(sw[i][0], lex)
                    if r:
                        rows.append({"kind": "listen", "id": sw[i][1], "script": sw[i][0], "heard": " ".join(x[0] for x in hw[H[b1 + k][1]:H[b1 + k][2] + 1]),
                                     "t": round(hw[H[b1 + k][1]][1], 2), "why": r[0], "fix": r[1]})
            continue
        s_idx = [i for x in S[a1:a2] for i in range(x[1], x[2] + 1)]
        h_idx = [i for x in H[b1:b2] for i in range(x[1], x[2] + 1)]
        js, jh = "".join(k for k, _, _ in S[a1:a2]), "".join(k for k, _, _ in H[b1:b2])
        jl = "".join(k for k, _, _ in canon([hw[j] for j in h_idx], lex, loose=True))   # a lone שתי / אחד opposite a digit
        if s_idx and h_idx and (js == jh or skel(js) == skel(jh) or js == jl):
            for i in s_idx:   # the same sound, split or spelled another way
                r = risk(sw[i][0], lex)
                if r:
                    rows.append({"kind": "listen", "id": sw[i][1], "script": sw[i][0], "heard": " ".join(hw[j][0] for j in h_idx),
                                 "t": round(hw[h_idx[0]][1], 2), "why": r[0], "fix": r[1]})
            continue
        if s_idx and h_idx and len(s_idx) == len(h_idx) and len(s_idx) > 1:
            pairs = [([i], [j]) for i, j in zip(s_idx, h_idx)]   # same length: compare word by word
        else:
            pairs = [(s_idx, h_idx)]
        for si, hi in pairs:
            ks = "".join(lex.key(sw[i][0]) for i in si)
            kh = "".join(lex.key(hw[j][0]) for j in hi)
            kl = "".join(k for k, _, _ in canon([hw[j] for j in hi], lex, loose=True))
            if si and hi and (ks == kh or skel(ks) == skel(kh) or ks == kl):
                continue
            script = " ".join(sw[i][0] for i in si)
            r = next((x for x in (risk(sw[i][0], lex) for i in si) if x), None)
            ipa = any(lex.say_n.get(norm(sw[i][0]), "").strip().startswith("/") for i in si)
            if not si:
                kind, fix = "extra", "a word the script does not have: retake the sentence (fix --redo)"
            elif not hi:
                kind, fix = "missing", "the voice skipped it: retake the sentence (fix --redo), or respell the word"
            else:
                kind = "listen" if ipa else "mismatch"
                fix = r[1] if r else "add nikud on the word, or respell it the way it is said; if it was a one-off slip: fix --redo"
            t = hw[hi[0]][1] if hi else (hw[H[min(b1, len(H) - 1)][1]][1] if H else 0.0)   # a missing word: where it should have been
            sid = sw[si[0]][1] if si else (sw[S[a1 - 1][2]][1] if a1 else sw[0][1])
            rows.append({"kind": kind, "id": sid, "script": script or "—", "heard": " ".join(hw[j][0] for j in hi) or "—",
                         "t": round(t, 2), "why": r[0] if r else "heard differently", "fix": fix})
    return sorted(rows, key=lambda r: r["t"])


# ---------------------------------------------------------------- transcribers
def read_json(p, default):
    try:
        return json.loads(pathlib.Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def eleven_cli():
    exe = shutil.which("elevenlabs")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "auth", "status", "--format", "json"], capture_output=True, text=True, timeout=20)
        logged = '"logged_in": true' in (r.stdout or "")
    except (OSError, subprocess.TimeoutExpired):
        logged = False
    return exe if logged or key("ELEVENLABS_API_KEY") else None


def scribe(audio, lang):
    """ElevenLabs Scribe v3 word timings: the official CLI first, the API as the fallback."""
    exe = eleven_cli()
    if exe:
        env = dict(os.environ)
        if key("ELEVENLABS_API_KEY"):
            env["ELEVENLABS_API_KEY"] = key("ELEVENLABS_API_KEY")
        r = subprocess.run([exe, "speech-to-text", "convert", "--model-id", "scribe_v3", "--file", audio, "--language-code", lang,
                            "--timestamps-granularity", "word", "--numbers-format", "words", "--tag-audio-events", "false",
                            "--format", "json"], capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
        if r.returncode == 0:
            return json.loads(r.stdout), "ElevenLabs Scribe v3 (CLI)"
        print(f"  [--] the elevenlabs CLI failed ({(r.stderr or r.stdout).strip()[:160]}); trying the API", flush=True)
    k = key("ELEVENLABS_API_KEY")
    if not k:
        fail("The elevenlabs CLI is not signed in and ELEVENLABS_API_KEY is not set", "run creator.py keys, or: elevenlabs auth login")
    b = uuid.uuid4().hex
    fields = {"model_id": "scribe_v3", "language_code": lang, "timestamps_granularity": "word", "numbers_format": "words", "tag_audio_events": "false"}
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode() for n, v in fields.items())
    body += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{os.path.basename(audio)}"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode()
    body += open(audio, "rb").read() + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request("https://api.elevenlabs.io/v1/speech-to-text", body, method="POST",
                                 headers={"xi-api-key": k, "Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r), "ElevenLabs Scribe v3 (API)"
    except urllib.error.HTTPError as e:
        api_fail("ElevenLabs", e.code, e.read().decode(errors="replace"))
    except urllib.error.URLError as e:
        fail(f"No connection to ElevenLabs ({e.reason})", "check the internet connection and try again")


def gemini(audio, prompt):
    """One Gemini Helium call on the audio; returns (JSON list from the answer, cost in $)."""
    k = key("GEMINI_API_KEY")
    body = {"model": "gemini-helium", "input": [{"type": "audio", "mime_type": "audio/mpeg", "data": base64.b64encode(open(audio, "rb").read()).decode()},
                                                {"type": "text", "text": prompt}]}
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/interactions", json.dumps(body).encode(), method="POST",
                                 headers={"x-goog-api-key": k, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.load(r)
        while d.get("status") == "in_progress":
            time.sleep(3)
            with urllib.request.urlopen(urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/interactions/{d['id']}",
                                                               headers={"x-goog-api-key": k}), timeout=120) as r:
                d = json.load(r)
    except urllib.error.HTTPError as e:
        api_fail("Gemini", e.code, e.read().decode(errors="replace"))
    except urllib.error.URLError as e:
        fail(f"No connection to Gemini ({e.reason})", "check the internet connection and try again")
    text = "\n".join(c.get("text", "") for s in d.get("steps") or d.get("outputs") or [] if isinstance(s, dict)
                     for c in (s.get("content") or [s]) if isinstance(c, dict) and c.get("text"))
    m = re.search(r"\[.*\]", text, re.S)
    u = d.get("usage") or {}
    cost = (u.get("total_input_tokens", 0) * HELIUM_IN + u.get("total_output_tokens", 0) * HELIUM_OUT) / 1e6
    try:
        return (json.loads(m.group(0)) if m else None), cost
    except ValueError:
        return None, cost


def helium(audio, lang):
    """Fallback transcriber: Gemini Helium, asked for a verbatim transcript with word times."""
    words, cost = gemini(audio, f"Transcribe this {lang} narration VERBATIM, word by word, exactly as it is pronounced. Do not correct grammar, "
                         "do not fix mispronounced words to the likely intended word: if a word is said wrong, write what was actually said. "
                         "Write numbers in words. English words that are said in English may be written in Latin letters. "
                         'Answer with JSON only: [{"text": "word", "start": 0.00, "end": 0.00}, ...] with times in seconds.')
    if not words:
        fail("Gemini gave no word list", "run the check again, or set ELEVENLABS_API_KEY for Scribe")
    return {"words": [{"type": "word", **w} for w in words], "_cost": cost}, "Gemini Helium"


def ear(audio, rows, sentences, lang):
    """A second ear for the risky words a transcript can't prove: Gemini Helium hears each one in its sentence and says
    whether it was read right for that meaning, and how it sounded. Returns the cost."""
    items = [r for r in rows if r["kind"] == "listen"]
    if not items or not key("GEMINI_API_KEY"):
        return 0.0
    text = {s["id"]: s["text"] for s in sentences}
    ask = [{"n": i, "time": r["t"], "word": r["script"].strip(".,!?:;"), "sentence": text.get(r["id"], ""), "type": r["why"]} for i, r in enumerate(items)]
    got, cost = gemini(audio, f"Listen to this {lang} narration like a strict native-speaker editor. For each item below, find the word at about "
                       "that time and judge ONLY its pronunciation: is it said the way a native speaker would say it for the meaning it has in "
                       "its sentence (right vowels and stress for a Hebrew homograph, the usual Israeli way to say an English name or an "
                       "acronym, the right number form and gender)? Write 'said' as the exact sounds you heard, in Hebrew letters with nikud. "
                       "Be strict: if you are not sure it is right, set ok to false.\n" + json.dumps(ask, ensure_ascii=False) +
                       '\nAnswer with JSON only: [{"n": 0, "said": "...", "ok": true, "note": "short reason if not ok"}]')
    for g in got or []:
        try:
            r = items[int(g["n"])]
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        r["ear"] = g.get("said", "")
        if g.get("ok") is True:
            r["kind"] = "ok"
        elif g.get("ok") is False:
            r["kind"] = "mismatch"
            r["why"] += " (wrong by ear" + (f": {g['note']}" if g.get("note") else "") + ")"
    return cost


def transcriber():
    if eleven_cli() or key("ELEVENLABS_API_KEY"):
        return "scribe"
    if key("GEMINI_API_KEY"):
        return "helium"
    fail("No speech-to-text key for the pronunciation check", "set ELEVENLABS_API_KEY (best for Hebrew) or GEMINI_API_KEY with creator.py keys, or sign in to the ElevenLabs CLI: npm i -g @elevenlabs/cli, then elevenlabs auth login")


# ---------------------------------------------------------------- the check
def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def seconds(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        fail(f"Cannot read the audio {p}", "run gen_beats.mjs first")


def table(rows):
    if not rows:
        return "  (nothing flagged)"
    out = ["| # | time | sentence | script | heard | why | suggested fix |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        heard = r["heard"] + (f" / by ear: {r['ear']}" if r.get("ear") else "")
        tag = {"listen": " (listen)", "ok": " (ok by ear)"}.get(r["kind"], "")
        out.append(f"| {i} | {r['t']:.1f}s | {r['id']} | {r['script']} | {heard} | {r['why']}{tag} | {'-' if r['kind'] == 'ok' else r['fix']} |")
    return "\n".join(out)


def run_check(proj, audio, engine=None, use_ear=True):
    meta = read_json(proj / "audio" / "beats.json", None)
    if not meta:
        fail("No audio/beats.json in this project", "run node gen_beats.mjs first (this version writes the sentences it voiced)")
    sentences = [s for b in meta for s in b["sentences"]]
    rep_f = proj / "audio" / "pron_check.json"
    prev = read_json(rep_f, {})
    script_hash = hashlib.sha256("\n".join(s["text"] for s in sentences).encode()).hexdigest()[:16]
    rnd = prev.get("round", 0) if prev.get("script_hash") == script_hash else 0
    reel = read_json(proj / "reel.json", {})
    lang = reel.get("language", "he")
    dur = seconds(audio)
    engine = engine or transcriber()
    est = dur / 3600 * SCRIBE_PER_HOUR if engine == "scribe" else (dur * 32 * HELIUM_IN + 1500 * HELIUM_OUT) / 1e6
    if use_ear and key("GEMINI_API_KEY"):
        est += 0.014
    print(f"Pronunciation check: {dur:.1f} s of narration, {engine}" + (" + Gemini ear for risky words" if use_ear and key("GEMINI_API_KEY") else "") + f", about ${est:.3f}. "
          f"A fix round re-voices only the flagged sentences (about $0.01).", flush=True)
    d, label = scribe(str(audio), lang) if engine == "scribe" else helium(str(audio), lang)
    heard = [w for w in d.get("words") or [] if w.get("type", "word") == "word"]
    lex = Lexicon(proj)
    rows = compare(sentences, heard, lex)
    cost = d.get("_cost", est)
    if use_ear:
        cost += ear(str(audio), rows, sentences, lang)
    bad = [r for r in rows if r["kind"] not in ("listen", "ok")]
    status = "fail" if bad else ("listen" if any(r["kind"] == "listen" for r in rows) else "pass")
    h = sha(audio)
    sib = audio.with_suffix(".wav" if audio.suffix == ".mp3" else ".mp3")
    rep = {"status": status, "round": rnd, "script_hash": script_hash, "audio": str(audio), "audio_sha256": h,
           "also_sha256": [sha(sib)] if sib.exists() and abs(sib.stat().st_mtime - audio.stat().st_mtime) < 120 else [],
           "engine": label, "seconds": round(dur, 2), "cost_usd": round(cost, 5), "spent_total_usd": round(prev.get("spent_total_usd", 0) + cost, 5) if rnd else round(cost, 5),
           "heard": " ".join(w["text"] for w in heard), "words": [[w["text"], round(w["start"], 2), round(w["end"], 2)] for w in heard],
           "flags": rows, "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"), "history": (prev.get("history", []) if rnd else []) + [{"round": rnd, "status": status, "flags": len(rows)}]}
    rep_f.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nheard: {rep['heard']}\n")
    print(table(rows))
    print()
    if status == "pass":
        print(f"PASS (round {rnd}). The avatar render may go ahead for this audio. Check cost ${cost:.4f}.")
        return 0
    if status == "listen":
        print("LISTEN: no wrong words, but the rows above are risky words a transcript can't prove. Either apply the suggested fixes "
              "(pron_check.py fix ...), or have the user listen at those times and run: pron_check.py confirm")
    elif rnd >= MAX_ROUNDS:
        print(f"STILL FLAGGED after {MAX_ROUNDS} fix rounds. Stop and ask the user: try another fix (fix ... --again), "
              "or accept the audio as it is (pron_check.py accept).")
    else:
        print(f"FIX NEEDED (round {rnd} of {MAX_ROUNDS}). Show the user this table, then: pron_check.py fix \"WORD=how to say it\" ... "
              "(add --user to keep a fix for every reel), or fix --redo <sentence> for a one-off slip.")
    return 2


def gen_beats(proj, ids):
    node = shutil.which("node") or fail("node is not installed", "run setup.py")
    r = subprocess.run([node, "gen_beats.mjs", ",".join(ids) or "changed"], cwd=proj)
    if r.returncode:
        fail("gen_beats.mjs could not re-voice the sentences", "read its error above")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="check", choices=["check", "fix", "confirm", "accept", "status", "selftest"])
    ap.add_argument("items", nargs="*", help='fix: "WORD=how to say it" ...; confirm: words (default: every listen row)')
    ap.add_argument("--project", default=os.getcwd())
    ap.add_argument("--audio", help="default: audio/narration.mp3")
    ap.add_argument("--user", action="store_true", help="fix: also save the rules for every future reel")
    ap.add_argument("--redo", default="", help="fix: sentences to retake as they are, e.g. 2.1,3.2")
    ap.add_argument("--again", action="store_true", help="fix: one more round after the user said so")
    ap.add_argument("--engine", choices=["scribe", "helium"])
    ap.add_argument("--no-ear", action="store_true", help="skip the Gemini second ear for risky words")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    proj = pathlib.Path(a.project).resolve()
    audio = pathlib.Path(a.audio).resolve() if a.audio else proj / "audio" / "narration.mp3"
    rep_f = proj / "audio" / "pron_check.json"
    rep = read_json(rep_f, {})

    if a.cmd == "check":
        sys.exit(run_check(proj, audio, a.engine, not a.no_ear))
    if a.cmd == "status":
        ok = rep.get("audio_sha256") == sha(audio) if audio.exists() and rep else False
        print(f"status: {rep.get('status', 'not checked')}, round {rep.get('round', 0)}, "
              f"{'matches' if ok else 'does NOT match'} the current {audio.name}; spent ${rep.get('spent_total_usd', 0):.4f}")
        print(table(rep.get("flags", [])))
        return
    if not rep or rep.get("audio_sha256") != sha(audio):
        fail("The narration changed since the last check (or was never checked)", "run pron_check.py first")
    if a.cmd == "accept":
        rep.update(status="accepted", accepted_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        rep_f.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print("ACCEPTED by the user as it is. The avatar render may go ahead for this audio.")
        return
    if a.cmd == "confirm":
        words = a.items or [r["script"] for r in rep["flags"] if r["kind"] == "listen"]
        pf = proj / "pronunciation.json"
        d = read_json(pf, {})
        d["ok"] = sorted(set(d.get("ok", [])) | {w.strip(".,!?:;\"'") for w in words})
        pf.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        # the user's ear wins over the second ear: a word they name clears its 'wrong by ear' row too
        cleared = lambda r: r["script"] in words and (r["kind"] == "listen" or (a.items and "by ear" in r["why"]))
        for r in rep["flags"]:
            if cleared(r):
                r["kind"] = "ok"
        left = [r for r in rep["flags"] if r["kind"] != "ok"]
        rep.update(status="pass" if not left else ("listen" if all(r["kind"] == "listen" for r in left) else "fail"))
        rep_f.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"confirmed by ear: {', '.join(words)} (saved in pronunciation.json 'ok'). status: {rep['status'].upper()}")
        sys.exit(0 if rep["status"] == "pass" else 2)

    # fix
    if rep.get("round", 0) >= MAX_ROUNDS and not a.again:
        fail(f"{MAX_ROUNDS} fix rounds are done", "ask the user: accept as is (pron_check.py accept), or one more round (fix ... --again)")
    rules = {}
    for it in a.items:
        if "=" not in it:
            fail(f"'{it}' is not WORD=how to say it", 'example: fix "GPT=ג\'י פי טי" "2026=אלפיים עשרים ושש"')
        w, s = it.split("=", 1)
        rules[w.strip()] = s.strip()
    if not rules and not a.redo:
        fail("Nothing to fix", 'give rules ("WORD=how to say it") and/or --redo 2.1')
    for f in [proj / "pronunciation.json"] + ([HOME / "pronunciation.json"] if a.user else []):
        d = read_json(f, {})
        d.setdefault("say", {}).update(rules)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if rules:
        print(f"saved {len(rules)} rule(s) to {proj / 'pronunciation.json'}" + (f" and {HOME / 'pronunciation.json'}" if a.user else ""))
    rep["round"] = rep.get("round", 0) + 1
    rep_f.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    gen_beats(proj, [x for x in a.redo.split(",") if x])   # only the sentences whose words changed, plus --redo
    sys.exit(run_check(proj, audio, a.engine, not a.no_ear))


def selftest():
    """Offline: the matcher on known cases. Free."""
    class L(Lexicon):
        def __init__(self):
            self.say, self.ok, self.say_n = {"GPT": "ג'י פי טי"}, set(), {"gpt": "ג'י פי טי"}
            self.equiv = {k: norm("".join(tokens(v))) for k, v in TERMS.items()}
            self.equiv["gpt"] = norm("גיפיטי")
    lex = L()
    S = [{"id": "1.1", "text": "בבוקר פתחתי את ChatGPT ושאלתי 3 שאלות על ה-API של מנכ\"ל."}]
    S2 = [{"id": "1.1", "text": "בבוקר פתחתי את ChatGPT ושאלתי 2 שאלות על ה-API של מנכ\"ל."}]

    def W(s):
        return [{"text": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(s.split())]
    cases = [
        ("בבוקר פתחתי את ChatGPT ושאלתי שתי שאלות על ה API של מנכל", {"listen"}),
        ("בבוקר פתחתי את צ'אט ג'י פי טי ושאלתי שלוש שאלות על האיי פי איי של מנכ\"ל", {"listen"}),   # all equal, risky words listen
        ("בבוקר פתחתי את ChatGPT ושאלתי 3 שאלות על ה API של מנכל", {"listen"}),
        ("בבוקר פתחתי את צ'אט גי פי טי ושאלתי 13 שאלות על האיי פי איי של מנכ\"ל", {"mismatch", "listen"}),
        ("בבוקר פתחתי את צ'אט ושאלתי 3 שאלות על הפי איי של מנכ\"ל", {"mismatch", "listen"}),
    ]
    ok = True
    for heard, want in cases:
        rows = compare(S2 if "שתי " in heard else S, W(heard), lex)
        kinds = {r["kind"] for r in rows}
        good = (kinds & {"mismatch", "missing", "extra"}) == (want & {"mismatch", "missing", "extra"}) and ("listen" in kinds) == ("listen" in want)
        ok &= good
        print(f"[{'OK' if good else '!!'}] {heard[:50]}... -> {sorted(kinds)}")
    checks = [(norm("מִסְפָּר"), "מספר"), (norm("שלום!"), "שלומ"), (skel(norm("מילה")), skel(norm("מלה"))),
              (num_value([norm(w) for w in ("אלפיים", "עשרים", "שש")]), 2026), (he_number(2026), "אלפיים עשרים ושש"), (he_number(13), "שלוש עשרה"),
              (lex.key("GPT"), lex.key("ג'יפיטי")), (lex.key("בChatGPT")[:1], "ב")]
    for got, want in checks:
        good = got == want
        ok &= good
        print(f"[{'OK' if good else '!!'}] {got!r} == {want!r}")
    print("SELFTEST " + ("PASSED" if ok else "FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
