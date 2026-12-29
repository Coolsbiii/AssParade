"""faplane.com — AssParade search with the 30+ min filter; /video/<id>/<slug>/ pages."""
import re

from hosts import listing

SITE = "https://faplane.com"
BASES = (
    SITE + "/search?q=assparade&duration=long",
    SITE + "/search?q=ass+parade&duration=long",
    SITE + "/category/assparade",
)
VIDEO_RE = re.compile(r'href="(?:https://faplane\.com)?(/video/(\d+)/[^"]+)"')
HASH_TAIL = re.compile(r"-[0-9a-f]{8}$")


def scrape():
    out, seen = [], set()
    for base in BASES:
        for href, dur in listing.crawl(base, VIDEO_RE):
            url = href if href.startswith("http") else SITE + href
            if url in seen:
                continue
            seen.add(url)
            out.append(entry(url, dur))
    return out


def entry(url, dur):
    vid = re.search(r"/video/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    title = HASH_TAIL.sub("", slug).replace("-", " ")
    return {
        "host": "faplane.com",
        "title": title,
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/embed/{vid}/",
        "direct": True,
    }
