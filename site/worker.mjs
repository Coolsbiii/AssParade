// Cloudflare Worker port of server.js — the same site, API and stream resolver
// without a Node server or local filesystem. The catalogue is read from the repo's
// data/scenes.json on GitHub (public), so the weekly data commit shows up here
// without a redeploy; static files come from env.ASSETS.

const DATA_URL = 'https://raw.githubusercontent.com/Coolsbiii/AssParade/main/data/scenes.json';
const CATALOGUE_TTL_MS = 60 * 1000; // pick up a new data commit within a minute
const MIN_SECONDS = 1200;
const MAX_UPSTREAM_BYTES = 256 * 1024;
const PH_MAX_BYTES = 2 * 1024 * 1024;
const PO_MAX_BYTES = 1024 * 1024;
const PMZ_MAX_BYTES = 1024 * 1024;
const SB_MAX_BYTES = 2 * 1024 * 1024;
const FETCH_TIMEOUT_MS = 8000;
const RESOLVE_TTL_MS = 5 * 60 * 1000;
const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36';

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
    embed: () => null,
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
    page: null, embed: null,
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
    page: null, embed: null,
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
    page: null, embed: null,
  },
  pmz: {
    name: 'PornMZ', referer: 'https://pornmz.com/', kind: 'pmz',
    page: null, embed: null,
  },
  sb: {
    name: 'SpankBang', referer: 'https://spankbang.com/', kind: 'sb',
    page: null, embed: null,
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

function buildCatalogue(parsed) {
  const scenes = [];
  const bySlug = new Map();
  for (const raw of (parsed && parsed.scenes) || []) {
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

let catalogueCache = { cat: null, at: 0 };

async function getCatalogue() {
  const now = Date.now();
  if (catalogueCache.cat && now - catalogueCache.at < CATALOGUE_TTL_MS) return catalogueCache.cat;
  try {
    const minute = Math.floor(now / CATALOGUE_TTL_MS);
    const r = await fetch(`${DATA_URL}?v=${minute}`, {
      headers: { 'User-Agent': UA, Accept: 'application/json' },
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
    });
    if (!r.ok) throw new Error(`data ${r.status}`);
    const cat = buildCatalogue(await r.json());
    catalogueCache = { cat, at: now };
    return cat;
  } catch (err) {
    console.error(`[catalogue] ${err && err.message ? err.message : err}`);
    return catalogueCache.cat || emptyCatalogue();
  }
}

function json(status, body) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
    },
  });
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
      break;
    }
    chunks.push(value);
  }
  const keep = Math.min(total, maxBytes);
  const buf = new Uint8Array(keep);
  let off = 0;
  for (const chunk of chunks) {
    const take = Math.min(chunk.length, keep - off);
    buf.set(take === chunk.length ? chunk : chunk.subarray(0, take), off);
    off += take;
    if (off >= keep) break;
  }
  return new TextDecoder().decode(buf.subarray(0, off));
}

function isVideoUrl(u) {
  return /^https?:\/\//i.test(u) || u.startsWith('//');
}

function isFileUrl(u) {
  return /\/get_file\//i.test(u) || /\.mp4(\?|$)/i.test(u) || /\.m3u8(\?|$)/i.test(u);
}

function absolutise(u) {
  return u.startsWith('//') ? `https:${u}` : u;
}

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

function extractEpornerDload(html) {
  const linkRe = /(?:https?:\/\/(?:www\.)?eporner\.com)?(\/dload\/[A-Za-z0-9]+\/\d+\/\d+-\d+p)(-av1)?\.mp4/g;
  const found = new Map();
  let m;
  while ((m = linkRe.exec(html))) {
    if (m[2]) continue;
    const q = Number(m[1].match(/-(\d+)p$/)[1]);
    if (!found.has(q)) found.set(q, `https://www.eporner.com${m[1]}.mp4`);
  }
  for (const q of [1080, 720, 480, 360, 240]) if (found.has(q)) return found.get(q);
  return found.size ? [...found.values()][0] : null;
}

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

function extractPornone(html) {
  const text = String(html || '').replace(/\\\//g, '/');
  const m = text.match(/<source[^>]+src=['"]([^'"]+\.mp4[^'"]*)['"][^>]*>/i)
    || text.match(/"contentUrl"\s*:\s*"([^"]+)"/i);
  return m ? m[1].replace(/&amp;/g, '&') : null;
}

function decodeBase64Utf8(s) {
  const padded = s + '='.repeat((4 - (s.length % 4)) % 4);
  const bin = atob(padded);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

function extractPornmz(html) {
  const text = String(html || '').replace(/&amp;/g, '&');
  const frame = text.match(/<iframe[^>]+src="([^"]+player-x\.php[^"]+)"/i);
  if (frame) {
    try {
      const q = new URL(frame[1], 'https://pornmz.com/').searchParams.get('q') || '';
      if (q) {
        const padded = q.replace(/-/g, '+').replace(/_/g, '/');
        const decoded = decodeBase64Utf8(padded);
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

const resolveCache = new Map();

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
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/data-hd="(https?:\/\/[^"]+)"/i) || html.match(/data-sd="(https?:\/\/[^"]+)"/i);
        if (m) url = m[1];
      } else if (cfg.kind === 'fv') {
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/<source[^>]+src=['"](https?:\/\/[^'"]+\.mp4[^'"]*)['"]/i)
          || html.match(/"contentUrl"\s*:\s*"([^"]+)"/i);
        if (m) url = m[1].replace(/\\\//g, '/');
      } else if (cfg.kind === 'hp') {
        const html = await fetchText(pageUrl, cfg.referer);
        const m = html.match(/vid\.hooporn\.com\/video\/(\d+)/i);
        if (m) embed = `https://vid.hooporn.com/video/${m[1]}`;
      } else if (cfg.kind === 'kvs') {
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractKvsVideo(html);
        if (!url && embed) {
          const embedHtml = await fetchText(embed, cfg.referer);
          url = extractKvsVideo(embedHtml);
        }
      } else if (cfg.kind === 'xv') {
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractXvideos(html);
      } else if (cfg.kind === 'tn') {
        const html = await fetchText(pageUrl, cfg.referer);
        url = extractTnaflix(html);
      } else if (cfg.kind === 'ph') {
        const html = await fetchText(pageUrl, cfg.referer, PH_MAX_BYTES);
        url = extractPornhub(html);
      } else if (cfg.kind === 'po') {
        const html = await fetchText(pageUrl, cfg.referer, PO_MAX_BYTES);
        url = extractPornone(html);
      } else if (cfg.kind === 'pmz') {
        const html = await fetchText(pageUrl, cfg.referer, PMZ_MAX_BYTES);
        url = extractPornmz(html);
      } else if (cfg.kind === 'sb') {
        const html = await fetchText(pageUrl, cfg.referer, SB_MAX_BYTES);
        url = extractSpankbang(html);
      }
    } catch (err) {
      console.error(`[resolve] ${scene.slug} (${s.src}): ${err && err.message ? err.message : err}`);
    }
    if (url || embed) {
      entry = { url, embed: embed || null, src: s.src, at: Date.now() };
      break;
    }
  }
  if (entry.url || entry.embed) resolveCache.set(scene.slug, entry);
  return entry;
}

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

async function handleStream(request, scene) {
  const range = request.headers.get('range') || 'bytes=0-';
  const entry = await resolveScene(scene);
  const page = (scene.sources[0] && scene.sources[0].page) || null;
  if (!entry.url) {
    return json(200, {
      ok: false, slug: scene.slug, embed: entry.embed || null, page,
      message: 'No direct stream; use the embedded player or source page.',
    });
  }
  let upstream;
  try {
    upstream = await followSigned(entry.url, SOURCES[entry.src].referer, range);
  } catch (err) {
    return json(502, {
      ok: false, slug: scene.slug, embed: entry.embed || null, page,
      error: err && err.message ? err.message : String(err),
    });
  }
  if (!upstream.ok || !upstream.body) {
    resolveCache.delete(scene.slug);
    return json(502, { ok: false, slug: scene.slug, embed: entry.embed || null, page, error: `upstream ${upstream.status}` });
  }
  const rawType = (upstream.headers.get('content-type') || 'video/mp4').split(',')[0].trim();
  if (/text\/html/i.test(rawType)) {
    upstream.body.cancel().catch(() => {});
    resolveCache.delete(scene.slug);
    return json(502, { ok: false, slug: scene.slug, embed: entry.embed || null, page, error: 'upstream returned html' });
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
  const status = upstream.status === 206 ? 206 : upstream.status === 200 ? 200 : upstream.status;
  if (request.method === 'HEAD') {
    upstream.body.cancel().catch(() => {});
    return new Response(null, { status, headers });
  }
  return new Response(upstream.body, { status, headers });
}

function sceneListView(s) {
  return {
    slug: s.slug, id: s.id, title: s.title, dur: s.dur, durText: s.durText,
    date: s.date, dateText: s.dateText, art: s.art, thumb: s.thumb,
    actors: s.actors, tags: s.tags.slice(0, 12), views: s.views,
    srcNames: s.srcNames,
  };
}

async function serveAsset(request, env, url, pathname) {
  const res = await env.ASSETS.fetch(request);
  if (res.status !== 404 || pathname.startsWith('/assets/') || request.method !== 'GET') return res;
  // SPA routes: everything else is the shell.
  const shell = await env.ASSETS.fetch(new Request(new URL('/', url).href, { method: 'GET' }));
  return shell.status === 404 ? res : shell;
}

export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);
      let pathname;
      try {
        pathname = decodeURIComponent(url.pathname);
      } catch (err) {
        pathname = url.pathname;
      }
      if (request.method !== 'GET' && request.method !== 'HEAD') {
        return json(405, { error: 'method not allowed' });
      }

      if (pathname === '/api/scenes') {
        const cat = await getCatalogue();
        const q = (url.searchParams.get('q') || '').toLowerCase().trim();
        const tag = url.searchParams.get('tag') || '';
        const model = url.searchParams.get('model') || '';
        let list = cat.scenes;
        if (tag) list = list.filter((s) => s.tags.some((t) => slugify(t) === tag));
        if (model) list = list.filter((s) => s.actors.some((a) => a.slug === model));
        if (q) {
          list = list.filter((s) => s.title.toLowerCase().includes(q)
            || s.actors.some((a) => a.name.toLowerCase().includes(q)));
        }
        return json(200, {
          count: list.length,
          total: cat.scenes.length,
          models: cat.models,
          tags: cat.tags,
          scenes: list.map(sceneListView),
        });
      }

      const apiScene = pathname.match(/^\/api\/(scene|stream|embed|diag)\/([a-z0-9-]+)$/);
      if (apiScene) {
        const [, kind, slug] = apiScene;
        const cat = await getCatalogue();
        const scene = cat.bySlug.get(slug);
        if (!scene) return json(404, { error: 'scene not found' });
        if (kind === 'diag') return json(200, await diagnose(scene));
        if (kind === 'scene') {
          const tags = new Set(scene.tags.map(slugify));
          const actors = new Set(scene.actors.map((a) => a.slug));
          const similar = cat.scenes
            .filter((s) => s.slug !== scene.slug)
            .map((s) => ({
              s,
              score: s.tags.reduce((n, t) => n + (tags.has(slugify(t)) ? 1 : 0), 0)
                + s.actors.reduce((n, a) => n + (actors.has(a.slug) ? 2 : 0), 0),
            }))
            .sort((a, b) => b.score - a.score || b.s.dur - a.s.dur)
            .slice(0, 12)
            .map((x) => sceneListView(x.s));
          return json(200, {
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
          return json(200, { embed: entry.embed || null, page: (scene.sources[0] || {}).page || null });
        }
        return handleStream(request, scene);
      }

      if (!env || !env.ASSETS) return json(404, { error: 'not built' });
      const res = await serveAsset(request, env, url, pathname);
      if (pathname.startsWith('/assets/') && res.status === 404) {
        return json(404, { error: 'not found' });
      }
      return res;
    } catch (err) {
      console.error(`[http] ${err && err.stack ? err.stack : err}`);
      return json(500, { error: 'server error' });
    }
  },
};
