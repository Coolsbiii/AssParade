"""One-off probe: what the missing scenes look like and whether new methods reach them.

Prints, for the CI log:
  - the catalogue scenes still without a source: by year, who is in them
  - what xvideos returns to a GitHub runner (search pages, channel, watch page, mp4)
  - what pornone.com and xzeroprice.com return (cards, links, durations)
Run from .github/workflows/xv_probe.yml (workflow_dispatch). Not part of the catalog run.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
           "Accept-Language": "en-US,en;q=0.9"}
TIMEOUT_S = 15
WATCH = ("https://www.xvideos.com/video.kidcvibecb6/"
         "bangbros_-_klassische_arschparade_mit_sara_jay_and_jessi_summers_vollvideo_")
PAGES = (
    "https://www.xvideos.com/?k=assparade&durf=20min_more&sort=length",
    "https://www.tnaflix.com/search?what=assparade&page=1",
)
LEADS = (
    ("ps_plain", "https://www.pussyspace.com/classic-ass-parade/"),
    ("ps_jina", "https://r.jina.ai/https://www.pussyspace.com/classic-ass-parade/"),
    ("xh_search", "https://xhamster.com/search/assparade"),
    ("xh_watch", "https://xhamster.com/videos/sarah-james-loves-dick-in-her-ass-xhPnioY"),
    ("ph_search", "https://www.pornhub.com/video/search?search=assparade"),
    ("ph_watch", "https://www.pornhub.com/view_video.php?viewkey=646cd42e6418c"),
    ("hq_jina", "https://r.jina.ai/https://m.hqporner.com/?q=assparade"),
)
TNA_WATCH = ("https://www.tnaflix.com/amateur-porn/"
             "Katja-kassin-jada-fire-massive-anal-pounding-watch-online.mp4/video11683453")


def main():
    with open(os.path.join(ROOT, "data", "catalog.json"), encoding="utf-8") as handle:
        cat = json.load(handle)
    with open(os.path.join(ROOT, "data", "scenes.json"), encoding="utf-8") as handle:
        scenes = json.load(handle)
    rows = cat["scenes"]
    have = {s["slug"] for s in scenes["scenes"]}
    missing = [r for r in rows if r.get("slug") not in have and (r.get("dur") or 0) >= 1800]
    tiny = [r for r in rows if r.get("slug") not in have and (r.get("dur") or 0) < 60]
    mid = [r for r in rows if r.get("slug") not in have and 60 <= (r.get("dur") or 0) < 1800]
    print("MISSING", len(missing), "of", len(rows), "tiny", len(tiny), "mid", len(mid))
    by_year = {}
    for row in missing:
        year = (row.get("date") or "?")[:4]
        by_year[year] = by_year.get(year, 0) + 1
    print("BY_YEAR", json.dumps(dict(sorted(by_year.items()))))
    for url in PAGES:
        _inspect(url)
    _watch(WATCH)
    _tnaflix()
    _title_search(missing)
    for name, url in LEADS:
        _lead(name, url)
    _official(rows)
    _catalog_api()


def _catalog_api():
    """One raw API page: is the tour API still returning the whole catalogue with runtimes?"""
    try:
        import catalog
        jwt = catalog._boot_jwt()
        url = (catalog.API + "?adaptiveStreamingOnly=false&orderBy=-dateReleased&type=scene"
               "&limit=48&offset=0")
        res = get(url, extra={"Instance": jwt, "Accept": "application/json"})
        body = res.get("body") or ""
        payload = json.loads(body)
        rows = payload.get("result") or []
        row = rows[0] if rows else {}
        mb = ((row.get("videos") or {}).get("mediabook") or {})
        print("API", json.dumps({
            "status": res.get("status"), "meta": payload.get("meta"), "rows": len(rows),
            "first": {"id": row.get("id"), "date": row.get("dateReleased"),
                      "title": (row.get("title") or "")[:50],
                      "mb_length": mb.get("length"), "mb_keys": list(mb.keys())[:8]},
        }))
    except Exception as err:  # noqa: BLE001 - the probe reports, never fails the job
        print("API_ERR", str(err)[:200])


def get(url, extra=None, timeout=TIMEOUT_S):
    headers = dict(HEADERS)
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read(3_000_000)
            return {"status": res.status, "len": len(raw),
                    "type": res.headers.get("content-type", ""),
                    "body": raw.decode("utf-8", "replace")}
    except Exception as err:  # noqa: BLE001 - every failure is just a line in the log
        return {"status": 0, "len": 0, "type": "", "body": "", "error": str(err)[:200]}


def _lead(name, url):
    res = get(url, timeout=30)
    body = res.get("body") or ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
    print("LEAD", json.dumps({
        "name": name, "status": res.get("status"), "len": len(body),
        "type": res.get("type"), "error": res.get("error"),
        "title": _grab(r"<title>([^<]+)", body)[:70],
        "video_links": len(re.findall(r"/video", body)),
        "mp4": len(re.findall(r"\.mp4", body)),
        "m3u8": len(re.findall(r"\.m3u8", body)),
        "vkeys": body.count('data-video-vkey="'),
        "durations": len(re.findall(r'"videoDuration":\d+', body)),
        "cf": ("Just a moment" in body or "challenge-platform" in body
               or "turnstile" in body.lower()),
        "text": text[:260],
    }))


def _official(rows):
    tiny = [r for r in rows if (r.get("dur") or 0) < 60][:2]
    for row in tiny:
        url = f"https://www.assparade.com/video/{row['id']}/"
        res = get(url)
        body = res.get("body") or ""
        print("OFFICIAL", json.dumps({
            "id": row["id"], "status": res.get("status"), "len": len(body),
            "error": res.get("error"),
            "dur_meta": re.findall(r'"(?:duration|length)"\s*:\s*"?([0-9PTMSH.:]+)', body)[:8],
            "title": _grab(r"<title>([^<]+)", body)[:60],
        }))


def _inspect(url):
    res = get(url)
    body = res.get("body") or ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
    print("PAGE", json.dumps({
        "url": url, "status": res.get("status"), "len": len(body),
        "type": res.get("type"), "error": res.get("error"),
        "title": _grab(r"<title>([^<]+)", body)[:70],
        "video_blocks": body.count('<div id="video_'),
        "data_eid": body.count("data-eid="),
        "thumb_block": body.count("thumb-block"),
        "video_hrefs": len(re.findall(r'href="[^"]*video[^"]*"', body)),
        "sample_hrefs": re.findall(r'href="([^"]*video[^"]*)"', body)[:5],
        "text": text[:420],
    }))


def _watch(url):
    res = get(url)
    html = res.get("body") or ""
    mp4 = _grab(r"setVideoUrlHigh\('([^']+)'", html) or _grab(r"setVideoUrlLow\('([^']+)'", html)
    print("WATCH", json.dumps({
        "status": res.get("status"), "len": len(html), "error": res.get("error"),
        "dur": _grab(r'og:duration" content="(\d+)"', html),
        "title": _grab(r"<title>([^<]+)", html)[:70],
        "models": re.findall(r"/pornstars/([a-z0-9_]+)", html)[:5],
        "mp4": mp4[:110],
        "hls": _grab(r"setVideoHLS\('([^']+)'", html)[:100],
    }))
    if not mp4:
        return
    req = urllib.request.Request(mp4, headers={**HEADERS, "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res2:
            print("MP4", res2.status, res2.headers.get("content-type"),
                  res2.headers.get("content-range"), len(res2.read(1024)))
    except Exception as err:  # noqa: BLE001
        print("MP4_ERR", str(err)[:200])


def _tnaflix():
    page = get(TNA_WATCH)
    html = page.get("body") or ""
    srcs = re.findall(r'<source[^>]+src="([^"]+\.mp4[^"]*)"[^>]*>', html)
    print("TNA_WATCH", json.dumps({
        "status": page.get("status"), "len": len(html), "error": page.get("error"),
        "sources": len(srcs), "first": (srcs[0][:100] if srcs else ""),
    }))
    if not srcs:
        return
    req = urllib.request.Request(srcs[0], headers={**HEADERS, "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res2:
            print("TNA_MP4", res2.status, res2.headers.get("content-type"),
                  res2.headers.get("content-range"), len(res2.read(1024)))
    except Exception as err:  # noqa: BLE001
        print("TNA_MP4_ERR", str(err)[:200])


def _title_search(missing):
    for row in missing[:3]:
        query = " ".join(util.title_tokens(row.get("title") or "")[:8])
        url = "https://www.xvideos.com/?k=" + urllib.parse.quote_plus(query) + "&durf=20min_more"
        res = get(url)
        body = res.get("body") or ""
        print("T_SEARCH", json.dumps({
            "scene": row.get("title"), "dur": row.get("dur"), "q": query,
            "status": res.get("status"), "len": len(body),
            "video_blocks": body.count('<div id="video_'),
            "text": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))[:260],
        }))


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""


if __name__ == "__main__":
    main()
