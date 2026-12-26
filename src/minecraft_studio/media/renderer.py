"""FFmpeg composition, preview, bitrate budget and export encoding."""

from __future__ import annotations

import os
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job
from minecraft_studio.core.rules import heading
from minecraft_studio.media.inspection import probe, validate
from minecraft_studio.media.tools import (
    NO_WINDOW,
    Progress,
    binary,
    brief_error,
    run_progress,
)
from minecraft_studio.settings import (
    ASSETS,
    FPS,
    MAX_BYTES,
    TARGET_BYTES,
    TITLE_SECONDS,
)

AUDIO_K = 160


def filter_graph(
    job: Job, i: int, count: int, info: dict, work: Path, poster=False, text=True
) -> str:
    """Use a small blurred copy for speed. User text is read literally from files."""
    vin = info["video"]["index"]
    base = f"[0:{vin}]"
    if not poster:
        base += (
            f"fps={FPS}:start_time=0:round=near,tpad=stop_mode=clone:stop=30,"
            f"trim=end_frame={count},setpts=PTS-STARTPTS,"
        )
    # Normalise non-square source pixels before composing the two video layers.
    base += "scale=w='max(2,round(iw*sar/2)*2)':h=ih,setsar=1,split=2[back][front]"
    back = (
        "[back]scale=270:480:force_original_aspect_ratio=increase:force_divisible_by=2,"
        "crop=270:480,setsar=1,boxblur=6:2,eq=brightness=-0.045:saturation=0.95,"
        "scale=1080:1920:flags=bilinear[blur]"
    )
    if job.crop:
        front = (
            "[front]scale=1080:810:force_original_aspect_ratio=increase:force_divisible_by=2,"
            "crop=1080:810,setsar=1[sharp]"
        )
    else:
        front = (
            "[front]scale=1080:810:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            "setsar=1[sharp]"
        )
    graph = [base, back, front]
    compose = "[blur][sharp]overlay=(W-w)/2:(H-h)/2"
    if text:
        shutil.copyfile(ASSETS / "StudioDisplay.ttf", work / "face.ttf")
        lines = heading(job.first, job.second)
        center = 494 if job.crop else 551
        overlays = [
            (
                line,
                size,
                center - 100 * (len(lines) - j - 1),
                "white" if j == 0 else "0xFFF642",
                True,
            )
            for j, (line, size) in enumerate(lines)
        ]
        if job.total > 1:
            overlays.append(
                (
                    f"PART {i}/{job.total}",
                    74,
                    1552 if job.crop else 1480,
                    "0xFFF642",
                    False,
                )
            )
        for no, (string, size, y, color, timed) in enumerate(overlays):
            filename = f"layer{no}.txt"
            (work / filename).write_text(string, encoding="utf8")
            compose += (
                f",drawtext=fontfile=face.ttf:textfile={filename}:expansion=none:"
                f"fontsize={size}:fontcolor={color}:borderw=9:bordercolor=black:"
                f"shadowcolor=black@0.7:shadowx=3:shadowy=5:x=(w-text_w)/2:y={y}-text_h/2"
            )
            if timed:
                compose += f":enable='lt(t,{TITLE_SECONDS})'"
    graph.append(compose + (",scale=360:640" if poster else "") + ",setsar=1[out]")
    if info["audio"] and not poster:
        ain = info["audio"][0]["index"]
        graph.append(
            f"[0:{ain}]aresample=48000:async=1:first_pts=0,apad,"
            f"atrim=end_sample={count * (48000 // FPS)},asetpts=PTS-STARTPTS[sound]"
        )
    return ";".join(graph)


def preview_bytes(job: Job, file: Path, text=True) -> bytes:
    info = probe(file)
    with tempfile.TemporaryDirectory(prefix="studio-preview-") as temp:
        graph = filter_graph(job, 1, 0, info, Path(temp), poster=True, text=text)
        args = [
            binary("ffmpeg"),
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-threads",
            "2",
            "-filter_complex_threads",
            "2",
            "-protocol_whitelist",
            "file",
            "-i",
            str(file.resolve()),
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]
        result = sp.run(
            args,
            cwd=temp,
            capture_output=True,
            timeout=45,
            creationflags=NO_WINDOW,
            check=False,
        )
        if result.returncode or not result.stdout:
            raise StudioError("Preview failed. " + brief_error(result.stderr))
        return result.stdout


def rate_limit(frames: int, audio: bool, target: int = TARGET_BYTES) -> int:
    # Set a ceiling. Easy scenes can use far fewer bits than the budget.
    budget = int(target * 8 * FPS / (frames * 1000)) - (AUDIO_K if audio else 0) - 90
    return min(14000, max(300, budget))


def render(
    job: Job,
    file: Path,
    info: dict,
    dest: Path,
    i: int,
    a: int,
    b: int,
    progress: Progress,
) -> dict:
    count = b - a
    audio = bool(info["audio"])
    name = f"part-{i:02d}-of-{job.total:02d}.mp4"
    final = dest / name
    with tempfile.TemporaryDirectory(prefix=".render-", dir=dest) as temp:
        work = Path(temp)
        graph = filter_graph(job, i, count, info, work)
        temp_file = work / "video.mp4"
        v_rate = rate_limit(count, audio)
        for attempt in range(3):
            title = f"Rendering part {i}/{job.total}"
            if attempt:
                title += f"  ·  size retry {attempt}"

            def update(line, title=title):
                if line.startswith("out_time_us="):
                    try:
                        ratio = min(
                            1.0, max(0.0, int(line.split("=")[1]) / 1e6 * FPS / count)
                        )
                    except ValueError:
                        return
                    progress(title, (i - 1 + ratio) / job.total)

            progress(title, (i - 1) / job.total)
            cmd = [
                binary("ffmpeg"),
                "-y",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-xerror",
                "-nostats",
                "-progress",
                "pipe:1",
                "-threads",
                "3",
                "-filter_complex_threads",
                "3",
                "-protocol_whitelist",
                "file",
                "-ss",
                f"{a / FPS:.9f}",
                "-t",
                f"{(count + 2) / FPS:.9f}",
                "-i",
                str(file.resolve()),
                "-filter_complex",
                graph,
                "-map",
                "[out]",
            ]
            if audio:
                cmd += [
                    "-map",
                    "[sound]",
                    "-c:a",
                    "aac",
                    "-b:a",
                    f"{AUDIO_K}k",
                    "-ac",
                    "2",
                ]
            cmd += [
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-sn",
                "-dn",
                "-r:v",
                str(FPS),
                "-fps_mode:v",
                "cfr",
                "-c:v",
                "libx264",
                "-threads",
                "4",
                "-preset",
                "veryfast",
                "-crf",
                str(19 + attempt),
                "-maxrate",
                f"{v_rate}k",
                "-bufsize",
                f"{2 * v_rate}k",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-t",
                f"{count / FPS:.9f}",
                str(temp_file),
            ]
            run_progress(cmd, work, update)
            size = temp_file.stat().st_size
            if size > MAX_BYTES:
                v_rate = int(v_rate * TARGET_BYTES / size * 0.96)
                continue
            checks = validate(temp_file, count, audio)
            os.replace(temp_file, final)
            return {
                "number": i,
                "file": name,
                "start_frame": a,
                "end_frame": b,
                "caption": job.caption(i),
                "posted": False,
                **checks,
            }
    raise StudioError(
        f"Part {i} still exceeds the size limit after three encodes. No oversized part was released."
    )
