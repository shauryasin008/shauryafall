"""The chat window above the pill: what you said, what it answered, and a box to type in."""
import ctypes

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .ui import INK, font, hide_from_capture

u32 = ctypes.windll.user32
KEEP = 60


class Chat(QWidget):
    sent = Signal(str)
    W, H = 420, 400

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowTitle("Shaurya Fall chat")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(
            "QScrollArea,#inner{background:transparent;border:0}"
            "QScrollBar:vertical{background:transparent;width:6px}"
            "QScrollBar::handle:vertical{background:#4A505A;border-radius:3px;min-height:24px}"
            "QScrollBar::add-line,QScrollBar::sub-line{height:0}"
            "QScrollBar::add-page,QScrollBar::sub-page{background:transparent}"
            "QLabel{color:#F4F1EA;background:#2A2E36;border-radius:14px;padding:8px 13px}"
            "QLabel[who='you']{background:#FFB02E;color:#181410}"
            "QLabel[who='bad']{color:#FFB02E}"
            "QLineEdit{background:#24272E;color:#F4F1EA;border:1px solid #4A505A;border-radius:20px;"
            "padding:0 16px;selection-background-color:#FF5A3C}"
            "QLineEdit:focus{border-color:#FFB02E}")
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        inner = QWidget(objectName="inner")
        self.rows = QVBoxLayout(inner)
        self.rows.setContentsMargins(0, 0, 6, 0)
        self.rows.setSpacing(8)
        self.rows.addStretch(1)
        self.scroll.setWidget(inner)
        bar = self.scroll.verticalScrollBar()
        bar.rangeChanged.connect(lambda _, top: bar.setValue(top))
        self.input = QLineEdit(placeholderText="What should I do?")
        self.input.setFont(font(14))
        self.input.setFixedHeight(40)
        self.input.returnPressed.connect(self._go)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(12)
        box.addWidget(self.scroll, 1)
        box.addWidget(self.input)
        self.resize(self.W, self.H)
        self.back, self.count = None, 0
        self.away = QTimer(self)
        self.away.setSingleShot(True)
        self.away.timeout.connect(self._fade)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 38), 1))
        p.setBrush(INK)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 24, 24)

    def add(self, text, who):
        """who is "you", "it" or "bad". Plain text only, so a reply cannot inject markup or links."""
        b = QLabel()
        b.setTextFormat(Qt.PlainText)
        b.setText(text)
        b.setProperty("who", who)
        b.setFont(font(14))
        b.setWordWrap(True)
        b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b.ensurePolished()
        wide = b.fontMetrics().horizontalAdvance(max(text.split("\n"), key=len)) + 42
        b.setFixedWidth(min(320, max(48, wide)))
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        if who == "you":
            row.addStretch(1)
        row.addWidget(b)
        if who != "you":
            row.addStretch(1)
        self.rows.addLayout(row)
        self.count += 1
        if self.count > KEEP:           # drop the oldest message (index 0 is the stretch)
            old = self.rows.takeAt(1).layout()
            while old.count():
                if w := old.takeAt(0).widget():
                    w.deleteLater()
            old.deleteLater()
            self.count -= 1

    def clear(self):
        while self.count:
            old = self.rows.takeAt(1).layout()
            while old.count():
                if w := old.takeAt(0).widget():
                    w.deleteLater()
            old.deleteLater()
            self.count -= 1

    def _place(self, pill):
        g = pill.screen().availableGeometry()
        x = pill.geometry().center().x() - self.W // 2
        y = pill.y() - self.H - 10
        if y < g.top():
            y = pill.geometry().bottom() + 10
        self.move(max(g.left() + 8, min(x, g.right() - self.W - 8)), max(g.top() + 8, min(y, g.bottom() - self.H - 8)))

    def _up(self, pill):
        self._place(pill)
        self.show()
        hide_from_capture(self)
        self.raise_()

    def open_at(self, pill):
        """Open to type in. Remembers the window you were in, so the task runs there."""
        self.away.stop()
        if not self.isActiveWindow():
            self.back = u32.GetForegroundWindow()
        self._up(pill)
        self.activateWindow()
        self.input.setFocus()

    def toggle(self, pill):
        if self.isVisible() and self.isActiveWindow():
            self.close_()
        else:
            self.open_at(pill)

    def peek(self, pill, ms):
        """Show a reply for a while without taking the keyboard."""
        if not self.isVisible():
            self._up(pill)
        self.away.start(ms)

    def _fade(self):
        if self.underMouse() or self.isActiveWindow():
            self.away.start(3000)
        else:
            self.hide()

    def close_(self):
        self.away.stop()
        mine = self.isActiveWindow()
        self.hide()
        if mine and self.back:
            u32.SetForegroundWindow(ctypes.c_void_p(self.back))

    def _go(self):
        t = self.input.text().strip()
        if t:
            self.input.clear()
            self.close_()               # out of the way, so it never covers what Claude must click
            self.sent.emit(t)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_()
        else:
            super().keyPressEvent(e)
