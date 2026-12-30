"""One-off probe: what the missing scenes look like and whether new methods reach them.

Prints, for the CI log:
  - the catalogue scenes still without a source: by year, who is in them, samples
  - whether xvideos answers a GitHub runner, and what its search cards, watch page
    and mp4 look like
  - whether web search (DuckDuckGo, Bing) answers
  - which extra tubes answer at all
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
EXTRA_TUBES = (
    "https://www.pornone.com/search/?q=assparade",
    "https://www.sexvid.porn/search/assparade/",
    "https://xzeroprice.com/channel/assparade",
    "https://www.anyporn.com/search/assparade/",
    "https://www.pornhat.com/search?q=assparade",
    "https://www.porntube.com/search?q=assparade",
)


def main():
    with open(os.path.join(ROOT, "data", "catalog.json"), encoding="utf-8") as handle:
        cat = json.load(handle)
    with open(os.path.join(ROOT, "data", "scenes.json"), encoding="utf-8") as handle:
        scenes = json.load(handle)
    rows = cat["scenes"]
    have = {s["slug"] for s in scenes["scenes"]}
    missing = [r for r in rows if r.get("slug") not in have and (r.get("dur") or 0) >= 1800]
    print("MISSING", len(missing), "of", len(rows))
    by_year = {}
    for row in missing:
        year = (row.get("date") or "?")[:4]
        by_year[year] = by_year.get(year, 0) + 1
    print("BY_YEAR", json.dumps(dict(sorted(by_year.items()))))
    actors = {}
    for row in missing:
        for actor in row.get("actors") or []:
            name = (actor.get("name") or "").strip()
            if name and (not actor.get("gender") or actor.get("gender") == "female"):
                actors[name] = actors.get(name, 0) + 1
    print("TOP_ACTORS", [(n, c) for n, c in sorted(actors.items(), key=lambda kv: (-kv[1], kv[0]))[:30]])
    print("SAMPLE_ROWS")
    for row in missing[:12]:
        print(" -", (row.get("date") or "")[:10], row.get("dur"), "|", row.get("title"), "|",
              ", ".join(a.get("name", "") for a in (row.get("actors") or [])))
    _probe_xvideos(missing)
    _probe_search()
    _probe_tubes()


def get(url, extra=None):
    headers = dict(HEADERS)
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:
            raw = res.read(3_000_000)
            return {"status": res.status, "len": len(raw),
                    "type": res.headers.get("content-type", ""),
                    "body": raw.decode("utf-8", "replace")}
    except Exception as err:  # noqa: BLE001 - every failure is just a line in the log
        return {"status": 0, "len": 0, "type": "", "body": "", "error": str(err)[:200]}


def _brief(res):
    return {k: res.get(k) for k in ("status", "len", "type", "error")}


def _probe_xvideos(missing):
    res = get("https://www.xvideos.com/?k=assparade&durf=20min_more&sort=length")
    print("XV_SEARCH", _brief(res))
    cards = _xv_cards(res.get("body") or "")
    print("XV_CARDS", len(cards), cards[:3])
    if not cards:
        print("XV_HEAD", re.sub(r"\s+", " ", (res.get("body") or "")[:300]))
        return
    href = cards[0]["href"]
    page = get(href if href.startswith("http") else "https://www.xvideos.com" + href)
    html = page.get("body") or ""
    print("XV_PAGE", _brief(page))
    mp4 = _grab(r"setVideoUrlHigh\('([^']+)'", html) or _grab(r"setVideoUrlLow\('([^']+)'", html)
    print("XV_PAGE_FIELDS", json.dumps({
        "dur": _grab(r'og:duration" content="(\d+)"', html),
        "title": _grab(r"<title>([^<]+)", html)[:80],
        "models": re.findall(r"/pornstars/([a-z0-9_]+)", html)[:5],
        "mp4": mp4[:100],
        "hls": _grab(r"setVideoHLS\('([^']+)'", html)[:90],
    }))
    if mp4:
        req = urllib.request.Request(mp4, headers={**HEADERS, "Range": "bytes=0-1023"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res2:
                chunk = res2.read(1024)
                print("XV_MP4", res2.status, res2.headers.get("content-type"),
                      res2.headers.get("content-range"), len(chunk))
        except Exception as err:  # noqa: BLE001
            print("XV_MP4_ERR", str(err)[:200])
    _xv_title_probe(missing)


def _xv_title_probe(missing):
    """How many cards does a missing scene's own title bring up?"""
    for row in missing[:4]:
        query = " ".join(util.title_tokens(row.get("title") or "")[:8])
        if not query:
            continue
        url = "https://www.xvideos.com/?k=" + urllib.parse.quote_plus(query) + "&durf=20min_more"
        res = get(url)
        cards = _xv_cards(res.get("body") or "")
        print("XV_TITLE", json.dumps({
            "scene": row.get("title"), "dur": row.get("dur"), "q": query,
            "status": res.get("status"), "cards": len(cards),
            "hits": [{"t": c["title"][:60], "d": c["dur"]} for c in cards[:3]],
        }))


def _probe_search():
    q = urllib.parse.quote_plus("assparade full video")
    ddg = get("https://html.duckduckgo.com/html/?q=" + q)
    body = ddg.get("body") or ""
    print("DDG", _brief(ddg), "results", len(re.findall(r'class="result__a"', body)),
          "links", len(re.findall(r"uddg=", body)))
    bing = get("https://www.bing.com/search?q=" + q)
    bbody = bing.get("body") or ""
    print("BING", _brief(bing), "h2", len(re.findall(r"<h2[^>]*><a ", bbody)))
    lite = get("https://lite.duckduckgo.com/lite/?q=" + q)
    print("DDG_LITE", _brief(lite), "links", len(re.findall(r'class="result-link"', lite.get("body") or "")))


def _probe_tubes():
    for url in EXTRA_TUBES:
        res = get(url)
        body = (res.get("body") or "").lower()
        print("TUBE", url, _brief(res), "hits", body.count("assparade"),
              "videos", len(re.findall(r"/(?:video|videos)/", body)))


def _xv_cards(body):
    out = []
    for chunk in (body or "").split('<div id="video_')[1:]:
        eid = _grab(r'data-eid="([a-z0-9]+)"', chunk)
        href = _grab(r'href="(/video\.[^"]+)"', chunk)
        if not eid or not href:
            continue
        out.append({
            "eid": eid,
            "href": href,
            "title": _grab(r'title="([^"]+)"', chunk),
            "dur": " ".join(_grab(r'class="duration">\s*([^<]+)<', chunk).split()),
        })
    return out


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""


if __name__ == "__main__":
    main()
