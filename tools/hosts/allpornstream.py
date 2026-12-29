"""allpornstream.com — AssParade studio index (99 scenes) with full-length durations.

The post page carries no native <video>: it lists mirror players (Streamtape, Lulustream,
Mixdrop, …). The first mirror embed found on the page becomes our iframe fallback.
"""
import re

import net
import util
from hosts import listing

SITE = "https://allpornstream.com"
BASE = SITE + "/producers/ass-parade"
VIDEO_RE = re.compile(r'href="(?:https://allpornstream\.com)?(/post/([0-9a-f-]{8,})/[^"]*)"')
MIRRORS = (
    (re.compile(r"streamtape\.com/[ve]/([A-Za-z0-9]+)"), "https://streamtape.com/e/{}/"),
    (re.compile(r"lulustream\.com/[ed]/([A-Za-z0-9]+)"), "https://lulustream.com/e/{}/"),
    (re.compile(r"mixdrop\.[a-z]+/[ef]/([A-Za-z0-9]+)"), "https://mixdrop.ag/e/{}/"),
    (re.compile(r"doodstream\.com/[ed]/([A-Za-z0-9]+)"), "https://doodstream.com/e/{}/"),
)


def scrape():
    out = []
    for href, dur in listing.crawl(BASE, VIDEO_RE):
        url = href if href.startswith("http") else SITE + href
        out.append(entry(url, dur))
    return util.pool_map_safe(_with_embed, out, workers=8)


def _with_embed(entry):
    if not isinstance(entry, dict) or "error" in entry:
        return entry
    try:
        markup = net.fetch(entry["page"])
        for pattern, template in MIRRORS:
            found = pattern.search(markup)
            if found:
                entry["embed"] = template.format(found.group(1))
                entry["direct"] = True
                break
    except Exception:  # noqa: BLE001 - no embed leaves the source page as the fallback
        pass
    return entry


def entry(url, dur):
    uid = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "allpornstream.com",
        "title": _title(url),
        "dur": dur,
        "page": url,
        "embed": "",
        "direct": False,
        "_uid": uid,
    }


def _title(url):
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return re.sub(r"^ass-parade-", "", slug).replace("-", " ")
