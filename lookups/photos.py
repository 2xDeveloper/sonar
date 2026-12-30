"""What is hidden inside a photo file, and a copy without it."""
import datetime as dt
import io
import re

from PIL import ExifTags, Image, ImageOps

from helpers import dig, long_date

Image.MAX_IMAGE_PIXELS = 220_000_000
TAG = ExifTags.Base


async def look_up(run, raw, name):
    """The photo never leaves this computer. Only its rounded position goes out, to OpenStreetMap, for the
    name of the place and the map."""
    run.emit("head", title=name, sub="Reading the file...", icon="camera")
    run.node("me", name, "me")
    exif, size, kind = open_photo(raw)
    details = dict(exif.get_ifd(ExifTags.IFD.Exif)) if exif else {}
    gps = dict(exif.get_ifd(ExifTags.IFD.GPSInfo)) if exif else {}

    run.fact("Kind", kind)
    if size:
        run.fact("Size", f"{size[0]} x {size[1]}")
    run.fact("File size", f"{len(raw) / 1e6:.1f} MB" if len(raw) > 1e6 else f"{len(raw) / 1e3:.0f} KB")
    camera, maker = clean(exif.get(TAG.Model)), clean(exif.get(TAG.Make))
    if not camera.lower().startswith(maker.lower()):
        camera = f"{maker} {camera}".strip()
    run.fact("Taken with", camera)
    run.fact("Lens", clean(details.get(TAG.LensModel)))
    run.fact("Taken on", moment(clean(details.get(TAG.DateTimeOriginal) or exif.get(TAG.DateTime))))
    software = clean(exif.get(TAG.Software))
    run.fact("Phone software" if re.fullmatch(r"[\d.]+", software) else "Edited in", software)
    run.fact("Artist", clean(exif.get(TAG.Artist)))
    if camera:
        run.node("cam", camera, "Camera", "me")

    lat, lon = degrees(gps.get(2), gps.get(1)), degrees(gps.get(4), gps.get(3))
    if lat is not None and lon is not None and (lat or lon):
        await place(run, lat, lon)
    elif exif or details or gps:
        run.emit("sub", text="It has hidden details, but no location")
    else:
        run.emit("sub", text="Nothing hidden inside")
        run.emit(
            "text", id="none", title="Why it's empty", by="", url="",
            body="Instagram, X, WhatsApp and most apps wipe the hidden details when you post. You need the original "
            "file, straight from the camera or phone.",
        )
    run.emit(
        "list", id="find", title="Find where else it's posted", style="chips",
        note="These open in your browser. You drop the photo in yourself.",
        items=[
            {"text": "Google Lens", "url": "https://lens.google.com/"},
            {"text": "TinEye", "url": "https://tineye.com/"},
        ],
    )


def open_photo(raw):
    """Returns (hidden details, size, kind). The details of iPhone HEIC files are found by hand, since
    Pillow can't open those."""
    try:
        im = Image.open(io.BytesIO(raw))
        return im.getexif(), im.size, im.format
    except Exception:
        pass
    exif, at = Image.Exif(), raw.find(b"Exif\0\0")
    if at > 0:
        try:
            exif.load(raw[at:at + 200_000])
        except Exception:
            pass
    return exif, None, ""


def clean(v):
    return str(v).strip("\0 ") if v not in (None, "") else ""


def moment(taken):
    """'2026:06:14 17:42:09' as 'Sunday, June 14, 2026 at 5:42 PM'."""
    try:
        d = dt.datetime.strptime(taken, "%Y:%m:%d %H:%M:%S")
        return f"{d:%A}, {long_date(d)} at {d:%I:%M %p}".replace(" 0", " ")
    except ValueError:
        return taken


def degrees(v, ref):
    """Degrees, minutes and seconds as one number. South and west are below zero."""
    try:
        x = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        return -x if str(ref).upper().startswith(("S", "W")) else x
    except (TypeError, IndexError, ValueError, ZeroDivisionError):
        return None


async def place(run, lat, lon):
    url = f"https://nominatim.openstreetmap.org/reverse?lat={lat:.3f}&lon={lon:.3f}&zoom=14&format=json"
    address = dig((await run.net.get(url, 15, tries=2)).json, "address", default={})
    parts = [
        dig(address, "suburb") or dig(address, "neighbourhood"),
        dig(address, "city") or dig(address, "town") or dig(address, "village"),
        dig(address, "state"),
        dig(address, "country"),
    ]
    near = ", ".join(x for x in parts if x)
    here = near.split(",")[0]
    run.emit("sub", text="This photo gives away where it was taken", tone="bad")
    run.fact(
        "Taken near", near or f"{lat:.4f}, {lon:.4f}",
        f"https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=15/{lat:.5f}/{lon:.5f}",
    )
    run.emit("map", lat=lat, lon=lon, zoom=14, label=here or "Here", note="Read from the photo file itself.")
    run.node("place", here or "The place", "Place", "me")


def clean_photo(raw):
    """The same photo with every hidden detail taken out. Returns (bytes, extension)."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    see_through = im.mode in ("RGBA", "LA", "P")
    mode = "RGBA" if see_through else "RGB"
    fresh = Image.frombytes(mode, im.size, im.convert(mode).tobytes())
    out = io.BytesIO()
    if see_through:
        fresh.save(out, "PNG")
        return out.getvalue(), "png"
    fresh.save(out, "JPEG", quality=95)
    return out.getvalue(), "jpg"
