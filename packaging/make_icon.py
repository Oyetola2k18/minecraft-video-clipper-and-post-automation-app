"""Generate the geometric desktop icon from primitives for all supported Windows sizes."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF

out = []
sizes = [16, 24, 32, 48, 64, 128, 256]
for n in sizes:
    im = QImage(n, n, QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(n / 64, n / 64)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#C1F675"))
    p.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)

    def poly(c, pts, p=p):
        p.setBrush(QColor(c))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))

    poly("#152420", [(12, 20), (31, 10), (51, 20), (51, 43), (31, 54), (12, 43)])
    poly("#6b9e49", [(15, 21), (31, 13), (47, 21), (31, 29)])
    poly("#3A5941", [(15, 24), (29, 32), (29, 49), (15, 41)])
    poly("#C1F675", [(35, 31), (47, 35), (35, 44)])
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    im.save(buf, "PNG")
    out.append(bytes(buf.data()))
path = Path(__file__).resolve().parent
(path.parent / "src" / "minecraft_studio" / "assets" / "brand.png").write_bytes(out[-1])
header = struct.pack("<HHH", 0, 1, len(out))
offset = 6 + 16 * len(out)
for n, b in zip(sizes, out, strict=True):
    header += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), offset)
    offset += len(b)
(path / "studio.ico").write_bytes(header + b"".join(out))
