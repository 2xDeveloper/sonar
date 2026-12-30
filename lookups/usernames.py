"""One username on every site at once, and which of the accounts look like the same person."""
import asyncio
import datetime as dt
import html
import io
import json
import random
import re
import string
import time

from PIL import Image, ImageOps

import sites
from folders import DATA
from helpers import long_date
from net import quote

from .typed import host

# What sites add after somebody's name in the page title
NOISE = re.compile(
    r"\s+[\u2022|\u00b7\u2014\u2013]\s+"
    r"|\s+-\s+Profile\b"
    r"|\s+on (?:DeviantArt|Snapchat|TikTok|SoundCloud|Kaggle|Dribbble|Twitch|Facebook)\b"
    r"|'s (?:Profile|Blog)\b"
    r"|\s*\(@|, Say more"
)
# Sites whose profile links live on another address than the site itself
HOMES = {"Telegram": "telegram.org", "Minecraft": "minecraft.net"}
A_DAY = 86400


def picture_hash(raw):
    """A 64-bit fingerprint of a picture: is each spot brighter than the one to its right?
    Two copies of one picture give almost the same bits. It compares pictures, not faces."""
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("L")
        px = im.resize((9, 8), Image.Resampling.LANCZOS).tobytes()
        if max(px) - min(px) < 24:
            return None  # one flat color says nothing
        spots = [y * 9 + x for y in range(8) for x in range(8)]
        return sum(1 << i for i, at in enumerate(spots) if px[at] > px[at + 1])
    except Exception:
        return None


class Honest:
    """Some sites say yes to every name. Sonar asks each one about a name nobody has, and remembers
    the answer for a day."""

    path = DATA / "honest.json"

    def __init__(self):
        try:
            known = json.loads(self.path.read_text("utf-8"))
            self.answers = {k: v for k, v in known.items() if time.time() - v[1] < A_DAY}
        except (OSError, ValueError):
            self.answers = {}

    def get(self, name):
        return self.answers.get(name, [None])[0]

    def put(self, name, state):
        self.answers[name] = [state, time.time()]

    def save(self):
        DATA.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.answers), "utf-8")


async def ask(net, site, name):
    """Asks one site about one name. Returns (yes / no / unsure, why, profile)."""
    post = site.post.replace("{u}", re.sub(r'["\\]', "", name)) if site.post else None
    r = await net.get(site.check.replace("{u}", quote(name)), 13, post)
    body = r.text.lower()
    if r.error:
        return "unsure", r.error, None
    if site.gone and site.gone.lower() in body:
        return "no", "", None
    if r.code in (404, 410):
        return "no", "", None
    if site.name == "Bluesky" and ("accounttakedown" in body or "accountdeactivated" in body):
        return "no", "account was closed", None
    if r.code != 200:
        return "unsure", f"didn't let me in ({r.code})", None
    if site.must and site.must.lower() not in body:
        return "no", "", None
    try:
        return "yes", "", site.read(r.json, r.text) if site.read else from_page(r.text)
    except Exception as e:
        return "unsure", f"sent something odd ({type(e).__name__})", None


def tag(page, name):
    """One preview tag of a page, such as og:title. Sites write the two halves in either order."""
    value = r"""content=(?:"([^"]*)"|'([^']*)')"""
    label = rf"""(?:property|name)=["']{name}["']"""
    m = re.search(f"<meta[^>]+{label}[^>]*{value}", page, re.I)
    m = m or re.search(f"<meta[^>]+{value}[^>]*{label}", page, re.I)
    return html.unescape(html.unescape(m.group(1) or m.group(2) or "")).strip() if m else ""


def from_page(page):
    """A profile out of the preview tags that sites put in a page for sharing."""
    pic = tag(page, "og:image")
    name = NOISE.split(re.sub(r"^Disqus Profile - ", "", tag(page, "og:title")))[0]
    bio = tag(page, "og:description") or tag(page, "description")
    return sites.profile(name, bio, "https:" + pic if pic.startswith("//") else pic)


def home_of(site):
    return HOMES.get(site.name) or host(site.page.replace("{u}.", ""))


async def look_up(run, name):
    honest, hits = Honest(), []
    run.total = len(sites.ALL)
    run.emit("head", title="@" + name, sub="Looking everywhere...", icon="user")
    run.emit("wall", sites=[[s.name, s.kind, home_of(s)] for s in sites.ALL])
    run.node("me", "@" + name, "me")
    nobody = "zq" + "".join(random.choices(string.ascii_lowercase, k=11))

    async def one(site):
        state, why, info = await ask(run.net, site, name)
        if state == "yes":
            to_nobody = honest.get(site.name)
            if to_nobody is None:
                to_nobody = (await ask(run.net, site, nobody))[0]
                if to_nobody != "unsure":
                    honest.put(site.name, to_nobody)
            if to_nobody != "no":
                state = "unsure"
                why = "says yes to every name" if to_nobody == "yes" else "couldn't double-check"
        run.emit("cell", site=site.name, state=state, why=why)
        if state == "yes":
            url = site.page.replace("{u}", quote(name))
            hits.append((site, info))
            run.emit("hit", site=site.name, kind=site.kind, url=url, host=home_of(site), **info)
            run.node("s:" + site.name, site.name, site.kind, "me", url=url, pic="icon:" + home_of(site))
            run.emit("sub", text=f"On {len(hits)} site{'s' * (len(hits) != 1)} so far")
        run.step()

    await asyncio.gather(*(one(s) for s in sites.ALL))
    honest.save()
    if hits:
        run.emit("sub", text=f"Found on {len(hits)} of {len(sites.ALL)} sites")
    else:
        run.emit("sub", text=f"Not on any of the {len(sites.ALL)} sites I can check")
    await line_up(run, hits)
    run.emit(
        "list", id="hand", title="Check these yourself", style="chips",
        note="These sites don't allow apps, so you have to look yourself.",
        items=[{"text": n, "url": page.replace("{u}", quote(name))} for n, page in sites.BY_HAND],
    )


async def line_up(run, hits):
    """Which of these accounts belong to the same person? Same picture and same name are good signs."""
    if not hits:
        return
    clues = []
    info = {s.name: i for s, i in hits}
    group = {name: {name} for name in info}  # every account starts out alone

    def join(names):
        together = set().union(*(group[n] for n in names))
        for n in together:
            group[n] = together

    async def look(name):
        pic = info[name]["pic"]
        raw = (await run.net.get(pic, 10)).raw if pic.startswith("http") else b""
        return name, picture_hash(raw) if raw else None

    looks = [x for x in await asyncio.gather(*(look(n) for n in info)) if x[1] is not None]
    used = set()
    for i, (name, a) in enumerate(looks):
        same = [other for other, b in looks[i:] if other not in used and (a ^ b).bit_count() <= 6]
        if len(same) > 1 and name not in used:
            used |= set(same)
            join(same)
            clues.append({"text": "Same picture on " + ", ".join(same), "tone": "good"})

    names = {}
    for account, i in info.items():
        key = re.sub(r"[^a-z ]", "", i["name"].lower()).strip()
        if " " in key and 5 < len(key) < 40:
            names.setdefault(key, [i["name"], []])[1].append(account)
    for full_name, where in names.values():
        if len(where) > 1:
            join(where)
            clues.append({"text": f'"{full_name}" on ' + ", ".join(where), "tone": "good"})

    facts = [(account, k, v) for account, i in info.items() for k, v in i["facts"]]
    joined = sorted((d, account) for account, k, v in facts if k == "Joined" for d in [parse_joined(v)] if d)
    if joined:
        clues.append({"text": f"Oldest account: {joined[0][1]}, {long_date(joined[0][0])}", "tone": ""})
    for account, k, v in facts:
        if k == "Website" and "." in v and " " not in v:
            h = host(v)
            clues.append({"text": f"Links to {h} from {account}", "q": h, "tone": ""})
            run.node("w:" + h, h, "Website", "s:" + account, q=h)
        elif k == "Proved they own":
            clues.append({"text": f"Proved they own {v}", "tone": "good"})

    def called(team):
        full = [info[n]["name"] for n in team if " " in info[n]["name"]]
        return max(full, key=full.count) if full else "Same picture"

    teams = {frozenset(x) for x in group.values() if len(x) > 1}
    teams = sorted((sorted(x) for x in teams), key=len, reverse=True)
    if teams:
        pics = [info[n]["pic"] for n in teams[0] if n in dict(looks)]
        run.emit(
            "teams",
            teams=[{"title": called(t), "sites": t} for t in teams],
            pic=pics[0] if len(teams[0]) > 2 and pics else "",
        )
    if clues:
        run.emit(
            "list", id="line", title="What lines up", style="rows", items=clues[:14],
            note="The same name on two sites isn't proof that it's the same person. These clues help.",
        )


def parse_joined(v):
    """The day an account was made, from the text a site gives. None when it can't be read."""
    for f in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(v, f)
        except ValueError:
            pass
    return None
