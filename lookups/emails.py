"""One email address, but only the part after the @: can it get email, and which company runs it?
The address itself is never sent anywhere, and Sonar never checks which accounts it belongs to."""
import asyncio

from .dns import exists, mail_servers
from .typed import root

FREE = {
    "gmail.com": "Google",
    "googlemail.com": "Google",
    "outlook.com": "Microsoft",
    "hotmail.com": "Microsoft",
    "live.com": "Microsoft",
    "icloud.com": "Apple",
    "me.com": "Apple",
    "yahoo.com": "Yahoo",
    "proton.me": "Proton",
    "protonmail.com": "Proton",
    "aol.com": "AOL",
}


async def look_up(run, address):
    domain = address.split("@", 1)[1]
    run.emit("head", title=address, sub="Checking...", icon="mail")
    run.node("me", address, "me")
    run.node("dom", domain, "Website", "me", q=domain, pic="icon:" + domain)

    async def works():
        servers, there = await asyncio.gather(mail_servers(run.net, domain), exists(run.net, domain))
        if servers:
            run.emit("sub", text="This domain can get email", tone="")
        else:
            run.emit("sub", text="Email sent here will bounce", tone="bad")
        run.fact("Email company", FREE.get(domain) or (root(servers[0]) if servers else "None"))
        run.fact("Kind", "Free account" if domain in FREE else "Its own domain" if there else "Made-up domain")

    await run.each(("Address", works()))
