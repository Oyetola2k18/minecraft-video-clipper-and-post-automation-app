"""Desktop styling, procedural sample image and framing preview."""

from __future__ import annotations

import math
import random
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.rules import heading
from minecraft_studio.settings import ASSETS

MINT = "#C1F675"


GREY = "#9CABB1"


INK = "#112018"


LIGHT = "#F4F6F7"


PATHS = {
    "file": "M3 6h13v12H3z M16 10l5-3v10l-5-3z",
    "link": "M10 13a5 5 0 0 0 7 .5l3-3a5 5 0 0 0-7-7l-2 2 M14 11a5 5 0 0 0-7-.5l-3 3a5 5 0 0 0 7 7l2-2",
    "folder": "M3 5h7l2 2h9v12H3z M3 10h18",
    "add": "M5 12h14 M12 5v14",
    "play": "M6 4l13 8-13 8z",
    "pause": "M8 5v14 M16 5v14",
    "copy": "M9 9h11v12H9z M5 16H3V3h12v2",
    "external": "M14 3h7v7 M21 3L11 13 M17 13v7H4V7h7",
    "remove": "M6 6l12 12 M18 6L6 18",
    "done": "M4 12l5 5L20 6",
    "info": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 11v5M12 8v.1",
    "export": "M12 15V3 M7 8l5-5 5 5 M4 14v6h16v-6",
    "queue": "M4 5h16 M4 12h16 M4 19h10",
    "layers": "M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
    "edit": "M4 16L17 3l4 4L8 20l-5 1z M14 6l4 4",
    "retry": "M4 4v6h6 M4 10a8 8 0 1 1 2 8",
    "status": "M2 12h5l3-8 4 16 3-8h5",
    "post": "M4 8h16v13H4z M8 8V4h8v4 M9 14l2 2 4-4",
    "filter": "M3 7h4m4 0h10 M3 17h10m4 0h4 M7 5h4v4H7z M13 15h4v4h-4z",
}


STYLE = """
QWidget {color:#F1F4F5; font-family:Inter; font-size:13px;}
QMainWindow, QDialog, QMessageBox {background:#111417;}
QLabel {background:transparent; border:none;}
QFrame#panel {background:#191E22; border:1px solid #2D353A; border-radius:15px;}
QFrame#bar {background:#15191C;border:none; border-top:1px solid #2A3136;}
QFrame#top {background:#15191C; border-bottom:1px solid #2A3136;}
QFrame#rule {background:#30373C; max-height:1px;min-height:1px;border:none;}
QLabel#brand {font-size:18px;font-weight:700;color:#F5F7F8;}
QLabel#title {font-size:17px;font-weight:700; color:#F5F7F8;}
QLabel#big {font-size:21px;font-weight:700;}
QLabel#field {font-size:12px;color:#C5CFD3;font-weight:700;}
QLabel#muted {font-size:12px;color:#A0AEB5;}
QLabel#small {font-size:11px;color:#A0AEB5;}
QLabel#good {font-size:12px;color:#C1F675;font-weight:700;}
QLabel#count {font-size:11px;color:#CED9DE;background:#2B3339;font-weight:700;border-radius:8px;padding:3px 8px;}
QLabel#warn {font-size:12px;color:#FFB192;}
QPushButton {border:1px solid #39434A;border-radius:8px;padding:8px 13px;
             background:#242B30;font-weight:700;font-size:12px;color:#EFF3F5;}
QPushButton:hover {background:#30393F; border-color:#586771;}
QPushButton:pressed {background:#1C2227;}
QPushButton:disabled {color:#77868E; background:#1D2226; border-color:#2C3439;}
QPushButton#action {color:#152213;background:#C1F675;border:1px solid #C1F675;padding:10px 20px; font-size:13px;}
QPushButton#action:hover {background:#D5FF98;}
QPushButton#action:pressed {background:#A9DC63;}
QPushButton#action:disabled {color:#819085;background:#334333;border-color:#3C4A3D;}
QPushButton#ghost {background:transparent; border:1px solid transparent; color:#ACBBC1; padding:6px 9px; font-size:12px;}
QPushButton#ghost:hover {color:#FFFFFF; background:#283035;}
QPushButton#ghost:disabled {color:#667177;}
QPushButton#apply {background:transparent; border:none; padding:0; color:#B3E985; font-size:11px;}
QPushButton#apply:disabled {color:#72817B;}
QPushButton#tab {background:transparent; color:#AAB7BE; border:0; border-radius:8px; padding:9px 16px; font-size:13px;}
QPushButton#tab:hover {color:white;}
QPushButton#tab:checked {color:#C1F675; background:#283425;}
QPushButton#seg {background:#20262B; border:1px solid #333C42; border-radius:7px; padding:7px 11px; font-size:12px;color:#ACB9C0;}
QPushButton#seg:checked {background:#2D3931; color:#C1F675;border:1px solid #60834A;}
QPushButton#seg:hover {border-color:#6F837C;}
QPushButton#seg:disabled {color:#778188;}
QPushButton#seg:disabled:checked {color:#A7BC9F; border-color:#526653;}
QComboBox {background:#20282D;color:#F0F5F6;border:1px solid #39454A;border-radius:7px;padding:7px 9px;}
QComboBox:hover, QComboBox:focus {border-color:#90BA62;}
QComboBox QAbstractItemView {background:#21292E;color:white;selection-background-color:#425B34;selection-color:#ECFFE0;padding:4px;outline:0;}
QComboBox:disabled, QCheckBox:disabled {color:#78868E;}
QCheckBox {spacing:7px;font-size:12px;}
QCheckBox::indicator {width:15px;height:15px;}
QLineEdit, QPlainTextEdit {border:1px solid #384146;border-radius:8px;background:#111518;
                         color:white; padding:9px 11px;selection-background-color:#496834;}
QLineEdit:focus, QPlainTextEdit:focus {border-color:#B1E870;}
QLineEdit:disabled {color:#ABB7BE; border-color:#2C3539; background:#14191D;}
QLineEdit#gold {color:#FFF249;}
QLineEdit#empty {border-color:#E89A76;}
QListWidget {background:transparent; border:0; outline:0;}
QListWidget::item {border:1px solid transparent; border-radius:9px; margin:1px 1px 3px 0; background:#20262B;}
QListWidget::item:selected {background:#29352A;border:1px solid #65834E;}
QListWidget::item:hover:!selected {background:#293137;}
QScrollBar:vertical {background:transparent;width:7px; margin:0;}
QScrollBar::handle:vertical {background:#414D55; border-radius:3px; min-height:20px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0px;}
QScrollBar::sub-page:vertical,QScrollBar::add-page:vertical {background:transparent;}
QProgressBar {background:#303A40; border:none; border-radius:3px;max-height:6px; min-height:6px;}
QProgressBar::chunk {background:#C1F675;border-radius:3px;}
QToolTip {color:white; background:#232B31; border:1px solid #40505B; padding:5px;}
"""


def setup_app(app):
    for font in ("Inter-Regular.ttf", "Inter-Bold.ttf", "StudioDisplay.ttf"):
        QFontDatabase.addApplicationFont(str(ASSETS / font))
    app.setStyle("Fusion")
    app.setFont(QFont("Inter", 10))
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(ASSETS / "brand.png")))


@lru_cache(64)
def icon(key, color=LIGHT, size=18):
    svg = f'<svg width="24" height="24" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def button(text, key=None, style="", call=None):
    b = QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    if key:
        b.setIcon(
            icon(
                key,
                INK
                if style == "action"
                else GREY
                if style in ("ghost", "tab")
                else LIGHT,
            )
        )
        b.setIconSize(QSize(17, 17))
    if call:
        b.clicked.connect(call)
    return b


def label(text, style=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    return w


def frame(name="panel"):
    w = QFrame()
    w.setObjectName(name)
    return w


def layout(parent=None, vertical=False, margin=0, space=10):
    box = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    box.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    box.setSpacing(space)
    return box


def swatch(code):
    mark = label("")
    mark.setFixedSize(9, 9)
    mark.setStyleSheet(f"background:{code};border-radius:3px;")
    return mark


class Elided(QLabel):
    def __init__(self, text="", style=""):
        super().__init__()
        self.setObjectName(style)
        self.setTextFormat(Qt.PlainText)
        self.setMinimumWidth(15)
        self.setSizePolicy(
            self.sizePolicy().Policy.Ignored, self.sizePolicy().Policy.Preferred
        )
        self.setFull(text)

    def setFull(self, value):
        self.value = value
        self.setToolTip(value)
        self.fit()

    def fit(self):
        self.setText(
            self.fontMetrics().elidedText(self.value, Qt.ElideMiddle, self.width() - 2)
        )

    def resizeEvent(self, event):
        self.fit()
        super().resizeEvent(event)


@lru_cache(1)
def sample():
    """Draw a small, original pixel landscape for the empty preview."""
    w, h = 224, 126
    im = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(im)
    rand = random.Random(7)

    def rect(x, y, ww, hh, c):
        p.fillRect(int(x), int(y), int(ww), int(hh), QColor(c))

    sky = QLinearGradient(0, 0, 0, 81)
    for t, c in [
        (0, "#51439e"),
        (0.26, "#a56dd1"),
        (0.56, "#ff9a93"),
        (0.83, "#ffd28f"),
        (1, "#ff9965"),
    ]:
        sky.setColorAt(t, QColor(c))
    p.fillRect(im.rect(), sky)
    for _ in range(33):
        rect(rand.randrange(w), rand.randrange(0, 34), 1, 1, "#fce3bf")
    for _ in range(47):
        x, y = rand.randrange(-15, w), rand.randrange(10, 55)
        rect(
            x,
            y,
            rand.randrange(4, 32),
            rand.randrange(1, 3),
            "#55ffcec8" if y < 38 else "#90ffd198",
        )
    for y in range(-14, 15):
        r = round(math.sqrt(14**2 - y * y))
        rect(137 - r, 47 + y, r * 2 + 1, 1, "#FFF4B1" if y < 6 else "#FFDF86")
    for height, offset, c, face in [
        (56, 9, "#a75e9a", "#d881a1"),
        (68, 7, "#704480", "#965794"),
        (81, 4, "#443374", "#664287"),
    ]:
        for x in range(0, w, 2):
            peak = (
                10 * math.sin(x * 0.047 + offset)
                + 4 * math.sin(x * 0.105)
                + 2 * math.sin(x * 0.22 + height)
            )
            y = min(
                90,
                round(
                    height
                    + peak
                    + rand.uniform(-1, 1)
                    + 11 * math.exp(-(((x - 136) / 39) ** 2))
                ),
            )
            rect(x, y, 2, 96 - y, c)
            if x < 122 and (x + 4) % 12 < 6:
                rect(x, y, 2, rand.randrange(1, 6), face)
    lake = QLinearGradient(0, 83, 0, h)
    lake.setColorAt(0, QColor("#fd997b"))
    lake.setColorAt(0.26, QColor("#b570a0"))
    lake.setColorAt(1, QColor("#413a84"))
    p.fillRect(0, 83, w, 47, lake)
    for _ in range(230):
        x, y = rand.randrange(w), rand.randrange(83, h)
        rect(
            x,
            y,
            rand.randrange(2, 14),
            1,
            "#FFCE84" if abs(x - 136) < rand.randrange(5, 29) else "#738057ac",
        )

    def pine(x, y, hgt, c):
        rect(x - 1, y - hgt, 2, hgt, c)
        for t in range(4):
            yy = y - hgt + t * hgt // 6
            for j in range(1, hgt // 4 + 2, 2):
                rr = 1 + int(j * t / 10 + j * 0.28)
                rect(x - rr, yy + j, 2 * rr + 1, 2, c)

    for side in [1, -1]:
        for x in range(0, 83, 2):
            xx = x if side == 1 else w - 1 - x
            y = 84 + int(6 * math.cos(x * 0.08) + x / 13)
            pine(xx, y, rand.randrange(6, 17), "#332B5A")
            rect(xx - 1, y, 3, max(1, 92 - y), "#332B5A")
        for x in range(0, 82 if side == 1 else 62, 3):
            xx = x if side == 1 else w - 1 - x
            y = int(82 + x * 0.46 + 6 * math.sin(x * 0.13 + side))
            rect(xx - 2, y, 6, 130 - y, "#191F3F")
            rect(xx - 2, y, 5, 2, "#2a3850")
            if rand.random() < 0.32:
                pine(xx, y + 2, rand.randrange(13, 42), "#182241")
    for x, y, hh in [
        (12, 97, 72),
        (35, 99, 45),
        (47, 99, 32),
        (184, 105, 59),
        (218, 101, 82),
        (200, 94, 49),
    ]:
        pine(x, y, hh, "#101931")
    for x in range(0, 105, 4):
        y = int(102 + 8 * math.sin(x / 17) + x / 5)
        rect(x, y, 4, 130 - y, "#11172E")
        rect(x, y, 4, 2, "#254447")
        if rand.random() < 0.22:
            rect(x + 1, y - 2, 2, 2, "#d88e95")
    p.end()
    return im


def background(crop):
    pic = QImage(360, 640, QImage.Format_RGB32)
    p = QPainter(pic)
    src = sample()
    bg = src.scaled(12, 22, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    bg = bg.copy((bg.width() - 12) // 2, (bg.height() - 22) // 2, 12, 22)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(pic.rect(), bg)
    p.fillRect(pic.rect(), QColor(10, 15, 28, 49))
    p.setRenderHint(QPainter.SmoothPixmapTransform, False)
    if crop:
        s = src.copy(28, 0, 168, 126)
        p.drawImage(0, 185, s.scaled(360, 270))
    else:
        p.drawImage(0, 219, src.scaled(360, 202))
    p.end()
    return pic


class Preview(QWidget):
    """A 9:16 live guide with a true FFmpeg first frame for local media."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(160, 265)
        self.job = None
        self.after = False
        self.thumb = None
        self.count = 0
        self.backgrounds = {v: background(v) for v in (False, True)}

    def set_source(self, job):
        self.job = job
        self.thumb = None
        self.count = 0
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        factor = min(self.width() / 1080, self.height() / 1920)
        p.translate(
            (self.width() - 1080 * factor) / 2, (self.height() - 1920 * factor) / 2
        )
        p.scale(factor, factor)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, 1080, 1920), 48, 48)
        p.setClipPath(path)
        j = self.job
        crop = j.crop if j else False
        p.drawImage(QRectF(0, 0, 1080, 1920), self.thumb or self.backgrounds[crop])

        def lettering(value, size, colour, center):
            f = QFont("Studio Display")
            f.setPixelSize(size)
            shape = QPainterPath()
            shape.addText(QPointF(0, 0), f, value)
            bounds = shape.boundingRect()
            shape.setFillRule(Qt.WindingFill)
            shape.translate(540 - bounds.center().x(), center - bounds.center().y())
            p.strokePath(
                shape,
                QPen(QColor("#0A0B0D"), 18, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin),
            )
            p.fillPath(shape, QColor(colour))

        if not self.after:
            try:
                lines = (
                    heading(j.first, j.second)
                    if j
                    else heading("MINECRAFT BUT,", "DROPS ARE WEAPONS...")
                )
            except StudioError:
                lines = []
            for i, (s, size) in enumerate(lines):
                lettering(
                    s,
                    size,
                    "#FFF642" if i else "#FFFFFF",
                    (494 if crop else 551) - 100 * (len(lines) - 1 - i),
                )
        total = (j.total or self.count) if j else 3
        if total > 1:
            lettering(f"PART 1/{total}", 74, "#FFF642", 1552 if crop else 1480)
        p.setClipping(False)
        p.strokePath(path, QPen(QColor(234, 248, 255, 50), 4))
        p.end()
