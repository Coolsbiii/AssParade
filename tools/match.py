"""Join AssParade's own catalogue with the free-host sources.

A source only counts when the free copy itself is full length (30:00 or longer) and
either its printed runtime matches the studio's own runtime (the API's
videos.mediabook.length, seconds) or the title tokens agree outright. Performer
names decide tube uploads titled only "AssParade - <name>". Every candidate is
within DUR_NEAR_S of the studio runtime, so the scan is a bisect over runtimes
plus a handful of scenes — 30k host entries cost seconds, not minutes.
The site's list is the catalogue scenes with at least one such source and a
runtime of 30 minutes or longer — Olivia's floor: every scene on the site is
full length.
"""
import bisect
import re

import util

FULL_LENGTH_S = 30 * 60
DUR_TOLERANCE_S = 3        # same file, same seconds
DUR_NEAR_S = 10            # re-encode drift tolerated with a performer name + title overlap
TITLE_ONLY_OK = 0.7        # title alone is close enough when the runtime drifted
TITLE_AND_DUR_OK = 0.25    # a few title words plus the exact runtime
ACTOR_NEAR_OK = 0.25
MAX_PER_HOST = 2           # duplicate uploads of one scene on one host
MAX_SOURCES = 6
# Olivia's rule: no compilations on the site — a host upload whose title says it is one
# never becomes a scene's source (its runtime would rarely match a studio scene anyway).
COMPILATION_RE = re.compile(
    r"\b(?:comp|comps|compilation|compilations|compiled|vol\.?\s*\d+|volume\s*\d+|"
    r"best\s+of|best-of|collection|anthology|mega\s?mix|full\s+dvd|special\s+edition|"
    r"all\s+stars|mix\s*\d+)\b", re.I)
HOST_RANK = {
    "porntrex.com": 0, "megatube.xxx": 1, "freepornvideos.xxx": 1, "fpo.xxx": 2, "txxx.com": 2,
    "eporner.com": 3, "upornia.com": 3, "xvideos.com": 3, "xnxx.com": 3, "tnaflix.com": 3,
    "faplane.com": 4, "hooporn.com": 5, "hqporner.com": 5, "allpornstream.com": 6,
    "pornstellar.com": 6,
}


def build(catalog, sources):
    """[scene] ready for the site: catalogue fields + the sources that matched."""
    ranked = sorted(catalog, key=lambda s: s.get("dur") or 0)
    durs = [s.get("dur") or 0 for s in ranked]
    tokens = {scene["slug"]: set(util.title_tokens(scene["title"])) for scene in ranked}
    names = {scene["slug"]: [a.get("name", "") for a in (scene.get("actors") or [])]
             for scene in ranked}
    attached = {}
    for src in sources:
        scene = _best_match(src, ranked, durs, tokens, names)
        if scene:
            attached.setdefault(scene["slug"], []).append(src)
    scenes = []
    for scene in catalog:
        matched = _dedupe(attached.get(scene["slug"], []))
        if not matched:
            continue
        runtime = scene.get("dur") or max((s.get("dur") or 0 for s in matched), default=0)
        if runtime < FULL_LENGTH_S:
            continue
        scenes.append(_scene(scene, runtime, matched))
    scenes.sort(key=lambda item: (item.get("date", ""), item.get("id") or 0), reverse=True)
    return scenes


def _best_match(src, ranked, durs, tokens, names):
    if not isinstance(src, dict) or not src.get("host"):
        return None
    src_dur = src.get("dur") or 0
    if src_dur < FULL_LENGTH_S:
        return None            # the host copy itself must be full length
    if COMPILATION_RE.search(src.get("title") or ""):
        return None            # compilations never sit on the site
    src_tokens = set(util.title_tokens(src.get("title", "")))
    src_names = util.name_tokens(src.get("title", ""))
    hint = util.name_tokens(src.get("query", ""))
    models = src.get("models") or []
    lo = bisect.bisect_left(durs, src_dur - DUR_NEAR_S)
    hi = bisect.bisect_right(durs, src_dur + DUR_NEAR_S)
    best, best_score, ties = None, 0.0, 0
    for i in range(lo, hi):
        scene = ranked[i]
        score = _score(src_dur, src_tokens, src_names, hint, scene,
                       tokens[scene["slug"]], names[scene["slug"]], models)
        if score <= 0:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if not best or ties != 1:
        return None
    return best


def _score(src_dur, src_tokens, src_names, hint, scene, scene_tokens, names, models=()):
    sim = _similarity(src_tokens, scene_tokens)
    scene_dur = scene.get("dur") or 0
    diff = abs(src_dur - scene_dur) if scene_dur else 999
    exact = diff <= DUR_TOLERANCE_S
    near = diff <= DUR_NEAR_S
    actor = _actor_hit(src_names, names, hint, models)
    if exact and actor:
        return 4.0 + sim
    if exact and sim >= TITLE_AND_DUR_OK:
        return 3.0 + sim
    if near and actor and sim >= ACTOR_NEAR_OK:
        return 2.5 + sim
    if sim >= TITLE_ONLY_OK:
        return 2.0 + sim
    return 0.0


def _actor_hit(src_names, names, hint=(), models=()):
    """A performer in the cast: either the host's search word is that performer
    (per-performer sweeps), the host tagged her on the page, or the full two-token
    name is printed in the title."""
    if hint:
        hint = list(hint)
        for name in names:
            if util.name_tokens(name) == hint:
                return True
    for model in models:
        toks = util.name_tokens(model)
        if len(toks) < 2:
            continue
        for name in names:
            if util.name_tokens(name) == toks:
                return True
    if not src_names:
        return False
    for name in names:
        toks = util.name_tokens(name)
        if len(toks) < 2:
            continue
        for i in range(0, len(src_names) - len(toks) + 1):
            if src_names[i:i + len(toks)] == toks:
                return True
    return False


def _similarity(a, b):
    """Jaccard, or containment (discounted) when a host retitles with extra words."""
    inter = len(a & b)
    if not inter:
        return 0.0
    jaccard = inter / len(a | b)
    contain = (inter / min(len(a), len(b))) * 0.9
    return max(jaccard, contain)


def _dedupe(sources):
    """One entry per host page, best hosts first, a couple per host, capped."""
    kept = {}
    for src in sources:
        key = src.get("page") or src.get("embed")
        if key and key not in kept:
            kept[key] = src
    ordered = sorted(kept.values(),
                     key=lambda s: (HOST_RANK.get(s.get("host", ""), 9), s.get("dur") or 0))
    out, per_host = [], {}
    for src in ordered:
        host = src.get("host", "")
        if per_host.get(host, 0) >= MAX_PER_HOST:
            continue
        per_host[host] = per_host.get(host, 0) + 1
        out.append(src)
        if len(out) >= MAX_SOURCES:
            break
    return out


def _scene(scene, runtime, matched):
    return {
        "id": scene["id"],
        "slug": scene["slug"],
        "title": scene["title"],
        "date": scene.get("date", ""),
        "dur": runtime,
        "desc": scene.get("desc", ""),
        "art": scene.get("art") or "",
        "thumb": scene.get("thumb") or scene.get("art") or "",
        "actors": scene.get("actors", []),
        "tags": scene.get("tags", []),
        "views": scene.get("views", 0),
        "sources": [_source(s) for s in matched],
    }


def _source(src):
    return {
        "host": src.get("host", ""),
        "embed": src.get("embed", ""),
        "page": src.get("page", ""),
        "dur": src.get("dur", 0),
    }
