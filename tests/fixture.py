"""A small window to test on: a name box, a password box, a Greet button and a Send button."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
win, out = QWidget(), Path(sys.argv[1])
win.setWindowTitle("Fall Fixture")
name, pw, res = QLineEdit(), QLineEdit(), QLabel("Nothing yet")
name.setAccessibleName("Name")
pw.setAccessibleName("Password")
pw.setEchoMode(QLineEdit.Password)
pw.setText("hunter2")
box = QVBoxLayout(win)


def done(t):
    res.setText(t)
    out.write_text(t, "utf-8")


box.addWidget(name)
box.addWidget(pw)
for label, fn in (("Greet", lambda: done("Hello " + name.text())), ("Send", lambda: done("SENT"))):
    b = QPushButton(label)
    b.clicked.connect(fn)
    box.addWidget(b)
box.addWidget(res)
win.resize(520, 360)
win.setWindowFlag(Qt.WindowStaysOnTopHint)
win.show()
win.raise_()
win.activateWindow()
app.exec()
