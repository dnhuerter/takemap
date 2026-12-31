"""Tracks without a start time: the file date picks what to compare, only the sound joins them."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "macos" / "core")]
import detection  # noqa: E402
import lineup  # noqa: E402
import recording  # noqa: E402
import snapshot  # noqa: E402

PROOF = {"offset_s": 347.0, "match": -0.39, "next": -0.16, "agree": 3}


@pytest.fixture
def ask(monkeypatch):
    """Answers of the sound comparison by the names of both files."""
    answers, asked = {}, []

    def reply(python, script, mode, anchor, track, ffmpeg, timeout):
        asked.append((Path(anchor).name, Path(track).name))
        return answers.get(asked[-1], dict(PROOF, match=-0.2))
    monkeypatch.setattr(lineup.workers, "ask", reply)
    monkeypatch.setattr(lineup, "ANALYSIS_PYTHON", ROOT)
    return answers, asked


def track(folder, name, saved, dur=5800.0, clock=None, **more):
    (folder / name).write_bytes(b"x")
    return dict({"file": name, "recording_id": name, "source_type": "studio", "device": None, "content": "speech", "duration_s": dur,
                 "recorded_at": clock or saved, "time_source": "bwf" if clock else "upload", "saved_at": saved,
                 "_path": str(folder / name), "_source_folder": str(folder)}, **more)


def studio(tmp_path):
    clock = "2026-03-05T11:56:00"
    return [track(tmp_path, f"Mic_{n}.wav", "2026-03-05T14:29:00", 6147.0, clock, device="Logic Pro X") for n in (1, 2)]


def test_sound_joins_and_file_date_alone_does_not(tmp_path, ask):
    home = track(tmp_path, "home.aifc", "2026-03-05T13:49:00")
    mics = studio(tmp_path)
    lineup.link([home, *mics], {})
    assert len(detection.group_sessions([home, *mics])) == 2  # compared, but nothing heard
    assert home["time_source"] == "upload"

    ask[0]["Mic_2.wav", "home.aifc"] = PROOF  # only one microphone carries the proof
    lineup.link([home, *mics], {})
    [group] = detection.group_sessions([home, *mics])
    assert group["sync"] == {"Mic_1.wav": {"offset_s": 0.0, "drift_ms_per_h": 0, "by": "reference"},
                             "Mic_2.wav": {"offset_s": 0.0, "drift_ms_per_h": 0, "by": "device"},
                             "home.aifc": {"offset_s": 347.0, "drift_ms_per_h": 0, "by": "turns"}}
    assert (home["recorded_at"], home["time_source"]) == ("2026-03-05T12:01:47", "sound")


def test_two_exports_join_one_session_without_any_clock(tmp_path, ask):
    long = track(tmp_path, "studio.wav", "2026-03-05T11:53:00", 8940.0)
    parts = [track(tmp_path, "part.aifc", "2026-03-05T12:01:00", 7105.0), track(tmp_path, "pickups.aifc", "2026-03-05T09:48:00", 810.0)]
    ask[0]["studio.wav", "part.aifc"] = dict(PROOF, offset_s=1502.0)
    ask[0]["studio.wav", "pickups.aifc"] = dict(PROOF, offset_s=560.0)
    lineup.link([*parts, long], {})
    [group] = detection.group_sessions([*parts, long])
    assert {f: s["offset_s"] for f, s in group["sync"].items()} == {"studio.wav": 0.0, "part.aifc": 1502.0, "pickups.aifc": 560.0}


@pytest.mark.parametrize("weak", [{"match": -0.3}, {"next": -0.32}, {"agree": 1}])
def test_weak_proof_is_none(weak):
    assert lineup._proven(PROOF) and not lineup._proven(dict(PROOF, **weak)) and not lineup._proven({})


def test_not_compared(tmp_path, ask):
    mics = studio(tmp_path)
    others = [track(tmp_path, "other_day.aifc", "2026-03-06T13:49:00"), track(tmp_path, "short.aifc", "2026-03-05T13:49:00", 18.0),
              track(tmp_path, "sent.opus", "2026-03-05T13:49:00", source_type="messenger")]
    lineup.link([*mics, *others], {})
    assert ask[1] == []


def test_same_file_date_is_no_clock(tmp_path):
    a = track(tmp_path, "a.aifc", "2026-03-05T13:49:00", device="A")
    b = track(tmp_path, "b.wav", "2026-03-05T13:49:00", device="B")
    assert len(detection.group_sessions([a, b])) == 2


def index(archive, reports, folder, group):
    """What write_index leaves of a run: one report file per track and the archive entries."""
    for r in reports:
        r["session"] = group
        (folder / "runs" / group["id"]).mkdir(parents=True, exist_ok=True)
        saved = {k: v for k, v in dict(r, original=r["_path"]).items() if not k.startswith("_")}
        (folder / "runs" / group["id"] / f"avmapper_report ({r['file']}).json").write_text(json.dumps(saved))
        archive[r["_path"]] = {"recording_id": r["recording_id"], "session": group["id"], "episode_dir": str(folder / "runs" / group["id"]),
                               "duration_s": r["duration_s"], "kind": "studio", "source": "studio", "script": r.get("script"),
                               "recorded_at": r["recorded_at"]}


@pytest.mark.parametrize("home_first", [False, True])
def test_joins_a_session_of_an_earlier_run(tmp_path, ask, home_first):
    home = track(tmp_path, "home.aifc", "2026-03-05T13:49:00", script="Winter.txt", reason={"code": "spoken"})
    mics, archive = studio(tmp_path), {}
    ask[0]["Mic_2.wav", "home.aifc"] = PROOF
    for run in ([home], mics) if home_first else (mics, [home]):
        lineup.link(run, archive)
        [group] = detection.group_sessions(run)
        index(archive, run, tmp_path, group)
        lineup.join(run, archive)
    assert len({t["session"] for t in archive.values()}) == 1
    assert {t["kind"] for t in archive.values()} == {"podcast"}  # the script is heard on one of the voices
    for path in archive:
        places = {t["id"]: t for t in recording.in_sync(archive, path)}
        start = {n: places[recording.ident(str(tmp_path / n))]["offset"] for n in ("home.aifc", "Mic_1.wav", "Mic_2.wav")}
        assert start == {"home.aifc": 347.0, "Mic_1.wav": 0.0, "Mic_2.wav": 0.0}
        assert all(t["by"] for t in places.values())
    [row] = snapshot.summary("P", archive, ["Winter.txt"], {}, {}, 0, True)["rows"]
    assert (row["count"], row["script"]) == (3, "Winter.txt")


def test_missing_report_is_reported(tmp_path, ask, capsys):
    mics, archive = studio(tmp_path), {}
    [group] = detection.group_sessions(mics)
    index(archive, mics, tmp_path, group)
    home = track(tmp_path, "home.aifc", "2026-03-05T13:49:00")
    ask[0]["Mic_1.wav", "home.aifc"] = PROOF
    lineup.link([home], archive)
    index(archive, [home], tmp_path, detection.group_sessions([home])[0])
    os.remove(next((tmp_path / "runs" / group["id"]).glob("*Mic_2*")))
    lineup.join([home], archive)
    assert "home.aifc stays a session of its own" in "".join(capsys.readouterr())
    assert archive[home["_path"]]["session"] != group["id"]


def test_turns_finds_the_place():
    np = pytest.importorskip("numpy")
    import analyse_audio
    rng = np.random.default_rng(3)
    a = np.repeat(rng.random(500) > 0.5, rng.integers(10, 90, 500)).astype(float)
    b = 1 - a[1000:9000]
    for x, y, offset in ((b, a, 100), (a, b, -100), (1 - a[2000:], a[:16000], 200)):  # also a track that began earlier or ran longer
        t = analyse_audio.turns(x + rng.normal(0, 0.5, len(x)), y + rng.normal(0, 0.5, len(y)))
        assert lineup._proven(t) and t["offset_s"] == offset and t["agree"] == 3
    assert analyse_audio.turns(a[:3000], a) == {}
    assert not lineup._proven(analyse_audio.turns(np.zeros(8000), a))  # digital silence
