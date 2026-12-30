"""txxx.com — KVS tube; the s-parameter search is the only keyword route
(\u201c/search/<page>/?s=<q>&type=all&duration=all\u201d) and its watch pages carry the usual
kt_player flashvars (the mp4 lives in /get_file/<n>/..._hq.mp4...)."""
import re
import urllib.parse

import util
from hosts import listing

SITE = "https://txxx.com"
KEYWORD_URL = SITE + "/search/1/?s=assparade&type=all&duration=all"
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?txxx\.com)?(/videos/(\d+)/[^"]+)"')
WANTS_NAMES = True
NAME_WORKERS = 4
NAME_PAGES = 1            # txxx answers one page per query fast; one page is the budgeted sweep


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
        q = urllib.parse.quote_plus(name)
        items = []
        for page in range(1, NAME_PAGES + 1):
            try:
                more = listing.one_page(
                    f"{SITE}/search/{page}/?s={q}&type=all&duration=all", VIDEO_RE)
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
        "host": "txxx.com",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url.rstrip("/") + "/",
        "embed": f"{SITE}/embed/{vid}/",
        "direct": True,
        "query": query,
    }
