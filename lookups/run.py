"""One search from start to end."""
import asyncio
import time

from . import emails, famous, ips, photos, usernames, wallets, websites
from .dns import exists
from .typed import KINDS, guess, host

LOOKUPS = {
    "username": usernames,
    "website": websites,
    "ip": ips,
    "email": emails,
    "famous": famous,
    "wallet": wallets,
}


def other_kinds(kind, text):
    """What else the same text could mean, so the page can offer it."""
    fits = {"username": " " not in text, "famous": True, "website": "." in text}
    return [k for k, ok in fits.items() if ok and k != kind] if kind in fits else []


class Run:
    """One search. It sends out small events as answers come in, and the page draws them."""

    def __init__(self, net, send, pictures=None):
        self.net = net
        self.send = send
        self.pictures = pictures  # links to pictures in the results, the only ones the page may load
        self.events = []
        self.done = self.total = 0

    def emit(self, t, **k):
        e = {"t": t, **k}
        self.events.append(e)
        if self.pictures is not None:
            shown = [k.get("pic"), *(i.get("pic") for i in k.get("items", []) if isinstance(i, dict))]
            self.pictures.update(p for p in shown if p)
        self.send(e)

    def fact(self, k, v, url=""):
        if v not in ("", None):
            self.emit("fact", k=k, v=str(v), url=url)

    def node(self, id, label, group, to="", q="", url="", pic=""):
        """One dot in the picture of how things connect."""
        self.emit("node", id=id, label=label, group=group, to=to, q=q, url=url, pic=pic)

    def step(self):
        self.done += 1
        self.emit("progress", done=self.done, total=self.total)

    async def each(self, *jobs):
        """Runs the parts side by side. One part failing never hurts the others."""
        self.total += len(jobs)

        async def one(name, job):
            try:
                await job
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.emit("fail", what=name, why=f"{type(e).__name__}: {e}"[:140])
            self.step()

        await asyncio.gather(*(one(n, j) for n, j in jobs))

    async def go(self, text, kind="", raw=None, name=""):
        """Runs the whole search: `text` for most things, or `raw` and `name` for a photo."""
        began, sent = time.time(), self.net.sent
        if raw is not None:
            kind, text = "photo", name or "photo"
        else:
            guessed, clean = guess(text)
            if guessed in ("phone", "address"):
                self.refuse(text.strip())
                return
            kind, text = (kind, text.strip().lstrip("@")) if kind in LOOKUPS else (guessed, clean)
            if kind == "website":
                text = host(text)
                if not await exists(self.net, text) and guessed == "website" and "/" not in text:
                    kind = "username"
        self.emit("start", kind=kind, title=text, others=[[k, KINDS[k]] for k in other_kinds(kind, text)])
        if kind == "photo":
            await photos.look_up(self, raw, text)
        else:
            await LOOKUPS[kind].look_up(self, text)
        self.emit("end", secs=round(time.time() - began, 1), sent=self.net.sent - sent)

    def refuse(self, text):
        self.emit("start", kind="no", title=text, others=[])
        self.emit(
            "no",
            title="Sonar doesn't do phone numbers or home addresses",
            why="Those belong to private people. Try a username, a website, an IP address, a famous name, "
            "a photo or a crypto wallet.",
        )
        self.emit("end", secs=0, sent=0)
