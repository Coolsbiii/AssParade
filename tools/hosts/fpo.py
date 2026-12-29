"""fpo.xxx — AssParade search; kt_player embeds at /embed/<id>."""
import re

from hosts import listing

SITE = "https://www.fpo.xxx"
BASES = (SITE + "/search/assparade/", SITE + "/search/ass-parade/")
VIDEO_RE = re.compile(r'href="(https://www\.fpo\.xxx/video/(\d+)/[^"]+)"')


def scrape():
    out, seen = [], set()
    for base in BASES:
        for url, dur in listing.crawl(base, VIDEO_RE):
            if url not in seen:
                seen.add(url)
                out.append(entry(url, dur))
    return out


def entry(url, dur):
    vid = re.search(r"/video/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "host": "fpo.xxx",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url.rstrip("/") + "/",
        "embed": f"{SITE}/embed/{vid}",
        "direct": True,
    }
