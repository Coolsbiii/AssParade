"""spankbang.com — search pages (/s/<q>/?o=longest) list cards with a minute-only
runtime (span data-testid="video-item-length"); the watch page prints the exact runtime
(og:video:duration), the title (og:title) and the signed progressive mp4 URLs in its
stream_data JS dict (server.js kind 'sb' resolves the best mp4 per play, with Referer
https://spankbang.com/).

The new site paginates results client-side (the page URL carries no page number: ?page=2
returns page 1 again) and its search is loose: a per-title query returns related uploads
and generic fresh cards, and the catalog's short titles ("Caroline", "Dasha") hit
unrelated uploads on runtime alone. So scrape() keeps only the keyword listing with
watch-confirmed runtimes, and title_entries() — the per-title task title_sweep.py calls —
confirms every shortlisted card on its watch page and requires the resolved title to
cover the studio title's words before the entry can reach match.py.
"""
import ast
import html as htmllib
import re
import urllib.parse

import net
import util

SITE = "https://spankbang.com"
SEARCH = SITE + "/s/{q}/?o=longest"
REFERER = SITE + "/"
KEYWORDS = ("assparade", "ass parade")
MIN_CARD_S = 19 * 60            # match.py checks the scene's studio runtime itself
MAX_PAGES = 1                   # one page: the pager is client-side, ?page=N repeats page 1
WATCH_WORKERS = 6
MAX_KEYWORD_WATCHES = 24        # keyword listings only carry ~14 long cards; bounded either way
MINUTE_SLACK_S = 150            # a card prints whole minutes (floor): shortlist +-2.5 min
TITLE_SLACK_S = 120             # exact watch runtime vs studio runtime, same drift match.py allows
TITLE_MIN_COVER = 0.6           # share of the studio title's words the resolved title must carry
TITLE_MAX_WATCHES = 2
QUALITY_ORDER = ("1080p", "720p", "480p", "320p", "240p")
STREAM_RE = re.compile(r"stream_data\s*=\s*(\{[^}]*\})", re.S)
CARD_SPLIT = 'data-testid="video-item"'


def scrape():
    """Keyword listing: long cards, each confirmed on its watch page for the exact runtime."""
    out, seen, pending = [], set(), []
    for keyword in KEYWORDS:
        try:
            cards = search_cards(keyword)
        except Exception:  # noqa: BLE001 - a dead search page must not kill the host
            continue
        for card in cards:
            if card["vid"] in seen or card["mins"] * 60 < MIN_CARD_S:
                continue
            seen.add(card["vid"])
            pending.append(card)
            if len(pending) >= MAX_KEYWORD_WATCHES:
                break
        if len(pending) >= MAX_KEYWORD_WATCHES:
            break
    for card, row in zip(pending, util.pool_map_safe(watch_entry, pending, workers=WATCH_WORKERS)):
        if isinstance(row, dict) and row.get("dur", 0) >= MIN_CARD_S:
            out.append(row)
    return out


def search_cards(query, pages=MAX_PAGES):
    """Cards of a spankbang search: [{vid, url, title, mins, len_text}] (mins is floor minutes)."""
    out, seen = [], set()
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return out
    for _page in range(max(1, pages)):
        try:
            page_html = net.fetch(SEARCH.format(q=q), referer=REFERER)
        except Exception:  # noqa: BLE001 - no results page just ends the walk
            break
        fresh = 0
        for card in _cards(page_html):
            if card["vid"] in seen:
                continue
            seen.add(card["vid"])
            out.append(card)
            fresh += 1
        if not fresh:
            break
        break  # the pager is client-side; one request is the whole listing
    return out


def title_entries(title, target_s, slack_s=TITLE_SLACK_S):
    """Entries for one studio title: search, shortlist long cards whose minute length
    can cover the studio runtime and whose title carries the studio title's words, then
    confirm exact runtime + title on the watch page (at most TITLE_MAX_WATCHES fetches)."""
    if not (title or "").strip():
        return []
    target_s = target_s or 0
    try:
        cards = search_cards(title)
    except Exception:  # noqa: BLE001 - one dead search page yields nothing, never a crash
        return []
    short = []
    for card in cards:
        if card["mins"] * 60 < MIN_CARD_S or not _title_ok(card["title"], title):
            continue
        if target_s >= 60 and abs(card["mins"] * 60 - target_s) > MINUTE_SLACK_S:
            continue
        short.append(card)
        if len(short) >= TITLE_MAX_WATCHES:
            break
    out = []
    for card in short:
        try:
            meta = watch_meta(net.fetch(card["url"], referer=REFERER))
        except Exception:  # noqa: BLE001 - a dead watch page skips just that card
            continue
        dur = meta["dur"]
        if dur < MIN_CARD_S or (target_s >= 60 and abs(dur - target_s) > slack_s):
            continue
        if not _title_ok(meta["title"] or card["title"], title):
            continue
        out.append(entry(card, dur))
    return out


def watch_entry(card):
    """Resolve one card on its watch page; None when the runtime cannot be confirmed."""
    meta = watch_meta(net.fetch(card["url"], referer=REFERER))
    if meta["dur"] < MIN_CARD_S:
        return None
    return entry(card, meta["dur"])


def entry(card, dur=None):
    return {
        "host": "spankbang.com",
        "title": card.get("title") or card.get("vid", ""),
        "dur": int(dur if dur is not None else (card.get("mins") or 0) * 60),
        "page": card.get("url", ""),
        "embed": "",
        "direct": False,
        "query": "",
    }


def watch_meta(page_html):
    """Exact runtime and title off a watch page: {dur, title} (dur 0 when unreadable)."""
    text = page_html or ""
    dur = _grab(r'og:video:duration"\s+content="(\d+)"', text)
    if not dur:
        dur = _grab(r'itemprop="duration"\s+content="(\d+)"', text)
    title = htmllib.unescape(_grab(r'og:title"\s+content="([^"]+)"', text))
    # og:title reads "<title> by <uploader>: <tags> Porn - SpankBang"; card alt is cleaner
    return {"dur": int(dur) if dur.isdigit() else 0, "title": title}


def stream_urls(page_html):
    """{quality: [url, ...]} from the watch page's stream_data dict (signed, short-lived)."""
    found = STREAM_RE.search(page_html or "")
    if not found:
        return {}
    try:
        data = ast.literal_eval(found.group(1))
    except (ValueError, SyntaxError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for key, value in data.items():
        urls = value if isinstance(value, list) else [value]
        urls = [u for u in urls if isinstance(u, str) and u.startswith("http")]
        if urls:
            out[str(key)] = urls
    return out


def best_mp4(page_html):
    """Highest-quality progressive mp4 URL from stream_data (HLS keys skipped)."""
    urls = stream_urls(page_html)
    for quality in QUALITY_ORDER:
        if urls.get(quality):
            return urls[quality][0]
    for key, value in urls.items():
        if key.endswith("p") and value:
            return value[0]
    return ""


def _cards(page_html):
    out = []
    text = page_html or ""
    for hit in text.split(CARD_SPLIT)[1:]:
        chunk = hit[:6000]
        vid = _grab(r'data-id="(\d+)"', chunk)
        href = _grab(r'href="(/[^"]+/video/[^"]+)"', chunk)
        if not vid or not href:
            continue
        len_text = _grab(r'video-item-length[^>]*>\s*([^<]+?)\s*<', chunk).strip()
        alt = _grab(r'alt="([^"]*)"', chunk)
        out.append({
            "vid": vid,
            "url": SITE + href.split("?")[0],
            "title": htmllib.unescape(alt).strip(),
            "mins": _minutes(len_text),
            "len_text": len_text,
        })
    # the page repeats some cards (desktop/mobile markup): one card per video id, keep first
    kept, seen = [], set()
    for card in out:
        if card["vid"] in seen:
            continue
        seen.add(card["vid"])
        kept.append(card)
    return kept


def _minutes(text):
    hours = re.search(r"(\d+)\s*h", text or "")
    mins = re.search(r"(\d+)\s*m", text or "")
    return (int(hours.group(1)) * 60 if hours else 0) + (int(mins.group(1)) if mins else 0)


def _title_ok(src_title, query_title):
    """Coarse gate: the resolved title must carry most of the studio title's words
    (raw words, 4-letter stem fuzzy). Final identity stays with match.py."""
    query_words = re.findall(r"[a-z0-9']+", (query_title or "").lower())
    if not query_words:
        return False
    src_words = re.findall(r"[a-z0-9']+", (src_title or "").lower())
    hit = 0
    for word in query_words:
        for other in src_words:
            if word == other:
                hit += 1
                break
            if len(word) >= 4 and len(other) >= 4 and (
                    word.startswith(other) or other.startswith(word)
                    or (word[:4] == other[:4] and abs(len(word) - len(other)) <= 1)):
                hit += 1
                break
    return hit / len(query_words) >= TITLE_MIN_COVER


def _grab(pattern, text):
    found = re.search(pattern, text or "", re.S)
    return found.group(1) if found else ""
