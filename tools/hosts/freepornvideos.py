"""freepornvideos.xxx — KVS tube with an Ass Parade studio channel listing full scenes
('Ganzes Video'); the watch page carries the mp4 in a <source> tag plus /de/embed/<id>."""
import re

from hosts import listing

SITE = "https://www.freepornvideos.xxx"
BASE = SITE + "/de/sites/ass-parade/"
VIDEO_RE = re.compile(r'href="(?:https?://www\.freepornvideos\.xxx)?(/de/videos/(\d+)/[^"]+)"')
MAX_PAGES = 4             # the channel paged only to page 2 in probes; ceiling keeps the walk short


def scrape():
    out = []
    for href, dur in listing.crawl(BASE, VIDEO_RE, max_pages=MAX_PAGES):
        url = href if href.startswith("http") else SITE + href
        out.append(entry(url, dur))
    return out


def entry(url, dur):
    vid = re.search(r"/videos/(\d+)/", url).group(1)
    slug = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    return {
        "host": "freepornvideos.xxx",
        "title": slug.replace("-", " "),
        "dur": dur,
        "page": url,
        "embed": f"{SITE}/de/embed/{vid}",
        "direct": True,
    }
