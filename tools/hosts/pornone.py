"""pornone.com — search pages (?q=assparade&page=N) plus a per-title task in
title_sweep.py. Cards print the exact runtime inside span.durlabel (strip the HD
badge tag first); the watch page's <source> tag carries the signed mp4 (resolved at
play time by server.js, kind 'po').

No per-performer sweep: pornone's search is loose ("Rosario Stone" returns "Rosario
Antoline") and its unrelated uploads line up with studio runtimes by coincidence, so
only the keyword listing and the exact-title sweep feed the matcher."""
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://pornone.com"
SEARCH = SITE + "/search?q={q}"
KEYWORDS = ("assparade", "ass parade")
MAX_PAGES = 20
MIN_CARD_S = 19 * 60        # match.py checks the studio runtime itself
CARD_RE = re.compile(
    r'<a href="(https://(?:www\.)?pornone\.com/[^"/]+/[^"/]+/(\d+)/[^"]*)"'
    r'[^>]*class="[^"]*videocard[^"]*"')
TAG_RE = re.compile(r"<[^>]+>")


def scrape():
    out, seen = [], set()
    for keyword in KEYWORDS:
        for card in search_cards(keyword, pages=MAX_PAGES):
            _take(out, seen, card)
    return out


def _take(out, seen, card):
    if card["vid"] in seen or card["dur"] < MIN_CARD_S:
        return
    seen.add(card["vid"])
    out.append(entry(card))


def search_cards(query, pages=1):
    """Cards of a pornone search: [{vid, url, title, dur}] (dur is exact seconds)."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for page in range(1, pages + 1):
        url = SEARCH.format(q=q) + ("" if page == 1 else f"&page={page}")
        try:
            page_html = net.fetch(url)
        except Exception:  # noqa: BLE001 - a missing results page just ends the walk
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


def entry(card, query=""):
    return {
        "host": "pornone.com",
        "title": card.get("title") or card.get("vid", ""),
        "dur": card.get("dur") or 0,
        "page": card.get("url", ""),
        "embed": "",
        "direct": False,
        "query": query,
    }


def _cards(page_html):
    out = []
    text = page_html or ""
    hits = list(CARD_RE.finditer(text))
    for i, hit in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        chunk = text[hit.end(): min(end, hit.end() + 3200)]
        dur_text = TAG_RE.sub(" ", _grab(r'class="durlabel">(.*?)</span>', chunk))
        url = hit.group(1).split("#")[0].rstrip("/") + "/"
        parts = url.rstrip("/").split("/")
        slug = parts[-2] if len(parts) >= 2 else ""
        out.append({
            "vid": hit.group(2),
            "url": url,
            "title": htmllib.unescape(slug.replace("-", " ")),
            "dur": util.parse_duration(dur_text or chunk),
        })
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "", re.S)
    return found.group(1) if found else ""
