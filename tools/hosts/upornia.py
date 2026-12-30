"""upornia.com — porntrex's sister tube (same cdntrex player); one search page per
AssParade performer plus the AssParade keyword search."""
import re
import urllib.parse

import util
from hosts import listing

SITE = "https://www.upornia.com"
KEYWORD_URL = SITE + "/search/1/?s=assparade"
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?upornia\.com)?(/videos/(\d+)/[^"]+)"')
WANTS_NAMES = True
NAME_WORKERS = 4


def scrape(names=()):
    out, seen = [], set()
    try:
        for href, dur in listing.one_page(KEYWORD_URL, VIDEO_RE):
            _take(out, seen, href, dur)
    except Exception:  # noqa: BLE001 - the keyword page dying leaves the sweeps to run
        pass
    _name_sweep(out, seen, names)
    return out


def _name_sweep(out, seen, names):
    def query(name):
        try:
            return listing.one_page(f"{SITE}/search/1/?s={urllib.parse.quote_plus(name)}", VIDEO_RE)
        except Exception:  # noqa: BLE001 - one empty search is not a dead host
            return []

    for name, items in zip(names, util.pool_map_safe(query, names, workers=NAME_WORKERS)):
        if not isinstance(items, list):
            continue
        for href, dur in items:
            _take(out, seen, href, dur, name)


def _take(out, seen, href, dur, query=""):
    url = href if href.startswith("http") else SITE + href
    if url in seen:
        return
    seen.add(url)
    out.append(entry(url, dur, query))


def entry(url, dur, query=""):
    vid = re.search(r"/videos/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "upornia.com",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/embed/{vid}/",
        "direct": True,
        "query": query,
    }
