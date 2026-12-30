# Sonar

A local web app with one search box. Type a username, a website, a famous name, an IP address, an email address or a crypto wallet, or drop in a photo, and it shows what is public about it.

![A website lookup with its age, a quick scam check, a graph of connected parts and a map](docs/website.png)

Use it on yourself, on companies and on public figures, not to track down private people. Sonar only reads public pages and free public services. It never logs in, and it refuses phone numbers and street addresses.

## What it does

- **Username**: checks 68 sites in one go, shows the profiles it finds, and points out which ones share a picture or a full name. Another 20 sites do not want programs to read them, so those get a button that opens the page for you.
- **Website**: its age, owner record, server, mail company, security settings, other parts of the site, and how it looked in each year.
- **Famous name**: a short summary, the official accounts and recent headlines.
- **IP address and wallet**: the company behind an address and what is open on it, or the latest payments of a Bitcoin or Ethereum wallet.
- **Email**: tells you if the domain can get email and which company runs it. The address itself is never sent anywhere.
- **Photo**: shows the camera, time and place hidden in the file, and saves a clean copy without them. The photo stays on your computer.
- Every search draws a graph of how the results connect, and can be copied as text or saved as a report.

## How it works

`sonar.py` starts a small web server that only listens on your own computer, and opens the page in its own window. [`server.py`](server.py) hands each search to [`lookups/`](lookups), where every kind of search has its own file. All requests to the internet go through [`net.py`](net.py). The page in [`ui/`](ui) is plain HTML, CSS and JavaScript without a framework or a build step.

- Results show up as they come in. A search sends out small events (a fact, a found account, a place on the map), the server streams them as one line of JSON each, and the page draws them right away: [`lookups/run.py`](lookups/run.py) and [`ui/app.js`](ui/app.js).
- Some sites say yes to every username. When a site says yes, Sonar also asks it about a random made-up name, and stops trusting the site if it says yes to that too. The answer is remembered for a day: [`lookups/usernames.py`](lookups/usernames.py).
- Profile pictures are turned into 64-bit fingerprints, so the same picture is spotted on two sites. It compares pictures, not faces. This is in the same file.
- Other websites cannot use the local server. It checks the host and origin of each request, asks for a random key that is new on every start, and sends a strict content security policy: [`server.py`](server.py).
- The downloader refuses addresses inside a private network, so a link in a profile cannot point it at your router. When a site answers "no" (403) or "slow down" (429), the request is not repeated: [`net.py`](net.py).

![A drawn sample photo, with the camera, time and place that were stored in the file](docs/photo.png)

![A Bitcoin wallet with its latest payments and the wallets it deals with](docs/wallet.png)

## Run it

You need Python 3.10 or newer. It was made and tested on Windows, where it opens in its own Chrome or Edge window. Without those it opens a normal browser tab.

```
python -m pip install -r requirements.txt
python sonar.py
```

The same searches work in the terminal:

```
python sonar.py example.com
python sonar.py photo.jpg
```

Your search history and saved reports go in `data/` and `reports/` on your computer, and git ignores both.

## Built with

Python, asyncio, aiohttp, Pillow and plain JavaScript. The data comes from the free services listed in [CREDITS.md](CREDITS.md).

## Status

Working app, December 2026. Sites change their pages, so now and then one shows up as "not sure".
