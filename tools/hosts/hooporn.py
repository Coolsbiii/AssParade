"""hooporn.com — the AssParade category listing pages by path (/category/assparade/N/);
every card carries its title in the image alt and its runtime in div.time. The watch
page wraps the vid.hooporn.com player iframe (resolved at play time by server.js)."""
import re

import net
from hosts import listing

SITE = "https://hooporn.com"
BASE = SITE + "/category/assparade"
VIDEO_RE = re.compile(r'href="(?:https?://hooporn\.com)?(/watch/[a-z0-9]+)"')
ALT_RE = re.compile(r'alt="([^"]+)"')
MAX_PAGES = 30            # ceiling so a pager that ignores the page number cannot loop


def scrape():
    out, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        url = BASE if page == 1 else f"{BASE}/{page}/"
        try:
            html = net.fetch(url)
        except Exception:  # noqa: BLE001 - the first missing page ends the walk
            break
        fresh = 0
        for href, window in listing.cards(html, VIDEO_RE):
            full = href if href.startswith("http") else SITE + href
            if full in seen:
                continue
            seen.add(full)
            alt = ALT_RE.search(window)
            out.append(entry(full, listing.duration_of(window), alt.group(1) if alt else ""))
            fresh += 1
        if not fresh:
            break
    return out


def entry(url, dur, title=""):
    wid = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "host": "hooporn.com",
        "title": title or wid,
        "dur": dur,
        "page": url,
        "embed": "",
        "direct": False,
    }
