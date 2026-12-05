from __future__ import annotations

import fcntl
import json
import os
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .icon import guitar_icon
from .ui import TunerWindow

ORGANIZATION_NAME = "BlackMamba RECORDS"
ORGANIZATION_DOMAIN = "blackmamba.records"
APPLICATION_NAME = "BlackMamba Tuner"
RUNTIME = Path(__file__).resolve().parents[2] / "runtime"


class ResidentWindow(TunerWindow):
    def closeEvent(self, event) -> None:
        self.hide()
        event.ignore()


def main() -> int:
    resident = "--daemon" in sys.argv
    RUNTIME.mkdir(exist_ok=True)
    lock = (RUNTIME / "instance.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        (RUNTIME / "show-request").touch()
        return 0

    app = QApplication(sys.argv)
    app.setOrganizationName(ORGANIZATION_NAME)
    app.setOrganizationDomain(ORGANIZATION_DOMAIN)
    app.setApplicationName(APPLICATION_NAME)
    app.setQuitOnLastWindowClosed(not resident)
    app.setWindowIcon(guitar_icon())
    window = ResidentWindow() if resident else TunerWindow()

    def show_window() -> None:
        window.showNormal()
        window.raise_()
        window.activateWindow()

    def cleanup() -> None:
        window.stop_reference()
        window.stop_tuner()
        window.intelligence_worker.stop()
        (RUNTIME / "status.json").write_text(json.dumps({"running": False}))

    app.aboutToQuit.connect(cleanup)
    tray = QSystemTrayIcon(guitar_icon(template=True), app)
    tray.setToolTip("BlackMamba · Afinador")
    menu = QMenu()
    menu.addAction("Mostrar afinador", show_window)
    menu.addAction("Escuchar", window.start_tuner)
    menu.addAction("Pausar micrófono", window.stop_tuner)
    menu.addSeparator()
    menu.addAction("Salir", app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: show_window()
                           if reason == QSystemTrayIcon.Trigger else None)
    if resident:
        tray.show()

    signal.signal(signal.SIGTERM, lambda *_: app.quit())

    def heartbeat() -> None:
        quit_request = RUNTIME / "quit-request"
        if quit_request.exists():
            quit_request.unlink(missing_ok=True)
            app.quit()
            return
        request = RUNTIME / "show-request"
        if request.exists():
            request.unlink(missing_ok=True)
            show_window()
        state = {
            "running": True,
            "pid": os.getpid(),
            "microphone_active": window.audio.running,
            "audio_samples": int(window.audio.snapshot().size),
            "status": window.status_label.text(),
            "intelligence_active": window.intelligence_worker.isRunning(),
        }
        temporary = RUNTIME / "status.tmp"
        temporary.write_text(json.dumps(state, ensure_ascii=False))
        temporary.replace(RUNTIME / "status.json")

    timer = QTimer(app)
    timer.timeout.connect(heartbeat)
    timer.start(1000)
    show_window()
    if "--guitar" in sys.argv:
        window.theme_combo.setCurrentIndex(window.theme_combo.findData("guitar"))
    if resident:
        QTimer.singleShot(300, window.start_tuner)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
