#!/usr/bin/env python3
"""Tiny download server: big button page + the video as an attachment."""
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.join(BASE, "Pismo_ot_buduschego_malysha.mp4")

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Письмо от будущего малыша — скачать видео</title>
<style>
  body{font-family:system-ui,-apple-system,sans-serif;background:#fff7ee;color:#5b3a1e;
       margin:0;padding:32px 20px;text-align:center}
  h1{font-size:24px;line-height:1.35;margin:8px 0 6px}
  p{color:#8a6a4d;margin:0 0 26px}
  a.btn{display:inline-block;background:#e8845f;color:#fff;text-decoration:none;
        font-size:20px;font-weight:700;padding:18px 34px;border-radius:999px;
        box-shadow:0 6px 18px rgba(232,132,95,.45)}
  a.btn:active{transform:scale(.97)}
  .heart{font-size:38px}
</style></head><body>
  <div class="heart">💛</div>
  <h1>Письмо от будущего<br>братика или сестрёнки</h1>
  <p>Видео для папы и братьев · 43 секунды</p>
  <a class="btn" href="/download.mp4">⬇ Скачать видео</a>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path in ("/download.mp4", "/Pismo_ot_buduschego_malysha.mp4"):
            size = os.path.getsize(VIDEO)
            rng = self.headers.get("Range", "")
            m = re.match(r"bytes=(\d+)-(\d*)$", rng.strip())
            with open(VIDEO, "rb") as f:
                if m:
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                    end = min(end, size - 1)
                    f.seek(start)
                    data = f.read(end - start + 1)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else:
                    data = f.read()
                    self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition",
                             'attachment; filename="Pismo_ot_buduschego_malysha.mp4"')
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(404)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
