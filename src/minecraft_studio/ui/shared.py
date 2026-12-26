"""Shared dialogs and queue row widgets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    Qt,
    QUrl,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QWidget,
)

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.rules import clock, youtube_url
from minecraft_studio.ui.theme import (
    MINT,
    Elided,
    button,
    icon,
    label,
    layout,
)


def alert(parent, title, message, confirm=False):
    d = QMessageBox(parent)
    d.setWindowTitle("Minecraft Studio")
    d.setTextFormat(Qt.PlainText)
    d.setText(title)
    d.setInformativeText(message)
    if confirm:
        d.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        d.setDefaultButton(QMessageBox.No)
    else:
        d.setStandardButtons(QMessageBox.Ok)
    return d.exec() == QMessageBox.Yes


def open_file(parent, path):
    path = Path(path)
    if not path.exists() or not QDesktopServices.openUrl(
        QUrl.fromLocalFile(str(path.resolve()))
    ):
        alert(parent, "Could not open this item", str(path))


class Links(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add YouTube videos")
        self.resize(540, 394)
        box = layout(self, True, 24, 13)
        box.addWidget(label("Paste YouTube links", "big"))
        box.addWidget(
            label("One link per line. Each video gets its own heading.", "muted")
        )
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(
            "https://www.youtube.com/watch?v=…\nhttps://youtu.be/…"
        )
        box.addWidget(self.text, 1)
        row = layout()
        row.addWidget(label("Download quality", "field"))
        row.addStretch()
        self.quality = QComboBox()
        self.quality.addItem("Up to 720p · Save data", 720)
        self.quality.addItem("Up to 1080p", 1080)
        row.addWidget(self.quality)
        box.addLayout(row)
        note = label(
            "Use links only where downloading is permitted. Local video files also work offline.",
            "muted",
        )
        note.setWordWrap(True)
        box.addWidget(note)
        self.error = label("", "warn")
        self.error.setWordWrap(True)
        self.error.hide()
        box.addWidget(self.error)
        actions = layout()
        actions.addStretch()
        actions.addWidget(button("Cancel", style="ghost", call=self.reject))
        actions.addWidget(button("Add to queue", "add", "action", self.confirm))
        box.addLayout(actions)
        self.urls = []

    def confirm(self):
        urls = []
        for i, line in enumerate(self.text.toPlainText().splitlines(), 1):
            if not line.strip():
                continue
            try:
                urls.append(youtube_url(line))
            except StudioError as exc:
                self.error.setText(f"Line {i}  ·  {exc}")
                self.error.show()
                return
        if not urls:
            self.error.setText("Paste at least one YouTube video link.")
            self.error.show()
            return
        self.urls = urls
        self.accept()


class TableList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMinimumHeight(72)
        self.setDragDropMode(QAbstractItemView.NoDragDrop)
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self.setSpacing(0)


class SourceRow(QWidget):
    def __init__(self, number, job, remove):
        super().__init__()
        box = layout(self, False, (10, 3, 8, 3), 11)
        image = label("")
        image.setPixmap(icon("link" if job.link else "file", MINT, 20).pixmap(20, 20))
        box.addWidget(image)
        body = layout(vertical=True, space=2)
        self.name = Elided(job.name, "field")
        self.name.setToolTip(job.source)
        body.addWidget(self.name)
        self.note = Elided("", "small")
        body.addWidget(self.note)
        box.addLayout(body, 1)
        self.status = label("")
        box.addWidget(self.status)
        self.remove_btn = button("", "remove", "ghost", remove)
        self.remove_btn.setToolTip("Remove from the queue")
        self.remove_btn.setAccessibleName("Remove video " + str(number))
        self.remove_btn.setFixedSize(29, 29)
        box.addWidget(self.remove_btn)
        self.sync(job)

    def sync(self, job):
        name = " ".join((job.first + " " + job.second).split())
        detail = job.error.splitlines()[0] if job.error else name or "Heading required"
        if job.total:
            detail = (
                f"{clock(float(job.duration))}  ·  {job.total} part{'s' if job.total != 1 else ''}  ·  "
                + detail
            )
        self.note.setFull(detail)
        self.state(job.status)

    def state(self, value):
        c = {
            "Error": "#FFAB92",
            "Working": "#BAE6FF",
            "Paused": "#F2CC83",
            "Ready": MINT,
            "Posted": MINT,
        }.get(value, "#B0C0C9")
        self.status.setStyleSheet(f"color:{c};font-size:11px;font-weight:700;")
        self.status.setText(value)
