# AssParade — every scene, full length, free

A clone of [assparade.com](https://www.assparade.com) — layout, colours, type, header, footer and
age gate copied whole — rebuilt as an archive of the studio's own catalogue. Every scene on the site
is **full length (30:00 or longer)** and plays **free** from the free host that carries it.

## Run

Server app (Node 22, zero dependencies):

```
node server.js        # listens on $PORT (default 8080)
docker build -t assparade . && docker run -p 8080:8080 assparade
```

FreeMilk: Run / Publish builds the Dockerfile.

## How the catalogue is built

`tools/run_all.py` runs in GitHub Actions (`.github/workflows/catalog.yml`) on push, weekly, and by
hand. It writes `data/` and commits it back:

1. **Catalog** (`tools/catalog.py`) — reads assparade.com's own tour API (the `Instance` JWT is
   harvested from the page each run): every scene with title, release date, studio runtime, cast,
   tags, description, poster and views. Sitemap fallback if the API refuses.
2. **Sources** (`tools/hosts/*.py`) — walks each free host's AssParade listing for watch pages,
   player embeds and the runtime the host prints: porntrex.com, megatube.xxx, freepornvideos.xxx,
   fpo.xxx, eporner.com, faplane.com, hooporn.com, tnaflix.com, pussyspace.com, pornhub.com,
   xhamster.com, xvideos.com, xnxx.com, pornone.com, pornmz.com, spankbang.com (plus
   hqporner.com / allpornstream.com when the runner is not blocked).
3. **Match** (`tools/match.py`) — joins the two on the studio runtime (the API's
   `videos.mediabook.length`, seconds) or title tokens; performer names decide tube uploads titled
   only "AssParade - <name>"; a cast pass matches uploader-retitled copies that name two
   credited female performers within 200 s; slug-word hosts (PornOne, PornMZ, SpankBang) must
   cover the studio title. Rows whose API runtime is missing get theirs from
   `tools/runtime_overrides.json` (`runtime_fix.py`), gated on title coverage. Floor: 20:00
   studio runtime, 30:00 for rows with no studio runtime.
4. Writes `data/scenes.json` (the catalogue the server loads) and `data/status.json` (the run's own
   report: counts, per-host notes, errors).

Sources the player can serve: `pt` PornTrex, `fpo` FPO.XXX, `ep` Eporner, `fp` FapLane, `po` PornOne,
`pmz` PornMZ, `sb` SpankBang, `hq` HQPorner (mydaddy embed), `aps` AllPornStream (mirror embed).
`pt`/`fpo`/`fp` are KVS tubes — `server.js` reads the `flashvars` mp4 off the page and proxies it
with Range; `ep` uses its `/dload/` link or the embed; `po` reads the signed `<source>` mp4 off the
watch page; `pmz` decodes the player-x.php iframe token to the mp4; `sb` reads the best mp4 from
`stream_data`; `aps`/`hq` use the embed player.

## Server

- `/api/scenes` — catalogue (filters `?q=`, `?tag=`, `?model=`), models, tags.
- `/api/scene/<slug>` — one scene + similar.
- `/api/stream/<slug>` — resolves the source's direct mp4 server-side with the right Referer and
  proxies the bytes with HTTP Range.
- `/api/embed/<slug>` — the source's embed player, the automatic fallback when a stream fails.
- `/api/diag/<slug>` — read-only probe that reports which step failed for a source.

## Site (`public/`, `assets/`)

The AssParade clone: #2D2D2D header with the AssParade logo, orange `JOIN NOW` chip, black drawer
with Home/Videos/Girls/LOG IN/JOIN NOW, promo slider, black section bars, 16:9 cards with white info
panels, 5-column desktop grid, `Ass Parade Videos` listing with Filter by / Date Range / Sort by and
the square paginator, watch page with full-bleed player, Description, Information/tags, join card and
Featured Scenes, Ass Parade Girls grid, model pages, `#FFA804` join wall, copied footer and age gate.

Routes: `/` home · `/videos` all scenes · `/video/<id>/<slug>` watch · `/girls` models ·
`/model/<slug>` · `/tag/<key>`.

## Notes

- Every card and watch page shows the runtime; nothing under 30:00 is published.
- Posters hotlink from AssParade's own CDN.
