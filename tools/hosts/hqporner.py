"""m.hqporner.com — AssParade search (6 hits); the watch page holds the mydaddy.cc embed."""
import re

from hosts import listing

SEARCH = "https://m.hqporner.com/?q=assparade"
VIDEO_RE = re.compile(r'href="(https?://(?:m\.)?hqporner\.com/hdporn/(\d+)-[^"]+)"')


def scrape():
    out = []
    for url, dur in listing.crawl(SEARCH, VIDEO_RE):
        out.append(entry(url, dur))
    return out


def entry(url, dur):
    found = re.search(r"/hdporn/(\d+)-([^.]*)\.html", url)
    vid = found.group(1) if found else re.search(r"/hdporn/(\d+)", url).group(1)
    slug = (found.group(2) if found else vid).replace("_", " ")
    return {
        "host": "hqporner.com",
        "title": slug,
        "dur": dur,
        "page": url.replace("m.hqporner.com", "hqporner.com").replace("http://", "https://"),
        "embed": "",
        "direct": False,
    }
