"""The pill and the arrow."""
import ctypes
import math
import time
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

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
    p.moveTo(0, 0)
    p.lineTo(7.4 * s, 20.5 * s)
    p.quadTo(8.6 * s, 22.6 * s, 9.9 * s, 20.4 * s)
    p.lineTo(12.6 * s, 13.6 * s)
    p.quadTo(12.9 * s, 12.9 * s, 13.6 * s, 12.6 * s)
    p.lineTo(20.4 * s, 9.9 * s)
    p.quadTo(22.6 * s, 8.6 * s, 20.5 * s, 7.4 * s)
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
    mic = Signal()
    H = 48

    def __init__(self):
        super().__init__(None, FLOAT)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.levels = deque([0.0] * 26, 26)
        self.on = False         # always listening
        self.w, self.h_ = 152.0, float(self.H)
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
        size = min(700 if state in ("done", "error") else 430, QFontMetrics(font(14)).horizontalAdvance(text) + 6)
        self.want = {"idle": 152, "listening": 236}.get(state, 116 + size)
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
            self.timer.setInterval(33 if self.on else 80)
        if self.state != "idle" or self.on:
            self.update()

    def _mic_rect(self):
        """Where the microphone button is, or None while it is hidden."""
        return None if self.state in ("confirm", "listening") else QRectF(self.width() - 42, 8, 32, 32)

    def _paint_mic(self, p, t):
        r = self._mic_rect()
        if not r:
            return
        c = r.center()
        if self.on:
            halo = QColor(HOT)
            halo.setAlpha(int(70 + 40 * math.sin(t * 3)))
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(c, 18, 18)
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, WARM)
            g.setColorAt(1, HOT)
            p.setBrush(g)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 26))
        p.drawEllipse(c, 15, 15)
        ink = QColor("#181410") if self.on else MUTE
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(c.x() - 3, c.y() - 8.5, 6, 10.5), 3, 3)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 1.7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(c.x() - 5.8, c.y() - 6.3, 11.6, 11.6), 180 * 16, 180 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 5.6), QPointF(c.x(), c.y() + 8.4))
        if not self.on:
            p.drawLine(QPointF(c.x() - 7, c.y() - 7.5), QPointF(c.x() + 7, c.y() + 7.5))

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
        self._paint_mic(p, t)
        mid = self.H / 2
        if self.state in ("idle", "listening"):
            live = self.state == "listening"
            n = 26 if live else 7
            gap = (self.width() - (74 if live else 118)) / (n - 1)
            for i in range(n):
                v = self.levels[i if live else i + 19] if live or self.on else 0.0
                hh = 1 + v * 26
                p.setPen(QPen(HOT if v > 0.04 else MUTE, 3, Qt.SolidLine, Qt.RoundCap))
                x = 54 + i * gap
                p.drawLine(QPointF(x, mid - hh / 2), QPointF(x, mid + hh / 2))
            return
        p.setFont(font(14, self.state == "confirm"))
        p.setPen(WARM if self.state == "error" else PAPER)
        room = self.width() - (68 if self.state == "confirm" else 104)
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
        elif (r := self._mic_rect()) and r.contains(e.position()):
            self.mic.emit()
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
    PAD = 70                # room for the glow and the trail
    SIZE = 0.82             # a small pointer, about the size of the real one

    def __init__(self):
        super().__init__(None, FLOAT | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label, self.ring, self.pos_ = "", 0.0, None
        self.a = self.b = QPointF()
        self.t0, self.quiet = 0.0, 0.0
        self.trail = deque(maxlen=12)
        self.stay = False       # with the mic on it waits on screen instead of leaving
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self._tick)

    def fly(self, px, py, label, home):
        scr = QGuiApplication.primaryScreen()
        dpr, g = scr.devicePixelRatio(), scr.geometry()
        self.a = self.pos_ if self.isVisible() and self.pos_ else QPointF(home)
        self.b = QPointF(min(max(g.x() + px / dpr, g.x() + 2), g.right() - 20),   # never off the screen
                         min(max(g.y() + py / dpr, g.y() + 2), g.bottom() - 20))
        self.label, self.t0, self.ring = label[:48], time.time(), 0.0
        self.quiet = self.t0 + 90       # stays for the whole task; rest() sends it away
        self.resize(self.PAD * 2 + 40 + QFontMetrics(font(11, True)).horizontalAdvance(self.label), self.PAD * 2 + 44)
        self._tick()
        if not self.isVisible():
            self.show()
            hide_from_capture(self)
        self.raise_()
        self.timer.start()

    def begin(self, home):
        """Step out of the pill when a task starts."""
        if not self.isVisible():
            dpr, g = QGuiApplication.primaryScreen().devicePixelRatio(), QGuiApplication.primaryScreen().geometry()
            y = home.y() - 80 if home.y() - g.y() > 140 else home.y() + 60   # below the pill when it is at the top
            self.fly((home.x() + 70 - g.x()) * dpr, (y - g.y()) * dpr, "", home)

    def rest(self, after=1.2):
        self.quiet = time.time() + after
        if self.isVisible() and not self.timer.isActive():
            self.timer.start()          # a parked arrow must wake up to leave

    def ping(self):
        self.ring = time.time()

    def _tick(self):
        now = time.time()
        e = 1 - (1 - min(1.0, (now - self.t0) / 0.38)) ** 3
        d = self.b - self.a
        lift = math.sin(math.pi * e) * min(70, math.hypot(d.x(), d.y()) * 0.14)
        self.pos_ = QPointF(self.a.x() + d.x() * e, self.a.y() + d.y() * e - lift)
        self.trail.append(QPointF(self.pos_))
        self.move(round(self.pos_.x()) - self.PAD, round(self.pos_.y()) - self.PAD)
        self.update()
        if now > self.quiet:
            self.timer.stop()
            if self.stay:               # park where it is, without a label, until the next step
                self.label = ""
                self.update()
            else:
                self.hide()

    def paintEvent(self, _):
        p, now = QPainter(self), time.time()
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.PAD, self.PAD)
        here = self.pos_ or QPointF()
        # A comet trail that fades behind it while it flies.
        pts = [q - here for q in self.trail]
        for i in range(1, len(pts)):
            a, b, k = pts[i - 1], pts[i], i / len(pts)
            if (b - a).manhattanLength() > 0.5 and a.manhattanLength() < self.PAD:
                c = QColor(WARM)
                c.setAlpha(int(150 * k * k))
                p.setPen(QPen(c, 1 + 5 * k, Qt.SolidLine, Qt.FlatCap))
                p.drawLine(a + QPointF(4, 4), b + QPointF(4, 4))
        glow = QRadialGradient(QPointF(6, 7), 17)
        c = QColor(HOT)
        c.setAlpha(int(60 + 20 * math.sin(now * 3.2)) if self.timer.isActive() else 45)
        glow.setColorAt(0, c)
        glow.setColorAt(1, QColor(255, 90, 60, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(6, 7), 17, 17)
        age = now - self.ring
        press = 1.0
        if self.ring and age < 0.55:        # a click: two rings and a small squeeze
            press = 1 - 0.2 * max(0.0, 1 - age / 0.18)
            p.setBrush(Qt.NoBrush)
            for d in (0, 0.12):
                if age > d:
                    k = (age - d) / 0.45
                    c = QColor(HOT if d else WARM)
                    c.setAlpha(max(0, int(235 * (1 - k))))
                    p.setPen(QPen(c, 2))
                    p.drawEllipse(QPointF(0, 0), 3 + k * 16, 3 + k * 16)
        p.save()
        p.scale(press, press)
        shape = arrow_path(self.SIZE)
        for off, alpha in ((2.2, 26), (1.3, 40)):
            p.save()
            p.translate(0, off)
            p.setPen(QPen(QColor(0, 0, 0, alpha), 4.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawPath(shape)
            p.restore()
        p.setPen(QPen(QColor("white"), 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("white"))
        p.drawPath(shape)
        g = QLinearGradient(0, 0, 13, 16)
        g.setColorAt(0, QColor("#FFC04D"))
        g.setColorAt(0.55, HOT)
        g.setColorAt(1, QColor("#F0325A"))
        p.setPen(QPen(g, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(g)
        p.drawPath(shape)
        p.restore()
        if self.label:
            f = font(11, True)
            r = QRectF(17, 19, QFontMetrics(f).horizontalAdvance(self.label) + 20, 23)
            path = QPainterPath()
            path.addRoundedRect(r, 11, 11)
            corner = QPainterPath()         # square off the corner next to the arrow
            corner.addRoundedRect(QRectF(r.x(), r.y(), 12, 12), 3, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(INK)
            p.drawPath(path.united(corner))
            p.setPen(PAPER)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, self.label)
