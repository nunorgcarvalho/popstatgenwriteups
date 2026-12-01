"""``python -m psgw_reader serve DIR``: serve a built site to this machine only, compressed.

The site is static and opens from disk; this server is for viewing it from another computer
through a forwarded port (VS Code's Ports view, or ``ssh -L``). It listens on 127.0.0.1, so
other users of a shared node cannot reach it, and it sends text files gzip-compressed (the page
is about 4 MB as HTML and a quarter of a megabyte compressed). Only the standard library.
"""

from __future__ import annotations

import functools
import gzip
import http.server
import io
import os
from pathlib import Path

COMPRESS = {".html", ".js", ".css", ".json", ".svg", ".txt", ".md"}


class Handler(http.server.SimpleHTTPRequestHandler):
    cache: dict[tuple[str, float], bytes] = {}

    def send_head(self):  # type: ignore[override]
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            if not self.path.split("?")[0].endswith("/"):
                return super().send_head()          # the redirect to the folder's "/"
            path = path / "index.html"
        accepts = "gzip" in (self.headers.get("Accept-Encoding") or "")
        if not (accepts and path.is_file() and path.suffix in COMPRESS):
            return super().send_head()
        st = path.stat()
        key = (str(path), st.st_mtime)
        body = self.cache.get(key)
        if body is None:
            body = gzip.compress(path.read_bytes(), compresslevel=6)
            self.cache[key] = body
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        return io.BytesIO(body)

    def log_message(self, fmt: str, *args) -> None:  # quiet: one line per page, not per file
        if self.path in ("/", "/index.html"):
            super().log_message(fmt, *args)


def serve(site: Path, port: int, host: str = "127.0.0.1") -> int:
    if not (site / "index.html").is_file():
        print(f"no index.html in {site}")
        return 2
    handler = functools.partial(Handler, directory=os.fspath(site))
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"serving {site} at http://{host}:{port}/ (this machine only; Ctrl-C stops it)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":       # also usable on its own: python3 serve.py SITE [PORT]
    import sys
    sys.exit(serve(Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 8000))
