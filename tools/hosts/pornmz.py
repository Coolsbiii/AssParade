"""pornmz.com — WordPress tube carrying full-length AssParade uploads.

The WP REST API (posts?tags=70, the "AssParade" tag) lists every post with its title
and watch page; the watch page carries the runtime (video:duration meta) and the mp4
inside the player-x.php iframe (base64 q -> tag -> <source src>). Some posts only
carry an HLS playlist on video.twimg.com; those are skipped because the site player
proxies plain mp4 files. The mp4 is resolved at play time by server.js, kind 'pmz'."""
import base64
import html as htmllib
import json
import re
import urllib.parse

import net
import util

SITE = "https://pornmz.com"
API = SITE + "/wp-json/wp/v2/posts?{query}&per_page=100&page={page}"
SEARCH = SITE + "/wp-json/wp/v2/posts?search={q}&per_page=10&page={page}"
KEYWORD_QUERIES = ("tags=70", "search=assparade")  # tag "AssParade" + full-text search; the sets differ
MAX_PAGES = 3
WORKERS = 4
MIN_CARD_S = 19 * 60        # match.py picks the scene's studio runtime
ISO_RE = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")
DUR_META_RE = re.compile(r'duration["\']?\s*content=["\']([^"\']+)')
IFRAME_RE = re.compile(r'<iframe[^>]+src="([^"]+player-x\.php[^"]+)"')
MP4_RE = re.compile(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*')
TITLE_RE = re.compile(r"^\s*\[?\s*ass\s*parade\s*\]?\s*[–-]?\s*", re.I)


def scrape():
    out, seen = [], set()
    cards = _api_cards()
    infos = util.pool_map_safe(_watch, [c["url"] for c in cards], workers=WORKERS)
    for card, info in zip(cards, infos):
        _take(out, seen, card, info)
    return out


def search_cards(query, pages=1):
    """WP search cards for a title query: [{vid, url, title, dur}] (dur off the watch page)."""
    q = urllib.parse.quote_plus(query or "")
    if not q:
        return []
    out, seen = [], set()
    for page in range(1, pages + 1):
        try:
            payload = json.loads(net.fetch(SEARCH.format(q=q, page=page)))
        except Exception:  # noqa: BLE001 - no results page just ends the walk
            break
        if not isinstance(payload, list) or not payload:
            break
        for post in payload:
            link = post.get("link") or ""
            if not link or link in seen:
                continue
            seen.add(link)
            info = _watch(link)
            if info and info["dur"]:
                out.append({"vid": str(post.get("id") or link), "url": link,
                            "title": _clean_title(htmllib.unescape(
                                (post.get("title") or {}).get("rendered") or "")),
                            "dur": info["dur"]})
    return out


def entry(card, query=""):
    return {
        "host": "pornmz.com",
        "title": card.get("title") or card.get("vid", ""),
        "dur": card.get("dur") or 0,
        "page": card.get("url", ""),
        "embed": "",
        "direct": False,
        "query": query,
    }


def _api_cards():
    cards, seen = [], set()
    for query in KEYWORD_QUERIES:
        for page in range(1, MAX_PAGES + 1):
            try:
                payload = json.loads(net.fetch(API.format(query=query, page=page)))
            except Exception:  # noqa: BLE001 - a dead API page just ends the walk
                break
            if not isinstance(payload, list) or not payload:
                break
            for post in payload:
                link = post.get("link") or ""
                title = htmllib.unescape((post.get("title") or {}).get("rendered") or "")
                if not link or not title or link in seen:
                    continue
                seen.add(link)
                cards.append({"vid": str(post.get("id") or link), "url": link,
                              "title": _clean_title(title), "dur": 0})
            if len(payload) < 100:
                break
    return cards


def _take(out, seen, card, info):
    if not isinstance(info, dict) or not card["url"] or card["url"] in seen:
        return
    if info.get("dur", 0) < MIN_CARD_S or not info.get("src"):
        return
    seen.add(card["url"])
    out.append(entry({**card, "dur": info["dur"]}))


def _watch(url):
    try:
        page = net.fetch(url)
    except Exception:  # noqa: BLE001 - one dead post is not a dead run
        return None
    return {"dur": _duration(page), "src": _source(page)}


def _duration(page):
    found = DUR_META_RE.search(page or "")
    iso = ISO_RE.match(found.group(1)) if found else None
    if not iso:
        return 0
    days, hours, minutes, seconds = [int(x or 0) for x in iso.groups()]
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def _source(page):
    """Direct mp4: the player-x.php iframe carries the real <source>; some pages also
    repeat it as a plain .mp4 link (project1content.com links are related-video previews)."""
    hit = IFRAME_RE.search(page or "")
    if hit:
        src = _iframe_source(htmllib.unescape(hit.group(1)))
        if src:
            return src
    for url in MP4_RE.findall(page or ""):
        if "project1content.com" not in url:
            return htmllib.unescape(url)
    return ""


def _iframe_source(iframe):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(iframe).query).get("q", [""])[0]
    if not q:
        return ""
    padded = q + "=" * (-len(q) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a broken token is no source
        return ""
    tag = urllib.parse.parse_qs(decoded).get("tag", [""])[0] or urllib.parse.unquote(decoded)
    found = re.search(r'<source[^>]+src=["\']([^"\']+)["\']', tag)
    if not found:
        return ""
    src = htmllib.unescape(found.group(1))
    return src if re.search(r"\.mp4(?:[?#]|$)", src, re.I) else ""


def _clean_title(title):
    return TITLE_RE.sub("", title or "").strip()
