"""OutlawBot launcher. Runs bot.py with no window, restarts it if it stops, and puts an icon in the
system tray (by the clock). Right-click the icon: Open log / Restart bot / Quit.
Double-click this file (or a shortcut to it) to start. Output goes to bot.log."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
LOG = HERE / "bot.log"
CREATE_NO_WINDOW = 0x08000000

stop = threading.Event()
proc = None
lock = threading.Lock()


def python_exe():
    # pythonw.exe has no console; fall back to the current interpreter.
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe")) if exe.name.lower() == "pythonw.exe" else str(exe)


def run_forever():
    global proc
    while not stop.is_set():
        with open(LOG, "ab") as log:
            log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] starting bot\n".encode())
            log.flush()
            with lock:
                proc = subprocess.Popen(
                    [python_exe(), "-u", "bot.py"], cwd=HERE, stdout=log, stderr=log,
                    creationflags=CREATE_NO_WINDOW,
                )
            proc.wait()
        if stop.wait(10):   # waits 10 seconds, then loops to restart
            break


def make_icon():
    # OutlawBot: a gold "O" on the guild's dark navy.
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, 62, 62), fill=(17, 22, 38, 255), outline=(217, 169, 79, 255), width=3)
    d.ellipse((17, 15, 47, 49), outline=(242, 194, 97, 255), width=7)
    return img


def open_log(icon, item):
    os.startfile(LOG)


def restart(icon, item):
    with lock:
        if proc and proc.poll() is None:
            proc.terminate()   # the loop starts it again


def quit_app(icon, item):
    stop.set()
    with lock:
        if proc and proc.poll() is None:
            proc.terminate()
    icon.stop()


threading.Thread(target=run_forever, daemon=True).start()
pystray.Icon(
    "outlawbot", make_icon(), "OutlawBot (running)",
    menu=pystray.Menu(
        pystray.MenuItem("Open log", open_log),
        pystray.MenuItem("Restart bot", restart),
        pystray.MenuItem("Quit", quit_app),
    ),
).run()
