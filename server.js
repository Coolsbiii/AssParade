'use strict';
// AssParade clone — every scene, full length, free.
// Node stdlib only: serves the static site, the catalogue from data/scenes.json,
// and /api/stream, which resolves a free host's player URL server-side (tokens /
// referers) and proxies the bytes with Range support. /api/embed is the fallback.

const http = require('node:http');
const dns = require('node:dns');
const fs = require('node:fs');
const path = require('node:path');
const { Readable } = require('node:stream');

// Cloud Run resolves AAAA first; some tube CDNs stall on IPv6 from Google egress.
dns.setDefaultResultOrder('ipv4first');

const PORT = Number(process.env.PORT) || 8080; // Cloud Run / FreeMilk inject $PORT
const HOST = '0.0.0.0';
const ROOT = __dirname;
const PUBLIC_DIR = path.join(ROOT, 'public');
const ASSETS_DIR = path.join(ROOT, 'assets');
const DATA_FILE = path.join(ROOT, 'data', 'scenes.json');
// Every official scene is published at its whole studio length; the shortest official
// scene runs 20:00, and a copy without a studio runtime must be 30:00+ to count.
const MIN_SECONDS = 1200;
const MAX_UPSTREAM_BYTES = 256 * 1024; // watch pages are ~100-200 KB; cap protects memory
const PH_MAX_BYTES = 2 * 1024 * 1024; // Pornhub watch pages are ~1.3 MB (flashvars carry the streams)
const PO_MAX_BYTES = 1024 * 1024; // PornOne watch pages run ~200 KB; leave headroom
const PMZ_MAX_BYTES = 1024 * 1024; // PornMZ watch pages are ~45 KB
const SB_MAX_BYTES = 2 * 1024 * 1024; // SpankBang watch pages are ~520-650 KB (stream_data)
const FETCH_TIMEOUT_MS = 8000;
const RESOLVE_TTL_MS = 5 * 60 * 1000;
const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36';

// Where each source lives. referer is what the tube checks; page/embed are the
// human URLs. Kept in one block because these depend on the hosts' URL schemes.
const SOURCES = {
  pt: {
    name: 'PornTrex', referer: 'https://www.porntrex.com/', kind: 'kvs',
    page: (id) => `https://www.porntrex.com/video/${id}/`,
    embed: (id) => `https://www.porntrex.com/embed/${id}`,
  },
  fpo: {
    name: 'FPO.XXX', referer: 'https://www.fpo.xxx/', kind: 'kvs',
    page: (id) => `https://www.fpo.xxx/video/${id}/`,
    embed: (id) => `https://www.fpo.xxx/embed/${id}`,
  },
  ep: {
    name: 'Eporner', referer: 'https://www.eporner.com/', kind: 'ep',
    page: (id) => `https://www.eporner.com/video-${id}/`,
    embed: (id) => `https://www.eporner.com/embed/${id}/`,
  },
  fp: {
    name: 'FapLane', referer: 'https://faplane.com/', kind: 'kvs',
    page: (id) => `https://faplane.com/video/${id}/`,
    embed: (id) => `https://faplane.com/embed/${id}/`,
  },
  up: {
    name: 'Upornia', referer: 'https://www.upornia.com/', kind: 'kvs',
    page: (id) => `https://www.upornia.com/videos/${id}/`,
    embed: (id) => `https://www.upornia.com/embed/${id}/`,
  },
  mg: {
    name: 'MegaTube', referer: 'https://www.megatube.xxx/', kind: 'mt',
    page: (id) => `https://www.megatube.xxx/videos/${id}/`,
    embed: () => null,
  },
  fv: {
    name: 'FreePornVideos', referer: 'https://www.freepornvideos.xxx/', kind: 'fv',
    page: (id) => `https://www.freepornvideos.xxx/de/videos/${id}/`,
    embed: (id) => `https://www.freepornvideos.xxx/de/embed/${id}`,
  },
  hp: {
    name: 'HooPorn', referer: 'https://hooporn.com/', kind: 'hp',
    page: (id) => `https://hooporn.com/watch/${id}`,
    embed: () => null, // resolved at play time to the vid.hooporn.com iframe
  },
  tx: {
    name: 'TXXX', referer: 'https://txxx.com/', kind: 'kvs',
    page: (id) => `https://txxx.com/videos/${id}/`,
    embed: (id) => `https://txxx.com/embed/${id}/`,
  },
  hq: {
    name: 'HQPorner', referer: 'https://hqporner.com/', kind: 'hq',
    page: null, embed: null,
  },
  aps: {
    name: 'AllPornStream', referer: 'https://allpornstream.com/', kind: 'embed',
    page: null, embed: null,
  },
  xv: {
    name: 'xVideos', referer: 'https://www.xvideos.com/', kind: 'xv',
    page: null, embed: null, // resolved at play time to the watch page's signed mp4
  },
  xn: {
    name: 'XNXX', referer: 'https://www.xnxx.com/', kind: 'xv',
    page: null, embed: null,
  },
  tn: {
    name: 'TNAFlix', referer: 'https://www.tnaflix.com/', kind: 'tn',
    page: null, embed: null,
  },
  ps: {
    name: 'PussySpace', referer: 'https://www.pussyspace.com/', kind: 'embed',
    page: null, embed: null, // watch page allows framing; its own JS resolves the stream
  },
  ph: {
    name: 'Pornhub', referer: 'https://www.pornhub.com/', kind: 'ph',
    page: (id) => `https://www.pornhub.com/view_video.php?viewkey=${id}`,
    embed: () => null,
  },
  xh: {
    name: 'xHamster', referer: 'https://xhamster.com/', kind: 'embed',
    page: (id) => `https://xhamster.com/videos/${id}`,
    embed: (id) => `https://xhamster.com/embed/${id}`,
  },
  po: {
    name: 'PornOne', referer: 'https://pornone.com/', kind: 'po',
    page: null, embed: null, // watch page's <source> tag holds the signed mp4
  },
  pmz: {
    name: 'PornMZ', referer: 'https://pornmz.com/', kind: 'pmz',
    page: null, embed: null, // player-x.php iframe token holds the mp4
  },
  sb: {
    name: 'SpankBang', referer: 'https://spankbang.com/', kind: 'sb',
    page: null, embed: null, // stream_data dict holds the signed mp4 URLs
  },
};

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function slugify(text) {
  return String(text)
    .normalize('NFKD')
    .replace(/[^\x20-\x7e]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 80) || 'scene';
}

function formatDur(sec) {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  const mm = String(m).padStart(2, '0');
  const ss = String(s).padStart(2, '0');
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function dateText(iso) {
  const [y, m, d] = String(iso || '').split('-').map(Number);
  if (!y || !m || !d) return '';
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

function emptyCatalogue() {
  return { scenes: [], bySlug: new Map(), models: [], tags: [] };
}

function loadCatalogue() {
  let parsed;
  try {
    parsed = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
  } catch (err) {
    console.warn(`[catalogue] data/scenes.json not usable: ${err.message}`);
    return emptyCatalogue();
  }
  const scenes = [];
  const bySlug = new Map();
  for (const raw of parsed.scenes || []) {
    if (!raw || !raw.title || !(raw.dur >= MIN_SECONDS)) continue;
    const sources = (raw.sources || []).filter((s) => s && SOURCES[s.src]);
    if (!sources.length) continue;
    let slug = raw.slug || `${slugify(raw.title)}-${raw.id}`;
    if (bySlug.has(slug)) slug = `${slug}-${raw.id}`;
    if (bySlug.has(slug)) continue;
    const actors = (raw.actors || [])
      .filter((a) => a && a.name)
      .map((a) => ({ slug: slugify(a.name), name: a.name, gender: a.gender || '' }));
    const scene = {
      id: raw.id, slug, title: raw.title, dur: Math.round(raw.dur), durText: formatDur(raw.dur),
      date: raw.date || '', dateText: dateText(raw.date), desc: raw.desc || '',
      art: raw.art || '', thumb: raw.thumb || raw.art || '',
      actors, tags: (raw.tags || []).filter(Boolean).slice(0, 30), views: raw.views || 0,
      sources,
      src: sources[0].src,
      srcName: SOURCES[sources[0].src].name,
      srcNames: [...new Set(sources.map((s) => SOURCES[s.src].name))],
    };
    scenes.push(scene);
    bySlug.set(slug, scene);
  }
  scenes.sort((a, b) => (b.date || '').localeCompare(a.date || '') || (b.id || 0) - (a.id || 0));
  return { scenes, bySlug, models: buildModels(scenes), tags: buildTags(scenes) };
}

function buildModels(scenes) {
  const counts = new Map();
  for (const scene of scenes) {
    for (const actor of scene.actors) {
      // The studio's "Girls" index is its female performers; men stay credited on scenes.
      if (actor.gender && actor.gender !== 'female') continue;
      const entry = counts.get(actor.slug) || { slug: actor.slug, name: actor.name, count: 0, thumb: '' };
      entry.count += 1;
      if (!entry.thumb && scene.thumb) entry.thumb = scene.thumb;
      counts.set(actor.slug, entry);
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)).slice(0, 600);
}

function buildTags(scenes) {
  const counts = new Map();
  for (const scene of scenes) {
    for (const tag of scene.tags) {
      const key = slugify(tag);
      if (!key) continue;
      const entry = counts.get(key) || { key, label: tag, count: 0 };
      entry.count += 1;
      counts.set(key, entry);
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)).slice(0, 120);
}

const catalogue = loadCatalogue();
console.log(`[catalogue] ${catalogue.scenes.length} full-length scenes loaded`);

function json(res, status, body) {
  const text = JSON.stringify(body);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(text),
    'Cache-Control': 'no-store',
  });
  res.end(text);
}

function baseHeaders(referer) {
  return {
    'User-Agent': UA,
    Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
    Referer: referer,
    Origin: new URL(referer).origin,
  };
}

async function fetchText(url, referer, maxBytes = MAX_UPSTREAM_BYTES) {
  const r = await fetch(url, {
    headers: baseHeaders(referer),
    redirect: 'follow',
    signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
  });
  if (!r.ok) throw new Error(`upstream ${r.status} for ${url}`);
  const reader = r.body.getReader();
  const chunks = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.length;
    if (total > maxBytes) {
      await reader.cancel();
      break; // watch pages are well under the cap; stop rather than buffer forever
    }
    chunks.push(Buffer.from(value));
  }
  return Buffer.concat(chunks).toString('utf8');
}

function isVideoUrl(u) {
  return /^https?:\/\//i.test(u) || u.startsWith('//');
}

// KVS embed pages point video_alt_url* at the watch page as a redirect
// (video_alt_url_redirect: '1'); only a real file URL can be proxied.
function isFileUrl(u) {
  return /\/get_file\//i.test(u) || /\.mp4(\?|$)/i.test(u) || /\.m3u8(\?|$)/i.test(u);
}

function absolutise(u) {
  return u.startsWith('//') ? `https:${u}` : u;
}

// Pull the best progressive mp4 URL out of a KVS watch/embed page's flashvars.
function extractKvsVideo(html) {
  const text = String(html || '').replace(/\\\//g, '/');
  const grab = (name) => {
    const re = new RegExp(`${name}\\s*:\\s*'([^']+)'`);
    const m = text.match(re);
    return m ? absolutise(m[1]) : null;
  };
  for (const name of ['video_alt_url3', 'video_alt_url2', 'video_alt_url', 'video_url']) {
    const u = grab(name);
    if (u && isVideoUrl(u) && isFileUrl(u)) return u;
  }
  return null;
}

// Eporner watch pages carry /dload/<vid>/<quality>/<fid>-<quality>p.mp4 links.
function extractEpornerDload(html) {
  const linkRe = /(?:https?:\/\/(?:www\.)?eporner\.com)?(\/dload\/[A-Za-z0-9]+\/\d+\/\d+-\d+p)(-av1)?\.mp4/g;
  const found = new Map();
  let m;
  while ((m = linkRe.exec(html))) {
    if (m[2]) continue; // skip av1 variant
    const q = Number(m[1].match(/-(\d+)p$/)[1]);
    if (!found.has(q)) found.set(q, `https://www.eporner.com${m[1]}.mp4`);
  }
  for (const q of [1080, 720, 480, 360, 240]) if (found.has(q)) return found.get(q);
  return found.size ? [...found.values()][0] : null;
}

// TNAFlix watch pages carry signed mp4 <source> tags; size is the quality height.
function extractTnaflix(html) {
  const re = /<source[^>]+src=['"]([^'"]+\.mp4[^'"]*)['"][^>]*>/gi;
  let best = null;
  let bestSize = -1;
  let m;
  while ((m = re.exec(html))) {
    const size = Number((m[0].match(/size=['"](\d+)['"]/) || [])[1] || 0);
    if (size > bestSize) {
      best = m[1];
      bestSize = size;
    }
  }
  return best ? best.replace(/&amp;/g, '&') : null;
}

// xVideos watch pages carry the signed CDN mp4 in html5player; when the player
// script is missing, the quality links still hold the same signed URLs.
function extractXvideos(html) {
  const text = String(html || '').replace(/\\\//g, '/');
  const player = text.match(/setVideoUrlHigh\('([^']+)'/) || text.match(/setVideoUrlLow\('([^']+)'/);
  if (player) return player[1];
  let best = null;
  let bestHeight = -1;
  const re = /https:\/\/[^"'\s<>]+?\.mp4\?secure=[^"'\s<>]+/g;
  let hit;
  while ((hit = re.exec(text))) {
    const height = Number((hit[0].match(/video_(\d+)p\.mp4/) || [])[1] || 0);
    if (height > bestHeight) {
      best = hit[0];
      bestHeight = height;
    }
  }
  if (best) return best;
  const hls = text.match(/setVideoHLS\('([^']+)'/);
  return hls ? hls[1] : null;
}

// PornOne watch pages carry the signed CDN mp4 in a <source type="video/mp4"> tag.
function extractPornone(html) {
  const text = String(html || '').replace(/\\\//g, '/');
  const m = text.match(/<source[^>]+src=['"]([^'"]+\.mp4[^'"]*)['"][^>]*>/i)
    || text.match(/"contentUrl"\s*:\s*"([^"]+)"/i);
  return m ? m[1].replace(/&amp;/g, '&') : null;
}

// PornMZ watch pages embed a player-x.php iframe; its base64 q token decodes to a
// query string whose tag param holds the mp4 <source>; fall back to a plain .mp4 link.
function extractPornmz(html) {
  const text = String(html || '').replace(/&amp;/g, '&');
  const frame = text.match(/<iframe[^>]+src="([^"]+player-x\.php[^"]+)"/i);
  if (frame) {
    try {
      const q = new URL(frame[1], 'https://pornmz.com/').searchParams.get('q') || '';
      if (q) {
        const padded = q.replace(/-/g, '+').replace(/_/g, '/');
        const decoded = Buffer.from(padded, 'base64').toString('utf8');
        const tag = new URLSearchParams(decoded).get('tag') || decodeURIComponent(decoded);
        const m = String(tag).match(/<source[^>]+src=["']([^"']+)["']/i);
        if (m && /\.mp4(?:[?#]|$)/i.test(m[1])) return m[1];
      }
    } catch (err) {
      // fall through to a plain .mp4 link
    }
  }
  let m;
  const re = /https?:\/\/[^\s"'<>]+\.mp4[^\s"'<>]*/gi;
  while ((m = re.exec(text))) {
    if (!/project1content\.com/i.test(m[0])) return m[0];
  }
  return null;
}

// SpankBang watch pages carry signed progressive mp4 URLs in stream_data = {...}
// (keys 240p..1080p plus m3u8); pick the best mp4.
function extractSpankbang(html) {
  const text = String(html || '');
  const found = text.match(/stream_data\s*=\s*(\{[^}]*\})/s);
  if (!found) return null;
  const data = found[1];
  for (const q of ['1080p', '720p', '480p', '320p', '240p']) {
    let at = data.indexOf("'" + q + "'");
    if (at < 0) at = data.indexOf('"' + q + '"');
    if (at < 0) continue;
    const tail = data.slice(at + q.length + 2, at + q.length + 502);
    const m = tail.match(/https?:\/\/[^'"\s\]]+/);
    if (m) return m[0];
  }
  return null;
}

// Pornhub watch pages list every stream in flashvars' mediaDefinitions; the progressive
// mp4 URLs are signed and short-lived, so the best quality is read fresh at play time.
function extractPornhub(html) {
  const text = String(html || '').replace(/\\\//g, '/');
  let best = null;
  let bestQ = -1;
  const re = /"format"\s*:\s*"mp4"[^{}]{0,40}?"videoUrl"\s*:\s*"([^"]+)"/g;
  let m;
  while ((m = re.exec(text))) {
    const tail = text.slice(m.index, m.index + 500);
    const q = Number((tail.match(/"quality"\s*:\s*"(\d+)"/) || [])[1] || 0);
    if (q > bestQ) {
      best = m[1].replace(/&amp;/g, '&');
      bestQ = q;
    }
  }
  return best;
}

const resolveCache = new Map(); // slug -> { url, embed, src, at }

async function resolveScene(scene) {
  const cached = resolveCache.get(scene.slug);
  if (cached && Date.now() - cached.at < RESOLVE_TTL_MS) return cached;
  let entry = { url: null, embed: null, src: null, at: Date.now() };
  for (const s of scene.sources) {
    const cfg = SOURCES[s.src];
    if (!cfg) continue;
    const pageUrl = s.page || (cfg.page ? cfg.page(s.id) : '');
    let embed = s.embed || (cfg.embed ? cfg.embed(s.id) : null);
    let url = null;
    try {
      if (cfg.kind === 'hq') {
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/mydaddy\.cc\/video\/([a-f0-9]+)/i);
        if (m) embed = `https://mydaddy.cc/video/${m[1]}/`;
      } else if (cfg.kind === 'ep') {
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractEpornerDload(html);
      } else if (cfg.kind === 'mt') {
        // MegaTube: the player div carries the HD/SD mp4 in data-hd / data-sd.
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/data-hd="(https?:\/\/[^"]+)"/i) || html.match(/data-sd="(https?:\/\/[^"]+)"/i);
        if (m) url = m[1];
      } else if (cfg.kind === 'fv') {
        // FreePornVideos (KVS): the watch page holds the mp4 in a <source> tag.
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/<source[^>]+src=['"](https?:\/\/[^'"]+\.mp4[^'"]*)['"]/i)
          || html.match(/"contentUrl"\s*:\s*"([^"]+)"/i);
        if (m) url = m[1].replace(/\\\//g, '/');
      } else if (cfg.kind === 'hp') {
        // HooPorn: the watch page wraps the vid.hooporn.com player iframe.
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/vid\.hooporn\.com\/video\/(\d+)/i);
        if (m) embed = `https://vid.hooporn.com/video/${m[1]}`;
      } else if (cfg.kind === 'kvs') {
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractKvsVideo(html);
        if (!url && embed) {
          // KVS watch pages sometimes serve the site shell; the embed page carries the same flashvars.
          const embedHtml = await fetchText(embed, cfg.referer);
          url = extractKvsVideo(embedHtml);
        }
      } else if (cfg.kind === 'xv') {
        // xVideos: the watch page's html5player holds the signed CDN mp4 URL.
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractXvideos(html);
      } else if (cfg.kind === 'tn') {
        // TNAFlix: signed mp4 <source> tags; size is the quality height, so take the biggest.
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractTnaflix(html);
      } else if (cfg.kind === 'ph') {
        // Pornhub: mediaDefinitions holds the signed progressive mp4 URL for each quality.
        const html = await fetchText(pageUrl, cfg.referer, PH_MAX_BYTES);
        url = extractPornhub(html);
      } else if (cfg.kind === 'po') {
        // PornOne: the watch page's <source> tag holds the signed mp4 URL.
        const html = await fetchText(pageUrl, cfg.referer, PO_MAX_BYTES);
        url = extractPornone(html);
      } else if (cfg.kind === 'pmz') {
        // PornMZ: the player-x.php iframe token holds the mp4 URL.
        const html = await fetchText(pageUrl, cfg.referer, PMZ_MAX_BYTES);
        url = extractPornmz(html);
      } else if (cfg.kind === 'sb') {
        // SpankBang: stream_data holds the signed mp4 URLs.
        const html = await fetchText(pageUrl, cfg.referer, SB_MAX_BYTES);
        url = extractSpankbang(html);
      }
    } catch (err) {
      console.error(`[resolve] ${scene.slug} (${s.src}): ${err.message}`);
    }
    if (url || embed) {
      entry = { url, embed: embed || null, src: s.src, at: Date.now() };
      break;
    }
  }
  if (entry.url || entry.embed) resolveCache.set(scene.slug, entry);
  return entry;
}

// Follow the tube's redirect chain by hand so the Referer survives to the CDN.
async function followSigned(url, referer, range) {
  const headers = { 'User-Agent': UA, Referer: referer, Accept: '*/*' };
  if (range) headers.Range = range;
  let current = url;
  for (let hop = 0; hop < 4; hop++) {
    let r;
    try {
      r = await fetch(current, { headers, redirect: 'manual', signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
    } catch (err) {
      return fetch(current, { headers, redirect: 'follow', signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
    }
    if (r.status >= 300 && r.status < 400) {
      const loc = r.headers.get('location');
      if (!loc) return r;
      current = new URL(loc, current).href;
      continue;
    }
    return r;
  }
  return fetch(current, { headers, redirect: 'follow', signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
}

async function diagnose(scene) {
  const out = { slug: scene.slug, sources: scene.sources.map((s) => s.src) };
  try {
    const entry = await resolveScene(scene);
    out.resolved = { url: entry.url, embed: entry.embed, src: entry.src };
    if (entry.url) {
      const r = await followSigned(entry.url, SOURCES[entry.src].referer, 'bytes=0-1');
      out.probe = {
        status: r.status,
        type: r.headers.get('content-type'),
        range: r.headers.get('content-range'),
        len: r.headers.get('content-length'),
        location: r.headers.get('location'),
      };
      if (r.body) r.body.cancel().catch(() => {});
    }
  } catch (err) {
    out.error = err && err.message ? err.message : String(err);
  }
  return out;
}

async function handleStream(req, res, scene) {
  const range = req.headers.range || 'bytes=0-';
  const entry = await resolveScene(scene);
  const page = (scene.sources[0] && scene.sources[0].page) || null;
  if (!entry.url) {
    return json(res, 200, {
      ok: false, slug: scene.slug, embed: entry.embed || null, page,
      message: 'No direct stream; use the embedded player or source page.',
    });
  }
  let upstream;
  try {
    upstream = await followSigned(entry.url, SOURCES[entry.src].referer, range);
  } catch (err) {
    console.error(`[stream] ${scene.slug}: ${err.message}`);
    return json(res, 502, { ok: false, slug: scene.slug, embed: entry.embed || null, page, error: err.message });
  }
  if (!upstream.ok || !upstream.body) {
    resolveCache.delete(scene.slug);
    return json(res, 502, { ok: false, slug: scene.slug, embed: entry.embed || null, page, error: `upstream ${upstream.status}` });
  }
  const rawType = (upstream.headers.get('content-type') || 'video/mp4').split(',')[0].trim();
  if (/text\/html/i.test(rawType)) {
    // A redirect target answered with a page, not bytes: drop the cached resolve
    // and let the client fall back to the embed player.
    upstream.body.cancel().catch(() => {});
    resolveCache.delete(scene.slug);
    return json(res, 502, { ok: false, slug: scene.slug, embed: entry.embed || null, page, error: 'upstream returned html' });
  }
  const headers = {
    'Content-Type': rawType === 'application/octet-stream' ? 'video/mp4' : rawType,
    'Accept-Ranges': 'bytes',
    'Cache-Control': 'no-store',
  };
  const cr = upstream.headers.get('content-range');
  const cl = upstream.headers.get('content-length');
  if (cr) headers['Content-Range'] = cr;
  if (cl) headers['Content-Length'] = cl;
  res.writeHead(upstream.status === 206 ? 206 : upstream.status === 200 ? 200 : upstream.status, headers);
  if (req.method === 'HEAD') {
    upstream.body.cancel().catch(() => {});
    return res.end();
  }
  const nodeStream = Readable.fromWeb(upstream.body);
  nodeStream.on('error', () => res.destroy());
  res.on('close', () => nodeStream.destroy());
  nodeStream.pipe(res);
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
};

function serveFile(res, baseDir, relPath) {
  const safe = path.normalize(relPath).replace(/^(\.\.[/\\])+/, '');
  const file = path.join(baseDir, safe);
  if (!file.startsWith(baseDir)) return false;
  let stat;
  try {
    stat = fs.statSync(file);
  } catch {
    return false;
  }
  if (!stat.isFile()) return false;
  const ext = path.extname(file).toLowerCase();
  res.writeHead(200, {
    'Content-Type': MIME[ext] || 'application/octet-stream',
    'Content-Length': stat.size,
    'Cache-Control': ext === '.html' ? 'no-cache' : 'public, max-age=3600',
  });
  fs.createReadStream(file).pipe(res);
  return true;
}

function sceneListView(s) {
  return {
    slug: s.slug, id: s.id, title: s.title, dur: s.dur, durText: s.durText,
    date: s.date, dateText: s.dateText, art: s.art, thumb: s.thumb,
    actors: s.actors, tags: s.tags.slice(0, 12), views: s.views,
    srcNames: s.srcNames,
  };
}

const server = http.createServer(async (req, res) => {
  try {
    await route(req, res);
  } catch (err) {
    console.error(`[http] ${req.method} ${req.url}: ${err && err.stack ? err.stack : err}`);
    if (!res.headersSent) json(res, 500, { error: 'server error' });
    else res.end();
  }
});

async function route(req, res) {
  const urlObj = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const pathname = decodeURIComponent(urlObj.pathname);

  if (req.method !== 'GET' && req.method !== 'HEAD') {
    return json(res, 405, { error: 'method not allowed' });
  }

  if (pathname === '/api/scenes') {
    const q = (urlObj.searchParams.get('q') || '').toLowerCase().trim();
    const tag = urlObj.searchParams.get('tag') || '';
    const model = urlObj.searchParams.get('model') || '';
    let list = catalogue.scenes;
    if (tag) list = list.filter((s) => s.tags.some((t) => slugify(t) === tag));
    if (model) list = list.filter((s) => s.actors.some((a) => a.slug === model));
    if (q) {
      list = list.filter((s) => s.title.toLowerCase().includes(q)
        || s.actors.some((a) => a.name.toLowerCase().includes(q)));
    }
    return json(res, 200, {
      count: list.length,
      total: catalogue.scenes.length,
      models: catalogue.models,
      tags: catalogue.tags,
      scenes: list.map(sceneListView),
    });
  }

  const apiScene = pathname.match(/^\/api\/(scene|stream|embed|diag)\/([a-z0-9-]+)$/);
  if (apiScene) {
    const [, kind, slug] = apiScene;
    const scene = catalogue.bySlug.get(slug);
    if (!scene) return json(res, 404, { error: 'scene not found' });
    if (kind === 'diag') return json(res, 200, await diagnose(scene));
    if (kind === 'scene') {
      const tags = new Set(scene.tags.map(slugify));
      const actors = new Set(scene.actors.map((a) => a.slug));
      const similar = catalogue.scenes
        .filter((s) => s.slug !== scene.slug)
        .map((s) => ({
          s,
          score: s.tags.reduce((n, t) => n + (tags.has(slugify(t)) ? 1 : 0), 0)
            + s.actors.reduce((n, a) => n + (actors.has(a.slug) ? 2 : 0), 0),
        }))
        .sort((a, b) => b.score - a.score || b.s.dur - a.s.dur)
        .slice(0, 12)
        .map((x) => sceneListView(x.s));
      return json(res, 200, {
        scene: {
          ...sceneListView(scene),
          desc: scene.desc,
          sources: scene.sources.map((s) => ({
            src: s.src, name: SOURCES[s.src].name, dur: s.dur || 0,
            page: s.page || '', embed: s.embed || '',
          })),
        },
        similar,
      });
    }
    if (kind === 'embed') {
      const entry = await resolveScene(scene);
      return json(res, 200, { embed: entry.embed || null, page: (scene.sources[0] || {}).page || null });
    }
    return handleStream(req, res, scene);
  }

  if (pathname.startsWith('/assets/')) {
    if (serveFile(res, ASSETS_DIR, pathname.slice('/assets/'.length))) return;
    return json(res, 404, { error: 'not found' });
  }

  // Everything else is the SPA shell (client-side routes: /, /videos, /videos/:slug, …).
  if (pathname !== '/' && serveFile(res, PUBLIC_DIR, pathname.slice(1))) return;
  if (serveFile(res, PUBLIC_DIR, 'index.html')) return;
  json(res, 404, { error: 'not built' });
}

server.listen(PORT, HOST, () => {
  console.log(`[assparade] listening on ${HOST}:${PORT}`);
});

process.on('SIGTERM', () => {
  // Ordered teardown: stop accepting, then exit once sockets drain.
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 5000).unref();
});
