"""Host registry: each module exposes scrape() -> list of source entries.

A source entry is {host, title, dur, page, embed, direct}:
  page   — the host's own watch page
  embed  — the URL our player iframes ("" when the host gave us no player route)
  direct — True when `embed` is a real player route, False when it is the page

Modules that set WANTS_NAMES get the catalogue's female performers as their one
argument, so a host can also be searched per performer (durations still have to
match the studio runtime before anything is published). Modules that set
WANTS_CATALOG get the catalogue rows instead (e.g. to skip watch pages no scene
could ever use); the matcher still decides what is published.
"""
import importlib

MODULES = ("porntrex", "megatube", "freepornvideos", "hooporn", "txxx", "fpo", "eporner", "faplane", "upornia", "hqporner", "allpornstream", "pornstellar", "xvideos", "xnxx", "tnaflix", "pussyspace", "pornhub", "xhamster", "pornone", "pornmz", "spankbang")
MAX_NAMES = 800


def scrape_all(catalog_rows=None):
    """Every host, one module at a time; a dead host yields an error note, never a crash."""
    names = _performer_names(catalog_rows)
    entries, notes = [], {}
    for name in MODULES:
        module = importlib.import_module(f"hosts.{name}")
        try:
            if getattr(module, "WANTS_CATALOG", False):
                found = module.scrape(catalog_rows)
            elif getattr(module, "WANTS_NAMES", False):
                found = module.scrape(names)
            else:
                found = module.scrape()
            found = _finish(module, found)
            notes[name] = {"items": len(found), "with_embed": sum(1 for e in found if e.get("embed"))}
            entries.extend(found)
        except Exception as err:  # noqa: BLE001 - the room failing is not the bench failing
            notes[name] = {"items": 0, "error": str(err)}
    return entries, notes


def _performer_names(catalog_rows):
    """Performer names worth a host search: female cast with a two-word name, most credited first."""
    counts = {}
    for scene in catalog_rows or []:
        for actor in scene.get("actors") or []:
            name = (actor.get("name") or "").strip()
            if not name or len(name.split()) < 2:
                continue
            if actor.get("gender") and actor.get("gender") != "female":
                continue
            counts[name] = counts.get(name, 0) + 1
    return [n for n, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_NAMES]]


def _finish(module, found):
    """Hosts that resolve their player per watch page fill in embed/title here."""
    if not hasattr(module, "embed_for"):
        return found
    for entry in found:
        embed = module.embed_for(entry)
        entry["embed"] = embed or entry.get("embed") or ""
        entry["direct"] = bool(entry["embed"])
        if not entry.get("title") and hasattr(module, "page_title"):
            entry["title"] = module.page_title(entry)
    return found
