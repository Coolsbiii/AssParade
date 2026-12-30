"""megatube.xxx — the classic BangBros/AssParade archive; the watch page hands out a
data-hd mp4 (data-sd when HD is missing). Listings are 60 cards and the pager is
AJAX-only: ?mode=async&function=get_block&block_id=list_videos_videos_list_search_result
&q=assparade&from_videos=NN (page 1 is the plain URL; NN=02 is page 2). Performer pages
live at /<slug>.pornstar and page the same way (block_id=list_videos_common_videos_list
&from=NN). Cards print '52m:19s'; a hidden span prints the trailer time first, so the
longest value in the card window is the scene runtime."""
import re

import net
import util
from hosts import listing

SITE = "https://www.megatube.xxx"
SEARCH_URL = SITE + "/search/assparade/"
SEARCH_AJAX = (SITE + "/search/assparade/?mode=async&function=get_block&block_id="
               "list_videos_videos_list_search_result&q=assparade&category_ids=&sort_by="
               "&from_videos={page:02d}&from_albums={page:02d}")
STAR_URL = SITE + "/{slug}.pornstar"
STAR_AJAX = (SITE + "/{slug}.pornstar?mode=async&function=get_block&block_id="
             "list_videos_common_videos_list&duration_from=&duration_to=&category_ids=&"
             "sort_by=post_date&from={page:02d}")
# the whole BangBros network as one listing: 12,779 videos over 213 AJAX pages of 60
BRAND_URL = SITE + "/bangbros.porn-review"
BRAND_AJAX = (SITE + "/bangbros.porn-review?mode=async&function=get_block&block_id="
              "list_videos_common_videos_list&duration_from=&duration_to=&category_ids=&"
              "sort_by=post_date&from={page:02d}")
BRAND_PAGES = 220
VIDEO_RE = re.compile(r'href="(?:https?://(?:www\.)?megatube\.xxx)?(/videos/(\d+)/[^"]+)"')
DUR_RE = re.compile(r"(?<!\d)(\d{1,3})m:(\d{2})s")
WANTS_NAMES = True
NAME_WORKERS = 6
SEARCH_PAGES = 9          # plain page 1 + AJAX 02..09 (the keyword listing ran to 8 pages)
STAR_PAGES = 2            # her pornstar page + one AJAX page (keeps the sweep inside the job timeout)


def scrape(names=()):
    out, seen = [], set()
    _keyword_pages(out, seen)
    _brand_pages(out, seen)
    _name_sweep(out, seen, names)
    return out


def _brand_pages(out, seen):
    """Walk the BangBros network listing — AssParade scenes sit inside it too."""
    try:
        for href, dur in _items(net.fetch(BRAND_URL)):
            _take(out, seen, href, dur)
    except Exception:  # noqa: BLE001 - the plain page dying leaves the AJAX pages to try
        pass
    for _, html in _ajax_walk(BRAND_AJAX):
        for href, dur in _items(html):
            _take(out, seen, href, dur)


def _keyword_pages(out, seen):
    try:
        for href, dur in _items(net.fetch(SEARCH_URL)):
            _take(out, seen, href, dur)
    except Exception:  # noqa: BLE001 - the plain page dying leaves the AJAX pages to try
        pass
    for _, html in _ajax_walk(SEARCH_AJAX, SEARCH_PAGES):
        for href, dur in _items(html):
            _take(out, seen, href, dur)


def _ajax_walk(template, max_pages=BRAND_PAGES):
    """Yield (page, html) over an AJAX pager; a flaky page is skipped, three in a row ends it."""
    misses = 0
    for page in range(2, max_pages + 1):
        try:
            html = net.fetch(template.format(page=page))
        except Exception:  # noqa: BLE001 - one dead page does not end a 200-page listing
            misses += 1
            if misses >= 3:
                break
            continue
        if not _items(html):
            break
        misses = 0
        yield page, html


def _name_sweep(out, seen, names):
    def query(name):
        slug = util.slugify(name)
        if not slug:
            return []
        items = []
        try:
            items.extend(_items(net.fetch(f"{SITE}/search/{slug}/")))
        except Exception:  # noqa: BLE001 - no search page for this name: try the star page
            pass
        try:
            items.extend(_items(net.fetch(STAR_URL.format(slug=slug))))
        except Exception:  # noqa: BLE001 - no pornstar page either: nothing to add
            return items
        for page in range(2, STAR_PAGES + 1):
            try:
                more = _items(net.fetch(STAR_AJAX.format(slug=slug, page=page)))
            except Exception:  # noqa: BLE001 - a missing page just ends her walk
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
