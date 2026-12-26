"""Atomic writes of captions and portable export manifests."""

from __future__ import annotations

import json
import os
from pathlib import Path

from minecraft_studio.core.models import Job
from minecraft_studio.settings import FPS


def write_atomic(file: Path, text: str):
    temp = file.with_suffix(file.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, file)


def save_manifest(job: Job):
    dest = Path(job.folder)
    data = {
        "source": job.source,
        "heading": [job.first, job.second],
        "creator": job.credit,
        "fps": FPS,
        "parts": [
            {k: v for k, v in part.items() if k != "delivery"} for part in job.parts
        ],
        "total": job.total,
        "publication": "See posted and confirmed_at on each part",
    }
    write_atomic(dest / "parts.json", json.dumps(data, ensure_ascii=False, indent=2))
    write_atomic(
        dest / "post-captions.txt",
        "\n\n-----\n\n".join(p["file"] + "\n\n" + p["caption"] for p in job.parts),
    )
