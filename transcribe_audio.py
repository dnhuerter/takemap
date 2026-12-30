"""Transcription with Whisper; runs in its own venv .venv-whisper through workers.py, only tests import it.

mlx_whisper keeps the model in memory between calls, so it loads once per run.
Whisper hears only the parts where someone speaks: in long pauses it makes up text or repeats itself.
"""
import functools
import urllib.request
from pathlib import Path

RATE = 16000
STEP = 512  # samples the voice detector (Silero) hears at a time, 32 ms
BEFORE = 64  # samples it wants to hear again from the step before
VOICE = 0.3  # how sure it must be. Low: a quiet voice bleeding in from another mic has to stay
PAUSE = 2.0  # seconds; shorter pauses belong to the rhythm of the sentence
PEAK, LOUDER = 0.9, 100  # level every part gets for Whisper, and the most a quiet one is raised (40 dB)
NEARER = 10  # the detector takes bleed around -60 dB for a pause, so it hears everything this much louder
MARGIN = 0.4  # seconds kept around speech, so no word loses its edges
SILERO = Path.home() / ".cache" / "avmapper" / "silero-vad-6.0.onnx"
SILERO_URL = "https://raw.githubusercontent.com/snakers4/silero-vad/v6.0/src/silero_vad/data/silero_vad.onnx"


def answer(audio_path: str, model_repo: str) -> dict:
    """segments: timed text of one recording [{start, end, text, no_speech_prob, words}]. words are Whisper's raw
    pieces [[start, piece], ...], word_times.attach turns them into one start per word.
    pauses_kept: why the long pauses could not be left out, else None."""
    import mlx_whisper
    audio = load(audio_path)
    if not len(audio):
        return {"segments": [], "pauses_kept": None}
    length, problem = len(audio) / RATE, None
    try:
        spoken = parts(voice(audio), length)
    except Exception as exc:  # the text is worth more than clean pauses
        spoken, problem = [(0.0, length)], repr(exc)
    said = []
    if spoken:
        sound = cut(audio, spoken)
        result = mlx_whisper.transcribe(sound, path_or_hf_repo=model_repo, word_timestamps=True)
        said = put_back(without_leftover(result["segments"], len(sound) / RATE), spoken)
    # Transcribed, and nobody speaks: not the same as no transcript.
    silence = {"start": 0.0, "end": length, "text": "", "no_speech_prob": 1.0, "words": []}
    return {"segments": said or [silence], "pauses_kept": problem}


def load(audio_path: str):
    import av
    import numpy as np
    chunks = []
    with av.open(audio_path) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is not None:
            resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
            for frame in container.decode(stream):
                for r_frame in resampler.resample(frame):
                    chunks.append(np.asarray(r_frame.to_ndarray(), dtype=np.float32).reshape(-1))
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


@functools.cache
def silero():
    import onnxruntime as ort
    if not SILERO.exists():
        SILERO.parent.mkdir(parents=True, exist_ok=True)
        tmp = SILERO.with_suffix(".part")
        urllib.request.urlretrieve(SILERO_URL, tmp)
        tmp.rename(SILERO)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1  # each step is tiny, more threads only wait for each other
    return ort.InferenceSession(str(SILERO), options, providers=["CPUExecutionProvider"])


def voice(audio) -> list[float]:
    """How likely each step holds a voice, 0 to 1."""
    import numpy as np
    session, rate = silero(), np.array(RATE, np.int64)
    state, before, chances = np.zeros((2, 1, 128), np.float32), np.zeros(BEFORE, np.float32), []
    for i in range(0, len(audio), STEP):
        step = np.clip(audio[i:i + STEP] * NEARER, -1, 1)
        step = np.pad(step, (0, STEP - len(step)))
        chance, state = session.run(None, {"input": np.concatenate([before, step])[None], "state": state, "sr": rate})
        chances.append(float(chance[0, 0]))
        before = step[-BEFORE:]
    return chances


def parts(chances: list[float], length: float) -> list[tuple[float, float]]:
    """Start and end in seconds of every part with speech. Long pauses lie between them."""
    found: list[tuple[float, float]] = []
    for i, chance in enumerate(chances):
        if chance < VOICE:
            continue
        start, end = max(0.0, i * STEP / RATE - MARGIN), min(length, (i + 1) * STEP / RATE + MARGIN)
        if found and start - found[-1][1] < PAUSE - 2 * MARGIN:
            found[-1] = (found[-1][0], end)
        else:
            found.append((start, end))
    return found


def cut(audio, spoken: list[tuple[float, float]]):
    """Only the parts with speech, one after another and equally loud. Next to a loud voice Whisper drops a quiet one,
    such as another mic bleeding in, although it hears it on its own."""
    import numpy as np
    sound = [audio[round(a * RATE):round(b * RATE)] for a, b in spoken]
    return np.concatenate([part * min(LOUDER, PEAK / max(float(np.abs(part).max()), 1e-6)) for part in sound])


def without_leftover(segments: list[dict], length: float) -> list[dict]:
    """Whisper reads windows of 30 s. If less than a second is left for the last one, it makes up text there."""
    return [s for s in segments if not s["seek"] or length - s["seek"] / 100 >= 1]  # seek: start of the window in 10 ms


def put_back(segments: list[dict], spoken: list[tuple[float, float]]) -> list[dict]:
    """Whisper's segments of the cut sound with their times in the recording. One that runs across a pause becomes two:
    speech time, noise floor and script match would otherwise count the pause as spoken."""
    out = []
    for s in segments:
        if not s["text"].strip():
            continue
        pieces = s.get("words") or []
        runs: list[tuple[int, list]] = []
        for w in pieces or [{"start": s["start"], "end": s["end"], "word": s["text"]}]:
            part, start, end = _in_recording(float(w["start"]), float(w["end"]), spoken)
            if not runs or runs[-1][0] != part:
                runs.append((part, []))
            runs[-1][1].append((start, end, w["word"]))
        for _, run in runs:
            out.append({"start": run[0][0], "end": run[-1][1], "no_speech_prob": float(s.get("no_speech_prob") or 0.0),
                        "text": (s["text"] if len(runs) == 1 else "".join(word for *_, word in run)).strip(),
                        "words": [[start, word] for start, _, word in run] if pieces else []})
    return out


def _in_recording(start: float, end: float, spoken: list[tuple[float, float]]) -> tuple[int, float, float]:
    """Number of the part and the times there. A word belongs to the part its middle is in and never reaches into a pause."""
    middle, before = (start + end) / 2, 0.0
    for part, (first, last) in enumerate(spoken):
        if middle < before + last - first or part == len(spoken) - 1:
            break
        before += last - first
    return part, *(round(min(last, max(first, t + first - before)), 3) for t in (start, end))
