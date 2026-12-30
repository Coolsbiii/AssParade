"""eporner.com — the free API (keyword search), the two AssParade tag pages, and
one API query per AssParade performer (their uploads are often titled by name only;
the runtime match is what confirms them)."""
import json
import re

import net
import util
from hosts import listing

SITE = "https://www.eporner.com"
API = SITE + "/api/v2/video/search/"
API_QUERIES = ("assparade", "ass parade")
API_PER_PAGE = 100
API_MAX_PAGES = 10
TAG_BASES = (SITE + "/tag/ass-parade/", SITE + "/tag/assparade/")
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?eporner\.com)?(/video-([A-Za-z0-9]+)/[^"]*)"')
WANTS_NAMES = True
NAME_WORKERS = 4
NAME_PAGES = 2            # a full first page (100 longest) means more pages exist for her


def scrape(names=()):
    out, seen, api_ok = _api_entries()
    _tag_entries(out, seen)
    if names and api_ok:
        _name_entries(names, out, seen)
    return out


def _tag_entries(out, seen):
    for base in TAG_BASES:
        for href, dur in listing.crawl(base, VIDEO_RE):
            url = href if href.startswith("http") else SITE + href
            found = re.search(r"video-([A-Za-z0-9]+)/", url)
            if not found:
                continue
            vid = found.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            slug = url.split(f"video-{vid}/", 1)[-1].strip("/") or vid
            out.append(entry(vid, slug.replace("-", " "), dur, url))


def _name_entries(names, out, seen):
    """Performer searches: one API call each, pooled and bounded; failures are silent."""
    def query(name):
        items = []
        for page in range(1, NAME_PAGES + 1):
            url = (f"{API}?query={name.replace(' ', '+')}&per_page={API_PER_PAGE}"
                   f"&page={page}&order=longest&format=json")
            try:
                payload = json.loads(net.fetch(url))
            except Exception:  # noqa: BLE001 - one bad query is not a dead host
                break
            videos = payload.get("videos") or []
            items.extend(videos)
            if len(videos) < API_PER_PAGE:
                break
        return items

    for name, videos in zip(names, util.pool_map_safe(query, names, workers=NAME_WORKERS)):
        if not isinstance(videos, list):
            continue
        for video in videos:
            vid = str(video.get("id") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            out.append({
                "host": "eporner.com",
                "title": video.get("title") or vid,
                "dur": int(video.get("length_sec") or 0),
                "page": video.get("url") or f"{SITE}/video-{vid}/",
                "embed": video.get("embed") or f"{SITE}/embed/{vid}/",
                "direct": True,
                "query": name,
            })


def _api_entries():
    out, seen, api_ok = [], set(), False
    for query in API_QUERIES:
        for page in range(1, API_MAX_PAGES + 1):
            url = (f"{API}?query={query.replace(' ', '+')}&per_page={API_PER_PAGE}"
                   f"&page={page}&order=longest&format=json")
            try:
                payload = json.loads(net.fetch(url))
            except Exception:  # noqa: BLE001 - a dead API leaves the tag walk to cover the host
                break
            api_ok = True
            fresh = 0
            for video in payload.get("videos") or []:
                vid = str(video.get("id") or "")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                fresh += 1
                out.append({
                    "host": "eporner.com",
                    "title": video.get("title") or vid,
                    "dur": int(video.get("length_sec") or 0),
                    "page": video.get("url") or f"{SITE}/video-{vid}/",
                    "embed": video.get("embed") or f"{SITE}/embed/{vid}/",
                    "direct": True,
                })
            if not fresh or page >= int(payload.get("total_pages") or 1):
                break
    return out, seen, api_ok


def entry(vid, title, dur, page):
    return {
        "host": "eporner.com",
        "title": title,
        "dur": dur,
        "page": page,
        "embed": f"{SITE}/embed/{vid}/",
        "direct": True,
    }
