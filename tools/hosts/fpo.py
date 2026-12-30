"""fpo.xxx — AssParade search, then one search per performer; kt_player embeds at /embed/<id>."""
import re

import util
from hosts import listing

SITE = "https://www.fpo.xxx"
BASES = (SITE + "/search/assparade/", SITE + "/search/ass-parade/")
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?fpo\.xxx)?(/video/(\d+)/[^"]+)"')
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
        slug = util.slugify(name)
        if not slug:
            return []
        try:
            return listing.one_page(f"{SITE}/search/{slug}/", VIDEO_RE)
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
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "host": "fpo.xxx",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url.rstrip("/") + "/",
        "embed": f"{SITE}/embed/{vid}",
        "direct": True,
        "query": query,
    }
