"""Join AssParade's own catalogue with the free-host sources.

A source only counts when the runtime the host prints matches the studio's own runtime
(the API's videos.mediabook.length, seconds) or the title tokens agree outright.
Performer names decide tube uploads that are titled only "AssParade - <name>".
The site's list is the catalogue scenes with at least one such source and a runtime of
30 minutes or longer — Olivia's floor: every scene on the site is full length.
"""
import util

FULL_LENGTH_S = 30 * 60
DUR_TOLERANCE_S = 3        # same file, same seconds
DUR_NEAR_S = 90            # re-encode drift tolerated when the performer name confirms
TITLE_ONLY_OK = 0.62       # title alone is close enough (host printed no runtime)
TITLE_AND_DUR_OK = 0.3     # weaker title, confirmed by the runtime
HOST_RANK = {
    "porntrex.com": 0, "fpo.xxx": 1, "eporner.com": 2,
    "faplane.com": 3, "hqporner.com": 4, "allpornstream.com": 5,
}


def build(catalog, sources):
    """[scene] ready for the site: catalogue fields + the sources that matched."""
    tokens = {scene["slug"]: set(util.title_tokens(scene["title"])) for scene in catalog}
    names = {scene["slug"]: [a.get("name", "") for a in (scene.get("actors") or [])]
             for scene in catalog}
    attached = {}
    for src in sources:
        if not isinstance(src, dict) or not src.get("host"):
            continue
        found = _best_match(src, catalog, tokens, names)
        if found:
            attached.setdefault(found["slug"], []).append(src)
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


def _best_match(src, catalog, tokens, names):
    src_tokens = set(util.title_tokens(src.get("title", "")))
    src_names = util.name_tokens(src.get("title", ""))
    best, best_score, ties = None, 0.0, 0
    for scene in catalog:
        score = _score(src, src_tokens, src_names, scene, tokens[scene["slug"]], names[scene["slug"]])
        if score <= 0:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if not best or ties != 1:
        return None
    return best


def _score(src, src_tokens, src_names, scene, scene_tokens, names):
    sim = _similarity(src_tokens, scene_tokens)
    src_dur, scene_dur = src.get("dur") or 0, scene.get("dur") or 0
    diff = abs(src_dur - scene_dur) if (src_dur and scene_dur) else None
    dur_ok = diff is not None and diff <= DUR_TOLERANCE_S
    dur_near = diff is not None and diff <= DUR_NEAR_S
    actor = _actor_hit(src_names, names)
    if dur_ok and actor:
        return 4.0 + sim
    if dur_ok and sim >= TITLE_AND_DUR_OK:
        return 3.0 + sim
    if sim >= TITLE_ONLY_OK:
        return 2.0 + sim
    if actor and dur_near and sim >= 0.2:
        return 1.0 + sim
    return 0.0


def _actor_hit(src_names, names):
    """A full performer name (two tokens up) printed in the host's title."""
    if not src_names:
        return False
    for name in names:
        tokens = util.name_tokens(name)
        if len(tokens) < 2:
            continue
        for i in range(0, len(src_names) - len(tokens) + 1):
            if src_names[i:i + len(tokens)] == tokens:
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
    """One entry per host page; hosts with a player route first."""
    kept = {}
    for src in sources:
        key = src.get("page") or src.get("embed")
        current = kept.get(key)
        if current is None or (src.get("embed") and not current.get("embed")):
            kept[key] = src
    return sorted(kept.values(), key=lambda s: (not s.get("embed"), HOST_RANK.get(s.get("host", ""), 9)))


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
