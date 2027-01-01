"""Fill the studio runtime for catalogue rows the AssParade API ships without one.

site-api.project1service.com returns videos.mediabook.length = 1 for a handful of
scenes (broken metadata on the studio side), so match.py cannot use a runtime for
them and they stay unpublished unless a full-length copy happens to match by cast
and title alone. tools/runtime_overrides.json holds those scenes' true studio
runtimes, measured from the official assparade.com pages (Wayback snapshots, whose
span.sr-min printed "MM:SS minutes") or from two agreeing full-length copies.

apply(catalog_rows) returns the rows with those missing runtimes filled; rows that
already carry a runtime are never touched.
"""
import json
import os

OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "runtime_overrides.json")
MIN_RUNTIME_S = 60      # below this the API value is missing metadata, not a runtime
_cache = None


def load():
    """{scene id: override} from runtime_overrides.json (cached; bad file = no overrides)."""
    global _cache
    if _cache is None:
        try:
            with open(OVERRIDES_FILE, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except Exception:  # noqa: BLE001 - a missing/broken map never stops the catalog run
            payload = {}
        rows = payload.get("overrides") if isinstance(payload, dict) else None
        if not isinstance(rows, dict):
            rows = payload if isinstance(payload, dict) else {}
        _cache = {}
        for key, value in rows.items():
            if not isinstance(value, dict):
                continue
            dur = int(value.get("dur") or 0)
            if dur >= MIN_RUNTIME_S:
                _cache[str(key)] = value
    return _cache


def apply(catalog_rows):
    """Rows with dur filled from the override map (matched by id, then by slug)."""
    overrides = load()
    by_slug = {str(v.get("slug")): v for v in overrides.values() if v.get("slug")}
    out = []
    for row in catalog_rows or []:
        if not isinstance(row, dict) or (row.get("dur") or 0) >= MIN_RUNTIME_S:
            out.append(row)
            continue
        found = overrides.get(str(row.get("id"))) or by_slug.get(str(row.get("slug") or ""))
        if not found:
            out.append(row)
            continue
        fixed = dict(row)
        fixed["dur"] = int(found["dur"])
        fixed["runtime_fixed"] = True  # match.py gates restored rows on title coverage
        out.append(fixed)
    return out


def _selftest():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "data", "catalog.json")
    with open(path, "r", encoding="utf-8") as handle:
        catalog = json.load(handle).get("scenes") or []
    before = sum(1 for row in catalog if (row.get("dur") or 0) < MIN_RUNTIME_S)
    fixed = apply(catalog)
    after = sum(1 for row in fixed if (row.get("dur") or 0) < MIN_RUNTIME_S)
    changed = [(row["id"], row.get("title"), row.get("dur"))
               for old, row in zip(catalog, fixed) if old.get("dur") != row.get("dur")]
    print(f"catalog rows: {len(catalog)}; missing runtime before: {before}; after: {after}")
    for sid, title, dur in changed:
        print(f"  {sid}  {dur}s  ({dur // 60}:{dur % 60:02d})  {title}")
    return len(changed)


if __name__ == "__main__":
    _selftest()
