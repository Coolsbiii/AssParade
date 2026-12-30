"""freepornvideos.xxx — KVS tube with an Ass Parade studio channel listing full scenes
('Ganzes Video') plus a per-performer search that pages by path (/de/search/<slug>/2/);
the watch page carries the mp4 in a <source> tag and a /de/embed/<id>."""
import re

import util
from hosts import listing

SITE = "https://www.freepornvideos.xxx"
BASE = SITE + "/de/sites/ass-parade/"
VIDEO_RE = re.compile(r'href="(?:https?://www\.freepornvideos\.xxx)?(/de/videos/(\d+)/[^"]+)"')
MAX_PAGES = 4             # the channel paged only to page 2 in probes; ceiling keeps the walk short
WANTS_NAMES = True
NAME_WORKERS = 4
NAME_PAGES = 2            # her search page + page 2 (each returns a fresh 24 cards)


def scrape(names=()):
    out, seen = [], set()
    for href, dur in listing.crawl(BASE, VIDEO_RE, max_pages=MAX_PAGES):
        _take(out, seen, href, dur)
    _name_sweep(out, seen, names)
    return out


def _name_sweep(out, seen, names):
    def query(name):
        slug = util.slugify(name)
        if not slug:
            return []
        items, base = [], f"{SITE}/de/search/{slug}/"
        for page in range(1, NAME_PAGES + 1):
            url = base if page == 1 else f"{base}{page}/"
            try:
                more = listing.one_page(url, VIDEO_RE)
            except Exception:  # noqa: BLE001 - a missing page just ends the walk
                break
            if not more:
                break
            items.extend(more)
        return items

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
        "host": "freepornvideos.xxx",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/de/embed/{vid}",
        "direct": True,
        "query": query,
    }
