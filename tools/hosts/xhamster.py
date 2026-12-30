"""xhamster.com — /search/<q>?page=N lists cards carrying the exact runtime and the video
id in the link (…-xh<id>). The watch page itself is SAMEORIGIN-framed; the embed page
(https://xhamster.com/embed/<id>) allows framing, so entries play as iframe embeds."""
import re
import urllib.parse

import net
import util

SITE = "https://xhamster.com"
SEARCH = SITE + "/search/{q}?page={page}"
EMBED = SITE + "/embed/{vid}"
KEYWORDS = ("assparade",)
MAX_PAGES = 12
MIN_CARD_S = 19 * 60        # match.py picks the scene's studio runtime
FULL_LENGTH_S = 19 * 60
WANTS_NAMES = True
NAME_WORKERS = 6
VIDEO_RE = re.compile(r'href="(https://xhamster\.com/videos/[^"]+-xh([A-Za-z0-9]+))"')


def scrape(names=()):
    out, seen = [], set()
    for keyword in KEYWORDS:
        for card in search_cards(keyword, pages=MAX_PAGES):
            _take(out, seen, card)
    for name, cards in zip(names, util.pool_map_safe(
            lambda who: search_cards(who, pages=1), names, workers=NAME_WORKERS)):
        if isinstance(cards, list):
            for card in cards:
                _take(out, seen, card, name)
    return out


def _take(out, seen, card, query=""):
    if card["vid"] in seen or card["dur"] < MIN_CARD_S:
        return
    seen.add(card["vid"])
    out.append(entry(card, query))


def search_cards(query, pages=1):
    """Cards of an xhamster search: [{vid, url, title, dur}] (dur is exact)."""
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
        if not fresh or len(cards) < 10:
            break
    return out


def entry(card, query=""):
    return {
        "host": "xhamster.com",
        "title": card["title"] or card["vid"],
        "dur": card["dur"],
        "page": card["url"],
        "embed": EMBED.format(vid=card["vid"]),
        "direct": True,
        "query": query,
    }


def _cards(page_html):
    out = []
    text = page_html or ""
    hits = list(VIDEO_RE.finditer(text))
    for i, hit in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        chunk = text[hit.end(): min(end, hit.end() + 6000)]
        dur = util.parse_duration(_grab(
            r'data-role="video-duration">[\s\S]{0,400}?(\d{1,2}:\d{2}(?::\d{2})?)', chunk))
        if not dur:
            dur = util.parse_duration(chunk)  # the only M:SS token inside a card is its runtime
        slug = hit.group(1).rstrip("/").rsplit("/", 1)[-1].rsplit("-xh", 1)[0]
        out.append({"vid": hit.group(2), "url": hit.group(1), "dur": dur,
                    "title": slug.replace("-", " ")})
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
