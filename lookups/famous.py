"""A famous person or company: the short version, the official accounts and the news."""
import email.utils
import html
import json
import re
import urllib.parse

from helpers import dig, long_date, plain
from net import quote

from .typed import host

# Facts that are only useful to a computer
SKIP = re.compile(
    r"profile|\bID\b|channel|alias|wikidata|label|instance|^website$|official|signature|logo|coordinates"
    r"|image|caption|module",
    re.I,
)
# What the public record calls an account, its name, and where it is
ACCOUNTS = [
    ("Instagram profile", "Instagram", "https://www.instagram.com/"),
    ("Twitter profile", "X", "https://x.com/"),
    ("Youtube channel", "YouTube", "https://www.youtube.com/channel/"),
    ("Facebook profile", "Facebook", "https://www.facebook.com/"),
    ("TikTok username", "TikTok", "https://www.tiktok.com/@"),
    ("GitHub profile", "GitHub", "https://github.com/"),
    ("IMDb ID", "IMDb", "https://www.imdb.com/"),
    ("Spotify Artist ID", "Spotify", "https://open.spotify.com/artist/"),
]
RELATED = [
    "Spouse(s)", "Spouses", "Children", "Parents", "Relatives", "Founders", "Founder", "Key people", "Parent",
    "Subsidiaries",
]
FULL_NAME = re.compile(r"[A-Z][\w.'-]+( [A-Z][\w.'-]+){1,3}")


async def look_up(run, name):
    run.emit("head", title=name, sub="Opening the file...", icon="star")
    j, other = await find(run.net, name)
    if not dig(j, "AbstractText"):
        run.emit("sub", text="No public file on that name", tone="warn")
        run.emit(
            "no", title="Nobody famous by that name",
            why="This part only covers people and companies with a public article about them. "
            "Check the spelling, or try a username instead.",
        )
        return
    title = dig(j, "Heading")
    box = {}
    for i in dig(j, "Infobox", "content", default=[]):
        v = i.get("value")
        if isinstance(v, (str, list)):
            box.setdefault(i["label"], v if isinstance(v, str) else ", ".join(map(str, v)))
    # Q5 is Wikidata's number for "human"
    person = "Q5" in json.dumps(dig(j, "Infobox", default="")) or "Age" in box
    pic = dig(j, "Image")
    if pic.startswith("/"):
        pic = "https://duckduckgo.com" + pic
    about = box.get("Wikidata description", "") or plain(dig(j, "Entity"))
    run.emit("head", title=re.sub(r"\s*\(.*\)$", "", title), sub=about, icon="star", mark=not person, pic=pic)
    run.node("me", title, "me", pic=pic)

    facts = [(k, v) for k, v in box.items() if not SKIP.search(k) and len(v) < 260 and "{" not in v]
    for k, v in facts[:11]:
        run.fact("Husband or wife" if k == "Spouse(s)" else k.replace("(s)", "s"), v)
    article = dig(j, "AbstractURL")
    run.emit(
        "text", id="story", title="The short version", body=dig(j, "AbstractText"), by="From Wikipedia", url=article
    )

    links = [{"text": "Wikipedia", "url": article}]
    web = dig(j, "OfficialDomain") or (host(box["Official Website"]) if box.get("Official Website") else "")
    if web:
        links.append({"text": web, "q": web})
        run.node("web", web, "Website", "me", q=web, pic="icon:" + web)
    for label, site, url in ACCOUNTS:
        if box.get(label):
            if site == "IMDb":
                url += "name/" if person else "company/"
            links.append({"text": site, "url": url + box[label]})
            icon = "icon:" + host(url).removeprefix("www.")
            run.node("a:" + site, site, "Social", "me", url=url + box[label], pic=icon)
    run.emit(
        "list", id="links", title="Real accounts", style="chips", items=links,
        note="These are the official ones, so you can spot a fake.",
    )
    for k in RELATED:
        without_notes = re.sub(r"\([^)]*\)|\[[^]]*\]", "", box.get(k, ""))
        for x in re.split(r",\s*|\s{2,}", without_notes)[:5]:
            x = x.strip()
            if FULL_NAME.fullmatch(x):
                run.node("p:" + x, x, "People", "me", q=x)

    await run.each(("News", news(run, title)))
    others = [t for t in other[:8] if "/c/" not in t["FirstURL"]]
    if others:
        run.emit(
            "list", id="other", title="Meant somebody else?", style="chips",
            items=[{"text": short(t["Text"]), "q": article_name(t), "kind": "famous"} for t in others],
        )


async def find(net, name):
    """The public file on a name, and other people or things it could mean."""

    async def ask(x):
        url = f"https://api.duckduckgo.com/?q={quote(x)}&format=json&no_html=1&skip_disambig=1&t=sonardesktop"
        return (await net.get(url, tries=3)).json or {}

    j = await ask(name)
    if dig(j, "Type") != "D" and dig(j, "AbstractText"):
        return j, []
    # The name means several things, or was misspelled. Try the likeliest articles.
    other = [t for t in dig(j, "RelatedTopics", default=[]) if t.get("FirstURL")]
    names = [article_name(t) for t in other[:1]]
    url = f"https://lookup.dbpedia.org/api/search?query={quote(name)}&format=json&maxResults=6"
    docs = dig((await net.get(url, 15, tries=2)).json, "docs", default=[])
    labels = [plain(d["label"][0]) for d in docs if d.get("label")]
    names += [x for x in labels if any(w in x.lower() for w in name.lower().split())]
    for x in dict.fromkeys(names):
        better = await ask(x)
        if dig(better, "AbstractText"):
            return better, other
    return j, other


def article_name(topic):
    return topic["FirstURL"].rsplit("/", 1)[-1].replace("_", " ")


def short(text):
    """'Mercury A planet that...' to 'Mercury'."""
    return text.split(" An ")[0].split(" A ")[0].split(" The ")[0][:44]


async def news(run, title):
    who = re.sub(r",? Inc\.?$|\s*\(.*\)$", "", title)
    last_word = ([w for w in who.lower().split() if len(w) > 2] or [who.lower()])[-1]
    out, r = [], None
    for search in (who + " news", who):
        r = await run.net.get(f"https://www.bing.com/news/search?q={quote(search)}&format=rss", 12, tries=2)
        for item in re.findall(r"<item>(.*?)</item>", r.text, re.S):
            story, words = headline(item)
            if story["url"] and last_word in words and story["url"] not in [o["url"] for o in out]:
                out.append(story)
        if out:
            break
    if out:
        run.emit("list", id="news", title="In the news", style="rows", items=out[:8], wide=True)
    else:
        busy = r.error or r.code != 200
        run.emit("fail", what="News", why="the news list is busy" if busy else "nothing recent")


def headline(item):
    """One story of a news feed, and all of its words in lower case."""

    def part(tag):
        m = re.search(rf"<{tag}>(.*?)</{tag}>", item, re.S)
        return html.unescape(m.group(1)) if m else ""

    day = email.utils.parsedate_to_datetime(part("pubDate")) if part("pubDate") else None
    story = {
        "text": plain(part("title")),
        "sub": part("News:Source").replace(" on MSN", "") + (f", {long_date(day)}" if day else ""),
        "url": urllib.parse.parse_qs(urllib.parse.urlsplit(part("link")).query).get("url", [""])[0],
        "pic": part("News:Image").replace("http://", "https://"),
    }
    return story, (part("title") + part("description")).lower()
