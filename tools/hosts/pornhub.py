"""pornhub.com — search pages (video/search?search=<q>&page=N) print the video key, the
title and the exact runtime on every card, so entries are built straight from the listing.
The watch page's flashvars carry signed progressive mp4 URLs in mediaDefinitions; the
server resolves one per play (kind ph)."""
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://www.pornhub.com"
SEARCH = SITE + "/video/search?search={q}&o=lg&page={page}"   # longest first: relevance buries full scenes under clips
WATCH = SITE + "/view_video.php?viewkey={key}"
KEYWORDS = ("assparade", "ass parade")
MAX_PAGES = 8
MIN_CARD_S = 19 * 60        # match.py picks the scene's studio runtime
FULL_LENGTH_S = 19 * 60


def scrape():
    out, seen = [], set()
    for keyword in KEYWORDS:
        for card in search_cards(keyword, pages=MAX_PAGES):
            if card["key"] in seen:
                continue
            seen.add(card["key"])
            if card["dur"] >= MIN_CARD_S:
                out.append(entry(card))
    return out


def search_cards(query, pages=1):
    """Cards of a pornhub search: [{key, title, dur}]."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for page in range(1, pages + 1):
        try:
            page_html = net.fetch(SEARCH.format(q=q, page=page))
        except Exception:  # noqa: BLE001 - no results page just ends the walk
            break
        cards = _cards(page_html)
        fresh = 0
        for card in cards:
            if card["key"] in seen:
                continue
            seen.add(card["key"])
            out.append(card)
            fresh += 1
        if not fresh or len(cards) < 10:
            break
    return out


def entry(card):
    return {
        "host": "pornhub.com",
        "title": card.get("title") or card.get("key", ""),
        "dur": card.get("dur") or 0,
        "page": WATCH.format(key=card["key"]),
        "embed": "",
        "direct": False,
        "query": "",
    }


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split('data-video-vkey="')[1:]:
        key = _grab(r"^([a-zA-Z0-9]+)", chunk)
        if not key:
            continue
        title = htmllib.unescape(_grab(r'alt="([^"]{5,200})"', chunk))
        if not title:
            continue
        dur = util.parse_duration(_grab(r'bgEffect[^"]*"[^>]*>\s*([^<]+)<', chunk))
        if not dur:
            dur = util.parse_duration(chunk)  # the only M:SS token inside a card is its runtime
        out.append({"key": key, "title": title, "dur": dur})
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
