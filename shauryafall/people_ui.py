"""The People window: each person once, with their name on every app."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import private
from .ui import font

COLS = ("Who", *private.APPS, "Other apps", "Also called", "Private")
TIP = ("Write the name exactly as it shows in that app's chat list. Leave a box empty if they are not there. "
       "Kept encrypted on this PC; Claude is told these names so it can open the right chat. Anything about a Private person is "
       "written only in their chat, never in Notepad or the log.")


class People(QDialog):
    def __init__(self, on_saved=lambda: None):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.on_saved = on_saved
        self.setWindowTitle("People - Shaurya Fall")
        self.resize(1040, 560)
        self.setStyleSheet(
            "QDialog{background:#15171C} QLabel{color:#F4F1EA} QLabel#soft{color:#9BA1AB}"
            "QTableWidget,QPlainTextEdit{background:#24272E;color:#F4F1EA;border:1px solid #4A505A;border-radius:8px;gridline-color:#3A3F48}"
            "QTableWidget::item:selected{background:#4A4334} QHeaderView::section{background:#15171C;color:#9BA1AB;border:0;padding:6px}"
            "QLineEdit{background:#2A2E36;color:#F4F1EA} QCheckBox{color:#F4F1EA;margin-left:18px}"
            "QPushButton{border-radius:10px;padding:0 18px;min-height:38px;background:#2A2E36;color:#F4F1EA}"
            "QPushButton:hover{background:#363B45} QPushButton#go{background:#FFB02E;color:#181410} QPushButton#go:hover{background:#FFC04D}")
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.setSpacing(10)
        head = QLabel("Your people")
        head.setFont(font(20, True))
        tip = QLabel(TIP)
        tip.setObjectName("soft")
        tip.setWordWrap(True)
        tip.setFont(font(13))
        box.addWidget(head)
        box.addWidget(tip)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(len(COLS) - 1, QHeaderView.ResizeToContents)
        self.table.setFont(font(14))
        box.addWidget(self.table, 1)
        note = QLabel("Anything else it should know (optional)")
        note.setObjectName("soft")
        box.addWidget(note)
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(70)
        self.notes.setFont(font(13))
        box.addWidget(self.notes)
        row = QHBoxLayout()
        for label, fn in (("Add a person", lambda: self._add({"who": ""})), ("Remove selected", self._remove)):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        cancel, ok = QPushButton("Cancel"), QPushButton("Save")
        ok.setObjectName("go")
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(ok)
        box.addLayout(row)
        data = private.load()
        for r in data["rows"] or [{"who": w, "private": p} for w, p in private.START]:
            self._add(r)
        self.notes.setPlainText(data["notes"])

    def _add(self, r):
        t, i = self.table, self.table.rowCount()
        t.insertRow(i)
        cells = [r.get("who", ""), *(r.get("apps", {}).get(a, "") for a in private.APPS), r.get("other", ""), r.get("also", "")]
        for c, v in enumerate(cells):
            t.setItem(i, c, QTableWidgetItem(v))
        hold = QWidget()
        lay = QHBoxLayout(hold)
        lay.setContentsMargins(0, 0, 0, 0)
        check = QCheckBox()
        check.setChecked(bool(r.get("private")))
        lay.addWidget(check)
        t.setCellWidget(i, len(COLS) - 1, hold)
        if not r.get("who"):
            t.editItem(t.item(i, 0))

    def _remove(self):
        for i in sorted({x.row() for x in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(i)

    def rows(self):
        t, out = self.table, []
        for i in range(t.rowCount()):
            text = [(t.item(i, c).text() if t.item(i, c) else "").strip() for c in range(len(COLS) - 1)]
            out.append({"who": text[0], "apps": dict(zip(private.APPS, text[1:4])), "other": text[4], "also": text[5],
                        "private": t.cellWidget(i, len(COLS) - 1).findChild(QCheckBox).isChecked()})
        return out

    def _save(self):
        private.save({"rows": self.rows(), "notes": self.notes.toPlainText().strip()})
        self.on_saved()
        self.accept()
