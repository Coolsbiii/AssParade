"""Probe PussySpace's player traffic with headless Chromium.

Opens one classic AssParade video, records every player/xhr/media request (method, URL,
status, content-type, post body, first bytes of JSON/JS), prints them for the CI log.
Run from .github/workflows/probe.yml (workflow_dispatch). Not part of the catalog run.
"""
from playwright.sync_api import sync_playwright

VIDEO_URL = ("https://www.pussyspace.com/vid-3061030-bangbros-classic-ass-parade-scene-"
             "with-sara-jay-and-jessi-summers-full-video/")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
KEYS = ("player", "reversebuffer", "m3u8", "hash", "api", "/xv", "get/", "stream", "file")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = browser.new_context(user_agent=UA, locale="en-US",
                                  viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        events = []

        def on_response(resp):
            try:
                url = resp.url
                req = resp.request
                rtype = req.resource_type
                if not (any(k in url for k in KEYS) or rtype in ("xhr", "fetch", "media")):
                    return
                ct = (resp.headers or {}).get("content-type", "")
                body = ""
                if any(t in ct for t in ("json", "javascript", "html", "text/plain")):
                    try:
                        body = resp.text()[:400].replace("\n", " ")
                    except Exception:  # noqa: BLE001 - body unavailable is fine for the probe
                        body = "<no body>"
                post = (req.post_data or "")[:200]
                events.append((req.method, rtype, resp.status, ct[:40], url[:220], post, body))
            except Exception:  # noqa: BLE001 - never kill the probe on one event
                pass

        page.on("response", on_response)
        page.goto(VIDEO_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(9000)
        for i, ev in enumerate(events[:60]):
            print(f"PS-EVENT[{i}] {ev}")
        print("PS-DONE events:", len(events))
        browser.close()


if __name__ == "__main__":
    main()
