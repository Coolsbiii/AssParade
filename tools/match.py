"""Join AssParade's own catalogue with the free-host sources.

A source counts when the free copy is a complete scene (never a clip) and either its
printed runtime matches the studio's own runtime (the API's videos.mediabook.length,
seconds) or — for the scenes the API ships with no usable runtime (length 1) — the cast
name and title agree. Every candidate is within DUR_NEAR_S of the studio runtime, so the
scan is a bisect over runtimes plus a handful of scenes — 30k host entries cost seconds,
not minutes.
The site publishes every official scene whose studio runtime is 20:00 or longer (its
whole length is the studio's own runtime) plus the scenes with no studio runtime whose
matched copy runs 30:00 or longer — nothing on the site is a clip.
"""
import bisect
import re

import util

FULL_LENGTH_S = 30 * 60
MIN_SCENE_S = 20 * 60      # shortest official scene published: its studio runtime is its full length
UNKNOWN_DUR_S = 60         # studio runtime below this is missing metadata (the API returns length 1)
DUR_TOLERANCE_S = 3        # same file, same seconds
DUR_NEAR_S = 10            # re-encode drift tolerated with a performer name + title overlap
TITLE_ONLY_OK = 0.7        # title alone is close enough when the runtime drifted
TITLE_AND_DUR_OK = 0.25    # a few title words plus the exact runtime
ACTOR_NEAR_OK = 0.25
MAX_PER_HOST = 2           # duplicate uploads of one scene on one host
MAX_SOURCES = 6
COARSE_S = 100             # hosts that truncate runtimes to the minute (pussyspace)
RELAX_WINDOW_S = 120       # re-encodes drift further than DUR_NEAR_S: accepted only on cast + strong title
RELAX_SIM_OK = 0.45
PO_MIN_COVER = 0.6         # slug-word card titles (pornone/pornmz/spankbang): the copy must cover the studio title
SLUG_TITLE_HOSTS = ("pornone.com", "pornmz.com", "spankbang.com")
CAST_WINDOW_S = 200        # uploader-retitled copies (BangBros archives): two female names in the title
# Olivia's rule: no compilations on the site — a host upload whose title says it is one
# never becomes a scene's source (its runtime would rarely match a studio scene anyway).
COMPILATION_RE = re.compile(
    r"\b(?:comp|comps|compilation|compilations|compiled|vol\.?\s*\d+|volume\s*\d+|"
    r"best\s+of|best-of|collection|anthology|mega\s?mix|full\s+dvd|special\s+edition|"
    r"all\s+stars|mix\s*\d+)\b", re.I)
HOST_RANK = {
    "porntrex.com": 0, "megatube.xxx": 1, "freepornvideos.xxx": 1, "fpo.xxx": 2, "txxx.com": 2,
    "eporner.com": 3, "upornia.com": 3, "xvideos.com": 3, "xnxx.com": 3, "tnaflix.com": 3,
    "pornhub.com": 3, "pornone.com": 4, "spankbang.com": 4, "faplane.com": 4, "hooporn.com": 5,
    "hqporner.com": 5, "pornmz.com": 5, "allpornstream.com": 6, "pornstellar.com": 6,
    "xhamster.com": 6, "pussyspace.com": 7,
}


def publishable(dur):
    """A catalogue row worth searching for: known studio runtime >= 20:00, or no runtime at all."""
    dur = dur or 0
    return dur < UNKNOWN_DUR_S or dur >= MIN_SCENE_S


def _is_unknown(scene):
    return (scene.get("dur") or 0) < UNKNOWN_DUR_S


def build(catalog, sources):
    """[scene] ready for the site: catalogue fields + the sources that matched."""
    indexed = sorted((s for s in catalog if not _is_unknown(s)), key=lambda s: s.get("dur") or 0)
    durs = [s.get("dur") or 0 for s in indexed]
    unknown = [s for s in catalog if _is_unknown(s)]
    tokens = {scene["slug"]: set(util.title_tokens(scene["title"])) for scene in catalog}
    names = {scene["slug"]: [a.get("name", "") for a in (scene.get("actors") or [])]
             for scene in catalog}
    by_slug = {scene["slug"]: scene for scene in catalog}
    cast = {scene["slug"]: _female_cast(scene) for scene in catalog}
    unknown_names = _name_index(unknown)
    attached = {}
    for src in sources:
        scene = _best_match(src, indexed, durs, tokens, names, cast)
        if not scene and unknown:
            scene = _best_unknown(src, unknown_names, tokens, names, by_slug)
        if scene:
            attached.setdefault(scene["slug"], []).append(src)
    scenes = []
    for scene in catalog:
        matched = _dedupe(attached.get(scene["slug"], []))
        if not matched:
            continue
        if _is_unknown(scene):
            runtime = max((s.get("dur") or 0 for s in matched), default=0)
            if runtime < FULL_LENGTH_S:
                continue
        else:
            runtime = scene.get("dur") or 0
            if runtime < MIN_SCENE_S:
                continue
        scenes.append(_scene(scene, runtime, matched))
    scenes.sort(key=lambda item: (item.get("date", ""), item.get("id") or 0), reverse=True)
    return scenes


def _best_match(src, ranked, durs, tokens, names, cast=None):
    if not isinstance(src, dict) or not src.get("host"):
        return None
    src_dur = src.get("dur") or 0
    if src_dur < MIN_SCENE_S:
        return None            # the host copy itself must be a full scene
    if COMPILATION_RE.search(src.get("title") or ""):
        return None            # compilations never sit on the site
    src_tokens = set(util.title_tokens(src.get("title", "")))
    src_names = util.name_tokens(src.get("title", ""))
    hint = util.name_tokens(src.get("query", ""))
    models = src.get("models") or []
    window = COARSE_S if src.get("coarse") else DUR_NEAR_S
    lo = bisect.bisect_left(durs, src_dur - window)
    hi = bisect.bisect_right(durs, src_dur + window)
    best, best_score, ties = None, 0.0, 0
    for i in range(lo, hi):
        scene = ranked[i]
        if _cover_gate(src, scene):
            continue
        score = _score(src_dur, src_tokens, src_names, hint, scene,
                       tokens[scene["slug"]], names[scene["slug"]], models, window)
        if score <= 0:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if best and ties == 1:
        return best
    # Relaxed pass: a source no scene claimed in the tight window may still be a copy
    # whose runtime drifted (intro/outro cuts): cast in the title + strong title overlap.
    lo = bisect.bisect_left(durs, src_dur - RELAX_WINDOW_S)
    hi = bisect.bisect_right(durs, src_dur + RELAX_WINDOW_S)
    rbest, rscore, rties = None, 0.0, 0
    for i in range(lo, hi):
        scene = ranked[i]
        if _cover_gate(src, scene):
            continue
        score = _relaxed_score(src_dur, src_tokens, src_names, hint, models, scene,
                               tokens[scene["slug"]], names[scene["slug"]])
        if score <= 0:
            continue
        if score > rscore + 0.001:
            rbest, rscore, rties = scene, score, 1
        elif score >= rscore - 0.001:
            rties += 1
    if rbest and rties == 1:
        return rbest
    # Cast pass: uploader-retitled copies (BangBros network archives) print the performers'
    # names in the title instead of the studio title. Two credited female names in the
    # host title, runtime within CAST_WINDOW_S, one unique winner only.
    cbest, chits, cties = None, 0, 0
    lo = bisect.bisect_left(durs, src_dur - CAST_WINDOW_S)
    hi = bisect.bisect_right(durs, src_dur + CAST_WINDOW_S)
    for i in range(lo, hi):
        scene = ranked[i]
        hits = _cast_hits(src_names, (cast or {}).get(scene["slug"], ()))
        if hits < 2:
            continue
        if hits > chits:
            cbest, chits, cties = scene, hits, 1
        elif hits == chits:
            cties += 1
    if cbest and cties == 1:
        return cbest
    return None


def _relaxed_score(src_dur, src_tokens, src_names, hint, models, scene, scene_tokens, names):
    scene_dur = scene.get("dur") or 0
    if abs(src_dur - scene_dur) > RELAX_WINDOW_S:
        return 0.0
    sim = _similarity(src_tokens, scene_tokens)
    if sim < RELAX_SIM_OK:
        return 0.0
    if not _actor_hit(src_names, names, hint, models):
        return 0.0
    return 1.0 + sim


def _name_index(scenes):
    """Two-token performer name -> the no-runtime scenes that credit her (for lookup by title)."""
    index = {}
    for scene in scenes:
        for actor in scene.get("actors") or []:
            toks = tuple(util.name_tokens(actor.get("name") or ""))
            if len(toks) < 2:
                continue
            index.setdefault(toks, set()).add(scene["slug"])
    return index


def _best_unknown(src, name_index, tokens, names, by_slug):
    """Scenes the studio API gave no runtime: matched by cast name + title, copy must be 30:00+."""
    if not isinstance(src, dict) or not src.get("host"):
        return None
    src_dur = src.get("dur") or 0
    if src_dur < FULL_LENGTH_S:
        return None
    if COMPILATION_RE.search(src.get("title") or ""):
        return None
    src_tokens = set(util.title_tokens(src.get("title", "")))
    src_names = util.name_tokens(src.get("title", ""))
    hint = util.name_tokens(src.get("query", ""))
    models = src.get("models") or []
    cands = set()
    for i in range(len(src_names) - 1):
        cands.update(name_index.get((src_names[i], src_names[i + 1]), ()))
    if hint:
        cands.update(name_index.get(tuple(hint), ()))
    for model in models:
        cands.update(name_index.get(tuple(util.name_tokens(model)), ()))
    best, best_score, ties = None, 0.0, 0
    for slug in cands:
        scene = by_slug[slug]
        if _cover_gate(src, scene):
            continue
        sim = _similarity(src_tokens, tokens[slug])
        actor = _actor_hit(src_names, names[slug], hint, models)
        if actor and sim >= TITLE_AND_DUR_OK:
            score = 2.5 + sim
        elif sim >= TITLE_ONLY_OK:
            score = 2.0 + sim
        else:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if not best or ties != 1:
        return None
    return best


def _score(src_dur, src_tokens, src_names, hint, scene, scene_tokens, names, models=(),
           near_s=DUR_NEAR_S):
    sim = _similarity(src_tokens, scene_tokens)
    scene_dur = scene.get("dur") or 0
    diff = abs(src_dur - scene_dur) if scene_dur else 999
    exact = diff <= DUR_TOLERANCE_S
    near = diff <= near_s
    actor = _actor_hit(src_names, names, hint, models)
    # A studio title that leaves one stopword-stripped token ("College Ass!", "Dasha")
    # is too generic to match on runtime + title alone; it needs a credited performer too.
    weak_title = len(scene_tokens) < 2 and not actor
    if exact and actor:
        return 4.0 + sim
    if exact and sim >= TITLE_AND_DUR_OK and not weak_title:
        return 3.0 + sim
    if near and actor and sim >= ACTOR_NEAR_OK:
        return 2.5 + sim
    if sim >= TITLE_ONLY_OK and not weak_title:
        return 2.0 + sim
    return 0.0


def _tokens_in(src_names, toks):
    toks = list(toks)
    if not toks:
        return False
    for i in range(0, len(src_names) - len(toks) + 1):
        if src_names[i:i + len(toks)] == toks:
            return True
    return False


def _actor_hit(src_names, names, hint=(), models=()):
    """A performer in the cast: either the host's search word is that performer
    (per-performer sweeps), the host tagged her on the page, or the full two-token
    name is printed in the title."""
    if hint:
        hint = list(hint)
        for name in names:
            if util.name_tokens(name) == hint:
                # A search-by-name hit only counts when the host title prints her name:
                # loose tube search returns unrelated videos whose runtime can collide.
                if _tokens_in(src_names, hint):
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


def _po_cover_ok(src_title, scene_title):
    """Slug-word card titles (PornOne/PornMZ/SpankBang) and loose search ("big ass", "fuck
    ass"): a copy only counts when its words cover most of the studio title both raw and
    after stop-word stripping (4-letter stem fuzzy), so a generic upload cannot ride a
    runtime coincidence onto a scene."""
    if not _words_cover(re.findall(r"[a-z0-9']+", (scene_title or "").lower()),
                        re.findall(r"[a-z0-9']+", (src_title or "").lower()), PO_MIN_COVER):
        return False
    return _words_cover(util.title_tokens(scene_title or ""), util.title_tokens(src_title or ""), 0.65)


def _words_cover(scene_words, src_words, need):
    if not scene_words:
        return False
    hit = 0
    for word in scene_words:
        for other in src_words:
            if word == other:
                hit += 1
                break
            if len(word) >= 4 and len(other) >= 4 and (
                    word.startswith(other) or other.startswith(word)
                    or (word[:4] == other[:4] and abs(len(word) - len(other)) <= 1)):
                hit += 1
                break
    return hit / len(scene_words) >= need


def _cover_gate(src, scene):
    """Slug-word hosts and runtime-restored rows need the copy's title to cover the studio title."""
    if src.get("host") not in SLUG_TITLE_HOSTS and not scene.get("runtime_fixed"):
        return False
    return not _po_cover_ok(src.get("title", ""), scene.get("title", ""))


def _female_cast(scene):
    """Two-word female performer names credited on the scene (cast pass)."""
    out = []
    for actor in scene.get("actors") or []:
        if actor.get("gender") and actor.get("gender") != "female":
            continue
        toks = util.name_tokens(actor.get("name") or "")
        if len(toks) >= 2 and toks not in out:
            out.append(toks)
    return out


def _cast_hits(src_names, cast_names):
    hit = 0
    for toks in cast_names:
        for i in range(0, len(src_names) - len(toks) + 1):
            if src_names[i:i + len(toks)] == toks:
                hit += 1
                break
    return hit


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


RELAX_WINDOW_S = 120       # diagnostic: how far a near-miss runtime may drift
RELAX_SIM_OK = 0.2


def relaxed_report(catalog, sources, published_slugs):
    """Diagnostic only: unmatched scenes that a source nearly matches — runtime within
    RELAX_WINDOW_S (beyond DUR_NEAR_S), a cast name printed in the title (prefix-tolerant,
    so 'Rachel Star' finds 'Rachel Starr') and some title-word overlap. Nothing published
    from this; it says whether a wider window would pay."""
    rest = sorted((s for s in catalog if s.get("slug") not in published_slugs),
                  key=lambda s: s.get("dur") or 0)
    durs = [s.get("dur") or 0 for s in rest]
    tokens = {s["slug"]: set(util.title_tokens(s["title"])) for s in rest}
    names = {s["slug"]: [a.get("name", "") for a in (s.get("actors") or [])] for s in rest}
    hits = {}
    for src in sources:
        if not isinstance(src, dict) or not src.get("host"):
            continue
        dur = src.get("dur") or 0
        if dur < MIN_SCENE_S or COMPILATION_RE.search(src.get("title") or ""):
            continue
        title = src.get("title") or ""
        src_tokens = set(util.title_tokens(title))
        src_names = util.name_tokens(title)
        hint = util.name_tokens(src.get("query", ""))
        lo = bisect.bisect_left(durs, dur - RELAX_WINDOW_S)
        hi = bisect.bisect_right(durs, dur + RELAX_WINDOW_S)
        for i in range(lo, hi):
            scene = rest[i]
            if scene["slug"] in hits and hits[scene["slug"]]["n"] > 2:
                continue
            if not _actor_hit_fuzzy(src_names, names[scene["slug"]], hint):
                continue
            sim = _similarity(src_tokens, tokens[scene["slug"]])
            if sim < RELAX_SIM_OK:
                continue
            item = hits.setdefault(scene["slug"], {
                "title": scene["title"], "dur": scene.get("dur") or 0, "n": 0,
            })
            item["n"] += 1
            if item["n"] == 1:
                item.update({"host": src.get("host", ""), "src": title[:70],
                             "src_dur": dur, "delta": dur - (scene.get("dur") or 0),
                             "sim": round(sim, 2)})
    return {"scenes": len(hits), "samples": list(hits.values())[:25]}


def _actor_hit_fuzzy(src_names, names, hint=()):
    if hint:
        hint = list(hint)
        for name in names:
            toks = util.name_tokens(name)
            if toks == hint or _same_tokens(toks, hint):
                return True
    if not src_names:
        return False
    for name in names:
        toks = util.name_tokens(name)
        if len(toks) < 2:
            continue
        for i in range(0, len(src_names) - len(toks) + 1):
            if _same_tokens(toks, src_names[i:i + len(toks)]):
                return True
    return False


def _same_tokens(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x == y:
            continue
        if len(x) >= 4 and len(y) >= 4 and (x.startswith(y) or y.startswith(x)):
            continue
        return False
    return True
