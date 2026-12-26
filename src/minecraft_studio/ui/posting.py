"""Posting queue and manual confirmation controls."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QSize,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QListWidgetItem,
    QPlainTextEdit,
    QWidget,
)

from minecraft_studio.core.models import mark_posted
from minecraft_studio.core.rules import clock
from minecraft_studio.media.exports import save_manifest
from minecraft_studio.publishing.client import DASHBOARD
from minecraft_studio.publishing.workflow import pending
from minecraft_studio.ui.direct import DirectSession, browse
from minecraft_studio.ui.shared import TableList, alert, open_file
from minecraft_studio.ui.theme import (
    Elided,
    button,
    frame,
    label,
    layout,
)

TIKTOK = "https://www.tiktok.com/tiktokstudio/upload"


class Posting(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.host = parent
        self.direct = DirectSession(self, alert, open_file)
        self.items = []
        outer = layout(self, False, (24, 20, 24, 22), 18)
        pane = frame()
        left = layout(pane, True, 20, 12)
        header = layout()
        header.addWidget(label("Exported parts", "title"))
        self.count = label("0", "count")
        header.addWidget(self.count)
        header.addStretch()
        left.addLayout(header)
        left.addWidget(label("Listed in source order, then part order.", "muted"))
        self.table = TableList()
        self.table.currentRowChanged.connect(self.select)
        left.addWidget(self.table, 1)
        self.empty = label(
            "Your finished parts will appear here.\nRender a video in the editor to get started.",
            "muted",
        )
        self.empty.setAlignment(Qt.AlignCenter)
        left.addWidget(self.empty, 2)
        outer.addWidget(pane, 6)
        sidebar = frame()
        box = layout(sidebar, True, 20, 10)
        heading = layout()
        heading.addWidget(label("Post to TikTok", "title"))
        heading.addStretch()
        self.connect_btn = button("Connect TikTok", "link", call=self.direct.setup)
        heading.addWidget(self.connect_btn)
        box.addLayout(heading)
        self.connection = Elided("", "muted")
        box.addWidget(self.connection)
        self.connection_changed()
        box.addWidget(frame("rule"))
        self.selected = Elided("No part selected", "field")
        box.addWidget(self.selected)
        self.detail = label("", "muted")
        box.addWidget(self.detail)
        row = layout()
        self.play = button("Play", "play", call=lambda: self.open(False))
        self.reveal = button("Open folder", "folder", call=lambda: self.open(True))
        row.addWidget(self.play)
        row.addWidget(self.reveal)
        row.addStretch()
        box.addLayout(row)
        row = layout()
        row.addWidget(label("Post caption", "field"))
        row.addStretch()
        self.copy = button("Copy caption", "copy", "ghost", self.copy_caption)
        row.addWidget(self.copy)
        box.addLayout(row)
        self.caption = QPlainTextEdit()
        self.caption.setReadOnly(True)
        self.caption.setMinimumHeight(65)
        self.caption.setPlaceholderText("Select an exported part to see its caption.")
        box.addWidget(self.caption, 1)
        self.online = button("Open TikTok Studio", "external", call=self.launch)
        self.mark = button("Mark as posted", "done", call=self.confirm)
        self.send = button("Review && post", "post", "action", self.direct.run)
        self.hint = label("", "muted")
        self.hint.setWordWrap(True)
        box.addWidget(self.send)
        box.addWidget(self.hint)
        box.addWidget(frame("rule"))
        secondary = layout(space=6)
        secondary.addWidget(self.online, 1)
        secondary.addWidget(self.mark, 1)
        box.addLayout(secondary)
        self.resolve_btn = button(
            "I verified it was never submitted", "retry", "ghost", self.resolve
        )
        self.resolve_btn.hide()
        box.addWidget(self.resolve_btn)
        outer.addWidget(sidebar, 5)
        self.refresh()

    def connection_changed(self):
        acc = self.direct.account
        self.connect_btn.setText("Manage account" if acc else "Connect TikTok")
        self.connection.setFull(
            "Connected via Zernio   ·   " + acc.name
            if acc
            else "Use Zernio for direct posts or upload in TikTok Studio."
        )

    def resolve(self):
        row = self.table.currentRow()
        if row < 0 or row != self.first:
            return
        j, i = self.items[row]
        part = j.parts[i]
        if not pending(part) or part["delivery"].get("post"):
            return
        if alert(
            self,
            "Clear the unresolved request?",
            "Only continue if you checked Zernio and TikTok and confirmed the post is neither live nor queued. A delayed post could otherwise appear twice. Clearing this request does not publish anything.",
            True,
        ):
            part["delivery"]["phase"] = "cleared"
            self.host.store.save(j)
            self.refresh()

    def refresh(self):
        self.items = []
        self.table.blockSignals(True)
        self.table.clear()
        first = None
        for j in self.host.jobs:
            if not j.done:
                continue
            for i, p in enumerate(j.parts):
                if first is None and not p.get("posted"):
                    first = len(self.items)
                self.items.append((j, i))
                w = QWidget()
                row = layout(w, False, (13, 5, 12, 5), 12)
                num = label(f"{i + 1:02d}", "good")
                row.addWidget(num)
                sub = layout(vertical=True, space=2)
                sub.addWidget(
                    Elided(" ".join((j.first + " " + j.second).split()), "field")
                )
                sub.addWidget(
                    Elided(
                        f"Part {i + 1}/{j.total}   ·   {clock(p['seconds'])}   ·   {p['bytes'] / 1e6:.1f} MB",
                        "small",
                    )
                )
                row.addLayout(sub, 1)
                row.addWidget(
                    label(
                        "Posted"
                        if p["posted"]
                        else "Scheduled"
                        if p.get("delivery", {}).get("phase") == "scheduled"
                        else "Pending"
                        if pending(p)
                        else "Retry"
                        if p.get("delivery", {}).get("phase")
                        in ("failed", "refused", "cancelled")
                        else "Ready",
                        "good" if p["posted"] else "muted",
                    )
                )
                item = QListWidgetItem()
                item.setSizeHint(QSize(100, 61))
                self.table.addItem(item)
                self.table.setItemWidget(item, w)
        self.first = first
        self.table.blockSignals(False)
        self.count.setText(str(len(self.items)))
        self.empty.setVisible(not self.items)
        self.table.setVisible(bool(self.items))
        ix = (first if first is not None else 0) if self.items else -1
        self.table.setCurrentRow(ix)
        self.select(ix)

    def select(self, ix):
        chosen = 0 <= ix < len(self.items)
        self.copy.setText("Copy caption")
        for b in (self.play, self.reveal, self.copy):
            b.setEnabled(chosen)
        allow = chosen and self.first == ix
        self.send.setEnabled(allow)
        part = self.items[ix][0].parts[self.items[ix][1]] if chosen else {}
        waiting = pending(part)
        self.send.setText("Check status" if waiting else "Review && post")
        self.resolve_btn.setVisible(
            bool(allow and waiting and not part["delivery"].get("post"))
        )
        self.mark.setEnabled(allow)
        self.online.setText("Open Zernio" if waiting else "Open TikTok Studio")
        self.online.setEnabled(allow)
        if not chosen:
            self.selected.setFull("No part selected")
            self.caption.clear()
            self.detail.clear()
            self.hint.clear()
            return
        job, i = self.items[ix]
        p = job.parts[i]
        self.selected.setFull(job.name + "   /   " + p["file"])
        self.detail.setText(
            f"Part {i + 1}/{job.total}   ·   {clock(p['seconds'])}   ·   {p['bytes'] / 1e6:.2f} MB"
        )
        self.caption.setPlainText(p["caption"])
        self.hint.setText(
            "Published on TikTok via Zernio."
            if p.get("delivery", {}).get("phase") == "published"
            else "Confirmed by you."
            if p["posted"]
            else "Scheduled via Zernio for "
            + datetime.fromtimestamp(p["delivery"]["scheduled_at"]).strftime(
                "%d %b %Y, %H:%M"
            )
            + " (PC local time). Check status after publication."
            if p.get("delivery", {}).get("phase") == "scheduled"
            else "May still publish. Check status before attempting another upload."
            if waiting
            else "Review one part or a batch above. For manual uploads, mark each part after it goes live."
            if allow
            else "Confirm the earlier parts first."
        )

    def open(self, folder):
        job, i = self.items[self.table.currentRow()]
        path = Path(job.folder)
        open_file(self, path if folder else path / job.parts[i]["file"])

    def copy_caption(self):
        QApplication.clipboard().setText(self.caption.toPlainText())
        self.copy.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy.setText("Copy caption"))

    def launch(self):
        job, i = self.items[self.table.currentRow()]
        if pending(job.parts[i]):
            return browse(DASHBOARD)
        if not QDesktopServices.openUrl(QUrl(TIKTOK)):
            alert(self, "Unable to open TikTok Studio", TIKTOK)

    def confirm(self):
        job, i = self.items[self.table.currentRow()]
        if not alert(
            self,
            "Confirm this part is live",
            f"Have you posted {job.parts[i]['file']} from {job.name} on TikTok?",
            True,
        ):
            return
        if pending(job.parts[i]):
            job.parts[i]["delivery"]["phase"] = "manual"
        mark_posted(job, i)
        self.host.store.save(job)
        try:
            save_manifest(job)
        except OSError:
            alert(
                self,
                "Posting history saved locally",
                "The output folder was unavailable. Its copy of parts.json was not updated.",
            )
        self.host.update_row(job)
        self.host.update_actions()
        self.refresh()
