"""The page's own web server. It only listens on this computer."""
import asyncio
import datetime as dt
import hashlib
import hmac
import html
import json
import pathlib
import re
import secrets
import subprocess
import sys
import webbrowser

from aiohttp import WSMsgType, web

import lookups
from folders import DATA, REPORTS, UI
from net import Net

TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}
# How the first bytes of a picture start
PICTURES = [
    (b"\x89PNG", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF8", "image/gif"),
    (b"\0\0\1\0", "image/x-icon"),
]
SAFE = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}
NOT_STORED = {"Cache-Control": "no-store"}
MAX_UPLOAD = 80_000_000
KEEP_RUNS = 12
REPORT_STYLE = """
body { background: #0A0B0D; color: #E9ECF0; font: 17px/1.6 "Segoe UI", sans-serif; max-width: 820px;
  margin: 60px auto; padding: 0 24px; }
h1 { font-size: 40px; margin: 0; }
a { color: #7CC6FF; text-decoration: none; }
b { display: inline-block; color: #7CC6FF; margin-top: 14px; }
div { white-space: pre-wrap; overflow-wrap: anywhere; }
"""


class App:
    def __init__(self):
        self.key = secrets.token_urlsafe(24)  # new every time, and only the page Sonar opens knows it
        self.net = Net()
        self.pictures = set()
        self.runs = {}
        self.windows, self.seen = 0, False
        self.port = 0
        self.stop = asyncio.Event()

    @web.middleware
    async def guard(self, r, handler):
        """Only this computer, and only the window Sonar opened, can talk to it."""
        here = f"127.0.0.1:{self.port}"
        if r.host != here or r.headers.get("Origin", "http://" + here) != "http://" + here:
            raise web.HTTPForbidden(text="Not allowed.")
        key = r.query.get("k", "")
        if not r.path.startswith("/ui/") and not hmac.compare_digest(key.encode(), self.key.encode()):
            raise web.HTTPForbidden(text="Open Sonar with sonar.py.")
        a = await handler(r)
        if not a.prepared:
            a.headers.update(SAFE)
        return a

    async def page(self, r):
        text = (UI / "index.html").read_text("utf-8")
        return web.Response(text=text, content_type="text/html", headers=NOT_STORED)

    async def ui(self, r):
        f = (UI / r.match_info["f"]).resolve()
        if f.parent != UI.resolve() or f.suffix not in TYPES or not f.exists():
            raise web.HTTPNotFound()
        return web.Response(body=f.read_bytes(), content_type=TYPES[f.suffix], headers=NOT_STORED)

    async def search(self, r):
        """Runs a search and streams every answer to the page the moment it comes in, one JSON object per line."""
        raw, name = None, ""
        if r.method == "POST":
            raw, name = await r.read(), r.query.get("name", "photo")[:120]
        a = web.StreamResponse(headers={"Content-Type": "application/x-ndjson", **NOT_STORED})
        await a.prepare(r)
        events = asyncio.Queue()
        run = lookups.Run(self.net, events.put_nowait, self.pictures)
        rid = secrets.token_hex(6)
        self.runs[rid] = (run, raw)
        while len(self.runs) > KEEP_RUNS:
            self.runs.pop(next(iter(self.runs)))

        async def work():
            try:
                await run.go(r.query.get("q", "")[:300], r.query.get("as", ""), raw, name)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                run.emit("fail", what="This search", why=f"{type(e).__name__}: {e}"[:160])
                run.emit("end", secs=0, sent=0)
            events.put_nowait(None)

        job = asyncio.create_task(work())
        try:
            await a.write(json.dumps({"t": "id", "id": rid}).encode() + b"\n")
            while (e := await events.get()) is not None:
                await a.write(json.dumps(e).encode() + b"\n")
            await a.write_eof()
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            job.cancel()
        if raw is None and any(e["t"] == "head" for e in run.events):
            self.remember(r.query.get("q", "").strip(), run.events[0].get("kind", ""))
        return a

    async def pic(self, r):
        """Fetches a picture for the page, so other sites only ever see Sonar. Only pictures from your own results."""
        u = r.query.get("u", "")
        if re.fullmatch(r"icon:[a-z0-9.-]+", u):
            u = f"https://icons.duckduckgo.com/ip3/{u[5:]}.ico"
        elif re.fullmatch(r"tile:\d{1,2}/\d{1,7}/\d{1,7}", u):
            u = f"https://tile.openstreetmap.org/{u[5:]}.png"
        elif u not in self.pictures or not u.startswith("https://"):
            raise web.HTTPNotFound()
        f = DATA / "pics" / hashlib.sha256(u.encode()).hexdigest()
        if not f.exists():
            a = await self.net.get(u, 15, keep=False, tries=2)
            if a.error or a.code != 200 or not picture_type(a.raw):
                raise web.HTTPNotFound()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(a.raw)
        raw = f.read_bytes()
        return web.Response(
            body=raw, content_type=picture_type(raw), headers={"Cache-Control": "private, max-age=86400"}
        )

    # History and reports stay on this computer.
    def history(self):
        try:
            return json.loads((DATA / "history.json").read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def remember(self, text, kind):
        h = [[text, kind]] + [x for x in self.history() if x[0].lower() != text.lower()]
        DATA.mkdir(exist_ok=True)
        (DATA / "history.json").write_text(json.dumps(h[:12]), "utf-8")

    async def past(self, r):
        if r.method == "DELETE":
            (DATA / "history.json").unlink(missing_ok=True)
        return web.json_response(self.history())

    async def report(self, r):
        run, _ = self.runs.get(r.query.get("id", ""), (None, None))
        if not run:
            raise web.HTTPNotFound()
        text = lookups.as_text(run.events)
        if r.query.get("save") != "1":
            return web.json_response({"text": text})
        title = text.split("\n", 1)[0]
        name = re.sub(r"[^a-zA-Z0-9._ -]+", "", title)[:50].strip() or "search"
        REPORTS.mkdir(exist_ok=True)
        f = REPORTS / f"{dt.datetime.now():%Y-%m-%d %H.%M} {name}.html"
        f.write_text(report_page(text), "utf-8")
        return web.json_response({"path": str(f)})

    async def clean(self, r):
        _, raw = self.runs.get(r.query.get("id", ""), (None, None))
        if not raw:
            raise web.HTTPNotFound()
        try:
            out, ext = await asyncio.to_thread(lookups.clean_photo, raw)
        except Exception:
            return web.json_response({"error": "I can't open this kind of photo to clean it. Try a JPG or PNG."})
        REPORTS.mkdir(exist_ok=True)
        f = REPORTS / f"clean photo {dt.datetime.now():%Y-%m-%d %H.%M.%S}.{ext}"
        f.write_bytes(out)
        return web.json_response({"path": str(f)})

    async def live(self, r):
        """The page holds this open. When the last window closes, Sonar shuts itself down."""
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(r)
        self.windows, self.seen = self.windows + 1, True
        async for m in ws:
            if m.type == WSMsgType.ERROR:
                break
        self.windows -= 1
        asyncio.get_running_loop().call_later(4, lambda: self.windows or self.stop.set())
        return ws

    async def serve(self, port=0, show=True):
        await self.net.open()
        app = web.Application(middlewares=[self.guard], client_max_size=MAX_UPLOAD)
        app.add_routes([
            web.get("/", self.page),
            web.get("/ui/{f}", self.ui),
            web.get("/search", self.search),
            web.post("/search", self.search),
            web.get("/pic", self.pic),
            web.get("/history", self.past),
            web.delete("/history", self.past),
            web.post("/report", self.report),
            web.post("/clean", self.clean),
            web.get("/live", self.live),
        ])
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
        self.port = runner.addresses[0][1]
        url = f"http://127.0.0.1:{self.port}/?k={self.key}"
        if show:
            open_window(url)
        if sys.stdout:
            print("Sonar is open. Close its window to stop it." if show else url, flush=True)
        asyncio.get_running_loop().call_later(60, lambda: self.seen or self.stop.set())
        await self.stop.wait()
        await runner.cleanup()
        await self.net.close()


def picture_type(b):
    """The kind of picture, from its first bytes. Empty when it isn't one."""
    for start, kind in PICTURES:
        if b.startswith(start):
            return kind
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return "image/avif" if b[4:12] == b"ftypavif" else ""


def report_page(text):
    """The plain text report as a web page, with links you can click."""
    title, body = text.split("\n", 1)
    body = re.sub(r"(https?://[^\s<>\"']+)", r'<a href="\1">\1</a>', html.escape(body, quote=False))
    body = re.sub(r"(?m)^([A-Z0-9][A-Z0-9 ',.&;?]+)$", r"<b>\1</b>", body)
    title = html.escape(title)
    return (
        f'<!doctype html>\n<meta charset="utf-8">\n<title>{title}</title>\n<style>{REPORT_STYLE}</style>\n'
        f"<h1>{title}</h1>\n<div>{body}</div>\n"
    )


def open_window(url):
    """Opens Sonar in its own window, with no tabs or address bar. Without Chrome or Edge, it opens a normal tab."""
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if pathlib.Path(p).exists():
            subprocess.Popen([p, f"--app={url}", "--window-size=1500,940"])
            return
    webbrowser.open(url)
