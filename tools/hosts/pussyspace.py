"""pussyspace.com — the 'Classic Ass Parade' and 'Ass Parade' categories (62 pages each,
28 cards a page, paged /page=N) plus the site's own /search?q= listing. Cards are plain
HTML (div id=vid_<n>, duration truncated to the minute, title). Watch pages allow
framing and resolve their stream in their own JS, so a pussyspace entry plays as an
iframe embed. Durations are minute-truncated, so entries carry coarse=True and match.py
widens the window for them.

Cloudflare sits in front of the site and sometimes answers with its "Just a moment"
challenge page (HTTP 200, ~5 KB, no vid_ cards) instead of the listing — a runner IP
gets challenged for a while and then the site answers again. A challenge is detected
by its body, retried after a short back-off, and then cools the whole host down so
hundreds of queued search calls fail fast instead of hammering the challenge.
"""
import html as htmllib
import re
import time
import urllib.parse

import net
import util

SITE = "https://www.pussyspace.com"
CATEGORIES = (SITE + "/classic-ass-parade/", SITE + "/ass-parade/")
SEARCH = SITE + "/search?q={q}"
MAX_PAGES = 62              # both categories print pages=62 in their pager
MIN_CARD_S = 19 * 60        # cards are minute-truncated; match.py checks the real runtime
FULL_LENGTH_S = 19 * 60
WANTS_NAMES = True
NAME_WORKERS = 4            # gentler on Cloudflare than six at once
PAGE_PAUSE_S = 0.12         # steady pace between category pages; bursts draw the challenge
CHALLENGE_BACKOFF_S = (2.0, 6.0)   # sleep before re-asking after a challenge page
CHALLENGE_COOLDOWN_S = 90.0        # after a failed retry, skip the host for this long
TAG_RE = re.compile(r"<[^>]+>")

_challenge_until = 0.0


class _Blocked(RuntimeError):
    """Cloudflare answered with its challenge page (or the host is cooling down)."""


def scrape(names=()):
    out, seen, errors = [], set(), []
    if not _cooling():
        for base in CATEGORIES:
            for page in range(1, MAX_PAGES + 1):
                url = base if page == 1 else f"{base}page={page}"
                try:
                    page_html = _fetch(url)
                except Exception as err:  # noqa: BLE001 - keep the other category / name sweep going
                    errors.append(str(err))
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
                time.sleep(PAGE_PAUSE_S)
    _name_sweep(out, seen, names)
    if not out and errors:
        raise RuntimeError(errors[0])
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
            page_html = _fetch(url)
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


def _cooling():
    return time.time() < _challenge_until


def _fetch(url):
    """Listing page text; retries the Cloudflare challenge page, then cools the host down."""
    global _challenge_until
    if _cooling():
        raise _Blocked("pussyspace: challenge cooldown")
    last = None
    for wait in CHALLENGE_BACKOFF_S + (None,):
        page_html = net.fetch(url)
        if not _is_challenge(page_html):
            return page_html
        last = _Blocked(f"pussyspace: Cloudflare challenge on {url}")
        if wait is None:
            break
        _challenge_until = time.time() + CHALLENGE_COOLDOWN_S
        time.sleep(wait)
    _challenge_until = time.time() + CHALLENGE_COOLDOWN_S
    raise last


def _is_challenge(page_html):
    """Cloudflare's interstitial: ~5 KB, 'Just a moment...' title, no listing cards."""
    text = page_html or ""
    head = text[:4000]
    if "Just a moment" in head:
        return True
    return len(text) < 20000 and "challenges.cloudflare.com" in text and '<div id="vid_' not in text


def _cards(page_html):
    out = []
    for chunk in (page_html or "").split('<div id="vid_')[1:]:
        vid = _grab(r"^(\d+)", chunk)
        href = _grab(r'href="(/vid-[^"]+)"', chunk)
        if not vid or not href:
            continue
        title = htmllib.unescape(_grab(r'title="([^"]+)"', chunk))
        if not title:
            # Older cards print the title as the link text under div.ts3.
            title = htmllib.unescape(TAG_RE.sub("", _grab(r'<div class="ts3">\s*<a[^>]*>(.*?)</a>', chunk))).strip()
        out.append({
            "vid": vid,
            "url": SITE + href.split("?")[0],
            "title": title,
            "dur": util.parse_duration(_grab(r'class="video_duration">([^<]+)<', chunk)),
        })
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""
