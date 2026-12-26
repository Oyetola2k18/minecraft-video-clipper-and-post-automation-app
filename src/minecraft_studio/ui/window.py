"""Main desktop window, source editor and navigation."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import (
    QSize,
    Qt,
    QThreadPool,
    QTimer,
)
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFrame,
    QLineEdit,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QWidget,
)

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job
from minecraft_studio.core.rules import clock, source_key
from minecraft_studio.media.tools import toolcheck
from minecraft_studio.publishing.workflow import pending
from minecraft_studio.settings import ASSETS, VERSION, VIDEO_EXTS
from minecraft_studio.ui.posting import Posting
from minecraft_studio.ui.shared import Links, SourceRow, TableList, alert, open_file
from minecraft_studio.ui.theme import (
    INK,
    LIGHT,
    MINT,
    Elided,
    Preview,
    button,
    frame,
    icon,
    label,
    layout,
    swatch,
)
from minecraft_studio.ui.workers import PreviewEvents, Thumbnail, Worker

LOG = logging.getLogger("studio")


class StudioWindow(QMainWindow):
    def __init__(self, store, output):
        super().__init__()
        self.store = store
        self.output = Path(store.get("output", str(output)))
        self.jobs = self.store.load()
        self.rows = {}
        self.previews = {}
        self.worker = None
        self.finished_error = ""
        self.job_index = {}
        self.thumb_token = 0
        self.thumb_events = PreviewEvents()
        self.thumb_events.finished.connect(self.thumb_ready)
        self.thumb_pool = QThreadPool()
        self.thumb_pool.setMaxThreadCount(1)
        self.thumb_timer = QTimer(self)
        self.thumb_timer.setSingleShot(True)
        self.thumb_timer.timeout.connect(self.fetch_thumb)
        self.setWindowTitle("Minecraft Studio")
        self.setAcceptDrops(True)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1190, screen.width() - 25), min(830, screen.height() - 45))
        self.setMinimumSize(850, 555)
        center = QWidget()
        self.setCentralWidget(center)
        outer = layout(center, True, 0, 0)
        header = frame("top")
        row = layout(header, False, (24, 14, 24, 14), 11)
        logo = label("")
        logo.setPixmap(
            QPixmap(str(ASSETS / "brand.png")).scaled(
                35, 35, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        row.addWidget(logo)
        row.addWidget(label("Minecraft Studio", "brand"))
        row.addSpacing(24)
        self.tab_editor = button("Editor", "layers", "tab", lambda: self.set_page(0))
        self.tab_posts = button(
            "Posting queue", "post", "tab", lambda: self.set_page(1)
        )
        self.tabs = QButtonGroup(self)
        for tab in [self.tab_editor, self.tab_posts]:
            tab.setCheckable(True)
            self.tabs.addButton(tab)
            row.addWidget(tab)
        self.tab_editor.setChecked(True)
        row.addStretch()
        row.addWidget(button("Tools && info", "info", "ghost", self.about))
        outer.addWidget(header)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)
        self.pages.addWidget(self.editor())
        self.posts = Posting(self)
        self.pages.addWidget(self.posts)
        self.bar = self.footer()
        outer.addWidget(self.bar)
        for j in self.jobs:
            self.add_row(j)
        self.table.currentRowChanged.connect(self.select)
        self.table.setCurrentRow(
            next((i for i, j in enumerate(self.jobs) if not j.done), 0)
        )
        self.select(self.table.currentRow())
        self.update_actions()
        self.open_shortcut = QShortcut(QKeySequence("Ctrl+O"), self)
        self.open_shortcut.activated.connect(self.files)
        self.link_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        self.link_shortcut.activated.connect(self.links)

    def editor(self):
        page = QWidget()
        outer = layout(page, False, (24, 18, 24, 18), 18)
        pane = QWidget()
        pane.setMinimumWidth(460)
        left = layout(pane, True, 0, 14)
        media = frame()
        media_box = layout(media, True, (18, 15, 18, 14), 12)
        top = layout(space=8)
        top.addWidget(label("Source videos", "title"))
        self.count = label("0", "count")
        self.count.setFixedHeight(21)
        top.addWidget(self.count)
        top.addStretch()
        self.link_btn = button("Paste links", "link", call=self.links)
        self.link_btn.setToolTip("Add one or more YouTube videos  ·  Ctrl+L")
        self.file_btn = button("Add files", "add", call=self.files)
        self.file_btn.setToolTip("Choose videos on your computer  ·  Ctrl+O")
        top.addWidget(self.link_btn)
        top.addWidget(self.file_btn)
        media_box.addLayout(top)
        self.deck = QStackedWidget()
        self.table = TableList()
        self.empty = frame("drop")
        self.empty.setStyleSheet(
            "QFrame#drop {background:#151A1E; border:1px dashed #49575E; border-radius:11px;}"
        )
        content = layout(self.empty, True, 9, 6)
        content.addStretch()
        img = label("")
        img.setPixmap(icon("export", MINT, 26).pixmap(26, 26))
        content.addWidget(img, 0, Qt.AlignHCenter)
        content.addWidget(label("Drop your videos here", "field"), 0, Qt.AlignHCenter)
        content.addWidget(
            label("Choose local files or paste YouTube links above.", "muted"),
            0,
            Qt.AlignHCenter,
        )
        content.addStretch()
        self.deck.addWidget(self.empty)
        self.deck.addWidget(self.table)
        self.deck.setMinimumHeight(94)
        media_box.addWidget(self.deck, 1)
        left.addWidget(media, 1)
        self.details = frame()
        body = layout(self.details, True, (19, 15, 19, 16), 10)
        row = layout()
        row.addWidget(label("Clip details", "title"))
        row.addStretch()
        self.current_note = label("", "muted")
        row.addWidget(self.current_note)
        body.addLayout(row)
        self.error = Elided("", "warn")
        self.error_toggle = button("Details", style="apply", call=self.show_error)
        self.error_panel = QWidget()
        row = layout(self.error_panel)
        row.addWidget(self.error, 1)
        row.addWidget(self.error_toggle)
        body.addWidget(self.error_panel)
        upper = layout(space=14)
        self.first = QLineEdit()
        self.second = QLineEdit()
        self.credit = QLineEdit()
        for inp in (self.first, self.second, self.credit):
            inp.setMaxLength(95)
            inp.textEdited.connect(self.edit)
        self.first.setPlaceholderText("MINECRAFT BUT,")
        self.second.setPlaceholderText("DROPS ARE WEAPONS...")
        self.second.setObjectName("gold")
        self.credit.setPlaceholderText("Creator name or @handle")
        for heading_text, color, edit in (
            ("Heading  ·  required", LIGHT, self.first),
            ("Second line  ·  optional", "#FFF649", self.second),
        ):
            form = layout(vertical=True, space=7)
            caption = layout(space=6)
            caption.addWidget(swatch(color))
            caption.addWidget(label(heading_text, "field"))
            caption.addStretch()
            form.addLayout(caption)
            form.addWidget(edit)
            upper.addLayout(form, 1)
        body.addLayout(upper)
        credit_row = layout()
        credit_row.addWidget(label("Creator credit", "field"))
        credit_row.addStretch()
        self.apply_btn = button(
            "Apply credit to all", style="apply", call=self.apply_credit
        )
        credit_row.addWidget(self.apply_btn)
        body.addLayout(credit_row)
        body.addWidget(self.credit)
        info = label(
            "Add credit for reposts. It appears in each post caption.", "small"
        )
        body.addWidget(info)
        body.addWidget(frame("rule"))
        row = layout(space=7)
        row.addWidget(label("Gameplay", "field"))
        row.addStretch()
        self.full = button("Full frame", style="seg", call=lambda: self.set_crop(False))
        self.crop = button("4:3 crop", style="seg", call=lambda: self.set_crop(True))
        self.crop.setToolTip(
            "Match the reference layout. This can trim the edges of the gameplay."
        )
        self.full.setToolTip("Keep the full picture, including the edges.")
        self.framing = QButtonGroup(self)
        for b in [self.full, self.crop]:
            b.setCheckable(True)
            self.framing.addButton(b)
            row.addWidget(b)
        body.addLayout(row)
        left.addWidget(self.details)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea, QScrollArea>QWidget>QWidget {background:#111417; border:none;}"
        )
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(True)
        scroll.setWidget(pane)
        scroll.setMinimumWidth(480)
        outer.addWidget(scroll, 3)
        monitor = frame()
        col = layout(monitor, True, (18, 16, 18, 15), 12)
        row = layout()
        row.addWidget(label("Preview", "title"))
        self.preview_note = label("Example layout", "muted")
        row.addStretch()
        row.addWidget(self.preview_note)
        col.addLayout(row)
        self.preview = Preview()
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        col.addWidget(self.preview, 1)
        row = layout(space=7)
        row.addStretch()
        self.intro = button(
            "First 5s", style="seg", call=lambda: self.toggle_intro(False)
        )
        self.after = button(
            "After 5s", style="seg", call=lambda: self.toggle_intro(True)
        )
        self.preview_group = QButtonGroup(self)
        for b in (self.intro, self.after):
            b.setCheckable(True)
            self.preview_group.addButton(b)
            row.addWidget(b)
        self.intro.setChecked(True)
        row.addStretch()
        col.addLayout(row)
        self.specs = label("1080 × 1920    ·    9:16    ·    30 fps", "muted")
        self.specs.setAlignment(Qt.AlignCenter)
        col.addWidget(self.specs)
        outer.addWidget(monitor, 2)
        return page

    def footer(self):
        pane = frame("bar")
        row = layout(pane, False, (24, 15, 24, 15), 14)
        self.dir_btn = button("", "folder", "ghost", self.open_output)
        self.dir_btn.setAccessibleName("Open output folder")
        self.dir_btn.setToolTip("Open output folder")
        row.addWidget(self.dir_btn)
        sub = layout(vertical=True, space=4)
        self.dir_label = Elided(str(self.output), "field")
        self.status = Elided("Up to 8 minutes and 300 MB per part", "muted")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.hide()
        sub.addWidget(self.dir_label)
        sub.addWidget(self.status)
        sub.addWidget(self.progress)
        row.addLayout(sub, 1)
        self.choose_btn = button("Change folder", style="ghost", call=self.choose)
        row.addWidget(self.choose_btn)
        self.start_btn = button("Start queue", "play", "action", self.start_or_pause)
        self.start_btn.setMinimumWidth(150)
        row.addWidget(self.start_btn)
        return pane

    def set_page(self, index):
        if index == 1:
            self.posts.refresh()
        self.pages.setCurrentIndex(index)
        self.bar.setVisible(index == 0)
        self.tab_editor.setChecked(index == 0)
        self.tab_posts.setChecked(index == 1)

    def current(self):
        i = self.table.currentRow()
        return self.jobs[i] if 0 <= i < len(self.jobs) else None

    def links(self):
        if self.worker:
            return
        dialog = Links(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.add_sources(dialog.urls, dialog.quality.currentData())

    def files(self):
        if self.worker:
            return
        filt = "Video files (" + " ".join("*" + e for e in sorted(VIDEO_EXTS)) + ")"
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add videos", str(Path.home()), filt
        )
        if files:
            self.add_sources(files)

    def dragEnterEvent(self, event):
        if not self.worker and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.worker:
            return
        raw = [
            u.toLocalFile() if u.isLocalFile() else u.toString()
            for u in event.mimeData().urls()
        ]
        self.add_sources(raw)
        event.acceptProposedAction()

    def add_sources(self, values, download_height=720):
        if self.worker:
            return
        batch = []
        errors = []
        active = {source_key(j.source) for j in self.jobs}
        previous = {
            source_key(j.source)
            for j in self.store.load(history=True)
            if j.archived and (j.parts or j.done)
        }
        for value in values:
            try:
                src = source_key(value)
                if not src.startswith("https://") and (
                    not Path(src).is_file()
                    or Path(src).suffix.lower() not in VIDEO_EXTS
                ):
                    raise StudioError("Unsupported video file.")
                if src in active:
                    raise StudioError("Already in the queue.")
                if src in previous and not alert(
                    self,
                    "This video has previous exports",
                    f"Add a new copy to the queue? Previous files will be kept.\n\n{src}",
                    True,
                ):
                    continue
                active.add(src)
                batch.append(Job(src, download_height=download_height))
            except (ValueError, StudioError, OSError) as exc:
                errors.append(value[:70] + "  —  " + str(exc))
        if batch:
            self.set_page(0)
            pos = len(self.jobs)
            for job in batch:
                self.jobs.append(job)
                self.store.save(job)
                self.add_row(job)
            self.table.setCurrentRow(pos)
            self.select(pos)
            self.first.setFocus()
            self.update_actions()
        if errors:
            alert(self, "Some items were skipped", "\n".join(errors[:5]))

    def add_row(self, job):
        item = QListWidgetItem()
        item.setSizeHint(QSize(100, 55))
        widget = SourceRow(
            self.table.count() + 1,
            job,
            lambda checked=False, jid=job.id: self.remove(jid),
        )
        self.table.addItem(item)
        self.table.setItemWidget(item, widget)
        self.rows[job.id] = widget

    def update_row(self, job):
        if job.id in self.rows:
            self.rows[job.id].sync(job)

    def remove(self, jid):
        if self.worker:
            return
        i = next(n for n, j in enumerate(self.jobs) if j.id == jid)
        j = self.jobs[i]
        if any(pending(p) for p in j.parts):
            return alert(
                self,
                "A TikTok post is pending",
                "Check its status in the posting queue before removing this video.",
            )
        if (j.first or j.parts or j.folder) and not alert(
            self,
            "Remove this video?",
            f"{j.name}\n\nIts saved videos and posting history will be kept. This also removes its parts from the active posting queue.",
            True,
        ):
            return
        j.archived = True
        self.store.save(j)
        self.table.blockSignals(True)
        self.jobs.pop(i)
        self.rows.pop(jid)
        self.table.takeItem(i)
        self.table.setCurrentRow(min(i, len(self.jobs) - 1))
        self.table.blockSignals(False)
        self.select(self.table.currentRow())
        self.update_actions()

    def select(self, index):
        job = self.current()
        self.current_note.setText(
            f"Video {index + 1} of {len(self.jobs)}"
            if job
            else "Select a video to edit"
        )
        self.error_panel.setVisible(bool(job and job.error))
        self.error.setFull(job.error.replace("\n", " ") if job else "")
        for edit, value in (
            (self.first, job.first if job else ""),
            (self.second, job.second if job else ""),
            (self.credit, job.credit if job else ""),
        ):
            edit.setText(value)
        self.full.setChecked(not (job and job.crop))
        self.crop.setChecked(bool(job and job.crop))
        self.update_fields()
        self.preview.set_source(job)
        self.toggle_intro(False)
        self.queue_thumb()

    def update_fields(self):
        job = self.current()
        editable = bool(job and not job.locked and not self.worker)
        for w in (self.first, self.second, self.credit, self.full, self.crop):
            w.setEnabled(editable)
        self.apply_btn.setEnabled(
            bool(
                editable
                and self.credit.text().strip()
                and any(j is not job and not j.locked for j in self.jobs)
            )
        )

    def queue_thumb(self):
        self.thumb_token += 1
        self.thumb_pool.clear()
        self.thumb_timer.stop()
        self.preview_note.setText("Example layout")
        self.preview_note.setToolTip("")
        j = self.current()
        if not j:
            return
        if j.link and (
            not j.folder or not (Path(j.folder) / "source" / "source.mkv").is_file()
        ):
            self.preview_note.setToolTip(
                "The first frame appears after the video is downloaded."
            )
            return
        self.preview_note.setText("Loading frame…")
        self.thumb_timer.start(130)

    def fetch_thumb(self):
        j = self.current()
        if not j:
            return
        src = Path(j.folder) / "source" / "source.mkv" if j.link else Path(j.source)
        try:
            key = (str(src), src.stat().st_mtime_ns, j.crop)
        except OSError:
            self.preview_note.setText("Source unavailable")
            return
        self.thumb_key = key
        if key in self.previews:
            self.thumb_ready(self.thumb_token, *self.previews[key])
            return
        self.thumb_pool.start(Thumbnail(self.thumb_token, j, src, self.thumb_events))

    def thumb_ready(self, token, data, count, seconds, error):
        if token != self.thumb_token or not self.current():
            return
        if error:
            self.preview_note.setText("Example layout")
            self.preview_note.setToolTip(error)
        else:
            self.previews[self.thumb_key] = (data, count, seconds, error)
            if len(self.previews) > 12:
                self.previews.pop(next(iter(self.previews)))
            self.preview.thumb = QImage.fromData(data)
            self.preview.count = count
            self.preview_note.setText(
                f"{clock(seconds)}   ·   {count} part{'s' if count != 1 else ''}"
            )
            self.preview_note.setToolTip("First frame and estimated split count")
        self.preview.update()

    def edit(self):
        j = self.current()
        if not j or j.locked or self.worker:
            return
        j.first, j.second, j.credit = (
            self.first.text(),
            self.second.text(),
            self.credit.text(),
        )
        if j.status == "Error":
            j.error = ""
            j.status = "Queued"
            self.error_panel.hide()
        self.store.save(j)
        self.update_row(j)
        self.update_fields()
        self.preview.update()

    def apply_credit(self):
        if not self.credit.text().strip() or self.worker:
            return
        change = [
            j for j in self.jobs if not j.locked and j.credit != self.credit.text()
        ]
        if any(j.credit for j in change) and not alert(
            self,
            "Replace existing credits?",
            "This updates the creator credit on all editable videos.",
            True,
        ):
            return
        for j in change:
            j.credit = self.credit.text()
            self.store.save(j)
        self.status.setFull("Creator credit applied to all editable videos.")

    def set_crop(self, on):
        j = self.current()
        if j and not j.locked and not self.worker:
            j.crop = on
            self.store.save(j)
            self.preview.set_source(j)
            self.queue_thumb()

    def toggle_intro(self, after):
        self.intro.setChecked(not after)
        self.after.setChecked(after)
        self.preview.after = after
        self.preview.update()

    def choose(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose output folder", str(self.output)
        )
        if folder:
            self.output = Path(folder)
            self.store.set("output", str(self.output))
            self.dir_label.setFull(str(self.output))
            self.status.setFull(
                "New exports will use this folder. Paused jobs keep their original folder."
            )

    def open_output(self):
        j = self.current()
        dest = Path(j.folder) if j and j.folder else self.output
        try:
            dest.mkdir(exist_ok=True, parents=True)
        except OSError as e:
            return alert(self, "Cannot open the export folder", str(e))
        open_file(self, dest)

    def show_error(self):
        job = self.current()
        if job:
            alert(self, "This video needs attention", job.error)

    def update_actions(self):
        self.count.setText(str(len(self.jobs)))
        self.deck.setCurrentIndex(int(bool(self.jobs)))
        self.tab_posts.setText(
            "Posting queue"
            + (
                f"  ({n})"
                if (
                    n := sum(
                        not p["posted"] for j in self.jobs if j.done for p in j.parts
                    )
                )
                else ""
            )
        )
        pending = [j for j in self.jobs if not j.done]
        busy = bool(self.worker)
        for w in (self.link_btn, self.file_btn, self.choose_btn, self.tab_posts):
            w.setEnabled(not busy)
        for w in self.rows.values():
            w.remove_btn.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.update_fields()
        self.start_btn.setEnabled(bool(self.jobs))
        if busy:
            self.start_btn.setText("Pause queue")
            self.start_btn.setIcon(icon("pause", INK))
        elif self.jobs and not pending:
            self.start_btn.setText("View exports")
            self.start_btn.setIcon(icon("post", INK))
            self.status.setFull(
                "All parts validated. Open the posting queue to review them."
            )
        else:
            resume = any(j.status in ("Paused", "Error", "Working") for j in pending)
            self.start_btn.setText("Resume queue" if resume else "Start queue")
            self.start_btn.setIcon(icon("play", INK))
            self.status.setFull("Up to 8 minutes and 300 MB per part")

    def start_or_pause(self):
        if self.worker:
            self.worker.pause_requested.set()
            self.start_btn.setEnabled(False)
            self.start_btn.setText("Pausing…")
            self.status.setFull("Pausing after the current download or part finishes…")
            return
        pending = [j for j in self.jobs if not j.done]
        if not pending:
            if self.jobs:
                self.set_page(1)
            return
        for j in pending:
            try:
                j.validate()
            except StudioError as exc:
                self.table.setCurrentRow(self.jobs.index(j))
                alert(self, "Check video " + str(self.jobs.index(j) + 1), str(exc))
                self.first.setFocus()
                return
        self.finished_error = ""
        self.progress.setValue(0)
        self.job_index = {j.id: i for i, j in enumerate(pending)}
        self.worker = Worker(pending, self.store, self.output, self)
        self.worker.started_item.connect(self.begin_item)
        self.worker.updated.connect(self.update_progress)
        self.worker.completed.connect(self.end_item)
        self.worker.trouble.connect(self.trouble)
        self.worker.finished.connect(self.finish)
        self.update_actions()
        self.worker.start()

    def begin_item(self, jid):
        index = next(i for i, j in enumerate(self.jobs) if j.id == jid)
        job = self.jobs[index]
        job.status, job.error = "Working", ""
        self.rows[jid].state("Working")
        self.table.setCurrentRow(index)
        self.error_panel.hide()

    def update_progress(self, jid, text, value):
        pos = self.job_index[jid] + 1
        count = len(self.job_index)
        self.progress.setValue(int(1000 * (pos - 1 + value) / count))
        if self.worker and not self.worker.pause_requested.is_set():
            self.status.setFull(
                f"Video {pos}/{count}   ·   {text}   ·   {100 * value:.0f}%"
                if not text.startswith("Downloading")
                else f"Video {pos}/{count}   ·   {text}"
            )

    def end_item(self, job):
        i = next(i for i, x in enumerate(self.jobs) if x.id == job.id)
        self.jobs[i] = job
        self.update_row(job)
        if job.error:
            self.finished_error = job.error
        if self.table.currentRow() == i:
            self.select(i)

    def trouble(self, text):
        self.finished_error = text
        for j in self.jobs:
            if j.status == "Working":
                j.status = "Error"
                j.error = text
                self.update_row(j)

    def finish(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        self.update_actions()
        if self.finished_error:
            self.status.setFull(
                "Processing stopped. Fix the error and resume the queue."
            )
            alert(self, "Processing paused", self.finished_error)
        elif any(not j.done for j in self.jobs):
            self.status.setFull("Paused. Finished parts are saved.")
        else:
            self.set_page(1)

    def about(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            report = toolcheck()
        finally:
            QApplication.restoreOverrideCursor()
        alert(
            self,
            f"Minecraft Studio   /   {VERSION}",
            "Local rendering  ·  1080 × 1920  ·  30 fps\n8 minutes and 300 MB maximum per part.\n\n"
            "Use Ctrl+O for files and Ctrl+L for individual YouTube links. Enter your heading on each row. "
            "Only the heading and part labels are drawn. Subtitle tracks are ignored.\n\n"
            "Use authorised sources. Direct posting uses an optional Zernio key for this session. Manual uploads remain available in TikTok Studio.\n\n"
            + report
            + "\n\nLocal history\n"
            + str(self.store.path),
        )

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
            if alert(
                self,
                "A job is running",
                "Pause after the current operation? Close the window once the queue is paused.",
                True,
            ):
                self.start_or_pause()
            return
        self.thumb_timer.stop()
        self.thumb_pool.clear()
        self.thumb_token += 1
        self.thumb_pool.waitForDone(3000)
        event.accept()
