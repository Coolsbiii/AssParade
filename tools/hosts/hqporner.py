"""m.hqporner.com — AssParade search (6 hits); the watch page holds the mydaddy.cc embed."""
import re

from hosts import listing

SEARCH = "https://m.hqporner.com/?q=assparade"
VIDEO_RE = re.compile(r'href="(?:https?://(?:m\.)?hqporner\.com)?(/hdporn/(\d+)-[^"]+)"')


def scrape():
    out, seen = [], set()
    for href, dur in listing.crawl(SEARCH, VIDEO_RE):
        url = href if href.startswith("http") else "https://m.hqporner.com" + href
        if url in seen:
            continue
        seen.add(url)
        out.append(entry(url, dur))
    return out


def entry(url, dur):
    found = re.search(r"/hdporn/(\d+)-([^.]*)\.html", url)
    vid = found.group(1) if found else re.search(r"/hdporn/(\d+)", url).group(1)
    slug = (found.group(2) if found else vid).replace("_", " ")
    page = url.replace("m.hqporner.com", "hqporner.com").replace("http://", "https://")
    return {
        "host": "hqporner.com",
        "title": slug,
        "dur": dur,
        "page": page,
        "embed": "",
        "direct": False,
    }
