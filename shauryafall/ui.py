"""The pill, the arrow and the type box."""
import ctypes
import math
import time
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

INK, PAPER, MUTE = QColor(18, 20, 24, 244), QColor("#F4F1EA"), QColor("#9BA1AB")
HOT, WARM = QColor("#FF5A3C"), QColor("#FFB02E")
FLOAT = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
         | Qt.NoDropShadowWindowHint)


def font(px, bold=False):
    f = QFont("Segoe UI Variable Text")
    f.setPixelSize(px)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def hide_from_capture(widget):
    ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(widget.winId())), 0x11)


def arrow_path(s=1.0):
    p = QPainterPath()
    for i, (x, y) in enumerate([(0, 0), (0, 21), (5.6, 16.2), (9.4, 24.6), (13.2, 22.9), (9.5, 14.8), (16.8, 14.2)]):
        (p.lineTo if i else p.moveTo)(x * s, y * s)
    p.closeSubpath()
    return p


def paint_logo(p, x, y, size, t=0.0, alive=False):
    """An arrow in free fall, with its speed lines."""
    p.save()
    p.translate(x, y)
    k = size / 28
    for i, (lx, top, ln) in enumerate([(6, 1, 8), (12, -1, 7), (18, 2, 6)]):
        off = math.sin(t * 7 + i * 1.9) * 2.5 if alive else 0
        c = QColor(WARM)
        c.setAlpha(200 - i * 45)
        p.setPen(QPen(c, 2 * k, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx * k, (top + off) * k), QPointF(lx * k, (top + ln + off) * k))
    tri = QPainterPath()
    tri.moveTo(2 * k, 13 * k)
    for tx, ty in ((12, 17), (22, 13), (12, 29)):
        tri.lineTo(tx * k, ty * k)
    tri.closeSubpath()
    g = QLinearGradient(0, 12 * k, 0, 29 * k)
    g.setColorAt(0, WARM)
    g.setColorAt(1, HOT)
    p.setPen(QPen(g, 1.5 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(g)
    p.drawPath(tri)
    p.restore()


class Pill(QWidget):
    clicked = Signal()
    menu = Signal(object)
    answered = Signal(bool)
    H = 48

    def __init__(self):
        super().__init__(None, FLOAT)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.levels = deque([0.0] * 26, 26)
        self.w, self.h_ = 104.0, float(self.H)
        self.anchor = None      # bottom centre, moved by dragging
        self.grab_at = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.set("idle")
        self._tick()
        self.timer.start()
        self.show()
        hide_from_capture(self)

    def set(self, state, text="", detail=""):
        self.state, self.text, self.detail = state, text, detail
        size = min(430, QFontMetrics(font(14)).horizontalAdvance(text) + 6)
        self.want = {"idle": 104, "listening": 236}.get(state, 74 + size)
        if state == "confirm":
            self.want = max(470, min(540, 70 + size))
        self.want_h = 104 if state == "confirm" else self.H
        self.timer.setInterval(16)
        self.update()

    def level(self, v):
        self.levels.append(min(1.0, (v * 14) ** 0.7))

    def _tick(self):
        self.w += (self.want - self.w) * 0.24
        self.h_ += (self.want_h - self.h_) * 0.28
        if self.anchor is None:
            g = QGuiApplication.primaryScreen().availableGeometry()
            self.anchor = QPointF(g.center().x(), g.bottom() - 22)
        w, h = round(self.w), round(self.h_)
        x, y = round(self.anchor.x() - w / 2), round(self.anchor.y() - h)
        if (x, y, w, h) != (self.x(), self.y(), self.width(), self.height()):
            self.setGeometry(x, y, w, h)
        elif self.state == "idle":
            self.timer.setInterval(80)
        if self.state != "idle":
            self.update()

    def _buttons(self):
        w, y = self.width(), self.height() - 44
        return QRectF(w - 206, y, 90, 32), QRectF(w - 108, y, 92, 32)

    def paintEvent(self, _):
        p, t = QPainter(self), time.time()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 38), 1))
        p.setBrush(INK)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 23, 23)
        busy = self.state in ("thinking", "working")
        paint_logo(p, 17, 10, 26, t, busy or self.state == "listening")
        mid = self.H / 2
        if self.state in ("idle", "listening"):
            live = self.state == "listening"
            n = 26 if live else 7
            gap = (self.width() - 74) / (n - 1)
            for i in range(n):
                v = self.levels[i] if live else 0.0
                hh = 1 + v * 26
                p.setPen(QPen(HOT if v > 0.04 else MUTE, 3, Qt.SolidLine, Qt.RoundCap))
                x = 54 + i * gap
                p.drawLine(QPointF(x, mid - hh / 2), QPointF(x, mid + hh / 2))
            return
        p.setFont(font(14, self.state == "confirm"))
        p.setPen(WARM if self.state == "error" else PAPER)
        room = self.width() - 68
        s = p.fontMetrics().elidedText(self.text, Qt.ElideRight, int(room))
        if busy:
            p.setOpacity(0.78 + 0.22 * math.sin(t * 4))
        p.drawText(QRectF(52, 0, room, self.H), Qt.AlignVCenter, s)
        p.setOpacity(1)
        if self.state == "confirm":
            no, yes = self._buttons()
            p.setFont(font(12))
            p.setPen(MUTE)
            left = QRectF(20, no.y(), no.x() - 30, 32)
            p.drawText(left, Qt.AlignVCenter, p.fontMetrics().elidedText(self.detail, Qt.ElideRight, int(left.width())))
            for rect, label, bg, fg in ((no, "Cancel", QColor(255, 255, 255, 30), PAPER),
                                        (yes, "Allow", WARM, QColor("#181410"))):
                p.setPen(Qt.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(rect, 16, 16)
                p.setPen(fg)
                p.setFont(font(13, True))
                p.drawText(rect, Qt.AlignCenter, label)

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.menu.emit(e.globalPosition().toPoint())
        elif self.state == "confirm":
            no, yes = self._buttons()
            if yes.contains(e.position()) or no.contains(e.position()):
                self.answered.emit(yes.contains(e.position()))
        else:
            self.grab_at = (e.globalPosition(), QPointF(self.anchor), False)

    def mouseMoveEvent(self, e):
        if self.grab_at:
            start, a, moved = self.grab_at
            d = e.globalPosition() - start
            if moved or d.manhattanLength() > 6:
                self.grab_at = (start, a, True)
                self.anchor = a + d
                self.timer.setInterval(16)

    def mouseReleaseEvent(self, _):
        grab, self.grab_at = self.grab_at, None
        if grab and not grab[2]:
            self.clicked.emit()


class Arrow(QWidget):
    """A second pointer that is not your mouse. Clicks pass through it."""
    PAD = 26

    def __init__(self):
        super().__init__(None, FLOAT | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label, self.ring, self.pos_ = "", 0.0, None
        self.a = self.b = QPointF()
        self.t0, self.quiet = 0.0, 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self._tick)

    def fly(self, px, py, label, home):
        scr = QGuiApplication.primaryScreen()
        dpr, g = scr.devicePixelRatio(), scr.geometry()
        self.a = self.pos_ if self.isVisible() and self.pos_ else QPointF(home)
        self.b = QPointF(g.x() + px / dpr, g.y() + py / dpr)
        self.label, self.t0, self.ring = label[:48], time.time(), 0.0
        self.quiet = self.t0 + 6
        self.resize(self.PAD * 2 + 50 + QFontMetrics(font(13, True)).horizontalAdvance(self.label), 96)
        self._tick()
        if not self.isVisible():
            self.show()
            hide_from_capture(self)
        self.raise_()
        self.timer.start()

    def ping(self):
        self.ring = time.time()

    def _tick(self):
        now = time.time()
        e = 1 - (1 - min(1.0, (now - self.t0) / 0.38)) ** 3
        d = self.b - self.a
        lift = math.sin(math.pi * e) * min(70, math.hypot(d.x(), d.y()) * 0.14)
        self.pos_ = QPointF(self.a.x() + d.x() * e, self.a.y() + d.y() * e - lift)
        self.move(round(self.pos_.x()) - self.PAD, round(self.pos_.y()) - self.PAD)
        self.update()
        if now > self.quiet:
            self.timer.stop()
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.PAD, self.PAD)
        age = time.time() - self.ring
        if self.ring and age < 0.5:
            c = QColor(HOT)
            c.setAlpha(int(230 * (1 - age / 0.5)))
            p.setPen(QPen(c, 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(0, 0), 5 + age * 38, 5 + age * 38)
        g = QLinearGradient(0, 0, 10, 26)
        g.setColorAt(0, WARM)
        g.setColorAt(1, HOT)
        p.setPen(QPen(QColor("white"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(g)
        p.drawPath(arrow_path(1.15))
        if self.label:
            f = font(13, True)
            r = QRectF(20, 24, QFontMetrics(f).horizontalAdvance(self.label) + 24, 27)
            p.setPen(Qt.NoPen)
            p.setBrush(INK)
            p.drawRoundedRect(r, 13, 13)
            p.setPen(PAPER)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, self.label)


class AskBox(QLineEdit):
    """Type instead of talking."""
    sent = Signal(str)

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setPlaceholderText("What should I do?")
        self.setFont(font(15))
        self.setStyleSheet("QLineEdit{background:#121418;color:#F4F1EA;border:1px solid #FFB02E;"
                           "border-radius:22px;padding:0 20px;selection-background-color:#FF5A3C}")
        self.resize(460, 46)
        self.returnPressed.connect(self._go)
        self.back = 0

    def open_at(self, pill):
        self.back = ctypes.windll.user32.GetForegroundWindow()
        self.clear()
        self.move(pill.geometry().center().x() - 230, pill.y() - 58)
        self.show()
        self.activateWindow()
        self.setFocus()

    def _close(self):
        self.hide()
        ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(self.back))

    def _go(self):
        t = self.text().strip()
        self._close()
        if t:
            self.sent.emit(t)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._close()
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.PopupFocusReason:
            self.hide()
