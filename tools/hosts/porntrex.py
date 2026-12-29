"""porntrex.com — AssParade search (30+ min filter) + both tags; kt_player embeds at /embed/<id>."""
import re

from hosts import listing

SITE = "https://www.porntrex.com"
BASES = (
    SITE + "/search/assparade/thirty-all-min/",
    SITE + "/search/assparade/",
    SITE + "/search/ass-parade/thirty-all-min/",
    SITE + "/tags/ass-parade/",
    SITE + "/tags/assparade/",
)
VIDEO_RE = re.compile(r'href="(https://www\.porntrex\.com/video/(\d+)/[^"]+)"')


def scrape():
    out, seen = [], set()
    for base in BASES:
        for url, dur in listing.crawl(base, VIDEO_RE):
            if url in seen:
                continue
            seen.add(url)
            out.append(entry(url, dur))
    return out


def entry(url, dur):
    vid = re.search(r"/video/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "porntrex.com",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/embed/{vid}",
        "direct": True,
    }
