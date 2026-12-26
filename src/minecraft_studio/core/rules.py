"""Pure source validation, title layout and timeline planning."""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from minecraft_studio.core.errors import StudioError
from minecraft_studio.settings import (
    ASSETS,
    FPS,
    MAX_SECONDS,
    YOUTUBE,
)

UNITS, ADVANCES = json.loads((ASSETS / "metrics.json").read_text("utf-8"))


def youtube_url(value: str) -> str:
    """Accept individual video links only. Drop playlists and tracking parameters."""
    error = StudioError(
        "Use a YouTube video link, such as https://youtu.be/VIDEO_ID. Channels and playlists cannot be queued."
    )
    try:
        p = urlsplit(value.strip())
        host = p.hostname
        if (
            p.scheme not in ("http", "https")
            or p.username
            or p.password
            or p.port is not None
        ):
            raise error
        path = p.path.strip("/")
        vid = ""
        if host in {"youtu.be", "www.youtu.be"}:
            vid = path
        elif host in YOUTUBE:
            if path == "watch":
                vid = parse_qs(p.query).get("v", [""])[0]
            elif (
                path.split("/")[0] in {"shorts", "live", "embed"}
                and path.count("/") == 1
            ):
                vid = path.split("/")[1]
        if not re.fullmatch(r"[0-9A-Za-z_-]{11}", vid):
            raise error
    except ValueError:
        raise error from None
    return "https://www.youtube.com/watch?v=" + vid


def source_key(source: str) -> str:
    if source.lower().startswith(("https://", "http://")):
        return youtube_url(source)
    return os.path.normcase(str(Path(source).expanduser().resolve()))


def split_frames(duration: str | float | Decimal) -> list[tuple[int, int]]:
    """Plan contiguous half-open intervals on a common 30 Hz clock."""
    d = Decimal(str(duration))
    if not d.is_finite() or d <= 0:
        raise StudioError("The video duration must be greater than zero.")
    total = int((d * FPS).to_integral_value(rounding=ROUND_CEILING))
    count = math.ceil(total / (MAX_SECONDS * FPS))
    if count > 10000:
        raise StudioError("The source duration looks invalid. Check the file.")
    return [(i * total // count, (i + 1) * total // count) for i in range(count)]


def clock(seconds: float) -> str:
    s = round(seconds)
    return (
        f"{s // 3600}:{(s // 60) % 60:02d}:{s % 60:02d}"
        if s >= 3600
        else f"{s // 60}:{s % 60:02d}"
    )


def clean_line(line: str) -> str:
    return unicodedata.normalize("NFC", " ".join(line.split())).upper()


def font_size(text: str, maximum: int = 72) -> int:
    units = sum(ADVANCES.get(str(ord(char)), UNITS) for char in text)
    return min(maximum, int((902 * UNITS) / max(1, units)))


def heading(one: str, two: str) -> list[tuple[str, int]]:
    a, b = clean_line(one), clean_line(two)
    if not a:
        raise StudioError("Enter the first heading line for this video.")
    for char in a + b:
        if str(ord(char)) not in ADVANCES:
            raise StudioError(
                f"The heading font does not contain “{char}”. Change that character and try again."
            )
    # A single long line can wrap at a space. Preserve the user's words.
    if not b and font_size(a) < 53 and " " in a:
        options = [(a[:i], a[i + 1 :]) for i, ch in enumerate(a) if ch == " "]
        a, b = max(
            options, key=lambda ab: min(font_size(ab[0], 200), font_size(ab[1], 200))
        )
    lines = [(x, font_size(x)) for x in (a, b) if x]
    if min(n for _, n in lines) < 35:
        raise StudioError(
            "The heading is too wide. Shorten it or spread it across the two lines."
        )
    return lines
