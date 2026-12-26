"""Per-job rendering, pause/resume and durable checkpoint orchestration."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from minecraft_studio.core.errors import Paused, StudioError
from minecraft_studio.core.models import Job
from minecraft_studio.core.rules import split_frames
from minecraft_studio.core.store import Store
from minecraft_studio.media.exports import save_manifest, write_atomic
from minecraft_studio.media.inspection import probe, validate
from minecraft_studio.media.renderer import render
from minecraft_studio.media.source import get_input
from minecraft_studio.media.tools import (
    LOG,
    Progress,
    binary,
)
from minecraft_studio.settings import MAX_BYTES


def process(
    job: Job, base: Path, store: Store, progress: Progress, paused: Callable[[], bool]
):
    """One source at a time. Persist validated parts before allowing a pause."""
    if job.done:
        return
    job.validate()
    binary("ffmpeg")
    binary("ffprobe")
    job.status, job.error = "Working", ""
    dest = job.export_dir(base.resolve())
    dest.mkdir(parents=True, exist_ok=True)
    job.folder = str(dest)
    store.save(job)
    progress("Checking source…", 0)
    src = get_input(job, dest, progress)
    if paused():
        raise Paused
    stat = src.stat()
    stamp = f"{stat.st_size}-{stat.st_mtime_ns}"
    if job.fingerprint and job.fingerprint != stamp and job.parts:
        raise StudioError(
            "The original file changed while paused. Remove this job and add the new source."
        )
    info = probe(src)
    plan = split_frames(info["duration"])
    job.duration, job.total, job.fingerprint = info["duration"], len(plan), stamp
    store.save(job)
    for i, (start, end) in enumerate(plan, 1):
        if paused():
            raise Paused
        existing = job.parts[i - 1] if len(job.parts) >= i else None
        valid = False
        if existing:
            try:
                check = validate(
                    dest / existing["file"], end - start, bool(info["audio"])
                )
                valid = (
                    check["bytes"] == existing["bytes"]
                    and existing["start_frame"] == start
                    and existing["end_frame"] == end
                )
            except (StudioError, OSError):
                valid = False
        if not valid:
            if existing and existing.get("posted"):
                raise StudioError(
                    "A previously posted file is missing. Check the original export folder."
                )
            if shutil.disk_usage(dest).free < MAX_BYTES + 20_000_000:
                raise StudioError(
                    "Free at least 320 MB on the output drive, then resume."
                )
            part = render(job, src, info, dest, i, start, end, progress)
            if existing:
                job.parts[i - 1] = part
            else:
                job.parts.append(part)
            store.save(job)
        part = job.parts[i - 1]
        write_atomic(dest / Path(part["file"]).with_suffix(".txt"), part["caption"])
        progress(f"Validated part {i}/{job.total}", i / job.total)
    if len(job.parts) != job.total:
        raise StudioError("The split plan has changed. Add the source as a new job.")
    save_manifest(job)
    job.status = "Ready"
    store.save(job)
    LOG.info("Validated %s parts for %s", job.total, job.id)


def run_job(
    job: Job, base: Path, store: Store, progress: Progress, paused=lambda: False
):
    try:
        process(job, base, store, progress, paused)
    except Paused:
        job.status = "Paused"
        store.save(job)
    except Exception as exc:  # noqa: BLE001 - checkpoint on any media or disk failure
        job.status = "Error"
        job.error = str(exc)[:900] or type(exc).__name__
        LOG.error("Job %s stopped: %s", job.id, job.error)
        store.save(job)
    return job
