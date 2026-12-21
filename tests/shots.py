"""Draw every pill state and the arrow into one picture, without using the screen.
Run: python -m tests.shots out.png"""
import math
import sys
import time

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from shauryafall.chat import Chat
from shauryafall.ui import Arrow, Pill

app = QApplication([])
pill, arrow = Pill(), Arrow()
pill.timer.stop()
sheet = QPixmap(1080, 560)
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
arrow.resize(420, 280)
arrow.pos_ = QPointF()
arrow.trail.extend(QPointF(-7.0 * k, 3.5 * k) for k in range(13, -1, -1))
arrow.render(p, QPoint(270, 150))
pill.set("idle")
pill.on = True
pill.timer.stop()
pill.w = pill.want
pill.resize(round(pill.w), 48)
pill.render(p, QPoint(200, 20))
chat = Chat()
for i in range(70):         # also checks that old messages are dropped
    chat.add(f"old {i}", "it")
assert chat.count == 60
for m in (("Hey, how are you?", "you"), ("Good! Tell me what to do.", "it"),
          ("YouTube kholo aur lo-fi music chalao", "you"),
          ("Lo-fi music is playing on YouTube. <b>This stays plain text</b> and a longer answer wraps onto more lines.", "it"),
          ("Close the tab", "you"), ("I could not find that tab.", "bad")):
    chat.add(*m)
chat.setAttribute(Qt.WA_DontShowOnScreen)
chat.show()
for _ in range(20):
    app.processEvents()
    time.sleep(0.01)
chat.render(p, QPoint(640, 30))
p.end()
sheet.save(sys.argv[1])
