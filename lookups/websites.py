"""One website: how old it is, who runs it, where it lives, what it is built with and how it used to look."""
import asyncio
import datetime as dt
import html
import re

from helpers import age, dig, long_date, parse_date, plain

from .dns import exists, mail_servers, records
from .typed import host, root

YOUNG = 180  # days

# A word in the mail server's name, and the company it means
MAIL_COMPANIES = [
    ("google", "Google"), ("outlook", "Microsoft"), ("proton", "Proton"), ("zoho", "Zoho"), ("icloud", "Apple"),
    ("secureserver", "GoDaddy"), ("cloudflare", "Cloudflare"), ("privateemail", "Namecheap"),
]
# What it means, and a piece of the page's code that gives it away
PAGE_SIGNS = [
    ("WordPress", "wp-content"), ("Shopify", "cdn.shopify"), ("Squarespace", "squarespace"), ("Wix", "wixstatic"),
    ("Webflow", "webflow"), ("Next.js", "/_next/"), ("React", "react"), ("jQuery", "jquery"),
    ("Bootstrap", "bootstrap"), ("Tailwind", "tailwind"), ("Stripe payments", "js.stripe"), ("PayPal", "paypal"),
    ("Google Analytics", "googletagmanager"), ("Meta ad tracking", "connect.facebook.net"),
    ("TikTok ad tracking", "analytics.tiktok"), ("Google ads", "adsbygoogle"), ("Intercom chat", "intercom"),
    ("Cloudflare", "cdn-cgi"), ("Netlify", "netlify"), ("Vercel", "vercel"),
]
# The same for the domain's TXT records, where companies ask owners to leave a mark
RECORD_SIGNS = [
    ("Stripe", "stripe-verification"), ("Microsoft 365", "ms="), ("Google Workspace", "google-site-verification"),
    ("Meta business", "facebook-domain"), ("Apple", "apple-domain"), ("Atlassian", "atlassian"),
    ("OpenAI", "openai-domain"), ("Zoom", "zoom"), ("Slack", "slack-domain"), ("DocuSign", "docusign"),
    ("Mailchimp", "mcsv.net"), ("SendGrid", "sendgrid"), ("HubSpot", "hubspot"),
]
SOCIAL = [
    ("instagram.com", "Instagram"), ("x.com", "X"), ("twitter.com", "X"), ("tiktok.com", "TikTok"),
    ("youtube.com", "YouTube"), ("facebook.com", "Facebook"), ("linkedin.com", "LinkedIn"), ("github.com", "GitHub"),
    ("discord.gg", "Discord"), ("pinterest.com", "Pinterest"), ("t.me", "Telegram"), ("threads.net", "Threads"),
]
# Links to these pages are share buttons and so on, not the site's own account
NOT_ACCOUNTS = "share|sharer|intent|dialog|embed|watch|hashtag|home|tr|v|plugins"


async def look_up(run, h):
    domain = root(h)
    run.emit("head", title=h, sub="Digging...", icon="globe", host=h)
    run.node("me", h, "me")
    if h not in (domain, "www." + domain):
        run.fact("Part of", domain)
    if not await exists(run.net, h):
        run.emit("sub", text="This website doesn't exist", tone="bad")
        return
    know = {}  # what the verdict at the end needs

    async def birth():
        r = await run.net.get(f"https://rdap.org/domain/{domain}", 20, tries=2)
        dates = {e.get("eventAction"): parse_date(e.get("eventDate")) for e in dig(r.json, "events", default=[])}
        know["born"] = born = dates.get("registration")
        if born:
            young = days_since(born) < YOUNG
            run.emit(
                "sub", text=("Only " if young else "") + age(born) + " old", tone="bad" if young else ""
            )
            run.fact("Started", long_date(born))
        else:
            run.emit("sub", text="No birthday on record")
        if dates.get("expiration"):
            run.fact("Paid until", long_date(dates["expiration"]))
        run.fact("Bought from", contact(r.json, "registrar", "fn"))
        run.fact("Owner", contact(r.json, "registrant", "org") or "Kept private")

    async def place():
        ips = [a for a in await records(run.net, h, "A") if re.fullmatch(r"[\d.]+", a)]
        if not ips:
            run.fact("Server", "None right now")
            return
        j = (await run.net.get(f"https://ipwho.is/{ips[0]}", tries=2)).json
        company = dig(j, "connection", "org") or dig(j, "connection", "isp")
        run.fact("Server", ips[0] + (f" ({company})" if company else ""))
        for a in ips[:4]:
            run.node("ip:" + a, a, "Server", "me", q=a)
        if dig(j, "latitude") != "":
            run.emit(
                "map", lat=j["latitude"], lon=j["longitude"], zoom=9,
                label=f"{dig(j, 'city')}, {dig(j, 'country')}",
                note="Where the server's internet company is. Big sites use servers all over.",
            )

    async def mail():
        servers = await mail_servers(run.net, domain)
        know["mail"] = bool(servers)
        if not servers:
            run.fact("Email runs on", "No email here")
            return
        company = next((n for word, n in MAIL_COMPANIES if word in " ".join(servers)), root(servers[-1]))
        run.fact("Email runs on", company)
        run.node("mail", company + " email", "Email", "me")

    async def inside():
        r, txt, dmarc = await asyncio.gather(
            run.net.get(f"https://{h}", 16, tries=2),
            records(run.net, domain, "TXT"),
            records(run.net, "_dmarc." + domain, "TXT"),
        )
        page, txt, dmarc = r.text.lower(), " ".join(txt).lower(), " ".join(dmarc).lower()
        title = re.search(r"<title[^>]*>([^<]+)", r.text, re.I)
        if title:
            run.fact("Calls itself", plain(title.group(1))[:90])
        shut = bool(r.error) or r.code >= 400
        built = [n for n, sign in PAGE_SIGNS if sign in page]
        built += [n for n, sign in RECORD_SIGNS if sign in txt and n not in built]
        if r.headers.get("server"):
            built.insert(0, "Server: " + r.headers["server"][:40])
        if shut:
            note = "The site didn't let me look inside."
        else:
            note = "" if built else "Nothing I recognize. It may be hand made."
        run.emit(
            "list", id="built", title="Built with", style="chips", note=note, items=[{"text": x} for x in built]
        )
        if not shut:
            accounts(run, r.text)
            locks(run, r, txt, dmarc)

    async def parts():
        r = await run.net.get(
            f"https://api.certspotter.com/v1/issuances?domain={domain}&include_subdomains=true&expand=dns_names",
            22, tries=2,
        )
        names = {n for c in (r.json if isinstance(r.json, list) else []) for n in c.get("dns_names", [])}
        subs = [n for n in names if n.endswith("." + domain) and not n.startswith("*") and n != h]
        subs.sort(key=lambda n: (len(n), n))
        run.emit(
            "list", id="subs", title="Other parts of the site", style="chips",
            note="From the public record of security certificates." if subs
            else "None showed up in the public records.",
            items=[{"text": n, "q": n} for n in subs[:24]],
        )
        for n in subs[:9]:
            run.node("d:" + n, n, "Part of the site", "me", q=n)

    async def past():
        r = await run.net.get(
            f"https://web.archive.org/cdx/search/cdx?url={domain}&output=json&collapse=timestamp:4"
            "&fl=timestamp&filter=statuscode:200&limit=60",
            40, tries=2,
        )
        rows = r.json if isinstance(r.json, list) else []
        years = [row[0] for row in rows[1:] if len(row[0]) >= 8]
        know["past"] = len(years) if not r.error and r.code == 200 else None
        if years:
            note = "Click a year to see how it looked then."
        elif know["past"] == 0:
            note = "The web archive has never saved this site."
        else:
            note = "The web archive is busy right now."
        run.emit(
            "list", id="past", title="Its past, year by year", style="years", note=note,
            items=[{"text": y[:4], "url": f"https://web.archive.org/web/{y}/http://{domain}"} for y in years],
        )

    async def hidden():
        r = await run.net.get(f"https://{h}/robots.txt", 12)
        if r.code != 200 or "<html" in r.text.lower():
            return
        found = re.findall(r"(?im)^\s*disallow:\s*(/\S+)", r.text)
        pages = list(dict.fromkeys(p for p in found if 1 < len(p) < 44))
        if pages:
            run.emit(
                "list", id="hide", title="Pages it hides from Google", style="plain",
                note=f"And {len(pages) - 12} more." if len(pages) > 12 else "",
                items=[{"text": p} for p in pages[:12]],
            )

    await run.each(
        ("Age and owner", birth()), ("Server", place()), ("Email", mail()), ("Inside", inside()),
        ("Other parts", parts()), ("Past", past()), ("Hidden pages", hidden()),
    )
    verdict(run, know)


def days_since(d):
    return (dt.datetime.now(dt.timezone.utc) - d).days


def contact(j, role, field):
    """One field of a contact in the domain's public record, unless it was hidden."""
    for e in dig(j, "entities", default=[]):
        if role in e.get("roles", []):
            for v in dig(e, "vcardArray", 1, default=[]):
                if v[0] == field and v[3] and "redacted" not in str(v[3]).lower():
                    return str(v[3])
    return ""


def accounts(run, page):
    """The social accounts the page links to."""
    found = {}
    for site, name in SOCIAL:
        link = rf"""href=["'](https?://(?:www\.)?{re.escape(site)}/(?!(?:{NOT_ACCOUNTS})\b)[^"'?#\s<>]{{2,80}})"""
        m = re.search(link, page, re.I)
        if m and name not in found:
            found[name] = html.unescape(m.group(1))
    if not found:
        return
    run.emit(
        "list", id="social", title="Its accounts", style="chips",
        items=[{"text": n, "url": u} for n, u in found.items()],
    )
    for n, u in found.items():
        run.node("a:" + n, n, "Social", "me", url=u, pic="icon:" + host(u).removeprefix("www."))


def locks(run, r, txt, dmarc):
    """Which of the usual protections are switched on."""
    hd = r.headers
    framed = "x-frame-options" in hd or "frame-ancestors" in hd.get("content-security-policy", "")
    checks = [
        ("Uses a secure connection", r.url.startswith("https://")),
        ("Forces the secure connection", "strict-transport-security" in hd),
        ("Limits what scripts can run", "content-security-policy" in hd),
        ("Can't be hidden inside another site", framed),
        ("Lists who can send its email", "v=spf1" in txt),
        ("Blocks fake email in its name", bool(re.search(r"p=(reject|quarantine)", dmarc))),
    ]
    run.emit(
        "list", id="safe", title="How well it's locked", style="checks",
        note=f"{sum(ok for _, ok in checks)} of {len(checks)}",
        items=[{"text": n, "tone": "good" if ok else "bad"} for n, ok in checks],
    )


def verdict(run, know):
    """Is this a scam site? Not proof, just the signs people miss."""
    good, bad = [], []
    born = know.get("born")
    if born and days_since(born) < YOUNG:
        bad.append(f"It's only {age(born)} old")
    elif born:
        good.append("It isn't brand new")
    if know.get("mail") is False:
        bad.append("It can't get email")
    elif know.get("mail"):
        good.append("It can get email")
    if know.get("past") == 0:
        bad.append("The web archive has never seen it")
    elif know.get("past"):
        good.append(f"The web archive has {know['past']} years of it")

    if not born:
        tone, title = "", "Not enough to judge"
    elif not bad:
        tone, title = "good", "Nothing looks off"
    elif len(bad) == 1:
        tone, title = "warn", "Be a little careful"
    else:
        tone, title = "bad", "Be careful with this one"
    signs = [{"text": s, "tone": "bad"} for s in bad] or [{"text": s, "tone": "good"} for s in good]
    run.emit(
        "list", id="scam", title=title, tone=tone, style="rows", first=True, items=signs,
        note="A quick check for scam signs. It can't promise a site is honest.",
    )
