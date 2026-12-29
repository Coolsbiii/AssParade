"""pornstellar.com — AssParade studio index (76 scenes), same codebase as allpornstream."""
import re

from hosts import listing
from hosts.allpornstream import MIRRORS, _with_embed

SITE = "https://pornstellar.com"
BASE = SITE + "/producers/ass-parade"
VIDEO_RE = re.compile(r'href="(?:https://pornstellar\.com)?(/post/([0-9a-f-]{8,})/[^"]*)"')


def scrape():
    import util

    out = []
    for href, dur in listing.crawl(BASE, VIDEO_RE):
        url = href if href.startswith("http") else SITE + href
        out.append(entry(url, dur))
    return util.pool_map_safe(_with_embed, out, workers=4)


def entry(url, dur):
    uid = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "pornstellar.com",
        "title": re.sub(r"^ass-parade-", "", slug).replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": "",
        "direct": False,
        "_uid": uid,
    }
