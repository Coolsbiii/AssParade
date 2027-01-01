"""Title sweep: for catalogue scenes still without a source, search each free host by the
studio's own title (slugified). Tube uploads often carry the official title verbatim;
match.py still demands the studio runtime before anything is published.

Runs as one bounded pool: every task is (host, scene) and every worker holds one request.
xvideos cards print the minute only, so its task checks the watch page of any card whose
minute lies inside XV_SLACK_S of the studio runtime before it becomes a source.
"""
import json
import urllib.parse

import net
import util
from hosts import (eporner, fpo, listing, megatube, pornhub, pornone, porntrex, pussyspace,
                   spankbang, tnaflix, xhamster, xnxx, xvideos)

WORKERS = 8
MAX_SCENES = 600
EP_PAGE_SIZE = 20
XV_SLACK_S = 180           # xvideos cards print the minute only; the watch page has the exact one
PS_SLACK_S = 150           # pussyspace truncates its cards to the minute; match.py goes coarse
TN_SLACK_S = 20            # tnaflix prints the runtime to the second on every card
PO_SLACK_S = 20            # pornone prints the runtime to the second on every card


def sweep(scenes):
    """[source entry] found by title for the given (still unmatched) catalogue scenes."""
    tasks = []
    for scene in (scenes or [])[:MAX_SCENES]:
        slug = util.slugify(scene.get("title") or "")
        title = " ".join(util.title_tokens(scene.get("title") or "")[:8]) or slug
        if not slug:
            continue
        tasks.append(("pt", slug))
        tasks.append(("fpo", slug))
        tasks.append(("mg", slug))
        if title:
            tasks.append(("ep", title))
            tasks.append(("xv", (title, scene.get("dur") or 0)))
            tasks.append(("xn", (title, scene.get("dur") or 0)))
            tasks.append(("ps", (title, scene.get("dur") or 0)))
            tasks.append(("ph", (title, scene.get("dur") or 0)))
            tasks.append(("xh", (title, scene.get("dur") or 0)))
            tasks.append(("tn", (title, scene.get("dur") or 0)))
            tasks.append(("po", (title, scene.get("dur") or 0)))
            tasks.append(("sb", (title, scene.get("dur") or 0)))
    found = util.pool_map_safe(_fetch, tasks, workers=WORKERS)
    out = []
    for rows in found:
        if isinstance(rows, list):
            out.extend(rows)
    return out


def _fetch(task):
    host, key = task
    if host == "pt":
        items = listing.one_page(f"{porntrex.SITE}/search/{key}/", porntrex.VIDEO_RE)
        return [porntrex.entry(_abs(porntrex.SITE, href), dur) for href, dur in items]
    if host == "fpo":
        items = listing.one_page(f"{fpo.SITE}/search/{key}/", fpo.VIDEO_RE)
        return [fpo.entry(_abs(fpo.SITE, href), dur) for href, dur in items]
    if host == "mg":
        html = net.fetch(f"{megatube.SITE}/search/{key}/")
        return [megatube.entry(_abs(megatube.SITE, href), dur)
                for href, dur in megatube._items(html)]
    if host == "xv":
        query, target = key
        cards = xvideos.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= XV_SLACK_S)][:2]
        return xvideos.watch_entries(picks)
    if host == "xn":
        query, target = key
        cards = xnxx.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= XV_SLACK_S)][:2]
        return xnxx.watch_entries(picks)
    if host == "ps":
        query, target = key
        cards = pussyspace.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= PS_SLACK_S)][:2]
        return [pussyspace.entry(c) for c in picks]
    if host == "ph":
        query, target = key
        cards = pornhub.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= XV_SLACK_S)][:2]
        return [pornhub.entry(c) for c in picks]
    if host == "xh":
        query, target = key
        cards = xhamster.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= XV_SLACK_S)][:2]
        return [xhamster.entry(c) for c in picks]
    if host == "tn":
        query, target = key
        cards = tnaflix.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= TN_SLACK_S)][:2]
        return [tnaflix.entry(c) for c in picks]
    if host == "po":
        query, target = key
        cards = pornone.search_cards(query, pages=1)
        picks = [c for c in cards
                 if target < 60 or (c["dur"] and abs(c["dur"] - target) <= PO_SLACK_S)][:2]
        return [pornone.entry(c) for c in picks]
    if host == "sb":
        query, target = key
        return spankbang.title_entries(query, target)
    if host == "ep":
        query = urllib.parse.quote_plus(key)
        payload = json.loads(net.fetch(
            f"{eporner.API}?query={query}&per_page={EP_PAGE_SIZE}&page=1&format=json"))
        out = []
        for video in payload.get("videos") or []:
            vid = str(video.get("id") or "")
            if not vid:
                continue
            out.append({
                "host": "eporner.com",
                "title": video.get("title") or vid,
                "dur": int(video.get("length_sec") or 0),
                "page": video.get("url") or f"{eporner.SITE}/video-{vid}/",
                "embed": video.get("embed") or f"{eporner.SITE}/embed/{vid}/",
                "direct": True,
            })
        return out
    return []


def _abs(site, href):
    return href if href.startswith("http") else site + href
