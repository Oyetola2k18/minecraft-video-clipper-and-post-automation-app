"""Qt background workers for preview and media processing."""

from __future__ import annotations

import copy
import logging
import threading

from PySide6.QtCore import (
    QObject,
    QRunnable,
    QThread,
    Signal,
)

from minecraft_studio.core.rules import split_frames
from minecraft_studio.media.inspection import probe
from minecraft_studio.media.pipeline import run_job
from minecraft_studio.media.renderer import preview_bytes

LOG = logging.getLogger("studio")


class Worker(QThread):
    started_item = Signal(str)
    updated = Signal(str, str, float)
    completed = Signal(object)
    trouble = Signal(str)

    def __init__(self, jobs, store, target, parent):
        super().__init__(parent)
        self.jobs = copy.deepcopy(jobs)
        self.store = store
        self.target = target
        self.pause_requested = threading.Event()

    def run(self):
        try:
            for job in self.jobs:
                if self.pause_requested.is_set():
                    break
                self.started_item.emit(job.id)
                run_job(
                    job,
                    self.target,
                    self.store,
                    lambda text, percent, jid=job.id: self.updated.emit(
                        jid, text, percent
                    ),
                    self.pause_requested.is_set,
                )
                self.completed.emit(copy.deepcopy(job))
                if job.status != "Ready":
                    break
        except Exception as exc:
            LOG.exception("Queue failure")
            self.trouble.emit(str(exc))


class PreviewEvents(QObject):
    finished = Signal(int, bytes, int, float, str)


class Thumbnail(QRunnable):
    def __init__(self, token, job, path, signals):
        super().__init__()
        self.token, self.job, self.path, self.signals = (
            token,
            copy.deepcopy(job),
            path,
            signals,
        )

    def run(self):
        try:
            info = probe(self.path)
            count = len(split_frames(info["duration"]))
            data = preview_bytes(self.job, self.path, text=False)
            self.signals.finished.emit(
                self.token, data, count, float(info["duration"]), ""
            )
        except Exception as exc:  # noqa: BLE001 - relay all worker errors to the UI
            self.signals.finished.emit(self.token, b"", 0, 0, str(exc))
