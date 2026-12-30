"""DNS records, asked over the web at dns.google."""
import asyncio

from helpers import dig
from net import quote

from .typed import root

TYPES = {"A": 1, "NS": 2, "PTR": 12, "MX": 15, "TXT": 16}


async def records(net, name, kind):
    r = await net.get(f"https://dns.google/resolve?name={quote(name)}&type={kind}", 10, tries=2)
    answers = dig(r.json, "Answer", default=[])
    return [str(a.get("data", "")).strip('"') for a in answers if a.get("type") == TYPES[kind]]


async def exists(net, h):
    a, b = await asyncio.gather(records(net, h, "A"), records(net, root(h), "NS"))
    return bool(a or b)


async def mail_servers(net, domain):
    """The servers that take the domain's email. Some domains list only ".", which means they take none."""
    found = [r.split()[-1].strip(".").lower() for r in await records(net, domain, "MX")]
    return [h for h in found if h]
