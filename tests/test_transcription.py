"""Transcription: which model, what happens when one fails, and the long pauses Whisper does not hear."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest  # noqa: E402
import detection  # noqa: E402
import transcribe_audio as whisper  # noqa: E402
import transcription  # noqa: E402

SAID = {"segments": [{"start": 0.0, "end": 1.0, "text": "Hello.", "words": []}], "pauses_kept": None}


@pytest.fixture(autouse=True)
def no_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("AVMAPPER_CONFIG_FILE", str(tmp_path / "none.json"))
    for name in ("AVMAPPER_WHISPER_MODEL", "PODCAST_HELPER_WHISPER_MODEL"):
        monkeypatch.delenv(name, raising=False)


def ask(memory, *answers):
    with patch.object(transcription, "memory_gb", return_value=memory), \
            patch.object(transcription.workers, "ask", side_effect=answers) as called:
        try:
            return transcription.segments(Path("python"), Path("take.wav"), {}), [c.args[3] for c in called.call_args_list]
        except RuntimeError as exc:
            return exc, [c.args[3] for c in called.call_args_list]


def test_the_model_suits_the_memory_and_a_smaller_one_steps_in(capsys, monkeypatch):
    big, small = transcription.TURBO, transcription.SMALL
    assert ask(16, SAID) == (SAID["segments"], [big])
    assert ask(8, SAID) == (SAID["segments"], [small])
    assert capsys.readouterr().err == ""
    assert ask(16, OSError("no internet"), SAID) == (SAID["segments"], [big, small])
    assert "smaller model" in capsys.readouterr().err
    assert isinstance(ask(16, RuntimeError("a"), RuntimeError("b"))[0], RuntimeError)  # the next run tries again
    ask(16, {**SAID, "pauses_kept": "no onnxruntime"})
    assert "no onnxruntime" in capsys.readouterr().err
    monkeypatch.setenv("AVMAPPER_WHISPER_MODEL", "own")
    assert ask(8, SAID)[1] == ["own"]


def chances(*spans, length):
    steps = int(length * whisper.RATE / whisper.STEP)
    return [float(any(a <= i * whisper.STEP / whisper.RATE < b for a, b in spans)) for i in range(steps)]


def test_only_long_pauses_are_left_out():
    found = whisper.parts(chances((1, 3), (4.5, 6), (60, 62), length=70), 70)
    assert [(round(a, 1), round(b, 1)) for a, b in found] == [(0.6, 6.4), (59.6, 62.4)]
    assert whisper.parts(chances(length=70), 70) == []


def test_times_return_to_the_recording_and_no_segment_spans_a_pause():
    words = [{"start": 0.5, "end": 1.0, "word": " Before"}, {"start": 1.2, "end": 1.6, "word": " it."},
             {"start": 2.5, "end": 2.9, "word": " After."}]
    out = whisper.put_back([{"start": 0.5, "end": 2.9, "text": " Before it. After.", "words": words},
                            {"start": 3.0, "end": 9.0, "text": " No words", "no_speech_prob": 0.2},
                            {"start": 9.0, "end": 9.0, "text": " ", "words": []}], [(10.0, 12.0), (600.0, 603.0)])
    assert [(s["start"], s["end"], s["text"]) for s in out] == [(10.5, 11.6, "Before it."), (600.5, 600.9, "After."),
                                                               (601.0, 603.0, "No words")]
    assert [s["words"] for s in out] == [[[10.5, " Before"], [11.2, " it."]], [[600.5, " After."]], []]
    assert detection.speech_ratio(out, 603.0) == 0.01  # the ten minutes of pause do not count as spoken


def test_a_quiet_voice_after_a_loud_one_is_as_loud_for_whisper():
    np = pytest.importorskip("numpy")
    audio = np.concatenate([np.full(whisper.RATE, level, np.float32) for level in (0.8, 0.0, 0.02, 0.0001)])
    heard = whisper.cut(audio, [(0, 1), (2, 3), (3, 4)])
    assert [round(float(heard[i * whisper.RATE]), 3) for i in range(3)] == [0.9, 0.9, 0.01]
    assert audio.max() < 0.81 and heard.dtype == np.float32


def test_the_voice_detector_hears_faint_bleed_louder(monkeypatch):
    np = pytest.importorskip("numpy")
    heard = []

    class Detector:
        def run(self, _, given):
            heard.append(given["input"][0, -1])
            return np.zeros((1, 1)), given["state"]
    monkeypatch.setattr(whisper, "silero", Detector)
    whisper.voice(np.repeat(np.array([0.001, 0.5], np.float32), whisper.STEP))
    assert [round(float(x), 3) for x in heard] == [0.01, 1.0]


def test_text_from_a_tiny_last_window_is_made_up():
    said = [{"seek": 0, "text": "Real."}, {"seek": 2900, "text": "Also real."}, {"seek": 5950, "text": "Made up, made up, made up."}]
    assert whisper.without_leftover(said, 60.0) == said[:2]
    assert whisper.without_leftover(said[:1], 0.8) == said[:1]  # a recording of one word
