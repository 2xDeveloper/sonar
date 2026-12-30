"""One Bitcoin or Ethereum wallet, from the public ledger."""
import asyncio
import datetime as dt

from helpers import dig, long_date, money, num, parse_date
from net import quote

MEMPOOL = "https://mempool.space/api"
BLOCKSCOUT = "https://eth.blockscout.com/api/v2"
SATOSHI = 1e8  # Satoshi in one Bitcoin
WEI = 1e18  # wei in one Ether


async def look_up(run, a):
    title = a if len(a) < 24 else a[:10] + "..." + a[-8:]
    run.emit("head", title=title, sub="Reading the public ledger...", icon="coin")
    if len(a) > 23:
        run.fact("Full address", a)
    if a.lower().startswith("0x") or a.endswith(".eth"):
        await ethereum(run, a)
    else:
        await bitcoin(run, a)
    run.emit(
        "text", id="how", title="How this works", by="", url="",
        body="Every payment on these networks is public forever. You can follow the money from wallet to wallet, "
        "but the ledger never says who owns one.",
    )


async def bitcoin(run, a):
    r, prices, t = await asyncio.gather(
        run.net.get(f"{MEMPOOL}/address/{a}", 20, tries=2),
        run.net.get(f"{MEMPOOL}/v1/prices", tries=2, keep=False),
        run.net.get(f"{MEMPOOL}/address/{a}/txs", 30, tries=2),
    )
    stats = dig(r.json, "chain_stats", default=None)
    if stats is None:
        busy = "The Bitcoin ledger is busy. Try again soon."
        run.emit("sub", text="That isn't a real Bitcoin address" if r.code == 400 else busy, tone="warn")
        return
    usd = dig(prices.json, "USD", default=0)
    got, spent = stats["funded_txo_sum"] / SATOSHI, stats["spent_txo_sum"] / SATOSHI
    has = got - spent
    run.node("me", brief(a), "me")
    run.emit("sub", text=f"Holds {has:,.4f} BTC" + (f", about {money(has * usd)}" if usd else ""))
    run.fact("Network", "Bitcoin")
    run.fact("Got in total", f"{got:,.4f} BTC")
    run.fact("Sent in total", f"{spent:,.4f} BTC")
    run.fact("Payments", f"{stats['tx_count']:,}")

    rows, flow = [], {}
    for x in t.json if isinstance(t.json, list) else []:
        spent_from = [v.get("prevout") or {} for v in x["vin"]]
        froms = [(v.get("scriptpubkey_address"), v.get("value", 0)) for v in spent_from]
        tos = [(v.get("scriptpubkey_address"), v["value"]) for v in x["vout"]]
        change = (sum(n for who, n in tos if who == a) - sum(n for who, n in froms if who == a)) / SATOSHI
        others = {who for who, _ in (tos if change < 0 else froms)} - {a, None, ""}
        for o in list(others)[:3]:
            flow[o] = flow.get(o, 0) + 1
        paid = dig(x, "status", "block_time")
        when = long_date(dt.datetime.fromtimestamp(paid, dt.timezone.utc)) if paid else "Just now, still waiting"
        rows.append({
            "text": f"{'Got' if change >= 0 else 'Sent'} {abs(change):,.6f} BTC",
            "sub": when + (f", worth {money(abs(change) * usd)} today" if usd else ""),
            "url": f"https://mempool.space/tx/{x['txid']}",
            "tone": "good" if change >= 0 else "warn",
        })
    payments(run, rows, flow)


async def ethereum(run, a):
    if a.endswith(".eth"):
        j = (await run.net.get(f"{BLOCKSCOUT}/search?q={quote(a)}", 20, tries=2)).json
        found = [i for i in dig(j, "items", default=[]) if dig(i, "ens_info", "name") == a]
        a = dig(found, 0, "address_hash")
        if not a:
            run.emit("sub", text="Nobody owns that name", tone="warn")
            return
        run.fact("Points to", a)
    r, counters, t = await asyncio.gather(
        run.net.get(f"{BLOCKSCOUT}/addresses/{a}", 20, tries=2),
        run.net.get(f"{BLOCKSCOUT}/addresses/{a}/counters", 20, tries=2),
        run.net.get(f"{BLOCKSCOUT}/addresses/{a}/transactions", 25, tries=2),
    )
    j = r.json
    if r.code != 200 or not dig(j, "hash"):
        busy = "The Ethereum ledger is busy. Try again soon."
        run.emit("sub", text="Nothing has ever happened at this address" if r.code == 404 else busy, tone="warn")
        return
    has, usd = int(dig(j, "coin_balance") or 0) / WEI, float(dig(j, "exchange_rate") or 0)
    run.node("me", dig(j, "ens_domain_name") or brief(a), "me")
    run.emit("sub", text=f"Holds {has:,.4f} ETH" + (f", about {money(has * usd)}" if usd else ""))
    run.fact("Network", "Ethereum")
    run.fact("Goes by", dig(j, "ens_domain_name") or dig(j, "name"))
    tags = [x["name"] for x in dig(j, "metadata", "tags", default=[]) if x.get("tagType") == "name"]
    run.fact("Known as", ", ".join(tags))
    run.fact("Payments", num(int(dig(counters.json, "transactions_count") or 0)))
    if dig(j, "is_scam"):
        run.emit(
            "list", id="scam", title="Reported as a scam", tone="bad", style="rows", first=True,
            items=[{"text": "Don't send anything here", "tone": "bad"}],
        )

    rows, flow, names = [], {}, {}
    for x in dig(t.json, "items", default=[]):
        got = dig(x, "to", "hash").lower() == a.lower()
        other = x["from"] if got else x.get("to") or {}
        if dig(other, "hash"):
            o = other["hash"]
            flow[o] = flow.get(o, 0) + 1
            names[o] = dig(other, "ens_domain_name") or dig(other, "name")
        value, day = int(dig(x, "value") or 0) / WEI, parse_date(dig(x, "timestamp"))
        if value:
            text = f"{'Got' if got else 'Sent'} {value:,.5f} ETH"
        else:
            text = "Got a message" if got else "Used an app"
        worth = f", worth {money(value * usd)} today" if value and usd else ""
        rows.append({
            "text": text,
            "sub": (long_date(day) if day else "") + worth,
            "url": f"https://eth.blockscout.com/tx/{x['hash']}",
            "tone": "good" if got else "warn",
        })
    payments(run, rows, flow, names)


def brief(a):
    return a[:6] + "..." + a[-4:]


def payments(run, rows, flow, names=None):
    """The latest payments, and the wallets this one deals with most."""
    run.emit(
        "list", id="pay", title="Latest payments", style="rows", items=rows[:12],
        note="" if rows else "No payments yet.",
    )
    for o, _ in sorted(flow.items(), key=lambda x: -x[1])[:12]:
        run.node("w:" + o, (names or {}).get(o) or brief(o), "Wallet", "me", q=o)
