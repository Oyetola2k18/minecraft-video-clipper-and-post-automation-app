"""Single-video acquisition and recovery of completed local downloads."""

from __future__ import annotations

import os
import re
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job
from minecraft_studio.core.rules import youtube_url
from minecraft_studio.media.inspection import probe
from minecraft_studio.media.tools import (
    Progress,
    binary,
    downloader,
    run_progress,
)
from minecraft_studio.settings import ROOT


def download_args(src: str, directory: Path, height: int = 720) -> list[str]:
    # Only the explicitly supplied video. A link that also contains a playlist
    # is reduced to a canonical video URL before invoking the command-line tool.
    src = youtube_url(src)
    if height not in (720, 1080):
        raise StudioError("Choose 720p or 1080p for the download.")
    # Filter every fallback before transfer. Some uploads only have 60 fps at 720p.
    limit = f"[height<={height}]"
    args = [
        *downloader(),
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-playlist",
        "--no-write-subs",
        "--no-write-auto-subs",
        "--no-embed-subs",
        "--no-write-info-json",
        "--no-write-description",
        "--no-write-thumbnail",
        "--no-mtime",
        "--newline",
        "--progress",
        "--no-color",
        "--encoding",
        "utf-8",
        "--progress-template",
        "download:studio %(progress._percent_str)s",
        "--socket-timeout",
        "30",
        "--retries",
        "3",
        "--fragment-retries",
        "3",
        "--abort-on-unavailable-fragments",
        "--match-filters",
        "!is_live & !is_upcoming",
        "--ffmpeg-location",
        str(Path(binary("ffmpeg")).parent),
        "-S",
        f"res:{height},fps:30,codec:h264",
        "-f",
        f"bv*{limit}+ba/b{limit}",
        "--merge-output-format",
        "mkv",
        "--remux-video",
        "mkv",
        "--output",
        "source.%(ext)s",
    ]
    try:
        runtime = binary("deno")
        args.extend(["--js-runtimes", "deno:" + runtime])
    except StudioError:
        if os.name == "nt" and (ROOT / "runtime").is_dir():
            raise
    return args + ["--", src]


def get_input(job: Job, dest: Path, progress: Progress) -> Path:
    if not job.link:
        return Path(job.source).resolve()
    srcdir = dest / "source"
    srcdir.mkdir(exist_ok=True)
    file = srcdir / "source.mkv"
    # A completed merge can survive a stopped remux. Skip partial files and
    # separate video/audio fragments, including source.f137.mp4.
    for ext in (".mkv", ".mp4", ".webm", ".mov", ".m4v"):
        cached = file.with_suffix(ext)
        if not cached.is_file() or not cached.stat().st_size:
            continue
        try:
            details = probe(cached)
        except StudioError:
            if ext == ".mkv":
                cached.rename(
                    cached.with_name(f"invalid-{cached.stat().st_mtime_ns}.mkv")
                )
            continue
        if ext == ".mkv" or details["audio"]:
            progress("Using the saved download…", 0)
            return cached

    def on_line(line):
        m = re.search(r"studio\s+(\d+(?:\.\d+)?)%", line)
        if m:
            progress(f"Downloading media  ·  {m[1]}%", 0)

    progress("Connecting to YouTube…", 0)
    args = download_args(job.source, srcdir, job.download_height)
    try:
        run_progress(args, srcdir, on_line)
    except (OSError, StudioError) as exc:
        reason = str(exc).lower()
        if any(
            x in reason
            for x in ("no space left", "disk full", "not enough space", "winerror 112")
        ):
            raise StudioError(
                "Free space on the output and Windows temporary drives, then resume the queue."
            ) from exc
        if any(
            x in reason
            for x in (
                "[pyi-",
                "failed to extract entry",
                "unicodedata.pyd",
                "no module named",
                "dll load failed",
                "importerror",
            )
        ):
            raise StudioError(
                "The downloader could not start. Extract the entire ZIP into a fresh folder and run Diagnose.cmd, then resume the queue."
            ) from exc
        if isinstance(exc, OSError):
            raise StudioError(
                "Windows could not start the downloader or access its working folder. Run Diagnose.cmd and check disk space and folder permissions."
            ) from exc
        raise StudioError(
            "The link could not be downloaded. Check access, or add an authorised local file.\n"
            + str(exc)
        ) from exc
    if not file.is_file() or not file.stat().st_size:
        raise StudioError(
            "No complete download was returned. Check that this is an available, finished video."
        )
    return file
