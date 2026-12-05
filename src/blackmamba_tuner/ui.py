from __future__ import annotations

from collections import deque
from queue import Empty, Full, Queue
from time import monotonic

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QPointF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .audio import AudioInput
from .intelligence import MusicalGuidance, MusicalIntelligence
from .music import frequency_to_note
from .pitch import GuitarPitchEngine, PitchEngine, PitchResult
from .reference import (
    SAMPLE_RATE,
    STRINGS,
    STRINGS_BY_MIDI,
    GuitarString,
    bake_reference_tones,
    compare_waveforms,
)
from .settings import SettingsStore
from .themes import THEMES, Theme, build_stylesheet, get_theme


class CentsMeter(QWidget):
    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self._cents: float | None = None
        self.string_color: str | None = None
        self._theme = theme
        self.setMinimumHeight(100)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_cents(self, cents: float | None) -> None:
        self._cents = None if cents is None else max(-50.0, min(50.0, cents))
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect().adjusted(24, 24, -24, -24)
        center_x = rect.center().x()
        baseline = rect.bottom() - 12
        half_width = rect.width() / 2

        painter.setPen(QPen(QColor(self._theme.border), 2))
        painter.drawLine(rect.left(), baseline, rect.right(), baseline)

        painter.setPen(QPen(QColor(self._theme.muted), 2))
        for cents in (-50, -25, 0, 25, 50):
            x = center_x + (cents / 50.0) * half_width
            tick_height = 26 if cents == 0 else 14
            painter.drawLine(int(x), baseline - tick_height, int(x), baseline + 4)
            painter.drawText(int(x - 14), baseline + 24, 28, 20, Qt.AlignCenter, str(cents))

        if self._cents is None:
            return

        x = center_x + (self._cents / 50.0) * half_width
        in_tune = abs(self._cents) <= 3.0
        needle_color = self.string_color or (self._theme.in_tune if in_tune else self._theme.warning)
        painter.setPen(QPen(QColor(needle_color), 5, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(int(x), rect.top(), int(x), baseline - 8)


class WaveformView(QWidget):
    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.theme = theme
        self.waves: tuple[np.ndarray, np.ndarray] | None = None
        self.color: str | None = None
        self.setMinimumHeight(68)
        self.setAccessibleName("Comparación de la onda del micrófono y la referencia")

    def set_waves(self, waves: tuple[np.ndarray, np.ndarray] | None, color=None) -> None:
        self.waves = waves
        self.color = color
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area = self.rect().adjusted(8, 6, -8, -6)
        painter.setPen(QPen(QColor(self.theme.border)))
        painter.setBrush(QColor(self.theme.surface))
        painter.drawRoundedRect(area, 6, 6)
        center = area.center().y()
        painter.drawLine(area.left(), center, area.right(), center)
        if self.waves is None:
            return
        for wave, color, style in (
            (self.waves[0], self.color or self.theme.accent, Qt.SolidLine),
            (self.waves[1], self.theme.text, Qt.DashLine),
        ):
            painter.setPen(QPen(QColor(color), 1.6, style))
            points = [
                QPointF(x, center - float(value) * area.height() * 0.41)
                for x, value in zip(np.linspace(area.left() + 4, area.right() - 4, wave.size), wave)
            ]
            painter.drawPolyline(QPolygonF(points))


class StringButton(QPushButton):
    def __init__(self, string: GuitarString) -> None:
        super().__init__()
        self.string = string
        self.fretboard = False
        self.highlighted = False
        self.setAccessibleName(f"Reproducir cuerda {string.number}, {string.note}")
        self.setToolTip(f"{string.frequency:.2f} Hz")
        self.setMinimumHeight(33)

    def display(self, fretboard: bool, highlighted: bool) -> None:
        self.fretboard = fretboard
        self.highlighted = highlighted
        self.setText("" if fretboard else self.string.note)
        background = "#302016" if fretboard else "#171717"
        if highlighted:
            background = "#654631" if fretboard else "#303030"
        self.setStyleSheet(
            f"QPushButton {{color: {self.string.color}; background: {background};"
            " padding: 3px 6px; border-radius: 4px; font-weight: bold;}"
            f"QPushButton:hover, QPushButton:focus {{border-color: {self.string.color};}}"
        )
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.fretboard:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor(self.string.color)
        painter.setPen(color)
        painter.drawText(12, 0, 75, self.height(), Qt.AlignVCenter,
                         f"{self.string.number}   {self.string.note}")
        start, end = 88, self.width() - 18
        for fret in range(7):
            x = round(start + (end - start) * fret / 6)
            painter.setPen(QColor("#BE9872") if fret == 0 else QColor("#75553E"))
            painter.drawLine(x, 2, x, self.height() - 2)
        color.setAlpha(255 if self.highlighted or self.underMouse() else 145)
        width = 0.8 + 0.33 * self.string.number
        painter.setPen(QPen(color, width))
        painter.drawLine(start, self.height() // 2, end, self.height() // 2)


class PitchWorker(QThread):
    detected = Signal(object, object)
    opened = Signal()
    failed = Signal(str)

    def __init__(self, audio: AudioInput, engine: PitchEngine) -> None:
        super().__init__()
        self.audio = audio
        self.engine = engine

    def run(self) -> None:
        try:
            self.audio.start()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return
        self.opened.emit()
        while not self.isInterruptionRequested():
            try:
                samples = self.audio.snapshot()
                result = self.engine.detect(samples, self.audio.sample_rate)
                self.detected.emit(result, samples if result.voiced else None)
            except Exception as exc:  # noqa: BLE001 - worker must keep the UI alive
                self.failed.emit(str(exc))

            if self.isInterruptionRequested():
                break
            self.msleep(24)

    def stop(self) -> None:
        # Never let Python/Qt destroy a live QThread. The first librosa/Numba
        # analysis can take longer than a fixed timeout while JIT warms up.
        self.requestInterruption()
        self.wait()


class IntelligenceWorker(QThread):
    """Best-effort analysis that can never back up the audio/DSP path."""

    guided = Signal(object)
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.engine = MusicalIntelligence()
        self._latest: Queue[tuple[int, float]] = Queue(maxsize=1)

    def submit(self, midi: int, confidence: float) -> None:
        try:
            self._latest.put_nowait((midi, confidence))
        except Full:
            try:
                self._latest.get_nowait()
            except Empty:
                pass
            try:
                self._latest.put_nowait((midi, confidence))
            except Full:
                pass

    def run(self) -> None:
        while not self.isInterruptionRequested():
            try:
                midi, confidence = self._latest.get(timeout=0.1)
            except Empty:
                continue
            try:
                guidance = self.engine.observe(midi, confidence)
                if guidance is not None:
                    self.guided.emit(guidance)
            except Exception as exc:  # noqa: BLE001 - experimental engines are isolated here
                self.failed.emit(str(exc))

    def stop(self) -> None:
        self.requestInterruption()
        self.wait()


class TunerWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BlackMamba Tuner")
        self.resize(680, 580)

        self.settings = SettingsStore()
        self.theme = get_theme(self.settings.theme_key)
        self.audio = AudioInput()
        self.engine = GuitarPitchEngine()
        self.reference_tones = bake_reference_tones()
        self.reference_stream = None
        self.reference_midi: int | None = None
        self.reference_tail_until = 0.0
        self.active_midi: int | None = None
        self.worker: PitchWorker | None = None
        self.intelligence_worker = IntelligenceWorker()
        self.intelligence_worker.guided.connect(self.on_guidance)
        self.intelligence_worker.failed.connect(self._on_intelligence_error)
        self.intelligence_worker.start()
        self._cents_history: deque[float] = deque(maxlen=3)
        self._last_midi: int | None = None
        self._last_valid_at = 0.0

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(32, 24, 32, 28)
        layout.setSpacing(10)

        header = QHBoxLayout()
        brand_label = QLabel("BLACKMAMBA TUNER")
        brand_label.setFont(QFont("Arial", 14, QFont.Bold))
        header.addWidget(brand_label)
        header.addStretch(1)

        theme_label = QLabel("Theme")
        theme_label.setObjectName("mutedLabel")
        header.addWidget(theme_label)

        self.theme_combo = QComboBox()
        for key, theme in THEMES.items():
            self.theme_combo.addItem(theme.name, key)
        current_index = self.theme_combo.findData(self.theme.key)
        self.theme_combo.setCurrentIndex(max(0, current_index))
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        header.addWidget(self.theme_combo)

        self.note_label = QLabel("—")
        self.note_label.setAlignment(Qt.AlignCenter)
        self.note_label.setFont(QFont("Arial", 62, QFont.Bold))

        self.frequency_label = QLabel("Play a string")
        self.frequency_label.setAlignment(Qt.AlignCenter)
        self.frequency_label.setFont(QFont("Arial", 18))

        self.cents_label = QLabel("0.0 cents")
        self.cents_label.setAlignment(Qt.AlignCenter)

        self.meter = CentsMeter(self.theme)
        self.waveform = WaveformView(self.theme)
        self.waveform_legend = QLabel("Onda  ·  Micrófono (continua)   /   Referencia (discontinua)")
        self.waveform_legend.setObjectName("mutedLabel")
        self.waveform_legend.setAlignment(Qt.AlignCenter)
        self.string_layout = QHBoxLayout()
        self.string_buttons = {}
        for string in STRINGS:
            button = StringButton(string)
            button.clicked.connect(lambda checked=False, midi=string.midi: self.play_reference(midi))
            self.string_buttons[string.midi] = button
            self.string_layout.addWidget(button, 1)

        confidence_row = QHBoxLayout()
        confidence_label = QLabel("Confidence")
        confidence_label.setObjectName("mutedLabel")
        confidence_row.addWidget(confidence_label)
        self.confidence = QProgressBar()
        self.confidence.setRange(0, 100)
        self.confidence.setValue(0)
        self.confidence.setTextVisible(True)
        confidence_row.addWidget(self.confidence, 1)

        self.status_label = QLabel("Stopped")
        self.status_label.setObjectName("mutedLabel")
        self.status_label.setAlignment(Qt.AlignCenter)

        self.guidance_label = QLabel("AI musical context warming up…")
        self.guidance_label.setObjectName("mutedLabel")
        self.guidance_label.setAlignment(Qt.AlignCenter)
        self.guidance_label.setWordWrap(True)

        self.toggle_button = QPushButton("Start tuner")
        self.toggle_button.setObjectName("primaryButton")
        self.toggle_button.setMinimumHeight(48)
        self.toggle_button.clicked.connect(self.toggle)

        layout.addLayout(header)
        layout.addWidget(self.note_label)
        layout.addWidget(self.frequency_label)
        layout.addWidget(self.cents_label)
        layout.addWidget(self.meter)
        layout.addWidget(self.waveform_legend)
        layout.addWidget(self.waveform)
        layout.addLayout(self.string_layout)
        layout.addLayout(confidence_row)
        layout.addWidget(self.status_label)
        layout.addWidget(self.guidance_label)
        layout.addWidget(self.toggle_button)

        self.setCentralWidget(root)
        self._apply_theme(self.theme)

    def _apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(build_stylesheet(theme))
        self.meter.set_theme(theme)
        self.waveform.theme = theme
        self.waveform.update()
        fretboard = theme.key == "guitar"
        self.string_layout.setDirection(
            QHBoxLayout.Direction.TopToBottom if fretboard else QHBoxLayout.Direction.LeftToRight
        )
        self.string_layout.setSpacing(2 if fretboard else 8)
        self._show_string(self.active_midi)

    def _show_string(self, midi: int | None) -> None:
        self.active_midi = midi
        string = STRINGS_BY_MIDI.get(midi)
        color = string.color if string else self.theme.text
        self.note_label.setStyleSheet(f"color: {color};")
        self.meter.string_color = string.color if string else None
        self.meter.update()
        for value, button in self.string_buttons.items():
            button.display(self.theme.key == "guitar", value == midi)

    def _clear_pitch(self) -> None:
        self._cents_history.clear()
        self._last_midi = None
        self._show_string(None)
        self.note_label.setText("—")
        self.frequency_label.setText("Play a string")
        self.cents_label.setText("— cents")
        self.confidence.setValue(0)
        self.meter.set_cents(None)
        self.waveform.set_waves(None)

    def play_reference(self, midi: int) -> None:
        string = STRINGS_BY_MIDI[midi]
        try:
            sd.play(self.reference_tones[midi], SAMPLE_RATE)
            self.reference_stream = sd.get_stream()
        except (sd.PortAudioError, ValueError) as exc:
            self.reference_stream = None
            self.status_label.setText(f"Error de salida de audio: {exc}")
            return
        schedule_finish = self.reference_midi is None
        self.reference_midi = midi
        self.reference_tail_until = monotonic() + len(self.reference_tones[midi]) / SAMPLE_RATE + 0.30
        self._clear_pitch()
        self._show_string(midi)
        self.note_label.setText(string.note)
        self.frequency_label.setText(f"Referencia · {string.frequency:.2f} Hz")
        self.status_label.setText(f"Reproduciendo cuerda {string.number}")
        if schedule_finish:
            QTimer.singleShot(50, self._finish_reference)

    def stop_reference(self) -> None:
        if self.reference_stream is not None:
            sd.stop()
        self.reference_stream = None
        self.reference_midi = None

    def _finish_reference(self) -> None:
        if self.reference_midi is None:
            return
        if monotonic() < self.reference_tail_until or (
            self.reference_stream is not None and self.reference_stream.active
        ):
            QTimer.singleShot(50, self._finish_reference)
            return
        self.stop_reference()
        self._clear_pitch()
        self.status_label.setText("Listening…" if self.worker is not None else "Stopped")

    def _on_theme_changed(self) -> None:
        key = str(self.theme_combo.currentData())
        self.settings.theme_key = key
        self._apply_theme(get_theme(key))

    def toggle(self) -> None:
        if self.worker is None:
            self.start_tuner()
        else:
            self.stop_tuner()

    @staticmethod
    def _friendly_audio_error(exc: Exception) -> str:
        message = str(exc)
        lowered = message.lower()
        if "permission" in lowered or "not permitted" in lowered:
            return "Microphone permission required — grant it once in macOS Privacy & Security"
        return f"Audio error: {message}"

    def start_tuner(self) -> None:
        if self.worker is not None:
            return

        self.status_label.setText("Opening microphone…")
        worker = PitchWorker(self.audio, self.engine)
        worker.opened.connect(self._on_audio_opened)
        worker.detected.connect(self.on_pitch)
        worker.failed.connect(self._on_worker_error)
        self.worker = worker
        worker.start()
        self.toggle_button.setText("Stop tuner")

    def _on_audio_opened(self) -> None:
        if self.worker is not None:
            self.status_label.setText("Listening…")

    def stop_tuner(self) -> None:
        worker = self.worker
        if worker is not None:
            worker.stop()
            self.worker = None

        self.audio.stop()
        if self.reference_midi is None:
            self._clear_pitch()
        self.status_label.setText("Stopped")
        self.toggle_button.setText("Start tuner")

    def _on_worker_error(self, message: str) -> None:
        self.status_label.setText(f"DSP error: {message}")

    def on_pitch(self, result: PitchResult, samples: np.ndarray | None = None) -> None:
        if self.worker is None or self.reference_midi is not None:
            return
        reading = (
            frequency_to_note(result.frequency_hz)
            if result.voiced and result.frequency_hz is not None
            else None
        )
        self.confidence.setValue(round(result.confidence * 100))
        now = monotonic()
        acquiring = reading is not None and reading.midi != self._last_midi
        if reading is None or (acquiring and result.rms < 0.0025):
            self.meter.set_cents(None)
            self.waveform.set_waves(None)
            self.cents_label.setText("— cents")
            if self._last_midi is not None and now - self._last_valid_at < 0.22:
                self.frequency_label.setText("Señal débil")
                self.status_label.setText("Siguiendo el decaimiento…")
                return
            if self._last_midi is not None:
                self._clear_pitch()
            self.status_label.setText("Listening…")
            return

        self._last_valid_at = now
        if reading.midi != self._last_midi:
            self._cents_history.clear()
            self._last_midi = reading.midi
            self._show_string(reading.midi)
        self.intelligence_worker.submit(reading.midi, result.confidence)
        self._cents_history.append(reading.cents)
        smoothed_cents = float(np.median(self._cents_history))

        self.note_label.setText(reading.label)
        self.frequency_label.setText(
            f"{result.frequency_hz:.2f} Hz  •  target {reading.target_hz:.2f} Hz"
        )
        self.cents_label.setText(f"{smoothed_cents:+.1f} cents")
        self.meter.set_cents(smoothed_cents)
        if samples is not None:
            waves = compare_waveforms(
                samples, self.audio.sample_rate, result.frequency_hz, reading.target_hz,
            )
            self.waveform.set_waves(waves, self.meter.string_color)

        if abs(smoothed_cents) <= 3.0:
            state = "IN TUNE"
        elif smoothed_cents < 0:
            state = "FLAT — tune up"
        else:
            state = "SHARP — tune down"
        self.status_label.setText(state)

    def on_guidance(self, guidance: MusicalGuidance) -> None:
        self.guidance_label.setText(
            f"AI · {guidance.key} {guidance.scale}  •  {guidance.anticipation}"
        )

    def _on_intelligence_error(self, message: str) -> None:
        self.guidance_label.setText(f"AI analysis paused: {message}")

    def closeEvent(self, event) -> None:
        self.stop_reference()
        self.stop_tuner()
        self.intelligence_worker.stop()
        event.accept()
