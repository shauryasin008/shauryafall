"""Make "Shaurya Fall.exe", put it in your user folder and add a Desktop shortcut.
Run: python build.py [--no-install | --install-only]"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
WORK = Path(tempfile.gettempdir()) / "shauryafall-build"   # outside OneDrive, it is large
APP = Path.home() / "ShauryaFall"
NAME = "Shaurya Fall"


def icon(path):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter

    from shauryafall.ui import INK, paint_logo
    q = QGuiApplication([])  # noqa: F841
    img = QImage(256, 256, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(INK)
    p.drawRoundedRect(4, 4, 248, 248, 60, 60)
    paint_logo(p, 54, 34, 172)
    p.end()
    img.save(str(path.with_suffix(".png")))
    Image.open(path.with_suffix(".png")).save(path, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


def main():
    if "--install-only" not in sys.argv:
        WORK.mkdir(exist_ok=True)
        icon(WORK / "icon.ico")
        subprocess.run([
            sys.executable, "-m", "PyInstaller", str(ROOT / "app.py"), "--name", NAME, "--windowed", "--noconfirm",
            "--log-level", "WARN", "--icon", str(WORK / "icon.ico"), "--paths", str(ROOT),
            "--distpath", str(WORK / "dist"), "--workpath", str(WORK / "work"), "--specpath", str(WORK),
            "--collect-data", "faster_whisper", "--collect-all", "kaldi_native_fbank", "--collect-binaries", "ctranslate2", "--copy-metadata", "mcp",
            "--hidden-import", "PySide6.QtTextToSpeech", "--exclude-module", "tkinter"], check=True)
    built = WORK / "dist" / NAME
    print("built", built)
    if "--no-install" in sys.argv:
        return
    if APP.exists():
        if not (APP / f"{NAME}.exe").exists():
            sys.exit(f"{APP} holds something else. Move it, then run this again.")
        shutil.rmtree(APP)
    shutil.copytree(built, APP)
    env = {**os.environ, "FALL_EXE": str(APP / f"{NAME}.exe"), "FALL_NAME": NAME}
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell)."
                    "CreateShortcut((Join-Path $d ($env:FALL_NAME+'.lnk'))); $s.TargetPath=$env:FALL_EXE; "
                    "$s.WorkingDirectory=(Split-Path $env:FALL_EXE); $s.Description='Talk to your PC'; $s.Save()"],
                   env=env, check=True)
    print("installed", APP, "and a Desktop shortcut")


if __name__ == "__main__":
    main()
