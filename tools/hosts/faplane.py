"""faplane.com — AssParade search with the 30+ min filter, then one search per performer;
/video/<id>/<slug>/ pages."""
import re
import urllib.parse

import util
from hosts import listing

SITE = "https://faplane.com"
BASES = (
    SITE + "/search?q=assparade&duration=long",
    SITE + "/search?q=ass+parade&duration=long",
    SITE + "/category/assparade",
)
VIDEO_RE = re.compile(r'href="(?:https://faplane\.com)?(/video/(\d+)/[^"]+)"')
HASH_TAIL = re.compile(r"-[0-9a-f]{8}$")
WANTS_NAMES = True
NAME_WORKERS = 4


def scrape(names=()):
    out, seen = [], set()
    for base in BASES:
        for href, dur in listing.crawl(base, VIDEO_RE):
            _take(out, seen, href, dur)
    _name_sweep(out, seen, names)
    return out


def _name_sweep(out, seen, names):
    def query(name):
        q = urllib.parse.quote_plus(name)
        try:
            return listing.one_page(f"{SITE}/search?q={q}&duration=long", VIDEO_RE)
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
    vid = re.search(r"/video/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    title = HASH_TAIL.sub("", slug).replace("-", " ")
    return {
        "host": "faplane.com",
        "title": title,
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/embed/{vid}/",
        "direct": True,
        "query": query,
    }
