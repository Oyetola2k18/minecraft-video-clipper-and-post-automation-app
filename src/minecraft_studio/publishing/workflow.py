"""Sequential delivery with consent, file verification and recovery."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job, mark_posted
from minecraft_studio.media.exports import save_manifest, write_atomic
from minecraft_studio.media.inspection import probe, validate
from minecraft_studio.publishing.client import (
    TOGGLES,
    UNKNOWN,
    Refused,
    checkpoint,
    safe_id,
)
from minecraft_studio.settings import MAX_BYTES, MAX_SECONDS


def interactions(limits):
    settings = limits["postingLimits"].get("interactionSettings") or {}
    return {
        key: (settings.get(api_key) or {}).get("enabled") is True
        for key, (api_key, _) in TOGGLES.items()
    }


def pending(part):
    return not part.get("posted") and (part.get("delivery") or {}).get("phase") in (
        "scheduled",
        "submitting",
        "pending",
    )


@dataclass
class Clip:
    job: Job
    index: int
    caption: str
    path: Path
    size: int
    mtime: int

    @classmethod
    def load(cls, job, index):
        part = job.parts[index]
        file = Path(job.folder) / part["file"]
        if not file.is_file() or file.suffix.lower() != ".mp4":
            raise StudioError(
                f"Restore {file.name} to the export folder to publish it."
            )
        stat = file.stat()
        if (
            stat.st_size != part["bytes"]
            or stat.st_size > MAX_BYTES
            or stat.st_size <= 0
        ):
            raise StudioError(
                f"{file.name} has changed since export. Check the original MP4."
            )
        return cls(job, index, part["caption"], file, stat.st_size, stat.st_mtime_ns)

    @property
    def part(self):
        return self.job.parts[self.index]

    def check_file(self):
        s = self.path.stat()
        if (s.st_size, s.st_mtime_ns) != (self.size, self.mtime):
            raise StudioError(
                "The reviewed file changed. Review it again before publishing."
            )

    def check(self, limits, options, previous=None):
        self.check_file()
        if (
            self.job.status != "Ready"
            or (
                self.job.next_part != self.index
                and not (
                    previous
                    and previous.job is self.job
                    and previous.index + 1 == self.index
                    and previous.part.get("delivery", {}).get("phase") == "scheduled"
                )
            )
            or self.part.get("posted")
            or pending(self.part)
        ):
            raise StudioError(
                "This part is already submitted or out of order. Check the posting queue."
            )
        if not self.caption.strip():
            raise StudioError("Enter a caption for each part.")
        if re.search(r"sk_[a-fA-F0-9]{64}", self.caption):
            raise StudioError(
                "The caption looks like it contains an API key. Remove it before posting."
            )
        if (
            options.get("expressConsentGiven") is not True
            or options.get("contentPreviewConfirmed") is not True
        ):
            raise StudioError("Review the clips and authorise publishing.")
        audience = options.get("privacyLevel")
        if not audience or audience not in [
            o["value"] for o in limits["privacyLevels"]
        ]:
            raise StudioError(
                "The available audience changed. Review the audience setting again."
            )
        if any(
            options.get(key) not in (True, False) or (options[key] and not allowed)
            for key, allowed in interactions(limits).items()
        ):
            raise StudioError(
                "Interaction permissions changed. Review TikTok settings again."
            )
        disclosure = options.get("commercialContentType")
        if disclosure not in {"none", "brand_content", "brand_organic"} or (
            disclosure != "none"
            and disclosure
            not in [x["value"] for x in limits.get("commercialContentTypes") or []]
        ):
            raise StudioError("Review your commercial disclosure.")
        if disclosure == "brand_content" and audience == "SELF_ONLY":
            raise StudioError("Paid partnerships cannot be private.")
        maximum = min(MAX_SECONDS, limits["postingLimits"]["maxVideoDurationSec"])
        if not 3 <= self.part["seconds"] <= maximum:
            raise StudioError(
                f"TikTok requires a video between 3 and {maximum} seconds for this account."
            )
        frames = self.part["end_frame"] - self.part["start_frame"]
        validate(self.path, frames, bool(probe(self.path)["audio"]))


def sync_export(job, index):
    if not Path(job.folder).is_dir():
        return False
    try:
        part = job.parts[index]
        write_atomic(
            Path(job.folder) / Path(part["file"]).with_suffix(".txt"), part["caption"]
        )
        save_manifest(job)
        return True
    except OSError:
        return False


def check_post(api, account, store, job, index, progress, stop, attempts=1):
    part = job.parts[index]
    if not pending(part) or job.next_part != index or job.status != "Ready":
        raise StudioError("There is no pending post for this part.")
    d = part["delivery"]
    if account.id != d["account"]:
        raise StudioError("Select the TikTok account used to send this part.")
    checkpoint(stop)
    if not d.get("post"):
        d["post"] = api.find(account, d["request"])
        d["phase"] = "pending"
        store.save(job)
    for n in range(attempts):
        checkpoint(stop)
        progress("Waiting for TikTok confirmation", 100)
        status = api.status(d["post"], account)
        if status == "published":
            d["phase"] = "published"
            mark_posted(job, index)
            store.save(job)
            if not sync_export(job, index):
                raise StudioError(
                    "The post is confirmed and saved in your queue. Its caption files could not be updated. Check the export folder."
                )
            return
        if status in ("failed", "cancelled"):
            d["phase"] = status
            store.save(job)
            raise StudioError(
                "Zernio reports that the post "
                + status
                + ". Check the dashboard for details, then review this part again."
            )
        if n + 1 < attempts:
            stop.wait(5 if n < 12 else 15 if n < 28 else 30)
    raise StudioError(
        "Still pending. Zernio may publish it later. Use Check status to refresh this part without uploading again."
    )


def schedule_time(timestamp):
    if timestamp < time.time() + 60:
        raise StudioError(
            "Choose a later time. Allow at least one minute after upload. Check the queue for parts already submitted."
        )
    return (
        datetime.fromtimestamp(timestamp, timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def publish(
    api, account, store, clips, options, progress, stop, start=None, interval=60
):
    if start is not None and interval < 1:
        raise StudioError("Choose a positive interval between parts.")
    previous = None
    for position, clip in enumerate(clips, 1):

        def report(message, percent, position=position):
            progress(f"Part {position} of {len(clips)}   ·   {message}", percent)

        checkpoint(stop)
        report("Checking file and account", 0)
        due = None
        if start is not None:
            due = start + (position - 1) * interval * 60
            schedule_time(due)
        clip.check(api.limits(account), options, previous)
        checkpoint(stop)
        url = api.upload(clip, report, stop)
        checkpoint(stop)
        clip.check_file()
        report("Submitting post", 100)
        job, part = clip.job, clip.part
        when = schedule_time(due) if due is not None else None
        ref = uuid.uuid4().hex
        # A lost response must leave the queue on this part. An externalId
        # permits read-only reconciliation even when no post ID was received.
        part["caption"] = clip.caption
        part["delivery"] = {
            "phase": "submitting",
            **({"scheduled_at": due} if when else {}),
            "account": account.id,
            "request": ref,
            "at": int(time.time()),
        }
        store.save(job)
        try:
            result = api.submit(account, clip.caption, url, options, ref, when)
            post_id = safe_id(result.get("id"))
        except Refused:
            part["delivery"]["phase"] = "refused"
            store.save(job)
            raise
        except StudioError:
            raise StudioError(UNKNOWN) from None
        if when:
            part["delivery"].update(phase="scheduled", post=post_id)
            store.save(job)
            previous = clip
            continue
        part["delivery"].update(phase="pending", post=post_id)
        store.save(job)
        check_post(api, account, store, job, clip.index, report, stop, attempts=49)
    return len(clips)
