"""One IP address: the company behind it, the general area and what Shodan lists as open."""
import ipaddress

from helpers import dig, parse_date

from .dns import records
from .typed import root

PORTS = {
    21: "File transfer", 22: "Remote login", 25: "Email", 53: "Web address book", 80: "Website", 110: "Email",
    143: "Email", 443: "Secure website", 445: "File sharing", 587: "Email", 993: "Email", 995: "Email",
    1433: "Database", 3306: "Database", 3389: "Remote desktop", 5432: "Database", 6379: "Database",
    8080: "Website", 8443: "Secure website", 27017: "Database",
}
RISKY = {21, 23, 445, 1433, 3306, 3389, 5432, 6379, 27017}


async def look_up(run, a):
    run.emit("head", title="Your own IP address" if a == "me" else a, sub="Looking it up...", icon="server")
    if a != "me" and not ipaddress.ip_address(a).is_global:
        run.emit("sub", text="This one only works inside a home or office network", tone="warn")
        return
    j = (await run.net.get("https://ipwho.is/" + ("" if a == "me" else a), keep=a != "me", tries=2)).json
    if not dig(j, "success"):
        run.emit("sub", text="No public record of this address", tone="warn")
        return
    a, me = j["ip"], a == "me"
    run.node("me", a, "me")
    company = dig(j, "connection", "isp") or dig(j, "connection", "org")
    run.emit("sub", text="Every site you open can see this" if me else f"{company}, {dig(j, 'country')}")
    if me:
        run.fact("Address", a)
    run.fact("Near", ", ".join(x for x in (dig(j, "city"), dig(j, "region"), dig(j, "country")) if x))
    run.fact("Internet company", company)
    t = parse_date(dig(j, "timezone", "current_time"))
    run.fact("Local time", f"{t:%A} {t:%I:%M %p}".replace(" 0", " ") if t else "")
    run.node("isp", company, "Company", "me", q=dig(j, "connection", "domain"))
    run.emit(
        "map", lat=j["latitude"], lon=j["longitude"], zoom=9, label=dig(j, "city"),
        note="The general area of the internet company. An IP address never gives you somebody's house.",
    )

    async def name():
        for n in (await records(run.net, ipaddress.ip_address(a).reverse_pointer, "PTR"))[:3]:
            n = n.rstrip(".")
            run.fact("Goes by", n)
            run.node("n:" + n, n, "Name", "me", q=root(n))

    async def owner():
        j = (await run.net.get(f"https://rdap.org/ip/{a}", 20, tries=2)).json
        registrants = [e for e in dig(j, "entities", default=[]) if "registrant" in e.get("roles", [])]
        cards = [v for e in registrants for v in dig(e, "vcardArray", 1, default=[])]
        who = next((v[3] for v in cards if v[0] == "fn"), "")
        run.fact("Block belongs to", who if isinstance(who, str) else "")
        if dig(j, "startAddress"):
            run.fact("Block", f"{dig(j, 'startAddress')} to {dig(j, 'endAddress')}")

    async def ports():
        j = (await run.net.get(f"https://internetdb.shodan.io/{a}")).json
        found = dig(j, "ports", default=[])
        if found:
            note = "From Shodan's public list. Sonar never touches the machine itself."
        else:
            note = "Nothing open on Shodan's public list."
        run.emit(
            "list", id="ports", title="Open doors", style="rows", note=note,
            items=[
                {"text": f"{p}  {PORTS.get(p, 'Something else')}", "tone": "warn" if p in RISKY else ""}
                for p in found[:14]
            ],
        )
        holes = dig(j, "vulns", default=[])
        if holes:
            run.emit(
                "list", id="holes", title="Known weak spots", style="chips",
                note=f"{len(holes)} on Shodan's public list.",
                items=[{"text": x, "url": f"https://nvd.nist.gov/vuln/detail/{x}"} for x in holes[:12]],
            )
        for n in dig(j, "hostnames", default=[])[:6]:
            run.node("n:" + n, n, "Name", "me", q=n)

    await run.each(("Name", name()), ("Owner", owner()), ("Open doors", ports()))
