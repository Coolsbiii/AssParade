"""assparade.com's own catalogue: the tour API behind the client-rendered /videos list.

The site pages are app shells; every scene card comes from site-api.project1service.com
and the API wants the page's `Instance` JWT (window.one_core.fingerprint.jwt on any
assparade.com page, short-lived — harvested fresh each run). Paged 48 at a time from
offset 0 to meta.total with a hard page ceiling. If the API refuses, the scene sitemaps
carry URL/title/date/poster/description but no runtime or cast, and the run says so.

The API also carries each scene's own runtime: videos.mediabook.length (seconds) is the
studio runtime; the mediabook mp4 itself is only a 20-second trailer, so nothing is
streamed from it — the runtime is what lets a full-length host copy be confirmed.
"""
import html as html_mod
import json
import os
import re
import xml.etree.ElementTree as ET

import net
import util

SITE = "https://www.assparade.com"
BOOT = SITE + "/videos"
API = "https://site-api.project1service.com/v2/releases"
PAGE_SIZE = 48          # the API rejects limit >= 200; 48 verified working
MAX_PAGES = 40          # 1097 scenes / 48 = 23 pages; ceiling so a bad total cannot loop forever
SITEMAPS = SITE + "/sitemaps.xml"
JWT_RES = (
    re.compile(r'"jwt"\s*:\s*"(eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)"'),
    re.compile(r'(eyJ[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{12,})'),
)
TAG_RE = re.compile(r"<[^>]+>")
DESC_CAP = 1600


def scrape():
    """(scenes, notes) — API first, then the last good data/catalog.json, then the sitemaps."""
    try:
        return _api()
    except Exception as err:  # noqa: BLE001 - the API refusing falls back to the cache
        api_err = str(err)
    cached = _cached()
    if cached:
        return cached, {"source": "cache", "scenes": len(cached), "api_error": api_err}
    try:
        scenes = _sitemap()
    except Exception as err:  # noqa: BLE001
        return [], {"error": f"api: {api_err}; sitemap: {err}"}
    return scenes, {"source": "sitemap", "scenes": len(scenes), "api_error": api_err}


def _cached():
    """The previous run's full catalogue (data/catalog.json), kept in git so one bad
    fetch never costs the studio metadata (runtime, cast) the matching depends on."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "catalog.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except Exception:  # noqa: BLE001 - no cache yet is just the normal first run
        return []
    scenes = payload.get("scenes") if isinstance(payload, dict) else None
    return scenes if isinstance(scenes, list) and scenes else []


def _api():
    jwt = _boot_jwt()
    if not jwt:
        raise RuntimeError("no Instance token on the page")
    scenes, total, pages = [], 0, 0
    while pages < MAX_PAGES:
        url = (f"{API}?adaptiveStreamingOnly=false&orderBy=-dateReleased&type=scene"
               f"&limit={PAGE_SIZE}&offset={pages * PAGE_SIZE}")
        payload = json.loads(net.fetch(url, referer=SITE + "/",
                                       extra={"Instance": jwt, "Accept": "application/json"}))
        total = int((payload.get("meta") or {}).get("total") or 0)
        rows = payload.get("result") or []
        for rec in rows:
            scene = _scene(rec)
            if scene:
                scenes.append(scene)
        pages += 1
        if not rows or len(scenes) >= total:
            break
    if not scenes:
        raise RuntimeError("api returned no scenes")
    return _finish(scenes), {"source": "api", "total": total, "scenes": len(scenes), "pages": pages}


def _boot_jwt():
    """Any assparade.com page carries the Instance token; try the listing, then the root."""
    last = None
    for url in (BOOT, SITE + "/", SITE + "/girls", BOOT + "/page/2"):
        try:
            jwt = _jwt(net.fetch(url))
            if jwt:
                return jwt
        except Exception as err:  # noqa: BLE001 - one blocked URL leaves the others to try
            last = err
    if last:
        raise last
    return ""


def _jwt(markup):
    for pattern in JWT_RES:
        found = pattern.search(markup or "")
        if found:
            return found.group(1)
    return ""


def _scene(rec):
    if not rec or rec.get("type") not in (None, "scene"):
        return None
    title = _clean(rec.get("title") or "")
    if not title:
        return None
    mb = (rec.get("videos") or {}).get("mediabook") or {}
    actors = [
        {"id": a.get("id"), "name": _clean(a.get("name") or ""), "gender": a.get("gender") or ""}
        for a in (rec.get("actors") or []) if _clean(a.get("name") or "")
    ]
    return {
        "id": rec.get("id"),
        "title": title,
        "date": (rec.get("dateReleased") or "")[:10],
        "dur": int(mb.get("length") or 0),
        "desc": _clean(rec.get("description") or "")[:DESC_CAP],
        "art": _image(rec, ("xl", "lg", "md", "sm")),
        "thumb": _image(rec, ("md", "sm", "lg")),
        "actors": actors,
        "tags": [t.get("name") for t in (rec.get("tags") or []) if t.get("name")],
        "views": int((rec.get("stats") or {}).get("views") or 0),
    }


def _image(rec, sizes):
    """First CDN image URL of the best available size, found by walking the images block."""
    found = {}

    def walk(node, size):
        if isinstance(node, dict):
            urls = node.get("urls") if isinstance(node.get("urls"), dict) else None
            if urls is not None:
                url = urls.get("webp") or urls.get("default") or node.get("url")
                if isinstance(url, str) and url.startswith("http") and size:
                    found.setdefault(size, url)
                return
            for key, value in node.items():
                walk(value, key if key in ("xl", "lg", "md", "sm", "xs") else size)
        elif isinstance(node, list):
            for value in node:
                walk(value, size)

    walk(rec.get("images") or {}, None)
    for size in sizes:
        if size in found:
            return found[size]
    return next(iter(found.values()), "")


def _finish(scenes):
    """Unique by id, slug assigned from the title (server adds -<id> when two collide)."""
    out, seen_ids, used = [], set(), set()
    for scene in scenes:
        if not scene.get("id") or scene["id"] in seen_ids:
            continue
        seen_ids.add(scene["id"])
        slug = util.slugify(scene["title"]) or f"scene-{scene['id']}"
        if slug in used:
            slug = f"{slug}-{scene['id']}"
        used.add(slug)
        scene["slug"] = slug
        out.append(scene)
    out.sort(key=lambda item: (item.get("date", ""), item.get("id") or 0), reverse=True)
    return out


def _sitemap():
    """Fallback: scenes_sitemap{n}.xml from the sitemap index — no runtime, no cast."""
    root = ET.fromstring(net.fetch(SITEMAPS))
    chunks = [n.text.strip() for n in root.iter()
              if n.tag.endswith("loc") and n.text and "scenes_sitemap" in n.text]
    scenes, seen = [], set()
    for chunk in sorted(set(chunks)):
        try:
            doc = ET.fromstring(net.fetch(chunk))
        except Exception:  # noqa: BLE001 - an empty chunk (scenes_sitemap3) just ends
            continue
        for node in doc.iter():
            if not node.tag.endswith("url"):
                continue
            entry = _sitemap_entry(node)
            if entry and entry["id"] not in seen:
                seen.add(entry["id"])
                scenes.append(entry)
    return _finish(scenes)


def _sitemap_entry(node):
    fields = {}
    for child in node.iter():
        name = child.tag.rsplit("}", 1)[-1]
        if child.text and name in ("loc", "lastmod", "thumbnail_loc", "title",
                                   "description", "publication_date", "view_count"):
            fields.setdefault(name, child.text.strip())
    loc = fields.get("loc", "")
    vid = re.search(r"/video/(\d+)/", loc)
    if not vid:
        return None
    title = re.sub(r"^bangbros\s*-\s*", "", fields.get("title", ""), flags=re.I) or loc
    return {
        "id": int(vid.group(1)),
        "title": _clean(title),
        "date": (fields.get("publication_date") or fields.get("lastmod") or "")[:10],
        "dur": 0,
        "desc": _clean(fields.get("description", ""))[:DESC_CAP],
        "art": fields.get("thumbnail_loc", ""),
        "thumb": fields.get("thumbnail_loc", ""),
        "actors": [],
        "tags": [],
        "views": int(fields.get("view_count") or 0),
        "url": loc,
    }


def _clean(raw):
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", html_mod.unescape(raw or ""))).strip()
