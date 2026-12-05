from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from wave import open as open_wave

import numpy as np

SAMPLE_RATE = 44_100
ASSETS = Path(__file__).with_name("assets")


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


def load_reference_tones() -> dict[int, np.ndarray]:
    """Decode all six packaged recordings before users request playback."""
    tones = {}
    for string in STRINGS:
        with open_wave(str(ASSETS / f"{string.note}.wav"), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (
                1, 2, SAMPLE_RATE
            ):
                raise ValueError(f"Formato no válido para la cuerda {string.note}")
            data = audio.readframes(audio.getnframes())
        tones[string.midi] = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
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
