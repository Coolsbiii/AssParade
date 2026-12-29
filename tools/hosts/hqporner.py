"""m.hqporner.com — AssParade search; the watch page holds the mydaddy.cc embed."""
import re

from hosts import listing

SEARCHES = ("https://hqporner.com/?q=assparade", "https://m.hqporner.com/?q=assparade")
VIDEO_RE = re.compile(r'href="(?:https?://(?:m\.)?hqporner\.com)?(/hdporn/(\d+)-[^"]+)"')


def scrape():
    out, seen, last_err = [], set(), None
    for search in SEARCHES:
        try:
            found = listing.crawl(search, VIDEO_RE)
        except Exception as err:  # noqa: BLE001 - one blocked hostname leaves the other to try
            last_err = err
            continue
        for href, dur in found:
            url = href if href.startswith("http") else "https://m.hqporner.com" + href
            if url in seen:
                continue
            seen.add(url)
            out.append(entry(url, dur))
        if out:
            break
    if not out and last_err:
        raise last_err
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
