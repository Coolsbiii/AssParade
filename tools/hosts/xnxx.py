"""xnxx.com — xVideos' sister site: same card ids and the same html5player. Search is
/search/<q>/<page> (page 0 is the plain URL, then /1, /2 ...), cards print the runtime
only in whole minutes, so each candidate's watch page is asked for the exact og:duration.
The watch page carries the signed mp4 URLs itself (setVideoUrlHigh / setVideoUrlLow).
"""
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://www.xnxx.com"
SEARCH = SITE + "/search/{q}"
KEYWORDS = ("assparade", "ass parade")
MAX_PAGES = 45
MIN_CARD_S = 18 * 60        # the card rounds to the minute; the watch page decides the rest
FULL_LENGTH_S = 19 * 60     # match.py picks the scene's studio runtime; short official scenes start at 20:00
WORKERS = 6
MAX_WATCH = 400


def scrape():
    cards, seen = [], set()
    for keyword in KEYWORDS:
        for card in search_cards(keyword, pages=MAX_PAGES):
            if card["eid"] in seen:
                continue
            seen.add(card["eid"])
            if not card["dur"] or card["dur"] >= MIN_CARD_S:
                cards.append(card)
    entries = watch_entries(cards[:MAX_WATCH])
    return [entry for entry in entries if entry["dur"] >= FULL_LENGTH_S]


def search_cards(query, pages=1, start_page=0):
    """Cards of an xnxx search: [{eid, href, url, title, dur}] (dur is minute-rounded)."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for page in range(start_page, start_page + pages):
        url = SEARCH.format(q=q) + ("" if page == 0 else f"/{page}")
        try:
            page_html = net.fetch(url)
        except Exception:  # noqa: BLE001 - no results page just ends the walk
            break
        found = _cards(page_html)
        fresh = 0
        for card in found:
            if card["eid"] in seen:
                continue
            seen.add(card["eid"])
            out.append(card)
            fresh += 1
        if not fresh or len(found) < 20:
            break
    return out


def watch_entries(cards, workers=WORKERS):
    """Exact runtime + title from each card's watch page."""
    if not cards:
        return []
    rows = util.pool_map_safe(watch_entry, cards, workers=workers)
    return [row for row in rows if isinstance(row, dict) and row.get("host")]


def watch_entry(card):
    page = card.get("url") or (SITE + card.get("href", ""))
    page_html = net.fetch(page)
    dur = int(_grab(r'og:duration"\s+content="(\d+)"', page_html) or 0)
    title = htmllib.unescape(_grab(r'<meta property="og:title" content="([^"]+)"', page_html))
    if not title:
        title = htmllib.unescape(_grab(r"<title>([^<]+)", page_html))
        title = title.replace("- XNXX.COM", "").strip()
    return {
        "host": "xnxx.com",
        "title": title or card.get("title") or card.get("eid", ""),
        "dur": dur or card.get("dur") or 0,
        "page": page,
        "embed": "",
        "direct": False,
        "query": "",
    }


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split('<div id="video_')[1:]:
        eid = _grab(r'data-eid="([^"]+)"', chunk)
        href = _grab(r'href="(/video-[^"]+)"', chunk)
        if not eid or not href:
            continue
        href = href.split("?")[0]
        under = chunk.split("thumb-under", 1)[-1]
        out.append({
            "eid": eid,
            "href": href,
            "url": SITE + href,
            "title": htmllib.unescape(_grab(r'title="([^"]+)"', chunk)),
            "dur": _minutes_seconds(under),
        })
    return out


def _minutes_seconds(text):
    hours = re.search(r"(\d+)\s*(?:h\b|std\b)", text or "", re.I)
    mins = re.search(r"(\d+)\s*min", text or "", re.I)
    if not hours and not mins:
        return 0
    return (int(hours.group(1)) * 3600 if hours else 0) + (int(mins.group(1)) * 60 if mins else 0)


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
