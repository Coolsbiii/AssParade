"""tnaflix.com — search pages (?what=<q>&page=N) list classic full-length AssParade uploads
alongside the usual 12-minute clips, each card printing the runtime to the second. The
watch page carries signed mp4 <source> tags (size = quality height); the server picks the
biggest one at play time."""
import html as htmllib
import re

import net
import util

SITE = "https://www.tnaflix.com"
SEARCH = SITE + "/search?what={q}&page={page}"
KEYWORDS = ("assparade", "ass parade")
MAX_PAGES = 40
FULL_LENGTH_S = 30 * 60
CARD_SPLIT = '<div data-vid="'


def scrape():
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
    return out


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


def entry(card):
    return {
        "host": "tnaflix.com",
        "title": card["title"] or card["vid"],
        "dur": card["dur"],
        "page": card["href"],
        "embed": "",
        "direct": False,
        "query": "",
    }


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
