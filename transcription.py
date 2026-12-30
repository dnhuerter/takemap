"""Which Whisper model transcribes on this Mac, and asking it (transcribe_audio.py, in .venv-whisper) for the text."""
from __future__ import annotations

import os
from pathlib import Path

import config
import workers
from problems import warn

# large-v3-turbo hears better but needs memory. Not large-v3: three times as slow and it got stuck in loops.
TURBO, SMALL = "mlx-community/whisper-large-v3-turbo", "mlx-community/whisper-small-mlx"
TURBO_GB = 16


def memory_gb() -> float:
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3


def models() -> list[str]:
    """Best first, the next one steps in when it fails. A model from the settings is the only one."""
    own = config.get("AVMAPPER_WHISPER_MODEL", "PODCAST_HELPER_WHISPER_MODEL")
    return [own] if own else [TURBO, SMALL] if memory_gb() >= TURBO_GB else [SMALL]


def segments(python: Path, audio_path: Path, env: dict) -> list[dict]:
    """Raises what workers.ask raises if no model could do it."""
    choices = models()
    for model in choices:
        try:
            said = workers.ask(python, "transcribe_audio.py", str(audio_path), model, env=env)
            break
        except (OSError, ValueError, RuntimeError) as exc:
            if model == choices[-1]:
                raise
            warn(f"{model} failed for {audio_path.name}, trying a smaller model", exc)
    if said["pauses_kept"]:
        warn(f"long pauses stay in the transcription of {audio_path.name}, Whisper may make up text there: {said['pauses_kept']}")
    return said["segments"]
