"""tnaflix.com — search pages (?what=<q>&page=N) list classic full-length AssParade uploads
alongside the usual 12-minute clips, each card printing the runtime to the second. The
watch page carries signed mp4 <source> tags (size = quality height); the server picks the
biggest one at play time."""
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://www.tnaflix.com"
SEARCH = SITE + "/search?what={q}&page={page}"
KEYWORDS = ("assparade", "ass parade")
MAX_PAGES = 60
FULL_LENGTH_S = 19 * 60     # match.py picks the scene's studio runtime; short official scenes start at 20:00
CARD_SPLIT = '<div data-vid="'
WANTS_NAMES = True
NAME_WORKERS = 6
NAME_PAGES = 2


def scrape(names=()):
    out, seen = [], set()
    for keyword in KEYWORDS:
        for page in range(1, MAX_PAGES + 1):
            try:
                page_html = net.fetch(SEARCH.format(q=keyword.replace(" ", "+"), page=page))
            except Exception:  # noqa: BLE001 - a pager that fails just ends the walk
                break
            fresh = 0
            for card in _cards(page_html):
                if card["vid"] in seen:
                    continue
                seen.add(card["vid"])
                fresh += 1
                if card["dur"] >= FULL_LENGTH_S:
                    out.append(entry(card))
            if not fresh:
                break
    _name_sweep(out, seen, names)
    return out


def search_cards(query, pages=1):
    """Cards of a tnaflix search: [{vid, href, title, dur}] (dur is exact to the second)."""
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
            if card["vid"] in seen:
                continue
            seen.add(card["vid"])
            out.append(card)
            fresh += 1
        if not fresh:
            break
    return out


def _name_sweep(out, seen, names):
    """Relevance pages per performer; the search word rides along as the actor hint."""
    def query(name):
        items = []
        q = urllib.parse.quote_plus(name)
        for page in range(1, NAME_PAGES + 1):
            try:
                page_html = net.fetch(SEARCH.format(q=q, page=page))
            except Exception:  # noqa: BLE001 - a dead search page just ends her walk
                break
            cards = _cards(page_html)
            if not cards:
                break
            items.extend(cards)
        return items

    for name, cards in zip(names, util.pool_map_safe(query, names, workers=NAME_WORKERS)):
        if not isinstance(cards, list):
            continue
        for card in cards:
            if card["vid"] in seen or card["dur"] < FULL_LENGTH_S:
                continue
            seen.add(card["vid"])
            out.append(entry(card, name))


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split(CARD_SPLIT)[1:]:
        vid = _grab(r"^(\d+)", chunk)
        href = _grab(r'href="(https?://www\.tnaflix\.com/[^"]+/video\d+)"', chunk)
        if not vid or not href:
            continue
        out.append({
            "vid": vid,
            "href": href,
            "title": htmllib.unescape(_grab(r'alt="([^"]*)"', chunk)),
            "dur": util.parse_duration(_grab(r'video-duration">([^<]+)<', chunk)),
        })
    return out


def entry(card, query=""):
    return {
        "host": "tnaflix.com",
        "title": card["title"] or card["vid"],
        "dur": card["dur"],
        "page": card["href"],
        "embed": "",
        "direct": False,
        "query": query,
    }


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
