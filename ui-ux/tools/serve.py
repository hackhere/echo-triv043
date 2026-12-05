"""Serve the Echo UI prototype locally, with automatic reload.

    python ui-ux/tools/serve.py            -> http://127.0.0.1:5500
    python ui-ux/tools/serve.py --port 5600

- Serves ui-ux/prototype/ to this computer only (127.0.0.1), with caching turned off.
- The page checks for changes about once a second and reloads itself when any file in
  ui-ux/prototype/ or contract/examples/ changes. The current view (#library, #ask, ...) is kept.
- When a mock in contract/examples/*.json changes, js/mock-data.js is regenerated first.
- ui-ux/dist/echo-ui.html (the single-file build) is NOT rebuilt here; run build.py for that.

Standard library only. Stop with Ctrl+C.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import threading
import time
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build  # noqa: E402  (same folder: build_mock_data, PROTO, EXAMPLES)

PROTO: pathlib.Path = build.PROTO
EXAMPLES: pathlib.Path = build.EXAMPLES
MOCKS_JS = PROTO / "js" / "mock-data.js"

RELOAD_SNIPPET = """<script>/* dev only: injected by ui-ux/tools/serve.py */
(() => { let v = null;
  const tick = async () => {
    try { const r = await fetch('/__version', {cache: 'no-store'}); const j = await r.json();
      if (v !== null && j.v !== v) { location.reload(); return; } v = j.v; } catch (e) {}
    setTimeout(tick, 900); };
  tick(); })();
</script>
"""


def version() -> int:
    """Newest modification time across everything the page depends on."""
    newest = 0
    for base in (PROTO, EXAMPLES):
        for p in base.rglob("*"):
            if p.is_file():
                newest = max(newest, p.stat().st_mtime_ns)
    return newest


def watch_mocks(stop: threading.Event) -> None:
    """Regenerate js/mock-data.js whenever a contract example is newer than it."""
    tried = 0
    while not stop.wait(1.0):
        try:
            newest = max((p.stat().st_mtime_ns for p in EXAMPLES.glob("*.json")), default=0)
            built = MOCKS_JS.stat().st_mtime_ns if MOCKS_JS.exists() else 0
            if newest > built and newest != tried:
                tried = newest
                build.build_mock_data()
        except Exception as exc:  # a half-saved JSON file: report and wait for the next save
            print(f"mock-data.js not rebuilt: {exc}", flush=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        "": "application/octet-stream",
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".webp": "image/webp",
        ".ico": "image/x-icon",
    }

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/__version":
            self._send(json.dumps({"v": version()}).encode(), "application/json")
        elif path in ("/", "/index.html"):
            html = (PROTO / "index.html").read_text(encoding="utf-8")
            html = html.replace("</body>", RELOAD_SNIPPET + "</body>", 1)
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
        else:
            super().do_GET()

    def log_message(self, fmt: str, *args) -> None:
        if "/__version" not in self.requestline:
            super().log_message(fmt, *args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=5500)
    args = ap.parse_args()

    stop = threading.Event()
    threading.Thread(target=watch_mocks, args=(stop,), daemon=True).start()

    handler = functools.partial(Handler, directory=str(PROTO))
    http.server.ThreadingHTTPServer.daemon_threads = True
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"Echo UI: http://127.0.0.1:{args.port}  (serving {PROTO}, reloads on save; Ctrl+C to stop)", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__ == "__main__":
    main()
