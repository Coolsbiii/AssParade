"""Join AssParade's own catalogue with the free-host sources.

A source counts only when its host title proves it is the same scene: the title
carries most of the studio title's words, or it prints a credited performer's name
next to an exact runtime. A loose search hit whose title says nothing about the
scene (a runtime collision with another upload) never becomes a source — the
player would show a different video under the scene's poster.
Every candidate is within DUR_NEAR_S of the studio runtime, so the scan is a bisect
over runtimes plus a handful of scenes — 30k host entries cost seconds, not minutes.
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
MAX_PER_HOST = 2           # duplicate uploads of one scene on one host
MAX_SOURCES = 6
COARSE_S = 100             # hosts that truncate runtimes to the minute (pussyspace)
RELAX_WINDOW_S = 120       # re-encodes drift further than DUR_NEAR_S: accepted only on cast + strong title
RELAX_SIM_OK = 0.60
RELAX_TITLE_WINDOW_S = 60  # no performer printed: a near-verbatim studio title still needs a small drift
RELAX_TITLE_COVER = 0.90
TITLE_COVER_OK = 0.70      # share of the studio title's words (stopword-stripped) the host title must carry
TITLE_COVER_NEAR = 0.75
TITLE_COVER_ACTOR = 0.34   # with a credited performer printed in the host title
TITLE_MIN_SHARED = 2
UNKNOWN_TITLE_COVER = 0.7  # no-runtime rows: cast in title + most of the studio title's words
PO_MIN_COVER = 0.6         # slug-word card titles (pornone/pornmz/spankbang): raw-word cover too
SLUG_TITLE_HOSTS = ("pornone.com", "pornmz.com", "spankbang.com")
CAST_WINDOW_S = 60         # uploader-retitled copies (BangBros archives): two female names in the title
ASS_BRAND_RE = re.compile(r"\b(?:ass\s?parade|assparade|bang\s?bros|bangbros|ap)\b", re.I)
# Words that describe any scene on these sites: they never prove identity, so they are
# dropped from the studio title before coverage is measured ("Big Booty" is not a name).
GENERIC_WORDS = {
    "big", "booty", "booties", "ass", "asses", "butt", "butts", "phat", "thick", "huge",
    "hot", "sexy", "sex", "milf", "milfs", "teen", "teens", "anal", "oral", "fuck",
    "fucked", "fucking", "fucks", "cock", "cocks", "dick", "dicks", "pussy", "pussies",
    "bbc", "latina", "latin", "latina", "ebony", "blonde", "blond", "brunette", "curvy",
    "busty", "boobs", "tits", "oily", "oiled", "ride", "riding", "rides", "bounce",
    "bounces", "bouncing", "wild", "wet", "hard", "deep", "little", "new", "first",
    "time", "day", "girl", "girls", "chick", "chicks", "babe", "babes", "slut", "sluts",
    "whore", "whored", "amateur", "hardcore", "pov", "xxx", "hd", "4k", "video", "videos",
    "cum", "cums", "cumming", "squirt", "squirting", "orgasm", "orgasms", "load", "loads",
    "get", "gets", "getting", "got", "give", "gives", "giving", "take", "takes", "taking",
    "two", "double", "triple", "one", "some", "more", "most", "very", "too", "all",
    "good", "time", "times", "know", "knows", "how", "have", "has", "had", "having",
    "make", "makes", "making", "made", "want", "wants", "wanted", "like", "likes", "loved",
    "love", "loves", "look", "looks", "looking", "need", "needs", "needed", "way", "ways",
    "thing", "things", "come", "comes", "coming", "go", "goes", "going", "went", "put",
    "puts", "let", "lets", "suck", "sucks", "sucked", "sucking", "fuckin", "smokin",
    "smoking", "just", "still", "back", "out", "off", "over", "again", "ever", "never",
    "always", "around", "down", "only", "even", "also", "then", "there", "here", "what",
    "when", "where", "who", "why", "yes", "not", "does", "do", "did", "doing", "done",
    "say", "says", "said", "tell", "tells", "told", "see", "sees", "seen", "try", "tries",
    "tried", "use", "uses", "used", "show", "shows", "watch", "watching", "last", "next",
    "same", "other", "another", "every", "each", "both", "many", "much", "any",
    "can", "will", "would", "could", "should", "must", "may", "might", "shall",
}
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
    all_tokens = {scene["slug"]: _title_tokens(scene.get("title", "")) for scene in catalog}
    distinct = {scene["slug"]: _distinct_tokens(scene) for scene in catalog}
    names = {scene["slug"]: [a.get("name", "") for a in (scene.get("actors") or [])]
             for scene in catalog}
    cast2, cast1 = _cast_index(catalog)
    by_slug = {scene["slug"]: scene for scene in catalog}
    unknown_index = _name_index(unknown)
    attached = {}
    for src in sources:
        scene = _best_match(src, indexed, durs, distinct, all_tokens, cast2, cast1)
        if not scene and unknown:
            scene = _best_unknown(src, unknown_index, distinct, cast2, by_slug)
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


def _title_tokens(title):
    """Stopword-stripped title tokens (possessives folded: Berry’s -> berry)."""
    clean = re.sub(r"['\u2019]s\b", "", title or "")
    clean = clean.replace("\u2019", "'")
    toks = set(t.strip("'") for t in util.title_tokens(clean))
    toks.discard("")
    if not toks:
        toks = set(re.findall(r"[a-z0-9']+", clean.lower()))
    return toks


def _distinct_tokens(scene):
    """Studio title tokens that are not a credited performer's name — the words that name
    this scene and not its cast. Empty when the title is only performer names."""
    toks = _title_tokens(scene.get("title", ""))
    actor_toks = set()
    for actor in scene.get("actors") or []:
        actor_toks.update(util.name_tokens(actor.get("name") or ""))
    return toks - actor_toks - GENERIC_WORDS


def _cast_index(catalog):
    """Per scene: two-token credited female names (full-name sequences) and single-token names."""
    cast2, cast1 = {}, {}
    for scene in catalog:
        full, single = [], []
        for actor in scene.get("actors") or []:
            if actor.get("gender") and actor.get("gender") != "female":
                continue
            toks = util.name_tokens(actor.get("name") or "")
            if len(toks) >= 2:
                if toks not in full:
                    full.append(toks)
            elif len(toks) == 1 and toks[0] not in single:
                single.append(toks[0])
        cast2[scene["slug"]] = full
        cast1[scene["slug"]] = single
    return cast2, cast1


def _best_match(src, ranked, durs, tokens, all_tokens, cast2, cast1):
    if not isinstance(src, dict) or not src.get("host"):
        return None
    src_dur = src.get("dur") or 0
    if src_dur < MIN_SCENE_S:
        return None            # the host copy itself must be a full scene
    if COMPILATION_RE.search(src.get("title") or ""):
        return None            # compilations never sit on the site
    src_tokens = _title_tokens(src.get("title", ""))
    src_names = util.name_tokens(src.get("title", ""))
    models = src.get("models") or []
    window = COARSE_S if src.get("coarse") else DUR_NEAR_S
    lo = bisect.bisect_left(durs, src_dur - window)
    hi = bisect.bisect_right(durs, src_dur + window)
    best, best_score, ties = None, 0.0, 0
    for i in range(lo, hi):
        scene = ranked[i]
        if _cover_gate(src, scene):
            continue
        score = _score(src_dur, src_tokens, src_names, models, scene, src.get("title", ""),
                       tokens[scene["slug"]], all_tokens[scene["slug"]],
                       cast2[scene["slug"]], cast1[scene["slug"]], window)
        if score <= 0:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if best and ties == 1:
        return best
    # Relaxed pass: a source no scene claimed in the tight window may still be a copy
    # whose runtime drifted (intro/outro cuts): performer printed in the host title +
    # strong title overlap, one unique winner only.
    lo = bisect.bisect_left(durs, src_dur - RELAX_WINDOW_S)
    hi = bisect.bisect_right(durs, src_dur + RELAX_WINDOW_S)
    rbest, rscore, rties = None, 0.0, 0
    for i in range(lo, hi):
        scene = ranked[i]
        if _cover_gate(src, scene):
            continue
        score = _relaxed_score(src_dur, src_tokens, src_names, scene,
                               tokens[scene["slug"]], all_tokens[scene["slug"]], cast2[scene["slug"]])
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
        if _cover_gate(src, scene):
            continue
        hits = _names_in(src_names, cast2[scene["slug"]])
        if hits < 2:
            continue
        if hits > chits:
            cbest, chits, cties = scene, hits, 1
        elif hits == chits:
            cties += 1
    if cbest and cties == 1:
        return cbest
    return None


def _relaxed_score(src_dur, src_tokens, src_names, scene, scene_tokens, all_tokens, cast_names):
    scene_dur = scene.get("dur") or 0
    if abs(src_dur - scene_dur) > RELAX_WINDOW_S or not scene_tokens:
        return 0.0
    matched, cover = _title_cover(scene_tokens, src_tokens)
    if matched < min(2, len(scene_tokens)) or cover < RELAX_SIM_OK:
        return 0.0
    _am, all_cover = _title_cover(all_tokens, src_tokens)
    if all_cover < 0.5:
        return 0.0
    if _names_in(src_names, cast_names) < 1:
        # No credited performer printed in the host title: accept only a near-verbatim
        # studio title on a small drift, so two rare title words must both be present.
        if (abs(src_dur - scene_dur) <= RELAX_TITLE_WINDOW_S and matched >= 2
                and cover >= RELAX_TITLE_COVER and all_cover >= RELAX_TITLE_COVER):
            return 0.5 + cover
        return 0.0
    return 1.0 + cover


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


def _best_unknown(src, name_index, tokens, cast2, by_slug):
    """Scenes the studio API gave no runtime: matched by cast name + title, copy must be 30:00+."""
    if not isinstance(src, dict) or not src.get("host"):
        return None
    src_dur = src.get("dur") or 0
    if src_dur < FULL_LENGTH_S:
        return None
    if COMPILATION_RE.search(src.get("title") or ""):
        return None
    src_tokens = _title_tokens(src.get("title", ""))
    src_names = util.name_tokens(src.get("title", ""))
    models = src.get("models") or []
    cands = set()
    for i in range(len(src_names) - 1):
        cands.update(name_index.get((src_names[i], src_names[i + 1]), ()))
    for model in models:
        toks = tuple(util.name_tokens(model))
        if len(toks) >= 2:
            cands.update(name_index.get(toks, ()))
    best, best_score, ties = None, 0.0, 0
    for slug in cands:
        scene = by_slug[slug]
        if _cover_gate(src, scene):
            continue
        matched, cover = _title_cover(tokens[slug], src_tokens)
        in_title = _names_in(src_names, cast2[slug])
        for model in models:
            if util.name_tokens(model) in cast2[slug]:
                in_title += 1
        need = min(2, len(tokens[slug]))
        if in_title >= 1 and matched >= max(1, need) and cover >= UNKNOWN_TITLE_COVER:
            score = 2.5 + cover
        elif matched >= TITLE_MIN_SHARED and cover >= 0.85:
            score = 2.0 + cover
        else:
            continue
        if score > best_score + 0.001:
            best, best_score, ties = scene, score, 1
        elif score >= best_score - 0.001:
            ties += 1
    if not best or ties != 1:
        return None
    return best


def _score(src_dur, src_tokens, src_names, models, scene, src_title, scene_tokens, all_tokens,
           cast_names, single_names, near_s=DUR_NEAR_S):
    scene_dur = scene.get("dur") or 0
    diff = abs(src_dur - scene_dur) if scene_dur else 999
    exact = diff <= DUR_TOLERANCE_S
    near = diff <= near_s
    if not near:
        return 0.0
    matched, cover = _title_cover(scene_tokens, src_tokens)
    _am, all_cover = _title_cover(all_tokens, src_tokens)
    in_title = _names_in(src_names, cast_names)
    for model in models:
        if util.name_tokens(model) in cast_names:
            in_title += 1
    single_hit = 1 if any(tok in src_names for tok in single_names) else 0
    brand = bool(ASS_BRAND_RE.search(src_title or ""))
    if not scene_tokens:
        # Title is only performer names ("Dasha", "Jenaveve and Brianna"): the host title
        # must print a credited performer and the runtime must be exact.
        if exact and (in_title >= 1 or single_hit):
            return 4.0
        return 0.0
    if len(scene_tokens) < 2:
        # One-word studio title ("WOW!", "College Ass!", "Plumbing the Ass"): the host title
        # must name the word or the studio brand, print a credited performer, runtime exact.
        if exact and matched >= 1 and (in_title >= 1 or single_hit or brand):
            return 4.0 + cover
        return 0.0
    if exact and in_title >= 1 and (matched >= 1 and cover >= 0.2 or brand):
        return 4.0 + cover
    if exact and single_hit and matched >= 1 and cover >= TITLE_COVER_ACTOR:
        return 3.8 + cover
    if exact and matched >= TITLE_MIN_SHARED and cover >= TITLE_COVER_OK and all_cover >= 0.7:
        return 3.5 + cover
    if near and in_title >= 1 and matched >= 1 and cover >= TITLE_COVER_ACTOR:
        return 3.0 + cover
    if near and matched >= TITLE_MIN_SHARED and cover >= TITLE_COVER_NEAR and all_cover >= 0.85:
        return 2.8 + cover
    return 0.0


def _title_cover(scene_tokens, src_tokens):
    """(matched, cover): how many studio title tokens the host title carries (4-letter stem fuzzy)."""
    if not scene_tokens or not src_tokens:
        return 0, 0.0
    src = list(src_tokens)
    matched = 0
    for word in scene_tokens:
        for other in src:
            if word == other:
                matched += 1
                break
            if len(word) >= 4 and len(other) >= 4 and (
                    word.startswith(other) or other.startswith(word)
                    or (word[:4] == other[:4] and abs(len(word) - len(other)) <= 1)):
                matched += 1
                break
    return matched, matched / len(scene_tokens)


def _names_in(src_names, names):
    """How many credited names appear as consecutive tokens in the host title."""
    hits = 0
    for toks in names:
        for i in range(0, len(src_names) - len(toks) + 1):
            if src_names[i:i + len(toks)] == toks:
                hits += 1
                break
    return hits


def _po_cover_ok(src_title, scene_title):
    """Slug-word card titles (PornOne/PornMZ/SpankBang): a copy only counts when its
    words cover most of the studio title both raw and after stop-word stripping
    (4-letter stem fuzzy), so a generic upload cannot ride a runtime coincidence."""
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
    """Slug-word hosts and runtime-restored rows need the copy's title to cover the studio title
    (unless the title prints the studio brand)."""
    if src.get("host") not in SLUG_TITLE_HOSTS and not scene.get("runtime_fixed"):
        return False
    if ASS_BRAND_RE.search(src.get("title") or ""):
        return False
    return not _po_cover_ok(src.get("title", ""), scene.get("title", ""))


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


# Diagnostic only: unmatched scenes a source nearly matches (runtime within 120 s, a
# cast name in the title, some title overlap). Nothing is published from it.
def relaxed_report(catalog, sources, published_slugs):
    rest = sorted((s for s in catalog if s.get("slug") not in published_slugs),
                  key=lambda s: s.get("dur") or 0)
    durs = [s.get("dur") or 0 for s in rest]
    tokens = {s["slug"]: _title_tokens(s["title"]) for s in rest}
    names = {s["slug"]: [a.get("name", "") for a in (s.get("actors") or [])] for s in rest}
    cast2, _ = _cast_index(rest)
    hits = {}
    for src in sources:
        if not isinstance(src, dict) or not src.get("host"):
            continue
        dur = src.get("dur") or 0
        if dur < MIN_SCENE_S or COMPILATION_RE.search(src.get("title") or ""):
            continue
        title = src.get("title") or ""
        src_tokens = _title_tokens(title)
        src_names = util.name_tokens(title)
        lo = bisect.bisect_left(durs, dur - RELAX_WINDOW_S)
        hi = bisect.bisect_right(durs, dur + RELAX_WINDOW_S)
        for i in range(lo, hi):
            scene = rest[i]
            if scene["slug"] in hits and hits[scene["slug"]]["n"] > 2:
                continue
            if _names_in(src_names, cast2[scene["slug"]]) < 1 and not _actor_hit_fuzzy(src_names, names[scene["slug"]]):
                continue
            matched, cover = _title_cover(tokens[scene["slug"]], src_tokens)
            if matched < 1 or cover < 0.2:
                continue
            item = hits.setdefault(scene["slug"], {
                "title": scene["title"], "dur": scene.get("dur") or 0, "n": 0,
            })
            item["n"] += 1
            if item["n"] == 1:
                item.update({"host": src.get("host", ""), "src": title[:70],
                             "src_dur": dur, "delta": dur - (scene.get("dur") or 0),
                             "sim": round(cover, 2)})
    return {"scenes": len(hits), "samples": list(hits.values())[:25]}


def _actor_hit_fuzzy(src_names, names):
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
