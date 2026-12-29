// Narration in the creator's voice (reel.json: voice.provider elevenlabs | heygen): one take per sentence, so a wrong
// word costs one sentence to fix. Pronunciation rules are applied before speaking, then tempo-up, squeeze pauses, stitch.
// usage: node gen_beats.mjs              first run: every sentence. After that: only sentences that are new or changed
//                                        (edited text, or a new pronunciation rule), then re-stitch
//        node gen_beats.mjs 2,5          also retake beats 2 and 5
//        node gen_beats.mjs 2.1,3.2      also retake single sentences (beat.sentence), with a new seed
//        node gen_beats.mjs all          retake everything
//        (pron_check.py fix runs these for you)
// Pronunciation rules: ~/.twin-studio/pronunciation.json (yours, every reel) then pronunciation.json here (this reel).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { envKey, home } from "./keys.mjs";

const DIR = "{{PROJECT}}";
const R = JSON.parse(fs.readFileSync(`${DIR}/reel.json`, "utf8"));
const OUT = `${DIR}/audio`;
const args = (process.argv[2] || "").split(",").filter(Boolean);

// one beat per idea (2-4 sentences). Write it the way it should read; pron_check.py finds the words to respell.
const beats = [
  // "the hook line. the second line.",
];
if (!beats.length) throw new Error("write the beats first (one string per beat)");

// ---- pronunciation rules: {"say": {"word as written": "how to say it"}}
const readRules = (f) => { try { return JSON.parse(fs.readFileSync(f, "utf8").replace(/^\uFEFF/, "")).say || {}; } catch { return {}; } };
const RULES = { ...readRules(path.join(home, "pronunciation.json")), ...readRules(`${DIR}/pronunciation.json`) };
const L = "\\p{L}\\p{M}\\p{N}";
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function speak(text) {
  for (const [w, say] of Object.entries(RULES).sort((a, b) => b[0].length - a[0].length)) {
    // a Hebrew word matches only as written; a Latin word or number may carry a Hebrew prefix (ב-AI, לChatGPT)
    const pre = /^[\p{Script=Hebrew}]/u.test(w) ? "" : "((?:[והבלמשכ]{1,2}[-־]?)?)";
    const re = new RegExp(`(^|[^${L}])${pre}${esc(w)}(?![${L}])`, "gu");
    text = text.replace(re, (...m) => m[1] + (pre ? m[2] : "") + say);
  }
  return text;
}
const split = (b) => b.split(/(?<=[.!?…]["'״”)]*)\s+/u).map((s) => s.trim()).filter(Boolean);

// ---- what to (re)voice
fs.mkdirSync(OUT, { recursive: true });
const metaFile = `${OUT}/beats.json`;
const old = fs.existsSync(metaFile) ? JSON.parse(fs.readFileSync(metaFile, "utf8")) : [];
const meta = beats.map((b, i) => ({
  beat: i + 1,
  sentences: split(b).map((text, j) => {
    const id = `${i + 1}.${j + 1}`, prev = old[i]?.sentences?.[j];
    return { id, text, spoken: speak(text), take: prev && prev.text === text ? prev.take || 1 : 1, voiced: prev?.text === text ? prev.voiced : null };
  }),
}));
const all = meta.flatMap((b) => b.sentences);
const want = (s) => {
  if (!fs.existsSync(`${OUT}/raw${s.id.replace(".", "_")}.mp3`) || s.voiced !== s.spoken) return true;   // new, or its words changed
  if (!old.length || args.includes("all")) return true;
  return args.includes(String(s.id.split(".")[0])) || args.includes(s.id);
};
const todo = all.filter(want);

const V = R.voice, LANG = R.language;
for (const s of todo) {
  const k = all.indexOf(s);
  if (s.voiced === s.spoken) s.take += 1;   // a retake of the same words: a new seed, so it comes out different
  for (let a = 0; ; a++) {
    let r;
    if (V.provider === "heygen") {
      r = await fetch("https://api.heygen.com/v3/voices/speech", {
        method: "POST",
        headers: { "x-api-key": envKey("HEYGEN_API_KEY"), "Content-Type": "application/json" },
        body: JSON.stringify({ text: s.spoken, voice_id: V.voice_id || R.heygen.voice_id, language: LANG }),
      });
      if (r.ok) r = await fetch((await r.json()).data.audio_url);
    } else {
      r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${V.voice_id}?output_format=mp3_44100_192`, {
        method: "POST",
        headers: { "xi-api-key": envKey("ELEVENLABS_API_KEY"), "Content-Type": "application/json" },
        body: JSON.stringify({
          text: s.spoken, model_id: V.model || "eleven_v4", language_code: LANG, seed: 1000 + s.take,
          voice_settings: { stability: 0.45, similarity_boost: 0.85 },
          // the neighbouring sentences keep the flow natural across separate takes
          previous_text: all.slice(Math.max(0, k - 2), k).map((x) => x.spoken).join(" ") || undefined,
          next_text: all[k + 1]?.spoken,
        }),
      });
    }
    if (r.status === 429 && a < 6) { await new Promise((w) => setTimeout(w, 4000)); continue; }
    if (!r.ok) throw new Error(`sentence ${s.id}: ${r.status} ${await r.text()}`);
    fs.writeFileSync(`${OUT}/raw${s.id.replace(".", "_")}.mp3`, Buffer.from(await r.arrayBuffer()));
    s.voiced = s.spoken;
    console.log(`${s.id} ok${s.spoken !== s.text ? "  (said: " + s.spoken + ")" : ""}`);
    break;
  }
}
fs.writeFileSync(metaFile, JSON.stringify(meta, null, 1));

// ---- stitch: sentences -> beat (8 ms fades, so every cut is clean), tempo-up, squeeze pauses, beats -> narration
for (const b of meta) {
  const ins = b.sentences.map((s) => `${OUT}/raw${s.id.replace(".", "_")}.mp3`);
  const fc = ins.map((_, j) => `[${j}:a]aresample=44100,aformat=channel_layouts=stereo,afade=t=in:d=0.008,areverse,afade=t=in:d=0.008,areverse[s${j}]`).join(";")
    + ";" + ins.map((_, j) => `[s${j}]`).join("") + `concat=n=${ins.length}:v=0:a=1,atempo=${V.tempo || 1.1}[out]`;
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...ins.flatMap((f) => ["-i", f]), "-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-ac", "2", `${OUT}/a${b.beat}.wav`]);
}
execFileSync("python", ["-I", "squeeze.py", String(beats.length)], { cwd: DIR, stdio: "inherit" });

const dur = (f) => +execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]).toString().trim();
const files = beats.map((_, i) => `${OUT}/b${i + 1}.wav`);
const LEAD = 0.25, GAP = 0.3, TAIL = 1.2;
let t = LEAD; const starts = [];
files.forEach((f, i) => { if (i) t += GAP; starts.push(+t.toFixed(3)); t += dur(f); });
const fc = files.map((_, i) => `[${i}:a]aresample=44100,adelay=${(i ? GAP : LEAD) * 1000}|${(i ? GAP : LEAD) * 1000}${i === files.length - 1 ? `,apad=pad_dur=${TAIL}` : ""}[s${i}]`).join(";")
  + ";" + files.map((_, i) => `[s${i}]`).join("") + `concat=n=${files.length}:v=0:a=1[out]`;
execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...files.flatMap((f) => ["-i", f]), "-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-ac", "2", `${OUT}/narration.wav`]);
execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", `${OUT}/narration.wav`, "-b:a", "192k", `${OUT}/narration.mp3`]);
const total = dur(`${OUT}/narration.wav`);
fs.writeFileSync(`${OUT}/timing.json`, JSON.stringify({ starts, durs: files.map(dur), total }, null, 1));
console.log(JSON.stringify({ starts, total, voiced: todo.map((s) => s.id) }));
console.log("next: the pronunciation check (pron_check.py) before the twin render");
