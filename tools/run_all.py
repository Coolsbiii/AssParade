"""Catalog run: AssParade's own catalogue -> free full-length hosts -> data/.

Writes:
  data/scenes.json  the site's whole catalogue: scenes with their studio metadata
                    (title, date, runtime, cast, tags, description, poster, views)
                    and the free-host sources that carry the full scene
  data/status.json  the run's own report: counts, per-host notes, errors

A scene only reaches scenes.json when its studio runtime is 30 minutes or longer and
at least one free host carries it — Olivia's rule is full length only.
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import catalog          # noqa: E402
import match            # noqa: E402
import runtime_fix      # noqa: E402
from hosts import scrape_all  # noqa: E402

import title_sweep  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")

# host -> (server.js SOURCES key, how to pull the host's own id out of its page URL)
HOST_SOURCES = {
    "porntrex.com": ("pt", lambda page, embed: _grab(r"/video/(\d+)/", page)),
    "megatube.xxx": ("mg", lambda page, embed: _grab(r"/videos/(\d+)/", page)),
    "freepornvideos.xxx": ("fv", lambda page, embed: _grab(r"/videos/(\d+)/", page)),
    "hooporn.com": ("hp", lambda page, embed: page.rstrip("/").rsplit("/", 1)[-1]),
    "txxx.com": ("tx", lambda page, embed: _grab(r"/videos/(\d+)/", page)),
    "fpo.xxx": ("fpo", lambda page, embed: _grab(r"/video/(\d+)/", page)),
    "eporner.com": ("ep", lambda page, embed: _grab(r"video-([A-Za-z0-9]+)", page or embed)),
    "faplane.com": ("fp", lambda page, embed: _grab(r"/video/(\d+)/", page)),
    "upornia.com": ("up", lambda page, embed: _grab(r"/videos/(\d+)/", page)),
    "hqporner.com": ("hq", lambda page, embed: _grab(r"/hdporn/(\d+)", page)),
    "allpornstream.com": ("aps", lambda page, embed: _grab(r"/post/([0-9a-f-]{8,})", page)),
    "pornstellar.com": ("aps", lambda page, embed: _grab(r"/post/([0-9a-f-]{8,})", page)),
    "xvideos.com": ("xv", lambda page, embed: _grab(r"/video\.([^/?#]+)", page or embed)),
    "xnxx.com": ("xn", lambda page, embed: _grab(r"/video-([a-z0-9]+)", page or embed)),
    "tnaflix.com": ("tn", lambda page, embed: _grab(r"/video(\d+)", page or embed)),
    "pussyspace.com": ("ps", lambda page, embed: _grab(r"/vid-(\d+)", page or embed)),
    "pornhub.com": ("ph", lambda page, embed: _grab(r"viewkey=([a-zA-Z0-9]+)", page or embed)),
    "xhamster.com": ("xh", lambda page, embed: _grab(r"(-xh[A-Za-z0-9]+)(?:/|$)", page or embed)),
    "pornone.com": ("po", lambda page, embed: _grab(r"/(\d+)/?$", (page or "").split("#")[0])),
    "pornmz.com": ("pmz", lambda page, embed: _grab(r"id=([^/?#]+)", page)),
    "spankbang.com": ("sb", lambda page, embed: _grab(r"spankbang\.com/([a-z0-9]+)/", page)),
}
MAX_SCENES = 1500


def main():
    generated = _now()
    catalog_rows, catalog_notes = catalog.scrape()
    catalog_rows = runtime_fix.apply(catalog_rows)
    sources, host_notes = scrape_all(catalog_rows)
    matched = match.build(catalog_rows, sources)
    # second pass: search the catalogue's own titles for the scenes still without a source
    have = {scene["slug"] for scene in matched}
    missing = [row for row in catalog_rows
               if row.get("slug") not in have and match.publishable(row.get("dur") or 0)]
    extra = title_sweep.sweep(missing)
    sweep_hosts = {}
    for src in extra:
        host = src.get("host", "")
        if host:
            sweep_hosts[host] = sweep_hosts.get(host, 0) + 1
    host_notes["title_sweep"] = {"scenes": len(missing), "items": len(extra), "by_host": sweep_hosts}
    if extra:
        sources = sources + extra
        matched = match.build(catalog_rows, sources)
    scenes = []
    for scene in matched:
        final = _final(scene)
        if final["sources"]:
            scenes.append(final)
        if len(scenes) >= MAX_SCENES:
            break
    scenes, dropped_titles = _drop_duplicate_titles(scenes)
    relaxed = match.relaxed_report(catalog_rows, sources, {s["slug"] for s in scenes})
    payload = {
        "generated": generated,
        "catalog_total": len(catalog_rows),
        "count": len(scenes),
        "scenes": scenes,
    }
    _write("scenes.json", payload)
    if catalog_notes.get("source") in ("api", "browser-api"):
        _write("catalog.json", {"generated": generated, "scenes": catalog_rows})
    _write("sources.json", [
        {"host": s.get("host", ""), "title": s.get("title", ""), "dur": s.get("dur", 0), "page": s.get("page", "")}
        for s in sources if isinstance(s, dict) and s.get("host")
    ][:3000])
    by_host = {}
    for scene in scenes:
        for src in scene["sources"]:
            by_host[src["src"]] = by_host.get(src["src"], 0) + 1
    by_year = {}
    for scene in catalog_rows:
        year = (scene.get("date") or "")[:4] or "?"
        by_year.setdefault(year, {"official": 0, "published": 0})["official"] += 1
    for scene in scenes:
        year = (scene.get("date") or "")[:4] or "?"
        by_year.setdefault(year, {"official": 0, "published": 0})["published"] += 1
    status = {
        "generated": generated,
        "catalog": catalog_notes,
        "hosts": host_notes,
        "raw_sources": len(sources),
        "matched_scenes": len(matched),
        "published_scenes": len(scenes),
        "published_unique_ids": len({s["id"] for s in scenes}),
        "published_unique_titles": len({s["title"].lower() for s in scenes}),
        "dropped_duplicate_titles": dropped_titles[:20],
        "relaxed": relaxed,
        "published_by_host": by_host,
        "by_year": {k: by_year[k] for k in sorted(by_year)},
        "catalog_total": len(catalog_rows),
        "sample": [
            {"id": s["id"], "title": s["title"], "dur": s["dur"],
             "sources": [x["src"] for x in s["sources"]]}
            for s in scenes[:8]
        ],
    }
    _write("status.json", status)
    print(json.dumps(status, indent=2))


def _drop_duplicate_titles(scenes):
    """Same studio title twice in the catalogue (re-release): keep the first (newest)
    only — Olivia's rule: nothing on the site shows up twice."""
    kept, seen, dropped = [], set(), []
    for scene in scenes:
        key = re.sub(r"\s+", " ", (scene.get("title") or "").strip().lower())
        if key in seen:
            dropped.append(scene.get("title", ""))
            continue
        seen.add(key)
        kept.append(scene)
    return kept, dropped


def _final(scene):
    """Swap host names for server.js source codes + ids, dropping anything unmapped."""
    out_sources = []
    for src in scene["sources"]:
        mapped = HOST_SOURCES.get(src["host"])
        if not mapped:
            continue
        code, grab_id = mapped
        vid = grab_id(src.get("page", ""), src.get("embed", ""))
        if not vid:
            continue
        out_sources.append({
            "src": code,
            "id": vid,
            "dur": src.get("dur") or 0,
            "page": src.get("page", ""),
            "embed": src.get("embed", ""),
        })
    return {**scene, "sources": out_sources}


def _grab(pattern, text):
    found = re.search(pattern, text or "")
    return found.group(1) if found else ""


def _write(name, payload):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, name), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    main()
