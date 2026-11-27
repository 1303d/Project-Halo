# Draws Halo's app icon (a glass pill on a dark tile) and saves halo.ico for the Halo.exe build.
import os, sys
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QLinearGradient, QPen

app = QGuiApplication(sys.argv)
S = 256
img = QImage(S, S, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)

bg = QLinearGradient(0, 0, S, S)
bg.setColorAt(0, QColor("#1d2b64"))
bg.setColorAt(0.55, QColor("#5b3a8e"))
bg.setColorAt(1, QColor("#c0587e"))
p.setPen(Qt.NoPen)
p.setBrush(bg)
p.drawRoundedRect(QRectF(8, 8, S - 16, S - 16), 56, 56)

pill = QRectF(40, 92, S - 80, 72)  # the notch
p.setBrush(QColor(16, 16, 22, 200))
p.setPen(QPen(QColor(255, 255, 255, 170), 4))
p.drawRoundedRect(pill, 36, 36)
p.setPen(Qt.NoPen)
sheen = QLinearGradient(0, pill.top(), 0, pill.bottom())
sheen.setColorAt(0, QColor(255, 255, 255, 70))
sheen.setColorAt(0.6, QColor(255, 255, 255, 0))
p.setBrush(sheen)
p.drawRoundedRect(pill.adjusted(4, 4, -4, -4), 32, 32)
p.setBrush(QColor("#ff6a3d"))
p.drawRoundedRect(QRectF(64, 108, 40, 40), 10, 10)  # cover art
p.setBrush(QColor("#c9a8ff"))
for i, h in enumerate((22, 40, 30, 46, 26)):  # visualizer bars
    p.drawRoundedRect(QRectF(150 + i * 13, 128 - h / 2, 7, h), 3.5, 3.5)
p.end()

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "halo.ico")
print("saved" if img.save(out, "ICO") else "FAILED", out)
