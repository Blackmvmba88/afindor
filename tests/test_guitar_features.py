import numpy as np

from blackmamba_tuner.pitch import GuitarPitchEngine
from blackmamba_tuner.reference import SAMPLE_RATE, STRINGS, load_reference_tones


def test_tracks_fading_and_drifting_strings():
    rng = np.random.default_rng(6)
    time = np.arange(4096) / SAMPLE_RATE
    engine = GuitarPitchEngine()
    for string in STRINGS:
        for amplitude, cents in ((0.18, -24), (0.03, -4), (0.008, 7), (0.0015, 16)):
            frequency = string.frequency * 2 ** (cents / 1200)
            phase = 2 * np.pi * frequency * time
            wave = amplitude * (0.6 * np.sin(phase) + np.sin(2 * phase)) * np.exp(-2 * time)
            wave += rng.normal(0, 0.00015, time.size)
            result = engine.detect(wave, SAMPLE_RATE)
            assert result.voiced
            assert abs(1200 * np.log2(result.frequency_hz / frequency)) < 2


def test_reference_tones_match_each_open_string_and_silence_is_rejected():
    engine = GuitarPitchEngine()
    tones = load_reference_tones()
    for string in STRINGS:
        tone = tones[string.midi]
        assert tone[0] == 0
        assert abs(tone[-1]) < 0.001
        readings = []
        for seconds in np.arange(0.22, 0.92, 0.053):
            start = int(seconds * SAMPLE_RATE)
            result = engine.detect(tone[start:start + 4096], SAMPLE_RATE)
            assert result.voiced
            readings.append(1200 * np.log2(result.frequency_hz / string.frequency))
        assert abs(np.median(readings)) < 1
        assert np.max(np.abs(readings)) < 4
    assert not engine.detect(np.zeros(4096), SAMPLE_RATE).voiced
    noise = np.random.default_rng(20).normal(0, 0.004, 4096)
    assert not engine.detect(noise, SAMPLE_RATE).voiced


def test_phase_aligned_overlay_agrees_at_target_and_exposes_detuning():
    from blackmamba_tuner.reference import compare_waveforms

    time = np.arange(4096) / SAMPLE_RATE
    signal = 0.03 * np.sin(2 * np.pi * 110.0 * time + 0.78)
    live, target = compare_waveforms(signal, SAMPLE_RATE, 110.0, 110.0)
    assert np.max(np.abs(live - target)) < 0.02

    signal = 0.03 * np.sin(2 * np.pi * 116.0 * time + 0.78)
    live, target = compare_waveforms(signal, SAMPLE_RATE, 116.0, 110.0)
    assert np.max(np.abs(live - target)) > 0.2
