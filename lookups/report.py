"""A search written out as plain text."""
import datetime as dt

from helpers import long_date


def as_text(events):
    """For the report file, the terminal and pasting."""
    title = sub = ""
    for e in events:
        if e["t"] == "head":
            title, sub = e["title"], e["sub"]
        elif e["t"] == "sub":
            sub = e["text"]
    out = [title, sub, ""]
    out += [f"{e['k']}: {e['v']}" for e in events if e["t"] == "fact"]
    maps = [e for e in events if e["t"] == "map"]
    if maps:
        out.append(f"On the map: {maps[-1]['label']}")
    hits = sorted((e for e in events if e["t"] == "hit"), key=lambda h: h["site"].lower())
    if hits:
        out += ["", "ACCOUNTS", *(account(h) for h in hits)]
    for e in events:
        if e["t"] == "list" and e["id"] != "hand" and (e["items"] or e.get("note")):
            out += ["", e["title"].upper(), *(row(i, e["style"]) for i in e["items"])]
            if e.get("note"):
                out.append(e["note"])
        elif e["t"] == "text" and e["id"] == "story":
            out += ["", "THE SHORT VERSION", e["body"], f"{e['by']}: {e['url']}"]
        elif e["t"] == "no":
            out += [e["title"], e["why"]]
        elif e["t"] == "fail":
            out.append(f"(Couldn't get: {e['what']}. {e['why']})")
    end = next((e for e in events if e["t"] == "end"), None)
    if end:
        asked = f"{end['sent']} request{'s' * (end['sent'] != 1)} in {end['secs']} seconds"
        out += ["", f"Sonar, {long_date(dt.datetime.now())}. {asked}. Public information only."]
    return "\n".join(out).strip() + "\n"


def account(h):
    name = f"  {h['name']}" if h["name"] else ""
    return f"- {h['site']}: {h['url']}{name}" + "".join(f", {k}: {v}" for k, v in h["facts"])


def row(i, style):
    text = f"- {i['text']}"
    if i.get("sub"):
        text += f" ({i['sub']})"
    if i.get("url"):
        text += f"  {i['url']}"
    if style == "checks":
        text += "  yes" if i["tone"] == "good" else "  no"
    return text
