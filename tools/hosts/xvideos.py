"""xvideos.com — the archive of full-length BangBros/AssParade uploads ("VOLLVIDEO",
"Classic Ass Parade Scene ..."). Two listings: search (/?k=<q>&durf=20min_more&sort=length,
pages behind &p=N, 0-based) and the Ass Parade channel's own video feed
(/channels/ass_parade/videos/best/<page>, 36 JSON cards a page). Both print the runtime
only to the minute ("57 Min"), so the watch page is asked for the exact one: og:duration,
the original title and its /pornstars/ links. The watch page carries the mp4 URLs itself
(html5player.setVideoUrlHigh / Low).
"""
import html as htmllib
import json
import re
import urllib.parse

import net
import util

SITE = "https://www.xvideos.com"
SEARCH = SITE + "/?k={q}&durf=20min_more&sort=length"
PAGE_SUFFIX = "&p={page}"
CHANNEL_FEEDS = ((SITE + "/channels/ass_parade/videos/best/{page}", 30),)
KEYWORDS = ("assparade", "ass parade")
KEYWORD_PAGES = 5
MIN_CARD_S = 18 * 60        # the card rounds to the minute; the watch page decides the rest
FULL_LENGTH_S = 19 * 60     # match.py picks the scene's studio runtime; short official scenes start at 20:00
WORKERS = 6
MAX_WATCH = 400


def scrape():
    cards, seen = [], set()
    for keyword in KEYWORDS:
        for card in search_cards(keyword, pages=KEYWORD_PAGES):
            if card["eid"] in seen:
                continue
            seen.add(card["eid"])
            if not card["dur"] or card["dur"] >= MIN_CARD_S:
                cards.append(card)
    for feed, pages in CHANNEL_FEEDS:
        for page in range(pages):
            try:
                payload = json.loads(net.fetch(feed.format(page=page)))
            except Exception:  # noqa: BLE001 - a feed that ends early just ends the walk
                break
            videos = payload.get("videos") or []
            if not videos:
                break
            fresh = 0
            for video in videos:
                eid = str(video.get("eid") or "")
                if not eid or eid in seen:
                    continue
                seen.add(eid)
                fresh += 1
                dur = _card_seconds(video.get("d"))
                if not dur or dur >= MIN_CARD_S:
                    slug = str(video.get("u") or "").rstrip("/").rsplit("/", 1)[-1]
                    href = f"/video.{eid}/{slug}" if slug else f"/video.{eid}/"
                    cards.append({"eid": eid, "href": href, "url": SITE + href,
                                  "title": htmllib.unescape(str(video.get("tf") or "")),
                                  "dur": dur})
            if not fresh:
                break
    entries = watch_entries(cards[:MAX_WATCH])
    return [entry for entry in entries if entry["dur"] >= FULL_LENGTH_S]


def search_cards(query, pages=1, start_page=0):
    """Cards of an xvideos search: [{eid, href, url, title, dur}] (dur is minute-rounded)."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for page in range(start_page, start_page + pages):
        url = SEARCH.format(q=q) + (PAGE_SUFFIX.format(page=page) if page else "")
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
    """Exact runtime + title + performers from each card's watch page."""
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
        title = title.replace("- XVIDEOS.COM", "").strip()
    models = []
    for slug in re.findall(r'href="/pornstars/([a-z0-9_]+)"', page_html):
        name = " ".join(slug.replace("_", " ").split())
        if name and name not in models:
            models.append(name)
    return {
        "host": "xvideos.com",
        "title": title or card.get("title") or card.get("eid", ""),
        "dur": dur or card.get("dur") or 0,
        "page": page,
        "embed": "",
        "direct": False,
        "query": models[0] if models else "",
        "models": models[:6],
    }


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split('<div id="video_')[1:]:
        eid = _grab(r'data-eid="([^"]+)"', chunk)
        href = _grab(r'href="(/video\.[^"]+)"', chunk)
        if not eid or not href:
            continue
        href = href.split("?")[0]
        out.append({
            "eid": eid,
            "href": href,
            "url": SITE + href,
            "title": htmllib.unescape(_grab(r'title="([^"]+)"', chunk)),
            "dur": _card_seconds(_grab(r'class="duration[^"]*">\s*([^<]+)<', chunk)),
        })
    return out


def _card_seconds(text):
    text = " ".join((text or "").split()).lower()
    hours = re.search(r"(\d+)\s*(?:h\b|std\b|hour)", text)
    mins = re.search(r"(\d+)\s*(?:min|m\b)", text)
    if not hours and not mins:
        return 0
    return int(hours.group(1) if hours else 0) * 3600 + int(mins.group(1) if mins else 0) * 60


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
