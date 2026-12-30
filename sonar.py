"""Sonar. Type anything into one box and see what's public about it.

    python sonar.py                     opens the app
    python sonar.py example.com         prints the answer right here instead
    python sonar.py photo.jpg           reads what's hidden in a photo

    --quiet        starts the app without opening a window, and prints its address
    --port=8000    uses that port instead of any free one
"""
import asyncio
import pathlib
import sys

try:
    import lookups
    from net import Net
    from server import App
except ImportError as e:
    sys.exit(f"Sonar needs two free packages. Run this once:  python -m pip install -r requirements.txt\n({e})")

PHOTOS = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"}


async def once(text):
    """The same search, printed in the terminal."""

    def show(e):
        if e["t"] == "progress" and sys.stderr and sys.stderr.isatty():
            print(f"\rChecked {e['done']} of {e['total']}   ", end="", file=sys.stderr, flush=True)

    net = await Net().open()
    run, f = lookups.Run(net, show), pathlib.Path(text)
    photo = f.read_bytes() if f.suffix.lower() in PHOTOS and f.exists() else None
    await run.go(text, raw=photo, name=f.name)
    await net.close()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("\n" + lookups.as_text(run.events))


if __name__ == "__main__":
    words = [a for a in sys.argv[1:] if not a.startswith("--")]
    try:
        if words:
            asyncio.run(once(" ".join(words)))
        else:
            port = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--port=")), 0)
            asyncio.run(App().serve(port, show="--quiet" not in sys.argv))
    except KeyboardInterrupt:
        pass
