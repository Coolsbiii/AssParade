"""megatube.xxx — the classic BangBros/AssParade archive; the watch page hands out a
data-hd mp4 (data-sd when HD is missing). Cards print '52m:19s'; a hidden span prints
the trailer time first, so the longest value in the card window is the scene runtime."""
import re

import net
import util
from hosts import listing

SITE = "https://www.megatube.xxx"
KEYWORD_URL = SITE + "/search/assparade/"
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?megatube\.xxx)?(/videos/(\d+)/[^"]+)"')
DUR_RE = re.compile(r"(?<!\d)(\d{1,3})m:(\d{2})s")
WANTS_NAMES = True
NAME_WORKERS = 4


def scrape(names=()):
    out, seen = [], set()
    try:
        _take_page(KEYWORD_URL, out, seen)
    except Exception:  # noqa: BLE001 - the keyword page dying leaves the sweeps to run
        pass
    def query(name):
        slug = util.slugify(name)
        if not slug:
            return []
        try:
            return _items(net.fetch(f"{SITE}/search/{slug}/"))
        except Exception:  # noqa: BLE001 - one empty search is not a dead host
            return []

    for name, items in zip(names, util.pool_map_safe(query, names, workers=NAME_WORKERS)):
        if not isinstance(items, list):
            continue
        for href, dur in items:
            _take(out, seen, href, dur, name)
    return out


def _take_page(base, out, seen):
    for href, dur in _items(net.fetch(base)):
        _take(out, seen, href, dur)


def _items(html):
    out = []
    for href, window in listing.cards(html, VIDEO_RE):
        out.append((href, _longest_duration(window)))
    return out


def _longest_duration(window):
    times = [int(m) * 60 + int(s) for m, s in DUR_RE.findall(window or "")]
    return max(times) if times else 0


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
        "host": "megatube.xxx",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": "",
        "direct": True,
        "query": query,
    }
