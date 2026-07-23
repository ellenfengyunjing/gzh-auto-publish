#!/usr/bin/env node
/**
 * WeChat Draft Publisher with AI Cover Generation (Node.js)
 *
 * Usage: node scripts/publish_with_cover.mjs config.json
 *
 * This script can optionally generate a cover image using an OpenAI-compatible
 * image API before publishing the draft. Set NEW_API_KEY in .env to enable.
 *
 * For cover image with text overlay, use an external image processing tool
 * (e.g., Pillow) to add Chinese text to the base image.
 */

import fs from "node:fs/promises";
import { existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";

const scriptDir = decodeURIComponent(path.dirname(new URL(import.meta.url).pathname)).replace(/^\/([A-Za-z]:)/, "$1");
const defaultSkillDir = path.resolve(scriptDir, "..");
const skillDir = process.env.MP_DRAFT_PUSH_DIR || defaultSkillDir;
const envFile = path.join(skillDir, ".env");

// Default image API endpoint (OpenAI-compatible). Change if using a different provider.
const newApiBaseUrl = process.env.IMAGE_API_BASE || "https://api.openai.com/v1";
const imageModel = "dall-e-3";

function parseEnv(text) {
  const env = {};
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const [key, ...rest] = line.split("=");
    env[key.trim()] = rest.join("=").trim().replace(/^['"]|['"]$/g, "");
  }
  return env;
}

async function loadEnv() {
  const env = existsSync(envFile) ? parseEnv(await fs.readFile(envFile, "utf8")) : {};
  for (const key of ["WECHAT_APPID", "WECHAT_SECRET", "WECHAT_AUTHOR", "NEW_API_KEY", "RELAY_URL", "RELAY_KEY", "IMAGE_API_BASE"]) {
    if (process.env[key]) env[key] = process.env[key];
  }
  return env;
}

function wxBase(env) {
  return (env.RELAY_URL || "https://api.weixin.qq.com").replace(/\/+$/, "");
}
function relayHeaders(env) {
  return env.RELAY_KEY ? { "X-Relay-Key": env.RELAY_KEY } : {};
}

function imageBytesFromResponse(result) {
  for (const choice of result?.choices || []) {
    const content = choice?.message?.content;
    const items = Array.isArray(content) ? content : [content];
    for (const item of items) {
      const value = typeof item === "string" ? item : item?.image_url?.url || item?.url || item?.data;
      if (!value || typeof value !== "string") continue;
      const markdownDataUrl = value.match(/!\[[^\]]*\]\((data:image\/[^)]+)\)/);
      if (markdownDataUrl) return Buffer.from(markdownDataUrl[1].split(",", 2)[1], "base64");
      if (value.startsWith("data:image")) return Buffer.from(value.split(",", 2)[1], "base64");
      if (/^[A-Za-z0-9+/=\s]+$/.test(value) && value.length > 1000) return Buffer.from(value, "base64");
    }
  }
  return null;
}

function cleanImage(buffer) {
  for (const sig of [Buffer.from([0x89, 0x50, 0x4e, 0x47]), Buffer.from([0xff, 0xd8, 0xff])]) {
    const pos = buffer.indexOf(sig);
    if (pos > 0) return buffer.subarray(pos);
  }
  return buffer;
}

function coverPrompt(cfg) {
  const mainTitle = cfg.cover_main_title || cfg.title;
  return [
    "Create a 16:9 WeChat article cover image, 1280x720.",
    "Premium business technology editorial style, clean and high contrast.",
    `Visual theme: ${cfg.cover_theme || "AI workflow automation"}`,
    "Use deep charcoal background, clean white typography, electric blue accents.",
    `Main title text: "${mainTitle}"`,
    "Large bold title on the left, visual on the right, readable on mobile.",
    "No logos, no QR code, no watermark, no extra unreadable text.",
  ].join("\n");
}

async function generateCover(cfg, env) {
  if (!env.NEW_API_KEY) throw new Error("NEW_API_KEY not configured, cannot generate cover image");
  const outDir = cfg.cover_output_dir || path.join(skillDir, "generated");
  await fs.mkdir(outDir, { recursive: true });
  const outPath = cfg.generated_cover_path || path.join(outDir, `wechat_cover_${Date.now()}.png`);
  const payload = {
    model: cfg.cover_model || imageModel,
    messages: [{ role: "user", content: [{ type: "text", text: cfg.cover_prompt || coverPrompt(cfg) }] }],
    max_tokens: 2048,
  };
  const resp = await fetch(`${newApiBaseUrl}/chat/completions`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.NEW_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const text = await resp.text();
  if (!resp.ok) throw new Error(`Cover generation failed: HTTP ${resp.status} ${text.slice(0, 300)}`);
  const bytes = imageBytesFromResponse(JSON.parse(text));
  if (!bytes) throw new Error("Cover generation failed: no image data in response");
  await fs.writeFile(outPath, cleanImage(bytes));
  return outPath;
}

async function token(appid, secret, env) {
  const base = wxBase(env);
  const url = `${base}/cgi-bin/token?grant_type=client_credential&appid=${appid}&secret=${secret}`;
  const data = await (await fetch(url, { headers: relayHeaders(env) })).json();
  if (!data.access_token) throw new Error(`Failed to get access_token: ${JSON.stringify(data)}`);
  return data.access_token;
}

async function uploadCover(accessToken, filePath, env) {
  const base = wxBase(env);
  const bytes = await fs.readFile(filePath);
  const form = new FormData();
  form.append("media", new Blob([bytes]), path.basename(filePath));
  const url = `${base}/cgi-bin/material/add_material?access_token=${accessToken}&type=image`;
  const data = await (await fetch(url, { method: "POST", body: form, headers: relayHeaders(env) })).json();
  if (!data.media_id) throw new Error(`Cover upload failed: ${JSON.stringify(data)}`);
  return data.media_id;
}

async function createDraft(accessToken, article, env) {
  const base = wxBase(env);
  const url = `${base}/cgi-bin/draft/add?access_token=${accessToken}`;
  const data = await (await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json; charset=utf-8", ...relayHeaders(env) },
    body: JSON.stringify({ articles: [article] }),
  })).json();
  if (!data.media_id) throw new Error(`Draft creation failed: ${JSON.stringify(data)}`);
  return data.media_id;
}

async function main() {
  const cfgPath = process.argv[2];
  if (!cfgPath) throw new Error("Usage: node scripts/publish_with_cover.mjs config.json");
  const cfg = JSON.parse(await fs.readFile(cfgPath, "utf8"));
  const env = await loadEnv();
  const html = cfg.content_html_file ? await fs.readFile(cfg.content_html_file, "utf8") : cfg.content_html;
  if (!cfg.title || !cfg.digest || !html) throw new Error("title, digest, content_html/content_html_file are required");
  if (!env.WECHAT_APPID || !env.WECHAT_SECRET) throw new Error("WECHAT_APPID or WECHAT_SECRET not configured");

  if (env.RELAY_URL) console.log(`Using relay server: ${env.RELAY_URL}`);

  let coverPath = cfg.cover_image_path || "";
  if (!coverPath && cfg.generate_cover) coverPath = await generateCover(cfg, env);

  const accessToken = await token(env.WECHAT_APPID, env.WECHAT_SECRET, env);
  const thumbMediaId = coverPath ? await uploadCover(accessToken, coverPath, env) : "";
  const draftMediaId = await createDraft(accessToken, {
    title: cfg.title,
    author: cfg.author || env.WECHAT_AUTHOR || "Author",
    digest: cfg.digest,
    content: html,
    thumb_media_id: thumbMediaId,
    need_open_comment: 1,
    only_fans_can_comment: 0,
  });
  console.log(JSON.stringify({ ok: true, draft_media_id: draftMediaId, cover_image_path: coverPath }, null, 2));
}

main().catch((err) => {
  console.error(`ERROR: ${err.message}`);
  process.exit(1);
});
