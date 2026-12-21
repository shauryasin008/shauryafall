"""Draw every pill state and the arrow into one picture, without using the screen.
Run: python -m tests.shots out.png"""
import math
import sys
import time

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from shauryafall.ui import Arrow, Pill

app = QApplication([])
pill, arrow = Pill(), Arrow()
pill.timer.stop()
sheet = QPixmap(640, 560)
sheet.fill(QColor("#7FA3B5"))
p, y = QPainter(sheet), 20
for i in range(26):
    pill.level(0.05 * abs(math.sin(i * 0.7)) * (i / 26))
for state in (("idle",), ("listening",), ("thinking", "Open YouTube and find lo-fi music"),
              ("confirm", "Press Send", "Needs your OK: send in WhatsApp"),
              ("done", "Done. The music is playing."), ("error", "I didn't catch that. Try again.")):
    pill.set(*state)
    pill.timer.stop()
    pill.w, pill.h_ = pill.want, pill.want_h
    pill.resize(round(pill.w), round(pill.h_))
    pill.render(p, QPoint(20, y))
    y += pill.height() + 14
arrow.label, arrow.ring = "Open the Files tab", time.time() - 0.2
arrow.resize(260, 96)
arrow.pos_ = QPointF()
arrow.render(p, QPoint(360, 40))
p.end()
sheet.save(sys.argv[1])
