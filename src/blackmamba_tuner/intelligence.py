from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import exp
from time import monotonic

import numpy as np

from .music import NOTE_NAMES

MAJOR_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
MINOR_INTERVALS = (0, 2, 3, 5, 7, 8, 10)

# Krumhansl-Schmuckler pitch-class profiles. They provide a useful, tiny
# starting point for tonal inference and can later be replaced by a learned
# model without changing the public interface below.
MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    dtype=np.float64,
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    dtype=np.float64,
)


@dataclass(frozen=True, slots=True)
class MusicalObservation:
    midi: int
    confidence: float
    timestamp: float


@dataclass(frozen=True, slots=True)
class MusicalGuidance:
    key: str
    scale: str
    suggested_notes: tuple[str, ...]
    confidence: float
    anticipation: str
    analysis_ms: float


class MusicalIntelligence:
    """Bounded, low-cost musical context and next-note inference.

    This engine never receives audio. It consumes already detected MIDI notes,
    which isolates experimentation here from the real-time capture/DSP path.
    Work is bounded by ``history_size`` and twelve pitch classes.
    """

    def __init__(self, history_size: int = 96, half_life_seconds: float = 8.0) -> None:
        if history_size < 4:
            raise ValueError("history_size must be at least 4")
        if half_life_seconds <= 0:
            raise ValueError("half_life_seconds must be positive")
        self.history: deque[MusicalObservation] = deque(maxlen=history_size)
        self.half_life_seconds = half_life_seconds
        self.transitions = np.ones((12, 12), dtype=np.float64) * 0.05

    def observe(
        self, midi: int, confidence: float, timestamp: float | None = None
    ) -> MusicalGuidance | None:
        if not 0 <= midi <= 127:
            raise ValueError("midi must be between 0 and 127")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if confidence < 0.55:
            return None

        started = monotonic()
        now = monotonic() if timestamp is None else timestamp
        observation = MusicalObservation(midi, confidence, now)
        if self.history:
            previous = self.history[-1].midi % 12
            current = midi % 12
            if previous != current:
                self.transitions[previous, current] += confidence
        self.history.append(observation)

        histogram = self._weighted_histogram(now)
        root, mode, tonal_confidence = self._estimate_key(histogram)
        suggestions = self._suggest(midi % 12, root, mode, histogram)
        key = NOTE_NAMES[root]
        scale = "major" if mode == "major" else "minor"
        names = tuple(NOTE_NAMES[pitch_class] for pitch_class in suggestions)
        anticipation = f"Next: {' · '.join(names)}"
        elapsed_ms = (monotonic() - started) * 1_000.0
        return MusicalGuidance(key, scale, names, tonal_confidence, anticipation, elapsed_ms)

    def _weighted_histogram(self, now: float) -> np.ndarray:
        histogram = np.zeros(12, dtype=np.float64)
        decay_rate = np.log(2.0) / self.half_life_seconds
        for item in self.history:
            age = max(0.0, now - item.timestamp)
            histogram[item.midi % 12] += item.confidence * exp(-decay_rate * age)
        total = float(histogram.sum())
        if total:
            histogram /= total
        return histogram

    @staticmethod
    def _estimate_key(histogram: np.ndarray) -> tuple[int, str, float]:
        candidates: list[tuple[float, int, str]] = []
        for root in range(12):
            candidates.append((float(histogram @ np.roll(MAJOR_PROFILE, root)), root, "major"))
            candidates.append((float(histogram @ np.roll(MINOR_PROFILE, root)), root, "minor"))
        candidates.sort(reverse=True)
        best, root, mode = candidates[0]
        runner_up = candidates[1][0]
        confidence = 0.0 if best <= 0 else max(0.0, min(1.0, (best - runner_up) / best * 4.0))
        return root, mode, confidence

    def _suggest(
        self, current: int, root: int, mode: str, histogram: np.ndarray
    ) -> tuple[int, int, int]:
        intervals = MAJOR_INTERVALS if mode == "major" else MINOR_INTERVALS
        allowed = {(root + interval) % 12 for interval in intervals}
        transition = self.transitions[current] / self.transitions[current].sum()
        scores = transition * 0.62 + histogram * 0.23
        for pitch_class in range(12):
            if pitch_class in allowed:
                scores[pitch_class] += 0.15
            else:
                scores[pitch_class] -= 1.0
            if pitch_class == current:
                scores[pitch_class] -= 0.08
        ranked = sorted(allowed, key=lambda item: (-scores[item], item))
        return tuple(ranked[:3])  # type: ignore[return-value]
