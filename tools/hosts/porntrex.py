"""porntrex.com — AssParade search (30+ min filter) + both tags, then one search per
AssParade performer: the kt_player embed is the player, embeds at /embed/<id>."""
import re

import util
from hosts import listing

SITE = "https://www.porntrex.com"
BASES = (
    SITE + "/search/assparade/thirty-all-min/",
    SITE + "/search/assparade/",
    SITE + "/search/assparade/latest-updates/",
    SITE + "/search/assparade/longest/",
    SITE + "/tags/ass-parade/",
    SITE + "/tags/assparade/",
)
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?porntrex\.com)?(/video/(\d+)/[^"]+)"')
WANTS_NAMES = True
NAME_WORKERS = 4
NAME_PAGES = 3           # path pages /search/<slug>/N/ each return a fresh set (74-83 new cards)


def scrape(names=()):
    out, seen = [], set()
    for base in BASES:
        for href, dur in listing.crawl(base, VIDEO_RE):
            _take(out, seen, href, dur)
    _name_sweep(out, seen, names)
    return out


def _name_sweep(out, seen, names):
    """Search pages per performer (deepest NAME_PAGES); the search word rides along as the hint."""
    def query(name):
        slug = util.slugify(name)
        if not slug:
            return []
        items, base = [], f"{SITE}/search/{slug}/"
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
    vid = re.search(r"/video/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "porntrex.com",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/embed/{vid}",
        "direct": True,
        "query": query,
    }
