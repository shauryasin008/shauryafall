"""The first-start window: paste an NVIDIA key, and the app does the rest.
`python -m shauryafall.setup` only saves a key and changes no other setting."""
import sys
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .brain import find_claude
from .codex import find_codex
from .nvidia import KEY_PAGE, check_key, save_key
from .ui import font, paint_logo

PRIVACY = ("While it works, pictures of your main screen, button names and your words (as text) go to NVIDIA. "
           "This is NVIDIA's free trial service, so close anything private first. "
           "Your voice recording stays on this PC. Press Esc twice to stop at any time.")


class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(46, 50)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        paint_logo(p, 4, 4, 42)


class Setup(QDialog):
    checked = Signal(str, object)

    def __init__(self, check=check_key, save=save_key):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.check, self.save, self.engine = check, save, None
        self.setWindowTitle("Set up Shaurya Fall")
        self.setFixedWidth(500)
        self.setStyleSheet(
            "QDialog{background:#15171C} QLabel{color:#F4F1EA} QLabel#soft{color:#9BA1AB}"
            "QLineEdit{background:#24272E;color:#F4F1EA;border:1px solid #4A505A;border-radius:10px;padding:0 14px}"
            "QLineEdit:focus{border-color:#FFB02E}"
            "QPushButton{border-radius:10px;padding:0 18px;min-height:42px;background:#2A2E36;color:#F4F1EA}"
            "QPushButton:hover{background:#363B45} QPushButton:focus{border:1px solid #FFB02E}"
            "QPushButton#go{background:#FFB02E;color:#181410} QPushButton#go:hover{background:#FFC04D}"
            "QPushButton#go:disabled{background:#4A4334;color:#9BA1AB}"
            "QPushButton#link{background:transparent;color:#9BA1AB;min-height:28px;text-decoration:underline}")
        box = QVBoxLayout(self)
        box.setContentsMargins(30, 26, 30, 24)
        box.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(Logo())
        head.addWidget(self._text("Talk to your PC, and it does the work", 20, True), 1)
        box.addLayout(head)
        box.addSpacing(4)
        box.addWidget(self._text("1.  Get a free key from NVIDIA. Sign in, then choose Generate API Key.", 14))
        get = QPushButton("Open the NVIDIA key page")
        get.setFont(font(14))
        get.setAutoDefault(False)
        get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KEY_PAGE)))
        box.addWidget(get)
        box.addSpacing(4)
        box.addWidget(self._text("2.  Paste the key here. It starts with nvapi-", 14))
        self.key = QLineEdit(placeholderText="nvapi-...")
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setFont(font(14))
        self.key.setFixedHeight(42)
        self.key.textChanged.connect(lambda t: self.go.setEnabled(len(t.strip()) > 10))
        box.addWidget(self.key)
        self.note = self._text(PRIVACY, 12, soft=True)
        box.addWidget(self.note)
        self.go = QPushButton("Agree and start", objectName="go")
        self.go.setFont(font(14, True))
        self.go.setEnabled(False)
        self.go.setDefault(True)
        self.go.clicked.connect(self._go)
        box.addWidget(self.go)
        self.checked.connect(self._checked)

    @staticmethod
    def _text(s, px, bold=False, soft=False):
        q = QLabel(s, objectName="soft" if soft else "")
        q.setFont(font(px, bold))
        q.setWordWrap(True)
        return q

    def _go(self):
        key = self.key.text().strip()
        self.go.setEnabled(False)
        self.go.setText("Checking the key...")
        threading.Thread(target=lambda: self.checked.emit(key, self.check(key)), daemon=True).start()

    def _checked(self, key, problem):
        if problem:
            self.go.setText("Try again")
            self.go.setEnabled(True)
            self.note.setText(problem)
            self.note.setStyleSheet("color:#FFB02E")
            return
        self.save(key)
        self.engine = "nvidia"
        self.accept()


class Pick(QDialog):
    """The first question of all: Claude, or NVIDIA's free key?"""

    def __init__(self, has_claude):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.engine = None
        self.setWindowTitle("Set up Shaurya Fall")
        self.setFixedWidth(500)
        self.setStyleSheet(
            "QDialog{background:#15171C} QLabel{color:#F4F1EA} QLabel#soft{color:#9BA1AB}"
            "QPushButton{border-radius:10px;padding:0 18px;min-height:46px;background:#2A2E36;color:#F4F1EA}"
            "QPushButton:hover{background:#363B45} QPushButton:focus{border:1px solid #FFB02E}"
            "QPushButton:disabled{color:#6B717B}")
        box = QVBoxLayout(self)
        box.setContentsMargins(30, 26, 30, 24)
        box.setSpacing(12)
        box.addWidget(Setup._text("Which AI should do the work?", 20, True))
        claude = QPushButton("Claude (my Claude plan)")
        claude.setEnabled(has_claude)
        chatgpt = QPushButton("ChatGPT (my ChatGPT plan, through Codex)")
        chatgpt.setEnabled(bool(find_codex()))
        nvidia = QPushButton("NVIDIA (free API key)")
        for button, name in ((claude, "claude"), (chatgpt, "chatgpt"), (nvidia, "nvidia")):
            button.setFont(font(14, True))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=0, n=name: self._pick(n))
            box.addWidget(button)
        box.addWidget(Setup._text(
            "Claude uses your plan's limits. NVIDIA is free but slower and makes more mistakes."
            + ("" if has_claude else " To use Claude, install Claude Code and sign in first."), 12, soft=True))

    def _pick(self, engine):
        self.engine = engine
        self.accept()


def choose(settings):
    """Which engine to use. Asks until it has an answer; returns None when a window is closed."""
    if settings["engine"]:
        return settings["engine"]
    pick = Pick(bool(find_claude()))
    if not pick.exec():
        return None
    if pick.engine == "nvidia":
        if not Setup().exec():
            return None
        settings.put("consent", True)  # that window said what is sent and where
    settings.put("engine", pick.engine)
    return pick.engine


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ok = Setup().exec()
    print("key saved" if ok else "closed without a key")
