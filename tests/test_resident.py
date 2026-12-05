import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from blackmamba_tuner.app import ResidentWindow


def test_resident_keeps_workers_when_window_closes(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = ResidentWindow()
    monkeypatch.setattr(window.audio, "start", lambda: None)
    window.show()
    window.start_tuner()
    loop = QEventLoop()
    QTimer.singleShot(100, loop.quit)
    loop.exec()
    window.close()
    assert not window.isVisible()
    assert window.worker is not None and window.worker.isRunning()
    assert window.intelligence_worker.isRunning()
    window.stop_tuner()
    window.intelligence_worker.stop()
    app.processEvents()
