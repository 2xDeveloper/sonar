"""Works out what somebody typed: a username, a website, an address and so on."""
import ipaddress
import re

KINDS = {
    "username": "Username",
    "website": "Website",
    "ip": "IP address",
    "email": "Email",
    "famous": "Famous person or company",
    "wallet": "Crypto wallet",
    "photo": "Photo",
}
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}")
WEBSITE = re.compile(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}([/?#].*)?")
BITCOIN = re.compile(r"bc1[a-z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}")
ETHEREUM = re.compile(r"0x[0-9a-fA-F]{40}")
ETHEREUM_NAME = re.compile(r"[a-z0-9-]+\.eth")
PHONE = re.compile(r"[+()\d\s.\-]{7,}")
STREET = re.compile(
    r"^\d+\s+\S.*\b(street|st|avenue|ave|road|rd|lane|ln|drive|dr|boulevard|blvd|court|ct|way"
    r"|circle|cir|place|pl|terrace|parkway|pkwy|highway|hwy)\b",
    re.I,
)
TWO_PART_ENDING = re.compile("co|com|org|net|gov|ac|edu|gob|ne|or")


def guess(text):
    """Returns (kind, cleaned text). The kind can also be "phone" or "address", which Sonar refuses."""
    t = text.strip()
    low = t.lower()
    if low in ("me", "my ip", "myip"):
        return "ip", "me"
    if EMAIL.fullmatch(low):
        return "email", low
    try:
        return "ip", str(ipaddress.ip_address(t.strip("[]")))
    except ValueError:
        pass
    if ETHEREUM_NAME.fullmatch(low):
        return "wallet", low
    if BITCOIN.fullmatch(t) or ETHEREUM.fullmatch(t):
        return "wallet", t
    if PHONE.fullmatch(t) and sum(c.isdigit() for c in t) >= 7:
        return "phone", t
    if STREET.search(t):
        return "address", t
    if "://" in t or WEBSITE.fullmatch(low):
        return "website", host(t)
    if t.startswith("@"):
        return "username", t[1:].strip()
    return ("famous", t) if " " in t else ("username", t)


def host(t):
    """Just the host name, out of a web address or whatever was typed."""
    h = re.split(r"[/?#]", re.sub(r"^[a-z]+://", "", t.strip().lower()))[0].rsplit("@", 1)[-1]
    return h.split(":")[0] if h.count(":") == 1 else h


def root(h):
    """The part somebody bought: 'shop.example.co.uk' gives 'example.co.uk'."""
    p = h.split(".")
    longer = len(p) > 2 and len(p[-1]) == 2 and TWO_PART_ENDING.fullmatch(p[-2])
    return ".".join(p[-3 if longer else -2:])
