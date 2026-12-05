from blackmamba_tuner.intelligence import MAJOR_INTERVALS, MusicalIntelligence
from blackmamba_tuner.music import NOTE_NAMES


def test_rejects_low_confidence_without_polluting_history() -> None:
    engine = MusicalIntelligence()
    assert engine.observe(60, 0.2, 0.0) is None
    assert not engine.history


def test_c_major_phrase_produces_in_scale_suggestions() -> None:
    engine = MusicalIntelligence()
    guidance = None
    for index, midi in enumerate((60, 64, 67, 65, 62, 67, 64, 60) * 3):
        guidance = engine.observe(midi, 0.95, index * 0.2)

    assert guidance is not None
    assert guidance.key == "C"
    assert guidance.scale == "major"
    c_major = {NOTE_NAMES[interval] for interval in MAJOR_INTERVALS}
    assert set(guidance.suggested_notes) <= c_major


def test_history_and_work_remain_bounded() -> None:
    engine = MusicalIntelligence(history_size=8)
    guidance = None
    for index in range(1_000):
        guidance = engine.observe(60 + index % 12, 0.9, index * 0.01)

    assert len(engine.history) == 8
    assert guidance is not None
    assert guidance.analysis_ms < 20.0


def test_learns_a_repeated_transition() -> None:
    engine = MusicalIntelligence()
    for index in range(20):
        engine.observe(60, 0.99, index * 0.2)
        guidance = engine.observe(64, 0.99, index * 0.2 + 0.1)

    assert guidance is not None
    # From E, the learned phrase repeatedly returns to C.
    guidance = engine.observe(64, 0.99, 5.0)
    assert "C" in guidance.suggested_notes
