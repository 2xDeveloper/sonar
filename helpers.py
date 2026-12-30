"""Small helpers: reading JSON safely, and writing dates, numbers and money the way people do."""
import datetime as dt
import html
import re


def dig(j, *path, default=""):
    """Digs into JSON without crashing when a piece is missing."""
    for p in path:
        try:
            j = j[p]
        except (KeyError, IndexError, TypeError):
            return default
    return default if j is None else j


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()


def num(v):
    return f"{int(v):,}" if isinstance(v, (int, float)) and v else ""


def money(v):
    return f"${v:,.0f}" if v >= 100 else f"${v:,.2f}"


def parse_date(s):
    """A date from the web as a datetime, or None."""
    try:
        d = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def short_date(v):
    """Any kind of date from the web, as 'Mar 4, 2015'."""
    try:
        if isinstance(v, (int, float)) and v > 0:
            d = dt.datetime.fromtimestamp(v / 1000 if v > 1e11 else v, dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00").replace(" UTC", "+00:00"))
        return f"{d:%b} {d.day}, {d.year}"
    except (ValueError, OSError, OverflowError):
        return ""


def long_date(d):
    """A datetime as 'March 4, 2015'."""
    return f"{d:%B} {d.day}, {d.year}"


def age(d):
    """How long ago that was: '12 days', '8 months' or '3 years'."""
    days = (dt.datetime.now(dt.timezone.utc) - d).days
    if days < 60:
        return f"{max(days, 0)} days" if days != 1 else "1 day"
    if days < 365 * 2:
        return f"{int(days / 30.44)} months"
    return f"{int(days / 365.25)} years"
