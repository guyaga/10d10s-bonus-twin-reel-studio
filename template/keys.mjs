// API keys for the Node scripts, in the same order as scripts/common.py: the environment, then the key file
// ~/.twin-studio/.env (or $TWIN_HOME/.env), then (Windows) the User environment set after this shell started.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";

export const home = process.env.TWIN_HOME || path.join(os.homedir(), ".twin-studio");
const file = {};
try {
  for (const line of fs.readFileSync(path.join(home, ".env"), "utf8").replace(/^﻿/, "").split(/\r?\n/)) {
    const m = line.trim().match(/^([A-Z0-9_]+)\s*=\s*(.*)$/);
    if (m && !line.trim().startsWith("#")) file[m[1]] = m[2].trim().replace(/^["']|["']$/g, "");
  }
} catch {}

export const envKey = (n) => {
  // ElevenLabs: ELEVENLABS_API_KEY is the official name; the older ELEVEN_API_KEY still works
  if (n === "ELEVENLABS_API_KEY" || n === "ELEVEN_API_KEY") return envKey1("ELEVENLABS_API_KEY") || envKey1("ELEVEN_API_KEY");
  return envKey1(n);
};
const envKey1 = (n) => {
  const v = process.env[n] || file[n];
  if (v || process.env.TWIN_HOME || process.platform !== "win32") return v || "";
  try {
    return execFileSync("powershell", ["-NoProfile", "-Command", `[Environment]::GetEnvironmentVariable('${n}','User')`]).toString().trim();
  } catch { return ""; }
};

export const needKey = (n, where) => {
  const v = envKey(n);
  if (!v) { console.error(`[!!] ${n} is not set\n     fix: run creator.py keys and paste it (${where})`); process.exit(1); }
  return v;
};

// Nano Banana 3 (gemini-nano-banana-3) through the Gemini Interactions API.
// Returns { status, image: base64 PNG or null, body }. Thought steps can hold drafts, so they are skipped.
export async function nb3(key, prompt, ratio = "1:1", size = "2K", thinking = "medium") {
  const res = await fetch("https://generativelanguage.googleapis.com/v1beta/interactions", {
    method: "POST",
    headers: { "content-type": "application/json", "x-goog-api-key": key },
    body: JSON.stringify({
      model: "gemini-nano-banana-3",
      input: [{ type: "text", text: prompt }],
      response_format: { type: "image", mime_type: "image/png", image_size: size, aspect_ratio: ratio },
      generation_config: { thinking_level: thinking },
    }),
    signal: AbortSignal.timeout(600000),
  });
  const body = await res.json().catch(() => ({}));
  const found = [];
  const walk = (o) => {
    if (!o || typeof o !== "object" || o.type === "thought") return;
    if (o.type === "image" && o.data) { found.push(o.data); return; }
    for (const v of Object.values(o)) walk(v);
  };
  if (res.ok) walk(body.steps || body.outputs || body);
  return { status: res.status, image: found.at(-1) || null, body };
}
