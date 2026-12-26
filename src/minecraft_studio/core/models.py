"""Queue records and publication state transitions."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.rules import (
    heading,
    youtube_url,
)
from minecraft_studio.settings import VIDEO_EXTS


@dataclass
class Job:
    source: str
    first: str = ""
    second: str = ""
    credit: str = ""
    crop: bool = False
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "Queued"
    error: str = ""
    folder: str = ""
    fingerprint: str = ""
    duration: str = ""
    total: int = 0
    parts: list[dict] = field(default_factory=list)
    archived: bool = False
    download_height: int = 720

    @property
    def link(self) -> bool:
        return self.source.startswith("https://")

    @property
    def name(self) -> str:
        return (
            "YouTube  /  " + self.source[-11:] if self.link else Path(self.source).name
        )

    @property
    def done(self) -> bool:
        return self.status in {"Ready", "Posted"}

    @property
    def locked(self) -> bool:
        return self.done or bool(self.parts) or self.status == "Working"

    @property
    def next_part(self) -> int | None:
        return next((i for i, p in enumerate(self.parts) if not p.get("posted")), None)

    def caption(self, index: int) -> str:
        if not self.first.strip():
            raise StudioError("Enter the first heading line for this video.")
        title = " ".join((self.first + " " + self.second).split())
        blocks = [title]
        if self.total > 1:
            blocks.append(f"PART {index}/{self.total}")
        if self.credit.strip():
            blocks.append("Original creator: " + " ".join(self.credit.split()))
        return "\n\n".join(blocks + ["#Minecraft #MinecraftGaming #Gaming"])

    def export_dir(self, base: Path) -> Path:
        if self.folder:
            return Path(self.folder)
        title = re.sub(r"[^a-zA-Z0-9_-]+", "-", self.first + " " + self.second).strip(
            "-"
        )
        return base / ((title[:40] or "Video") + "-" + self.id[:10])

    def validate(self):
        heading(self.first, self.second)
        if self.link:
            youtube_url(self.source)
        elif not Path(self.source).is_file():
            raise StudioError(
                "This file could not be found. Restore it or add it again from its new location."
            )
        elif Path(self.source).suffix.lower() not in VIDEO_EXTS:
            raise StudioError(
                "Choose a supported video file, such as MP4, MKV, WebM or MOV."
            )


def mark_posted(job: Job, index: int):
    if job.status != "Ready" or index != job.next_part:
        raise StudioError("Confirm the next unposted part in order.")
    job.parts[index]["posted"] = True
    job.parts[index]["confirmed_at"] = int(time.time())
    if job.next_part is None:
        job.status = "Posted"
