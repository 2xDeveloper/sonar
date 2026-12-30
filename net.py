"""All web requests go through here. Sonar says honestly that it is an app, and takes no for an answer."""
import asyncio
import functools
import ipaddress
import json
import urllib.parse

import aiohttp

AGENT = "Mozilla/5.0 (compatible; SonarDesktop/1.0)"
MAX_BYTES = 1_500_000
MAX_REMEMBERED = 1500


class Outside(aiohttp.TCPConnector):
    """Only talks to the public internet, so a picture link in a profile can't point Sonar at your own router."""

    async def _resolve_host(self, host, port, traces=None):
        found = await super()._resolve_host(host, port, traces)
        safe = [f for f in found if ipaddress.ip_address(f["host"].split("%")[0]).is_global]
        if not safe:
            raise OSError("that address is inside a private network")
        return safe


class Reply:
    """What came back from one request. When something went wrong, `error` says what."""

    def __init__(self, code=0, text="", url="", error="", headers=None, raw=b""):
        self.code = code
        self.text = text
        self.url = url
        self.error = error
        self.headers = headers or {}
        self.raw = raw

    @functools.cached_property
    def json(self):
        """The answer as JSON, or None when it isn't JSON."""
        try:
            return json.loads(self.text)
        except ValueError:
            return None


class Net:
    """One shared session with a small memory of recent answers. `sent` counts the requests."""

    def __init__(self):
        self.session = None
        self.sent = 0
        self.cache = {}

    async def open(self):
        self.session = aiohttp.ClientSession(
            connector=Outside(limit=60, limit_per_host=6, ttl_dns_cache=300),
            headers={"User-Agent": AGENT, "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip, deflate"},
            cookie_jar=aiohttp.DummyCookieJar(),
            max_line_size=32768,
            max_field_size=32768,
        )
        return self

    async def close(self):
        await self.session.close()

    async def get(self, url, secs=14, post=None, keep=True, tries=1):
        """One request. Never raises: problems come back in Reply.error.

        A site that is broken for a moment is asked again, up to `tries` times. A site that says
        no (403) or slow down (429) is left alone.
        """
        key = (url, post)
        if keep and key in self.cache:
            return self.cache[key]
        r = Reply(error="never asked")
        for n in range(tries):
            if n:
                await asyncio.sleep(1.4 * n)
            r = await self.once(url, secs, post)
            if not r.error and r.code not in (500, 502, 503, 504):
                break
        if keep and not r.error and (r.code < 400 or r.code == 404):
            self.cache[key] = r
            if len(self.cache) > MAX_REMEMBERED:
                self.cache.pop(next(iter(self.cache)))
        return r

    async def once(self, url, secs, post):
        self.sent += 1
        body = {"data": post.encode(), "headers": {"Content-Type": "application/json"}} if post else {}
        wait = aiohttp.ClientTimeout(total=secs, connect=9)
        try:
            async with self.session.request(
                "POST" if post else "GET", url, timeout=wait, max_redirects=6, **body
            ) as a:
                raw = b""
                async for part in a.content.iter_chunked(65536):
                    raw += part
                    if len(raw) > MAX_BYTES:
                        break
                text = raw.decode(a.charset or "utf-8", "replace")
                headers = {k.lower(): v for k, v in a.headers.items()}
                return Reply(a.status, text, str(a.url), "", headers, raw)
        except asyncio.TimeoutError:
            return Reply(error="took too long")
        except (aiohttp.ClientError, OSError, ValueError, LookupError) as e:
            return Reply(error=(str(e) or type(e).__name__)[:160])


def quote(s):
    """Makes text safe to put in a web address."""
    return urllib.parse.quote(str(s), safe="")
