"""pussyspace.com — the 'Classic Ass Parade' category (3,007 items, paged /page=N) and
the site's own /search?q= listing. Cards are plain HTML (div id=vid_<n>, duration
truncated to the minute, title). Watch pages allow framing and resolve their stream in
their own JS, so a pussyspace entry plays as an iframe embed. Durations are
minute-truncated, so entries carry coarse=True and match.py widens the window for them.
"""
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://www.pussyspace.com"
CATEGORY = SITE + "/classic-ass-parade/"
SEARCH = SITE + "/search?q={q}"
MAX_PAGES = 120
MIN_CARD_S = 19 * 60        # cards are minute-truncated; match.py checks the real runtime
FULL_LENGTH_S = 19 * 60
WANTS_NAMES = True
NAME_WORKERS = 6


def scrape(names=()):
    out, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        url = CATEGORY if page == 1 else f"{CATEGORY}page={page}"
        try:
            page_html = net.fetch(url)
        except Exception:  # noqa: BLE001 - a pager that fails just ends the walk
            break
        cards = _cards(page_html)
        fresh = 0
        for card in cards:
            if card["vid"] in seen:
                continue
            seen.add(card["vid"])
            fresh += 1
            if card["dur"] >= MIN_CARD_S:
                out.append(entry(card))
        if not fresh:
            break
    _name_sweep(out, seen, names)
    return out


def _name_sweep(out, seen, names):
    """One relevance page per performer: old scenes filed under another category still list her."""
    def query(name):
        return search_cards(name, pages=1)

    for name, cards in zip(names, util.pool_map_safe(query, names, workers=NAME_WORKERS)):
        if not isinstance(cards, list):
            continue
        for card in cards:
            if card["vid"] in seen or card["dur"] < MIN_CARD_S:
                continue
            seen.add(card["vid"])
            out.append(entry(card, name))


def search_cards(query, pages=1):
    """Cards of a pussyspace search: [{vid, url, title, dur}] (dur is minute-truncated)."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for page in range(1, pages + 1):
        url = SEARCH.format(q=q) + ("" if page == 1 else f"&page={page}")
        try:
            page_html = net.fetch(url)
        except Exception:  # noqa: BLE001 - no results page just ends the walk
            break
        cards = _cards(page_html)
        fresh = 0
        for card in cards:
            if card["vid"] in seen:
                continue
            seen.add(card["vid"])
            out.append(card)
            fresh += 1
        if not fresh or len(cards) < 20:
            break
    return out


def entry(card, query=""):
    page = card["url"]
    return {
        "host": "pussyspace.com",
        "title": card.get("title") or card.get("vid", ""),
        "dur": card.get("dur") or 0,
        "page": page,
        "embed": page,
        "direct": True,
        "query": query,
        "coarse": True,
    }


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split('<div id="vid_')[1:]:
        vid = _grab(r"^(\d+)", chunk)
        href = _grab(r'href="(/vid-[^"]+)"', chunk)
        if not vid or not href:
            continue
        out.append({
            "vid": vid,
            "url": SITE + href.split("?")[0],
            "title": htmllib.unescape(_grab(r'title="([^"]+)"', chunk)),
            "dur": util.parse_duration(_grab(r'class="video_duration">([^<]+)<', chunk)),
        })
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
