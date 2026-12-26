"""FFprobe inspection and validation of exported clips."""

from __future__ import annotations

import json
import subprocess as sp
from decimal import Decimal
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.media.tools import (
    NO_WINDOW,
    binary,
    brief_error,
)
from minecraft_studio.settings import (
    FPS,
    HEIGHT,
    MAX_BYTES,
    MAX_SECONDS,
    WIDTH,
)


def probe(path: Path) -> dict:
    fields = "format=duration,format_name:stream=index,nb_frames,r_frame_rate,codec_name,codec_type,width,height,duration,pix_fmt,sample_aspect_ratio:stream_disposition=attached_pic"
    res = sp.run(
        [
            binary("ffprobe"),
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-show_entries",
            fields,
            "-of",
            "json",
            "-i",
            str(path.resolve()),
        ],
        capture_output=True,
        timeout=120,
        check=False,
        creationflags=NO_WINDOW,
    )
    if res.returncode:
        raise StudioError("Could not read this video. " + brief_error(res.stderr))
    obj = json.loads(res.stdout)
    streams = obj.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video"
            and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if not video or not video.get("width") or not video.get("height"):
        raise StudioError("A playable video track is required.")
    durations = []
    for s in (obj.get("format", {}), video, *audio[:1]):
        if s.get("duration") not in (None, "N/A"):
            t = Decimal(s["duration"])
            if t.is_finite() and t > 0:
                durations.append(t)
    if not durations:
        raise StudioError(
            "The video has no readable duration. Try a complete MP4 or MKV."
        )
    return {
        "video": video,
        "audio": audio,
        "duration": str(max(durations)),
        "streams": streams,
        "container": obj["format"].get("format_name", ""),
    }


def validate(file: Path, frames: int, audio: bool) -> dict:
    nbytes = file.stat().st_size
    if not 0 < nbytes <= MAX_BYTES:
        raise StudioError("The export is empty or exceeds 300 MB.")
    info = probe(file)
    d = Decimal(info["duration"])
    if d > MAX_SECONDS or abs(d - Decimal(frames) / FPS) > Decimal("0.075"):
        raise StudioError(f"The export duration of {d} seconds failed validation.")
    v = info["video"]
    if v.get("r_frame_rate") != f"{FPS}/1":
        raise StudioError("The MP4 does not have a constant 30 fps video stream.")
    if int(v.get("nb_frames", 0)) != frames:
        raise StudioError(
            f"Frame count mismatch. Expected {frames} frames, received {v.get('nb_frames', 'unknown')}."
        )
    if (v["width"], v["height"], v["codec_name"], v["pix_fmt"]) != (
        WIDTH,
        HEIGHT,
        "h264",
        "yuv420p",
    ):
        raise StudioError("The exported video is not 1080 × 1920 H.264.")
    if "mp4" not in info["container"] or len(info["streams"]) != 1 + int(audio):
        raise StudioError("The exported MP4 has unexpected tracks.")
    if audio and (len(info["audio"]) != 1 or info["audio"][0]["codec_name"] != "aac"):
        raise StudioError("The audio track failed validation.")
    return {"bytes": nbytes, "seconds": float(d)}
