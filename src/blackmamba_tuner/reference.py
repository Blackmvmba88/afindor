from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SAMPLE_RATE = 44_100
DURATION = 1.65


@dataclass(frozen=True)
class GuitarString:
    number: int
    note: str
    midi: int
    color: str

    @property
    def frequency(self) -> float:
        return 440.0 * 2 ** ((self.midi - 69) / 12)


STRINGS = (
    GuitarString(6, "E2", 40, "#FB7185"),
    GuitarString(5, "A2", 45, "#FDBA74"),
    GuitarString(4, "D3", 50, "#FDE047"),
    GuitarString(3, "G3", 55, "#86EFAC"),
    GuitarString(2, "B3", 59, "#67E8F9"),
    GuitarString(1, "E4", 64, "#C4B5FD"),
)
STRINGS_BY_MIDI = {string.midi: string for string in STRINGS}


def bake_reference_tones() -> dict[int, np.ndarray]:
    """Render fixed-pitch plucks once, before any playback is requested."""
    time = np.arange(round(DURATION * SAMPLE_RATE)) / SAMPLE_RATE
    attack = np.minimum(time / 0.012, 1.0)
    release = np.clip((DURATION - time) / 0.09, 0.0, 1.0)
    tones = {}
    for string in STRINGS:
        phase = 2 * np.pi * string.frequency * time
        tone = (
            0.65 * np.sin(phase) * np.exp(-1.6 * time)
            + 0.23 * np.sin(2 * phase) * np.exp(-3.0 * time)
            + 0.10 * np.sin(3 * phase) * np.exp(-5.0 * time)
            + 0.04 * np.sin(4 * phase) * np.exp(-7.0 * time)
        )
        tones[string.midi] = (0.48 * attack * release * tone).astype(np.float32)
    return tones


def compare_waveforms(
    samples: np.ndarray, sample_rate: int, measured_hz: float, target_hz: float,
) -> tuple[np.ndarray, np.ndarray] | None:
    """Compare two target periods with phase aligned at the center of the plot."""
    span = 2 * sample_rate / target_hz
    if samples.size < np.ceil(span) + 1:
        return None

    positions = np.linspace(-span / 2, span / 2, 128)
    end = samples.size - 1
    first = end - int(np.ceil(span))
    live = np.interp(positions + end - span / 2, np.arange(first, end + 1), samples[first:])
    live -= live.mean()
    angle = 2 * np.pi * measured_hz * positions / sample_rate
    # Fit over a symmetric window so cosine and sine remain orthogonal.
    cosine, sine = np.cos(angle), np.sin(angle)
    phase = np.arctan2(
        (live @ sine) / (sine @ sine),
        (live @ cosine) / (cosine @ cosine),
    )
    target = np.cos(2 * np.pi * target_hz * positions / sample_rate - phase)
    peak = np.max(np.abs(live))
    if peak <= 1e-9:
        return None
    return live / peak, target
