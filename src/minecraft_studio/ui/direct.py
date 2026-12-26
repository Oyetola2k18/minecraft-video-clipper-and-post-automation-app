"""Account connection, review and posting progress dialogs."""

from __future__ import annotations

import sqlite3
import subprocess as sp
import threading
import time

from PySide6.QtCore import QDateTime, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
)

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.rules import clock
from minecraft_studio.media.tools import NO_WINDOW, binary
from minecraft_studio.publishing.client import (
    DASHBOARD,
    KEYS,
    TOGGLES,
    Zernio,
    checkpoint,
)
from minecraft_studio.publishing.workflow import (
    Clip,
    check_post,
    interactions,
    pending,
    publish,
)
from minecraft_studio.ui.theme import Elided, button, frame, label, layout

POLICY = "https://www.tiktok.com/legal/page/global/"


def note(text, style="muted"):
    w = label(text, style)
    w.setWordWrap(True)
    return w


def browse(url):
    QDesktopServices.openUrl(QUrl(url))


def no_default(dialog):
    for b in dialog.findChildren(QPushButton):
        b.setAutoDefault(False)
        b.setDefault(False)


class Task(QThread):
    update = Signal(str, int)

    def __init__(self, work):
        super().__init__()
        self.work = work
        self.stop = threading.Event()
        self.result = None
        self.message = ""

    def run(self):
        try:
            self.result = self.work(self.update.emit, self.stop)
        except StudioError as e:
            self.message = str(e)
        except sqlite3.Error:
            self.message = "Could not save the posting history. Check disk space and restart the app. Check Zernio before trying again."
        except OSError:
            self.message = "Could not read the selected file or reach the service. Check the folder and connection."
        except Exception:  # noqa: BLE001 - Avoid reporting signed URLs or request details.
            self.message = (
                "Unexpected response. Review the post in Zernio before continuing."
            )


class Progress(QDialog):
    def __init__(self, parent, title, work):
        super().__init__(parent)
        self.setWindowTitle("Minecraft Studio")
        self.setFixedWidth(486)
        box = layout(self, True, 24, 15)
        box.addWidget(label(title, "title"))
        self.line = label("Connecting…", "muted")
        box.addWidget(self.line)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        self.stop_button = button("Stop", "pause", call=self.reject)
        box.addWidget(self.stop_button)
        self.task = Task(work)
        self.task.update.connect(self.update_line)
        self.task.finished.connect(self.accept)

    def update_line(self, text, value):
        if self.task.stop.is_set():
            return
        self.line.setText(text + (f"   {value}%" if 0 < value < 100 else ""))
        self.bar.setRange(0, 100)
        self.bar.setValue(value)

    def reject(self):
        self.task.stop.set()
        self.stop_button.setEnabled(False)
        self.line.setText("Stopping after the current request…")

    def closeEvent(self, event):
        if self.task.isRunning():
            self.reject()
            event.ignore()
        else:
            event.accept()


def run_task(parent, title, fn):
    dialog = Progress(parent, title, fn)
    dialog.task.start()
    dialog.exec()
    dialog.task.wait()
    dialog.task.work = None
    dialog.deleteLater()
    if dialog.task.message:
        raise StudioError(dialog.task.message)
    checkpoint(dialog.task.stop)
    return dialog.task.result


class Connect(QDialog):
    def __init__(self, parent, session):
        super().__init__(parent)
        self.setWindowTitle("TikTok connection")
        self.setFixedWidth(560)
        self.session = session
        self.api = session.api
        self.accounts = []
        box = layout(self, True, 24, 13)
        box.addWidget(label("Connect TikTok", "big"))
        box.addWidget(
            note(
                "Direct posting uses Zernio, an external publishing service. Connect your TikTok account in its dashboard, then create a Zernio API key. Plan limits and charges may apply."
            )
        )
        actions = layout()
        actions.addWidget(
            button("1   Open Zernio", "external", call=lambda: browse(DASHBOARD))
        )
        actions.addWidget(
            button("2   Create API key", "external", call=lambda: browse(KEYS))
        )
        box.addLayout(actions)
        box.addWidget(frame("rule"))
        box.addWidget(label("Zernio API key", "field"))
        row = layout()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setMaxLength(128)
        self.key.setPlaceholderText(
            "Using this session’s key" if self.api else "Paste your key here"
        )
        self.key.setAccessibleName("Zernio API key")
        self.key.textChanged.connect(self.reset)
        row.addWidget(self.key, 1)
        self.load = button("Load accounts", "retry", call=self.lookup)
        row.addWidget(self.load)
        box.addLayout(row)
        box.addWidget(
            note(
                "The key stays in memory until you disconnect or close the app. Only Zernio receives it. Never enter your TikTok password here."
            )
        )
        box.addWidget(label("Destination account", "field"))
        self.picker = QComboBox()
        self.picker.setAccessibleName("TikTok destination")
        self.picker.addItem("Load your TikTok accounts first")
        self.picker.setEnabled(False)
        self.picker.currentIndexChanged.connect(self.toggle)
        box.addWidget(self.picker)
        self.error = note("", "warn")
        self.error.hide()
        box.addWidget(self.error)
        row = layout()
        if self.api:
            row.addWidget(button("Disconnect", "remove", "ghost", self.disconnect))
        row.addStretch()
        row.addWidget(button("Cancel", call=self.reject))
        self.apply = button("Connect", "link", "action", self.choose)
        self.apply.setEnabled(False)
        row.addWidget(self.apply)
        box.addLayout(row)
        if session.account:
            self.populate([session.account])
        no_default(self)

    def reset(self):
        self.error.hide()
        self.picker.clear()
        self.picker.setEnabled(False)
        self.apply.setEnabled(False)
        self.accounts = []
        self.api = None

    def populate(self, accounts):
        self.accounts = accounts
        self.picker.clear()
        self.picker.addItem("Choose a TikTok account")
        for acc in accounts:
            self.picker.addItem(acc.name + "    ·    " + acc.id[-6:])
        self.picker.setEnabled(True)
        if len(accounts) == 1:
            self.picker.setCurrentIndex(1)

    def toggle(self):
        self.apply.setEnabled(self.picker.currentIndex() > 0)

    def lookup(self):
        self.error.hide()
        try:
            api = (
                Zernio(self.key.text()) if self.key.text().strip() else self.session.api
            )
            if api is None:
                raise StudioError("Paste your Zernio API key first.")
            accounts = run_task(
                self,
                "Loading TikTok accounts",
                lambda progress, stop: api.accounts(stop),
            )
            self.api = api
            self.populate(accounts)
        except StudioError as e:
            self.error.setText(str(e))
            self.error.show()

    def choose(self):
        if not self.api or self.picker.currentIndex() < 1:
            return
        self.session.api = self.api
        self.session.account = self.accounts[self.picker.currentIndex() - 1]
        self.accept()

    def disconnect(self):
        self.session.api = self.session.account = None
        self.api = None
        self.accept()


def thumb(clip):
    clip.check_file()
    try:
        result = sp.run(
            [
                binary("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-threads",
                "2",
                "-i",
                str(clip.path.resolve()),
                "-frames:v",
                "1",
                "-vf",
                "scale=306:544",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
            creationflags=NO_WINDOW,
            timeout=12,
        )
    except (sp.SubprocessError, OSError):
        raise StudioError(
            "Could not preview this clip. Check the file in its export folder."
        ) from None
    pix = QPixmap()
    if not pix.loadFromData(result.stdout, "PNG"):
        raise StudioError("Could not preview this export.")
    return pix


class Review(QDialog):
    def __init__(self, parent, account, limits, rows, opener):
        super().__init__(parent)
        self.setWindowTitle("Review TikTok posts")
        self.setFixedWidth(720)
        self.resize(720, 632)
        self.rows = rows
        self.opener = opener
        self.limits = limits
        self.clips = {}
        self.index = 0
        self.approved = []
        self.options = {}
        self.valid = False
        box = layout(self, True, (22, 18, 22, 18), 10)
        top = layout()
        top.addWidget(label("Review TikTok posts", "title"))
        top.addStretch()
        who = (limits.get("creator") or {}).get("nickname", "")
        top.addWidget(
            Elided(
                account.name
                + ("   ·   " + who if who and who != account.name.strip("@") else ""),
                "good",
            ),
            1,
        )
        self.scope = QComboBox()
        self.scope.setAccessibleName("Parts to publish")
        self.scope.addItem("This part only", 1)
        same = sum(j.id == rows[0][0].id for j, _ in rows)
        if same > 1:
            self.scope.addItem(f"This video   ·   {same} parts", same)
        if len(rows) > same:
            self.scope.addItem(f"All remaining   ·   {len(rows)} parts", len(rows))
        top.addWidget(self.scope)
        box.addLayout(top)
        card = frame()
        card.setMinimumHeight(266)
        media = layout(card, False, 12, 15)
        self.preview = label("")
        self.preview.setFixedSize(135, 240)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background:#090C0F;border-radius:6px;")
        media.addWidget(self.preview)
        middle = layout(vertical=True, space=7)
        self.name = Elided("", "field")
        middle.addWidget(self.name)
        self.detail = label("", "muted")
        middle.addWidget(self.detail)
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Edit TikTok caption")
        self.text.setMinimumHeight(104)
        self.text.setPlaceholderText("Enter the post caption")
        middle.addWidget(self.text, 1)
        nav = layout(space=6)
        self.play = button("Play", "play", call=self.watch)
        nav.addWidget(self.play)
        nav.addStretch()
        self.back = button("Back", call=lambda: self.move(-1))
        self.next = button("Next part", call=lambda: self.move(1))
        nav.addWidget(self.back)
        self.position = label("", "good")
        nav.addWidget(self.position)
        nav.addWidget(self.next)
        middle.addLayout(nav)
        media.addLayout(middle, 1)
        box.addWidget(card)
        row = layout()
        self.privacy = QComboBox()
        self.privacy.setAccessibleName("Who can see these posts")
        self.privacy.addItem("Choose audience")
        for o in limits["privacyLevels"]:
            self.privacy.addItem(o["label"], o["value"])
        self.commercial = QComboBox()
        self.commercial.setAccessibleName("Commercial disclosure")
        self.commercial.addItem("No commercial content", "none")
        for o in limits.get("commercialContentTypes") or []:
            if o["value"] in ("brand_organic", "brand_content"):
                self.commercial.addItem(o["label"], o["value"])
        for title, widget in (
            ("Audience", self.privacy),
            ("Disclosure", self.commercial),
        ):
            col = layout(vertical=True, space=4)
            col.addWidget(label(title, "field"))
            col.addWidget(widget)
            row.addLayout(col, 1)
        box.addLayout(row)
        row = layout(space=20)
        row.addWidget(label("Allow", "field"))
        self.toggles = {}
        for k, allowed in interactions(limits).items():
            b = QCheckBox(TOGGLES[k][1])
            b.setEnabled(allowed)
            if not allowed:
                b.setToolTip("Unavailable for this account in TikTok")
            self.toggles[k] = b
            row.addWidget(b)
        row.addStretch()
        box.addLayout(row)
        row = layout(space=8)
        self.timing = QComboBox()
        self.timing.addItems(["Post now", "Schedule via Zernio"])
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setTime(self.when.time().addSecs(-self.when.time().second()))
        self.when.setDisplayFormat("dd MMM yyyy  HH:mm")
        self.when.setCalendarPopup(True)
        self.zone = label("PC local time", "small")
        self.spacing = QSpinBox()
        self.spacing.setRange(1, 10080)
        self.spacing.setValue(60)
        self.spacing.setPrefix("Every ")
        self.spacing.setSuffix(" min")
        for widget in (self.timing, self.when, self.zone, self.spacing):
            row.addWidget(widget)
        row.addStretch()
        box.addLayout(row)
        self.message = note("", "warn")
        box.addWidget(self.message)
        box.addWidget(
            note(
                "Zernio receives each selected MP4 and caption. Anyone with the media link can access the video. TikTok or Zernio may delay publication. Keep the app open for later parts."
            )
        )
        self.agree = QCheckBox(
            "I reviewed these clips, have permission and approve posting to this account."
        )
        box.addWidget(self.agree)
        self.terms = label("", "small")
        self.terms.setTextFormat(Qt.RichText)
        self.terms.setOpenExternalLinks(True)
        self.terms.setWordWrap(True)
        box.addWidget(self.terms)
        actions = layout()
        actions.addWidget(button("Cancel", call=self.reject))
        actions.addStretch()
        self.post = button("Post to TikTok", "post", "action", self.approve)
        actions.addWidget(self.post)
        box.addLayout(actions)
        self.timing.currentIndexChanged.connect(self.changed)
        self.when.dateTimeChanged.connect(self.changed)
        self.spacing.valueChanged.connect(self.changed)
        self.scope.currentIndexChanged.connect(self.reset)
        self.privacy.currentIndexChanged.connect(self.changed)
        self.commercial.currentIndexChanged.connect(self.changed)
        self.text.textChanged.connect(self.changed)
        self.agree.toggled.connect(self.toggle)
        for b in self.toggles.values():
            b.toggled.connect(self.changed)
        no_default(self)
        self.draw()

    @property
    def count(self):
        return self.scope.currentData()

    def save_caption(self):
        if self.valid:
            self.clips[self.index].caption = self.text.toPlainText()

    def reset(self):
        self.save_caption()
        self.index = 0
        self.draw()

    def move(self, direction):
        self.save_caption()
        if 0 <= self.index + direction < self.count:
            self.index += direction
            self.draw()

    def watch(self):
        if self.valid:
            self.opener(self, self.clips[self.index].path)

    def draw(self):
        self.valid = False
        self.preview.clear()
        self.text.clear()
        self.name.setFull("")
        self.detail.setText("")
        self.agree.setChecked(False)
        self.back.setEnabled(self.index > 0)
        self.next.setEnabled(False)
        self.position.setText(f"{self.index + 1} / {self.count}")
        job, i = self.rows[self.index]
        self.name.setFull(" ".join((job.first + " " + job.second).split()))
        self.error = ""
        try:
            if self.index not in self.clips:
                self.clips[self.index] = Clip.load(job, i)
            clip = self.clips[self.index]
            maximum = self.limits["postingLimits"]["maxVideoDurationSec"]
            if not 3 <= clip.part["seconds"] <= maximum:
                raise StudioError(
                    f"This account accepts clips from 3 to {maximum} seconds. Check this part’s length."
                )
            self.preview.setPixmap(
                thumb(clip).scaled(
                    self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
            self.detail.setText(
                f"Part {i + 1}/{job.total}    ·    {clock(clip.part['seconds'])}    ·    {clip.size / 1e6:.1f} MB    ·    Edit caption below"
            )
            self.text.setPlainText(clip.caption)
            self.valid = True
        except (OSError, StudioError) as e:
            self.error = str(e)
        self.text.setEnabled(self.valid)
        self.play.setEnabled(self.valid)
        self.changed()

    def changed(self):
        self.agree.setChecked(False)
        self.save_caption()
        self.toggle()

    def toggle(self):
        if not hasattr(self, "error"):
            return
        paid = self.commercial.currentData() == "brand_content"
        private = self.privacy.currentData() == "SELF_ONLY"
        for widget, key, enabled in (
            (self.commercial, "brand_content", not private),
            (self.privacy, "SELF_ONLY", not paid),
        ):
            idx = widget.findData(key)
            if idx >= 0:
                widget.model().item(idx).setEnabled(enabled)
                widget.setItemData(
                    idx,
                    "" if enabled else "Paid partnerships cannot be private.",
                    Qt.ToolTipRole,
                )
        branded = (
            f'<a style="color:#C1F675" href="{POLICY}bc-policy/en">Branded Content Policy</a> and '
            if paid
            else ""
        )
        self.terms.setText(
            f'By posting, you agree to TikTok’s {branded}<a style="color:#C1F675" href="{POLICY}music-usage-confirmation/en">Music Usage Confirmation</a>.'
        )
        ready = self.valid and bool(self.text.toPlainText().strip())
        last = self.index == self.count - 1
        self.next.setEnabled(ready and not last)
        warning = self.error
        if not warning and not ready:
            warning = "Enter a post caption."
        if not warning and paid and private:
            warning = "Paid partnerships cannot be private."
        if not warning and not last:
            warning = "Review each part with Next part. The publishing settings apply to the whole selection."
        if not warning and not self.privacy.currentData():
            warning = "Choose who can see the post before continuing."
        scheduled = self.timing.currentIndex() == 1
        self.when.setVisible(scheduled)
        self.zone.setVisible(scheduled)
        self.spacing.setVisible(scheduled and self.count > 1)
        if scheduled and self.when.dateTime().toSecsSinceEpoch() < time.time() + 60:
            warning = (
                "Choose a future time with at least one minute to spare after upload."
            )
        self.message.setText(
            warning
            or (
                "TikTok will show a paid partnership label."
                if paid
                else "TikTok will show a promotional label."
                if self.commercial.currentData() == "brand_organic"
                else "Upload now. Manage scheduled posts in Zernio."
                if scheduled
                else "Each part waits for the previous post to publish."
            )
        )
        self.message.setStyleSheet(
            "color:#FFB192;"
            if warning or self.commercial.currentData() != "none"
            else "color:#A0AEB5;"
        )
        self.agree.setEnabled(not warning)
        self.post.setText(
            f"{'Schedule' if scheduled else 'Post'} {self.count} part{'s' if self.count != 1 else ''} to TikTok"
        )
        self.post.setEnabled(not warning and self.agree.isChecked())

    def approve(self):
        self.toggle()
        if not self.post.isEnabled():
            return
        self.save_caption()
        self.approved = [self.clips[i] for i in range(self.count)]
        self.options = {
            "privacyLevel": self.privacy.currentData(),
            "commercialContentType": self.commercial.currentData(),
            **{k: v.isChecked() for k, v in self.toggles.items()},
            "contentPreviewConfirmed": True,
            "expressConsentGiven": True,
        }
        self.accept()


class DirectSession:
    def __init__(self, panel, alert, opener):
        self.panel = panel
        self.alert = alert
        self.opener = opener
        self.api = None
        self.account = None

    def setup(self):
        dialog = Connect(self.panel, self)
        accepted = dialog.exec()
        dialog.key.clear()
        dialog.api = None
        dialog.deleteLater()
        self.panel.connection_changed()
        return bool(accepted and self.account)

    def run(self):
        pane = self.panel
        start = pane.table.currentRow()
        if start < 0 or pane.first != start:
            return
        if not self.account and not self.setup():
            return
        api, account = self.api, self.account
        job, index = pane.items[start]
        store = pane.host.store
        try:
            if pending(job.parts[index]):
                run_task(
                    pane,
                    "Checking TikTok post",
                    lambda progress, stop: check_post(
                        api, account, store, job, index, progress, stop
                    ),
                )
                self.alert(
                    pane,
                    "Publication confirmed",
                    "Zernio reports this part as published on TikTok.",
                )
                return
            rows = []
            for j, i in pane.items[start:]:
                p = j.parts[i]
                if pending(p):
                    break
                if not p.get("posted"):
                    rows.append((j, i))
            limits = run_task(
                pane,
                "Checking TikTok settings",
                lambda progress, stop: api.limits(account),
            )
            review = Review(pane, account, limits, rows, self.opener)
            accepted = review.exec()
            clips, options = review.approved, review.options
            start_at = (
                review.when.dateTime().toSecsSinceEpoch()
                if review.timing.currentIndex()
                else None
            )
            interval = review.spacing.value()
            review.deleteLater()
            if not accepted or not clips:
                return
            count = run_task(
                pane,
                ("Scheduling for " if start_at else "Posting to ") + account.name,
                lambda progress, stop: publish(
                    api,
                    account,
                    store,
                    clips,
                    options,
                    progress,
                    stop,
                    start_at,
                    interval,
                ),
            )
            if start_at:
                self.alert(
                    pane,
                    "Schedule submitted",
                    f"Zernio accepted {count} part(s). Manage them in Zernio. Use Check status after publication.",
                )
                return
            self.alert(
                pane,
                "Publication confirmed",
                f"Zernio reports {count} published part{'s' if count != 1 else ''} on {account.name}.",
            )
        except StudioError as exc:
            self.alert(pane, "Posting paused", str(exc))
        finally:
            for j in pane.host.jobs:
                pane.host.update_row(j)
            pane.host.update_actions()
            pane.refresh()
