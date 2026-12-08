import "server-only";
import fs from "node:fs";
import https from "node:https";
import path from "node:path";
import { UserError } from "@/core/action";
import { decrypt, encrypt } from "@/core/crypto";
import { DEFAULT_CATEGORY } from "./csv";
import { flagsYoutubeDefaults } from "./flags";
import { CHAOS_HOME, getJob, getYoutubeMeta, imageCredit, jobDir, jobFacts, jobQuestions, musicCheck, setMark, thumbPath, videoPath, type JobView, type YoutubeMeta } from "./jobs";
import { photoCreditLines } from "./photo-credits";

// Publishing Chaos Creators videos to YouTube (YouTube Data API v3).
// Rahul's own Google Cloud project supplies the OAuth client; he signs in on Google's page and
// allows uploads. We keep only the refresh token (encrypted) — never his Google password.
// Stored in %LOCALAPPDATA%\RSC Classroom\chaos\youtube.json, outside OneDrive. Each video's
// upload state lives next to it in jobs\<id>\youtube.json.

const FILE = path.join(CHAOS_HOME, "youtube.json");
/**
 * Which channel: "chaos" (Chaos Creators, the original connection) or "edu" (the Edu videos
 * channel). Both use the same Google OAuth client (kept in youtube.json); each channel keeps its
 * own sign-in. The Edu channel's lives in youtube-edu.json.
 */
export type Channel = "chaos" | "edu" | "satisfy" | "curious";
export const CHANNELS: Channel[] = ["chaos", "edu", "satisfy", "curious"];
// satisfy (2 Dec): the Satisfying videos channel (src/modules/satisfy), login in youtube-satisfy.json
// curious (5 Dec): Curious Facts (src/modules/curious), login in youtube-curious.json. It publishes to The
// Academy of Curious Minds, the same channel as Edu videos, so those two may share a channel (SHARED_OK).
const fileFor = (ch: Channel) => (ch === "chaos" ? FILE : path.join(CHAOS_HOME, `youtube-${ch}.json`));
const CHANNEL_NAME: Record<Channel, string> = { chaos: "Chaos Creators", edu: "the Edu videos channel", satisfy: "the Satisfying videos channel", curious: "The Academy of Curious Minds" };
const where = (ch: Channel) =>
  ch === "edu" ? "Edu videos → Settings" : ch === "satisfy" ? "Satisfying videos → Settings" : ch === "curious" ? "Curious Facts → Settings" : "Chaos Creators → YouTube";
/** Connections that may be the same YouTube channel */
const SHARED_OK = (a: Channel, b: Channel) => (a === "edu" && b === "curious") || (a === "curious" && b === "edu");
const P_SECRET = "chaos.youtube.clientSecret";
const P_REFRESH = "chaos.youtube.refreshToken";
// force-ssl (30 Nov): lets the Flag Flash series move an uploaded video's publish time (videos.update)
// yt-analytics.readonly (1 Dec): channel insights (age, gender, countries, watch time) for Rahul
export const YT_SCOPES = [
  "https://www.googleapis.com/auth/youtube.upload",
  "https://www.googleapis.com/auth/youtube.readonly",
  "https://www.googleapis.com/auth/youtube.force-ssl",
  "https://www.googleapis.com/auth/yt-analytics.readonly",
];
export const CALLBACK_PATH = "/chaos/youtube/callback";
export const STATE_COOKIE = "chaos_yt_state";

type Stored = {
  clientId?: string;
  clientSecret?: string; // encrypted
  refreshToken?: string; // encrypted
  channelId?: string;
  channelTitle?: string;
  connectedAt?: string;
  problem?: string;
};

const readStored = (ch: Channel = "chaos"): Stored => {
  try {
    return JSON.parse(fs.readFileSync(fileFor(ch), "utf8")) as Stored;
  } catch {
    return {};
  }
};

function writeStored(s: Stored, ch: Channel = "chaos") {
  const f = fileFor(ch);
  fs.mkdirSync(CHAOS_HOME, { recursive: true });
  fs.writeFileSync(f + ".tmp", JSON.stringify(s, null, 1), "utf8");
  fs.renameSync(f + ".tmp", f);
}

export type YoutubeConnection = {
  clientId: string | null;
  hasSecret: boolean;
  connected: boolean;
  channelId: string | null;
  channelTitle: string | null;
  connectedAt: string | null;
  problem: string | null;
};

export function youtubeConnection(ch: Channel = "chaos"): YoutubeConnection {
  const c = readStored();
  const s = readStored(ch);
  return {
    clientId: c.clientId ?? null,
    hasSecret: !!c.clientSecret,
    connected: !!s.refreshToken,
    channelId: s.channelId ?? null,
    channelTitle: s.channelTitle ?? null,
    connectedAt: s.connectedAt ?? null,
    problem: s.problem ?? null,
  };
}

/** Saves the OAuth client from Google Cloud. A different client means connecting again. */
export function saveClient(clientId: string, clientSecret: string | undefined) {
  const s = readStored();
  const changed = s.clientId !== clientId;
  if (!clientSecret && (changed || !s.clientSecret)) throw new UserError("Paste the client secret too.");
  writeStored(
    changed
      ? { clientId, clientSecret: encrypt(clientSecret!, P_SECRET) }
      : { ...s, clientSecret: clientSecret ? encrypt(clientSecret, P_SECRET) : s.clientSecret, problem: undefined },
  );
}

function client() {
  const s = readStored();
  if (!s.clientId || !s.clientSecret) throw new UserError("Add your Google OAuth client first (Chaos Creators → YouTube).");
  return { id: s.clientId, secret: decrypt(s.clientSecret, P_SECRET) };
}

/** The address Google sends Rahul back to. Must be listed in the OAuth client exactly. */
export function redirectUriFor(h: Headers) {
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "localhost:4310";
  const proto = h.get("x-forwarded-proto") ?? (/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host) ? "http" : "https");
  return `${proto}://${host}${CALLBACK_PATH}`;
}

export function authUrl(redirectUri: string, state: string) {
  const q = new URLSearchParams({
    client_id: client().id,
    redirect_uri: redirectUri,
    response_type: "code",
    scope: YT_SCOPES.join(" "),
    access_type: "offline", // a refresh token, so uploads work without signing in every time
    prompt: "consent select_account", // always return a refresh token; let him pick the channel's account
    include_granted_scopes: "true",
    state,
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${q}`;
}

type TokenResponse = { access_token?: string; refresh_token?: string; expires_in?: number; error?: string; error_description?: string };

async function tokenRequest(params: Record<string, string>): Promise<TokenResponse> {
  const r = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams(params),
  });
  return (await r.json().catch(() => ({ error: `HTTP ${r.status}` }))) as TokenResponse;
}

/** Google redirected back with a code: swap it for tokens and find the channel. */
export async function finishConnect(code: string, redirectUri: string, chan: Channel = "chaos") {
  const c = client();
  const t = await tokenRequest({ code, client_id: c.id, client_secret: c.secret, redirect_uri: redirectUri, grant_type: "authorization_code" });
  if (!t.access_token) throw new UserError(`Google refused the sign-in: ${t.error_description || t.error || "unknown error"}`);
  if (!t.refresh_token) throw new UserError("Google didn't give lasting permission. Remove “Chaos Creators Studio” at myaccount.google.com/permissions and connect again.");
  const ch = await fetch("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", { headers: { Authorization: `Bearer ${t.access_token}` } });
  const body = (await ch.json().catch(() => ({}))) as { items?: { id: string; snippet?: { title?: string } }[]; error?: { message?: string } };
  if (!ch.ok) throw new UserError(`Couldn't read your channel: ${body.error?.message ?? ch.status}`);
  const item = body.items?.[0];
  if (!item) throw new UserError(`That Google account has no YouTube channel. Connect again and choose the account (or brand account) that owns ${CHANNEL_NAME[chan]}.`);
  for (const o of CHANNELS) {
    if (o === chan || SHARED_OK(o, chan)) continue;
    const other = readStored(o);
    if (other.refreshToken && other.channelId === item.id)
      throw new UserError(`That channel (${item.snippet?.title ?? item.id}) is already connected as ${CHANNEL_NAME[o]}. Connect again and pick ${CHANNEL_NAME[chan]} on Google's account list.`);
  }
  writeStored({
    ...readStored(chan),
    refreshToken: encrypt(t.refresh_token, P_REFRESH),
    channelId: item.id,
    channelTitle: item.snippet?.title ?? "your channel",
    connectedAt: new Date().toISOString(),
    problem: undefined,
  }, chan);
  cachedToken.delete(chan);
  return item.snippet?.title ?? "your channel";
}

// conn = the connectedAt the token came from: the series timer can live in a different module copy than the
// page that reconnects (Next.js bundles), so a reconnect is noticed from the file, not only by delete() (1 Dec)
const cachedToken = new Map<Channel, { token: string; until: number; conn?: string }>();

async function accessToken(ch: Channel = "chaos") {
  const hit = cachedToken.get(ch);
  const s = readStored(ch);
  if (hit && hit.until > Date.now() && hit.conn === s.connectedAt) return hit.token;
  if (!s.refreshToken) throw new UserError(`YouTube isn't connected. Connect it first (${where(ch)}).`);
  const c = client();
  const t = await tokenRequest({ refresh_token: decrypt(s.refreshToken, P_REFRESH), client_id: c.id, client_secret: c.secret, grant_type: "refresh_token" });
  if (!t.access_token) {
    if (t.error === "invalid_grant") {
      // Revoked, password changed, or the 7-day limit of a "Testing" OAuth app
      writeStored({ ...readStored(ch), refreshToken: undefined, problem: "YouTube's permission expired or was removed. Connect again." }, ch);
      throw new UserError(`YouTube's permission expired or was removed. Connect YouTube again (${where(ch)}).`);
    }
    if (t.error === "invalid_client" || t.error === "unauthorized_client") throw new UserError("Google rejected the client ID or secret. Check them on the YouTube page.");
    throw new UserError(`Google sign-in failed (${t.error ?? "no answer"}). Try again in a minute.`);
  }
  cachedToken.set(ch, { token: t.access_token, until: Date.now() + ((t.expires_in ?? 3600) - 120) * 1000, conn: s.connectedAt });
  return t.access_token;
}

export async function disconnect(ch: Channel = "chaos") {
  const s = readStored(ch);
  // Google's revoke ends the whole grant (same client + account): when a sharing connection (Edu videos /
  // Curious Facts) uses the same channel, only forget this sign-in, or the other one stops working too.
  const shared = CHANNELS.some((o) => o !== ch && SHARED_OK(o, ch) && readStored(o).refreshToken && readStored(o).channelId === s.channelId);
  if (s.refreshToken && !shared) {
    await fetch("https://oauth2.googleapis.com/revoke", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ token: decrypt(s.refreshToken, P_REFRESH) }),
    }).catch(() => undefined);
  }
  writeStored(ch !== "chaos" ? {} : { clientId: s.clientId, clientSecret: s.clientSecret }, ch);
  cachedToken.delete(ch);
}

/** Turns a Google API error into something Rahul can act on. */
async function apiError(r: Response | { status: number; text: string }, what: string) {
  const text = r instanceof Response ? await r.text() : r.text;
  let reason = "";
  let message = text.slice(0, 300);
  try {
    const e = (JSON.parse(text) as { error?: { message?: string; errors?: { reason?: string }[] } }).error;
    reason = e?.errors?.[0]?.reason ?? "";
    message = e?.message ?? message;
  } catch {
    /* not JSON */
  }
  const known: Record<string, string> = {
    quotaExceeded: "Your Google project's daily YouTube allowance is used up (about 6 uploads a day). Try again tomorrow.",
    uploadLimitExceeded: "Your channel has reached YouTube's upload limit for today. Try again tomorrow.",
    youtubeSignupRequired: "That Google account has no YouTube channel. Connect the account that owns Chaos Creators.",
    forbidden:
      what === "thumbnail"
        ? "YouTube didn't accept the thumbnail: custom thumbnails need a verified channel (youtube.com/verify, a phone check)."
        : "YouTube refused the upload (forbidden).",
    mediaBodyTooLarge: "The file is too big for YouTube.",
    invalidTitle: "YouTube didn't accept the title.",
    invalidDescription: "YouTube didn't accept the description.",
    invalidTags: "YouTube didn't accept the tags.",
    insufficientPermissions: "YouTube needs one more permission to change uploaded videos: connect YouTube again (Chaos Creators → YouTube).",
    invalidPublishAt: "YouTube didn't accept the new publish time.",
  };
  return known[reason] ?? `YouTube error ${r.status}${reason ? ` (${reason})` : ""}: ${message}`;
}

// ------------------------------- uploads -------------------------------

export type UploadMeta = {
  title: string;
  description: string;
  tags: string[];
  privacy: "private" | "unlisted" | "public";
  madeForKids: boolean;
  useThumbnail: boolean;
  /** YouTube category id (Education when not given) */
  categoryId?: string;
  /** Scheduled publishing (ISO time): uploaded private, YouTube makes it public then (Flag Flash series) */
  publishAt?: string;
};

export type UploadState = {
  state: "uploading" | "done" | "error";
  sent: number;
  total: number;
  startedAt: string;
  updatedAt: number;
  title: string;
  privacy: UploadMeta["privacy"];
  channelTitle?: string;
  videoId?: string;
  finishedAt?: string;
  error?: string;
  thumbnail?: "set" | "failed" | "skipped";
  thumbnailError?: string;
};

const uploadFile = (id: string) => path.join(jobDir(id), "youtube.json");

export function getUpload(id: string): UploadState | null {
  try {
    const u = JSON.parse(fs.readFileSync(uploadFile(id), "utf8")) as UploadState;
    // The uploader writes a heartbeat every few seconds; silence means the app was restarted mid-upload
    if (u.state === "uploading" && Date.now() - u.updatedAt > 45_000) return { ...u, state: "error", error: "The upload was interrupted (the app restarted). Try again." };
    return u;
  } catch {
    return null;
  }
}

function saveUpload(id: string, u: UploadState) {
  const f = uploadFile(id);
  fs.writeFileSync(f + ".tmp", JSON.stringify(u), "utf8");
  for (let i = 0; i < 20; i++) {
    try {
      fs.renameSync(f + ".tmp", f);
      return;
    } catch {
      /* Windows: the status poll is reading it; try again */
    }
  }
  fs.writeFileSync(f, JSON.stringify(u), "utf8");
}

const clean = (s: string) => s.replace(/[<>]/g, "");

/** Starts the upload in the background; the video page polls getUpload() for progress. */
export async function startUpload(id: string, meta: UploadMeta) {
  const job = getJob(id);
  if (!job || job.status.stage !== "done") throw new UserError("This video isn't ready yet.");
  const prev = getUpload(id);
  if (prev?.state === "uploading") throw new UserError("It's already uploading.");
  if (prev?.state === "done") throw new UserError("This video is already on YouTube.");
  const music = musicCheck(job);
  if (!music.ok) throw new UserError(music.problem!);
  const conn = youtubeConnection();
  await accessToken(); // fail now (not in the background) if the connection is broken
  const size = fs.statSync(videoPath(id)).size;
  const state: UploadState = {
    state: "uploading",
    sent: 0,
    total: size,
    startedAt: new Date().toISOString(),
    updatedAt: Date.now(),
    title: meta.title,
    privacy: meta.privacy,
    channelTitle: conn.channelTitle ?? undefined,
  };
  saveUpload(id, state);
  void runUpload(id, meta, state);
}

async function runUpload(id: string, meta: UploadMeta, state: UploadState) {
  const beat = setInterval(() => {
    state.updatedAt = Date.now();
    saveUpload(id, state);
  }, 3000);
  try {
    const file = videoPath(id);
    const token = await accessToken();
    const init = await fetch("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": String(state.total),
        "X-Upload-Content-Type": "video/mp4",
      },
      body: JSON.stringify({
        snippet: {
          title: clean(meta.title),
          description: clean(meta.description),
          tags: meta.tags,
          categoryId: meta.categoryId || DEFAULT_CATEGORY,
          defaultLanguage: "en",
          defaultAudioLanguage: "en",
        },
        status: { privacyStatus: meta.privacy, selfDeclaredMadeForKids: meta.madeForKids, embeddable: true, license: "youtube" },
      }),
    });
    if (!init.ok) throw new UserError(await apiError(init, "video"));
    const location = init.headers.get("location");
    if (!location) throw new Error("YouTube gave no upload address");

    const video = await sendResumable(location, file, state, () => accessToken());
    state.videoId = video.id;
    state.sent = state.total;

    if (meta.useThumbnail && fs.existsSync(thumbPath(id))) {
      try {
        await setThumbnail(id, video.id);
        state.thumbnail = "set";
      } catch (e) {
        state.thumbnail = "failed";
        state.thumbnailError = e instanceof UserError ? e.message : String(e);
      }
    } else state.thumbnail = "skipped";
    state.state = "done";
    state.finishedAt = new Date().toISOString();
    try {
      setMark(id, "uploaded", true); // ticks it on the dashboard and adds it to the upload log
    } catch (e) {
      console.error("[chaos youtube upload] couldn't log the upload", e);
    }
  } catch (e) {
    state.state = "error";
    state.error = e instanceof UserError ? e.message : `Upload failed: ${e instanceof Error ? e.message : String(e)}`;
    console.error("[chaos youtube upload]", e);
  } finally {
    clearInterval(beat);
    state.updatedAt = Date.now();
    saveUpload(id, state);
  }
}

/** Sets a JPG/PNG file as an uploaded video's custom thumbnail (YouTube: at most 2 MB; needs a verified channel). */
export async function setThumbnailFile(videoId: string, file: string, ch: Channel = "chaos") {
  const body = fs.readFileSync(file);
  if (body.length > 2 * 1024 * 1024) throw new UserError("The thumbnail is over YouTube's 2 MB limit.");
  const r = await fetch(`https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=${encodeURIComponent(videoId)}&uploadType=media`, {
    method: "POST",
    headers: { Authorization: `Bearer ${await accessToken(ch)}`, "Content-Type": /\.png$/i.test(file) ? "image/png" : "image/jpeg" },
    body,
  });
  if (!r.ok) {
    const text = await r.text();
    console.error(`[youtube thumbnail] ${videoId}: ${r.status} ${text.slice(0, 600)}`);
    throw new UserError(await apiError({ status: r.status, text }, "thumbnail"));
  }
}

/**
 * Moves a still-private video's scheduled publish time (and, when given, swaps its description).
 * Returns "public" without changing anything if the video is no longer private.
 */
export async function reschedulePublish(videoId: string, publishAt: string, description?: string, ch: Channel = "chaos"): Promise<"done" | "public"> {
  const token = await accessToken(ch);
  const got = await fetch(`https://www.googleapis.com/youtube/v3/videos?part=snippet,status&id=${encodeURIComponent(videoId)}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!got.ok) throw new UserError(await apiError(got, "video"));
  type Sn = { title?: string; tags?: string[]; categoryId?: string; defaultLanguage?: string; defaultAudioLanguage?: string };
  type St = { privacyStatus?: string; embeddable?: boolean; license?: string; publicStatsViewable?: boolean };
  const v = ((await got.json()) as { items?: { snippet: Sn; status: St }[] }).items?.[0];
  if (!v) throw new UserError(`YouTube can't find video ${videoId} (deleted?).`);
  if (v.status.privacyStatus !== "private") return "public";
  // an update replaces the whole part, so everything that should stay is sent back
  const body = {
    id: videoId,
    status: { privacyStatus: "private", publishAt, selfDeclaredMadeForKids: false, embeddable: v.status.embeddable ?? true, license: v.status.license ?? "youtube", publicStatsViewable: v.status.publicStatsViewable ?? true },
    ...(description !== undefined
      ? { snippet: { title: v.snippet.title, description: clean(description), tags: v.snippet.tags, categoryId: v.snippet.categoryId, defaultLanguage: v.snippet.defaultLanguage, defaultAudioLanguage: v.snippet.defaultAudioLanguage } }
      : {}),
  };
  const r = await fetch(`https://www.googleapis.com/youtube/v3/videos?part=${description !== undefined ? "snippet,status" : "status"}`, {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json; charset=UTF-8" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new UserError(await apiError(r, "video"));
  return "done";
}

/**
 * Uploads any MP4 (and optional JPG thumbnail) to a connected channel. Used by the Edu videos
 * module (src/modules/edu), which publishes to its own channel ("edu"). `save` receives the state as it
 * changes (with a heartbeat every few seconds). Resolves with the final state; never throws.
 */
export async function uploadVideoFile(file: string, thumb: string | null, meta: UploadMeta, save: (s: UploadState) => void, ch: Channel = "chaos"): Promise<UploadState> {
  const conn = youtubeConnection(ch);
  const state: UploadState = {
    state: "uploading",
    sent: 0,
    total: fs.statSync(file).size,
    startedAt: new Date().toISOString(),
    updatedAt: Date.now(),
    title: meta.title,
    privacy: meta.privacy,
    channelTitle: conn.channelTitle ?? undefined,
  };
  save(state);
  const beat = setInterval(() => {
    state.updatedAt = Date.now();
    save(state);
  }, 3000);
  try {
    const token = await accessToken(ch);
    const init = await fetch("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": String(state.total),
        "X-Upload-Content-Type": "video/mp4",
      },
      body: JSON.stringify({
        snippet: {
          title: clean(meta.title),
          description: clean(meta.description),
          tags: meta.tags,
          categoryId: meta.categoryId || DEFAULT_CATEGORY,
          defaultLanguage: "en",
          defaultAudioLanguage: "en",
        },
        status: {
          privacyStatus: meta.publishAt ? "private" : meta.privacy,
          ...(meta.publishAt ? { publishAt: meta.publishAt } : {}),
          selfDeclaredMadeForKids: meta.madeForKids,
          embeddable: true,
          license: "youtube",
        },
      }),
    });
    if (!init.ok) throw new UserError(await apiError(init, "video"));
    const location = init.headers.get("location");
    if (!location) throw new Error("YouTube gave no upload address");
    const video = await sendResumable(location, file, state, () => accessToken(ch));
    state.videoId = video.id;
    state.sent = state.total;
    if (meta.useThumbnail && thumb && fs.existsSync(thumb)) {
      try {
        await setThumbnailFile(video.id, thumb, ch);
        state.thumbnail = "set";
      } catch (e) {
        state.thumbnail = "failed";
        state.thumbnailError = e instanceof UserError ? e.message : String(e);
      }
    } else state.thumbnail = "skipped";
    state.state = "done";
    state.finishedAt = new Date().toISOString();
  } catch (e) {
    state.state = "error";
    state.error = e instanceof UserError ? e.message : `Upload failed: ${e instanceof Error ? e.message : String(e)}`;
    console.error("[youtube upload]", e);
  } finally {
    clearInterval(beat);
    state.updatedAt = Date.now();
    save(state);
  }
  return state;
}

type HttpResult = { status: number; text: string; headers: Record<string, string | string[] | undefined> };

function put(url: string, headers: Record<string, string>, body?: fs.ReadStream, onData?: (n: number) => void): Promise<HttpResult> {
  return new Promise((resolve, reject) => {
    const req = https.request(url, { method: "PUT", headers }, (res) => {
      let text = "";
      res.setEncoding("utf8");
      res.on("data", (c: string) => (text += c));
      res.on("end", () => resolve({ status: res.statusCode ?? 0, text, headers: res.headers }));
    });
    req.on("error", reject);
    req.setTimeout(120_000, () => req.destroy(new Error("network timeout")));
    if (body) {
      body.on("data", (c) => onData?.(c.length));
      body.on("error", reject);
      body.pipe(req);
    } else req.end();
  });
}

/** Sends the file; after a network drop it asks YouTube how much arrived and carries on from there. */
async function sendResumable(location: string, file: string, state: UploadState, token: () => Promise<string>): Promise<{ id: string }> {
  const size = state.total;
  let start = 0;
  for (let attempt = 0; ; attempt++) {
    try {
      const auth = `Bearer ${await token()}`;
      const headers: Record<string, string> = { Authorization: auth, "Content-Type": "video/mp4", "Content-Length": String(size - start) };
      if (start > 0) headers["Content-Range"] = `bytes ${start}-${size - 1}/${size}`;
      state.sent = start;
      const r = await put(location, headers, fs.createReadStream(file, { start }), (n) => (state.sent += n));
      if (r.status === 200 || r.status === 201) return JSON.parse(r.text) as { id: string };
      if (r.status < 500 && r.status !== 308) throw new UserError(await apiError(r, "video"));
    } catch (e) {
      if (e instanceof UserError || attempt >= 6) throw e;
    }
    // Something went wrong in transit: wait, then ask how much YouTube already has
    await new Promise((res) => setTimeout(res, Math.min(30_000, 2000 * 2 ** attempt)));
    const q = await put(location, { Authorization: `Bearer ${await token()}`, "Content-Range": `bytes */${size}`, "Content-Length": "0" }).catch(() => null);
    if (q && (q.status === 200 || q.status === 201)) return JSON.parse(q.text) as { id: string };
    const range = q?.headers.range;
    const m = typeof range === "string" ? /bytes=0-(\d+)/.exec(range) : null;
    start = m ? Number(m[1]) + 1 : q?.status === 308 ? 0 : start;
  }
}

async function setThumbnail(id: string, videoId: string) {
  const r = await fetch(`https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=${encodeURIComponent(videoId)}&uploadType=media`, {
    method: "POST",
    headers: { Authorization: `Bearer ${await accessToken()}`, "Content-Type": "image/jpeg" },
    body: fs.readFileSync(thumbPath(id)),
  });
  if (!r.ok) throw new UserError(await apiError(r, "thumbnail"));
}

/** Sends the current thumbnail design to the already-uploaded video. */
export async function pushThumbnail(id: string) {
  const u = getUpload(id);
  if (u?.state !== "done" || !u.videoId) throw new UserError("Upload the video first.");
  if (!fs.existsSync(thumbPath(id))) throw new UserError("There's no thumbnail yet.");
  try {
    await setThumbnail(id, u.videoId);
    saveUpload(id, { ...u, thumbnail: "set", thumbnailError: undefined });
  } catch (e) {
    saveUpload(id, { ...u, thumbnail: "failed", thumbnailError: e instanceof UserError ? e.message : String(e) });
    throw e;
  }
}

// ------------------------- suggested title etc. -------------------------

const titleCase = (s: string) => s.toLowerCase().replace(/\b(gk|iq)\b/g, (w) => w.toUpperCase()).replace(/\b[a-z]/g, (c) => c.toUpperCase());
const stamp = (t: number) => {
  const s = Math.floor(t);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
};

/** Chapters for long videos: YouTube needs the first at 0:00, at least 3, each 10+ seconds. */
function chapterLines(job: JobView, labels: "full" | "short"): string[] | null {
  const ch = job.status.result?.chapters;
  const end = job.status.result?.duration;
  if (job.format !== "youtube" || !ch?.length || !end) return null;
  if (job.kind === "facts") return factChapterLines(job, ch, end, labels);
  if (job.kind === "flags") {
    // Intro, then one chapter per round, then the score
    const out: { t: number; label: string }[] = [{ t: 0, label: "How to play" }];
    for (const c of ch) {
      if (c.kind === "round" && c.q != null) out.push({ t: c.t, label: `Round ${c.q + 1}` });
      else if (c.kind === "outro") out.push({ t: c.t, label: "Your score" });
    }
    const ok = out.length >= 3 && out.every((c, k) => (out[k + 1]?.t ?? end) - c.t >= 10);
    return ok ? out.map((c) => `${stamp(c.t)} ${clean(c.label)}`) : null;
  }
  const qs = jobQuestions(job.id);
  const parts = ch.map((c, i) => ({ ...c, len: (ch[i + 1]?.t ?? end) - c.t }));
  const out: { t: number; label: string }[] = [];
  for (const p of parts) {
    if (p.kind === "intro" || (p.kind === "ranks" && !out.length)) continue; // folded into the first question below
    if (p.kind === "q" && p.q != null) {
      const text = qs[p.q]?.question ?? "";
      const label = labels === "full" && text ? `Q${p.q + 1}: ${text.length > 60 ? `${text.slice(0, 57).trimEnd()}…` : text}` : `Question ${p.q + 1}`;
      out.push({ t: out.length ? p.t : 0, label: out.length ? label : `Intro + ${label}` });
    } else if (p.kind === "ranks") out.push({ t: p.t, label: "Your rank & thanks for watching" });
    else if (p.kind === "outro" && p.len >= 10 && !out.at(-1)?.label.startsWith("Your rank")) out.push({ t: p.t, label: "Your score & thanks for watching" });
  }
  // Every chapter (except the last) must last 10 s or more
  for (let i = 0; i < out.length - 1; i++) if (out[i + 1]!.t - out[i]!.t < 10) return null;
  if (out.length < 3) return null;
  return out.map((c) => `${stamp(c.t)} ${clean(c.label)}`);
}

/** Facts are 5-10 s each, so a chapter holds a fact and the ones after it until it lasts 10 s. */
function factChapterLines(job: JobView, ch: NonNullable<NonNullable<JobView["status"]["result"]>["chapters"]>, end: number, labels: "full" | "short"): string[] | null {
  const facts = jobFacts(job.id);
  const parts = ch.filter((c) => c.kind === "fact" && c.q != null);
  const outroAt = ch.find((c) => c.kind === "outro")?.t ?? end;
  const out: { t: number; label: string }[] = [];
  let i = 0;
  while (i < parts.length) {
    const first = parts[i]!;
    let j = i;
    while (j + 1 < parts.length && parts[j + 1]!.t - first.t < 10) j++;
    const until = parts[j + 1]?.t ?? outroAt;
    if (until - first.t < 10 && out.length) break; // the last few join the chapter before
    const n0 = first.q! + 1;
    const n1 = parts[j]!.q! + 1;
    const text = facts[first.q!]?.headline ?? "";
    const label = labels === "full" && text ? `${n0 === n1 ? `Fact ${n0}` : `Facts ${n0}–${n1}`}: ${text.length > 55 ? `${text.slice(0, 52).trimEnd()}…` : text}` : n0 === n1 ? `Fact ${n0}` : `Facts ${n0}–${n1}`;
    out.push({ t: out.length ? first.t : 0, label: out.length ? label : `Intro + ${label}` });
    i = j + 1;
  }
  if (end - outroAt >= 10) out.push({ t: outroAt, label: "Thanks for watching" });
  for (let k = 0; k < out.length - 1; k++) if (out[k + 1]!.t - out[k]!.t < 10) return null;
  if (out.length < 3) return null;
  return out.map((c) => `${stamp(c.t)} ${clean(c.label)}`);
}

/** Title / description / tags for a facts video when its CSV didn't give any. */
function suggestedFactsMeta(job: JobView): Omit<UploadMeta, "privacy" | "madeForKids" | "useThumbnail"> {
  const badge = titleCase(job.settings.quiz_badge || "Amazing Facts");
  const topic = /fact/i.test(badge) ? badge : `${badge} Facts`;
  const n = job.questions;
  const shorts = job.format === "shorts";
  let title = `${topic} You Didn't Know | ${n} Mind-Blowing Facts`;
  if (shorts) title += " #shorts";
  if (title.length > 100) title = `${topic}${shorts ? " #shorts" : ""}`.slice(0, 100);
  const intro = [`${topic}: ${n} amazing facts you probably never heard before!`, "Which fact surprised you the most? Comment below 👇"];
  const outro = [
    shorts ? "Subscribe to Chaos Creators for more amazing facts!" : "Thanks for watching! Like the video and subscribe to Chaos Creators for more amazing facts!",
    "",
    `#didyouknow #facts #amazingfacts #funfacts${shorts ? " #shorts" : ""}`,
  ];
  const credits = job.status.result?.credits ?? [];
  const music = credits.length ? ["", "Music:", ...credits] : [];
  let description = "";
  for (const labels of ["full", "short"] as const) {
    const ch = chapterLines(job, labels);
    description = [...intro, "", ...(ch ? ["Facts:", ...ch, ""] : []), ...outro, ...music].join("\n");
    if (description.length <= 4900) break;
  }
  if (description.length > 4900) description = [...intro, "", ...outro, ...music].join("\n");
  return { title: clean(title), description: clean(description), tags: ["did you know", "facts", "amazing facts", "fun facts", "facts you didn't know", "chaos creators"] };
}

export function suggestedMeta(job: JobView): Omit<UploadMeta, "privacy" | "madeForKids" | "useThumbnail"> {
  if (job.kind === "facts") return suggestedFactsMeta(job);
  if (job.kind === "flags") {
    const f = job.flags;
    const opt = { show: f?.show ?? 10, find: f?.find ?? 5, grid: f?.grid ?? 30, flagSeconds: f?.flag_seconds ?? 1, searchSeconds: f?.search_seconds ?? 30 };
    const m = flagsYoutubeDefaults(f?.level ?? "easy", job.questions, opt, job.format === "shorts");
    const ch = chapterLines(job, "short");
    const description = ch ? m.description.replace("\n\n", `\n\n${ch.join("\n")}\n\n`) : m.description;
    return { title: clean(m.title), description: clean(description), tags: m.tags };
  }
  const badge = titleCase(job.settings.quiz_badge || "GK Quiz");
  const n = job.questions;
  const secs = job.settings.timer_seconds ?? 5;
  const shorts = job.format === "shorts";
  let title = `${badge} | ${n} Question${n === 1 ? "" : "s"} | Can You Get Them All?`;
  if (shorts) title += " #shorts";
  if (title.length > 100) title = `${badge} | ${n} Questions${shorts ? " #shorts" : ""}`.slice(0, 100);

  const intro = [
    `Test your knowledge with this ${n}-question ${badge.toLowerCase().includes("quiz") ? badge : `${badge} quiz`}! You get ${secs} seconds for each question.`,
    "How many did you get right? Comment your score below 👇",
  ];
  const outro = [
    shorts ? "Subscribe to Chaos Creators for more quizzes!" : "Thanks for watching! Like the video and subscribe to Chaos Creators for more quizzes!",
    "",
    `#quiz #gk #generalknowledge #trivia${shorts ? " #shorts" : ""}`,
  ];
  // Creative Commons music must be credited: these lines are never dropped to save space
  const credits = job.status.result?.credits ?? [];
  const music = credits.length ? ["", "Music:", ...credits] : [];
  let description = "";
  for (const labels of ["full", "short"] as const) {
    const ch = chapterLines(job, labels);
    description = [...intro, "", ...(ch ? ["Questions:", ...ch, ""] : []), ...outro, ...music].join("\n");
    if (description.length <= 4900) break;
  }
  if (description.length > 4900) description = [...intro, "", ...outro, ...music].join("\n");

  return { title: clean(title), description: clean(description), tags: ["quiz", "gk quiz", "general knowledge", "trivia", "quiz time", "chaos creators"] };
}

/**
 * The title / description / tags to publish with: what was saved for the video (from its CSV or
 * edited in the studio), else the suggestion above. Creative Commons music always gets its credit
 * line, and a Short always carries #shorts, whatever was typed.
 */
export function videoMeta(job: JobView): YoutubeMeta & { fromCsvOrSaved: boolean } {
  const saved = getYoutubeMeta(job.id);
  const auto = suggestedMeta(job);
  const title = saved?.title || auto.title;
  let description = saved?.description || auto.description;
  const tags = saved?.tags?.length ? saved.tags : auto.tags;
  if (job.format === "shorts" && !/#shorts\b/i.test(`${title}\n${description}`)) description += `${description ? "\n" : ""}#shorts`;
  const credits = (job.status.result?.credits ?? []).filter((c) => !description.includes(c));
  if (credits.length) description += `\n\nMusic:\n${credits.join("\n")}`;
  // The thumbnail's topic photo (Creative Commons photos must be credited too)
  const photo = imageCredit(job.settings.thumb_image);
  if (photo && !description.includes(photo)) description += `${credits.length ? "\n" : "\n\n"}${photo}`;
  // Wikimedia photos picked for the pictures (8 Dec 2026): never dropped, like the music credits
  const photos = photoCreditLines(job.id).filter((c) => !description.includes(c) && c !== photo);
  if (photos.length) description += `\n\nPhoto credits:\n${photos.join("\n")}`;
  return {
    title,
    description: description.slice(0, 5000),
    tags,
    category: saved?.category || DEFAULT_CATEGORY,
    fromCsvOrSaved: !!(saved?.title || saved?.description || saved?.tags?.length),
  };
}
