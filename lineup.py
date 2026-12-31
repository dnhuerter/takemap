"""Tracks without a start time: which session they belong to.

A second host who records at home often sends an export without a date. The day it was saved, minus its length, says
roughly when it ran. That only picks what to compare: the sound decides (analyse_audio.py --turns), because an export, a
copy or a download changes the file date. Measured on one real project with two hosts: right pairs correlate from -0.39
to -0.44 and lead the next place by 0.13 or more, wrong ones reach -0.30 and 0.08.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import workers
from detection import (ANALYSIS_PYTHON, FFMPEG, OVERLAP_MIN, _is_copy, _same_device_take, _span, hosts, may_be_interview,
                       report_file, timeline_kind, track_key)
from problems import warn
from storage import atomic_text

MIN_S = 600  # shorter tracks hold too few turns
MATCH_MAX, LEAD_MIN, AGREE_MIN = -0.35, 0.10, 2
CANDIDATES = 6  # shortcut: compared per track, longest overlap first; raise it if many sessions run at the same time


def _ran(r: dict) -> tuple[float, float] | None:
    """Start and end by the clock, else guessed from the day the file was saved (measured up to 14 minutes late)."""
    if span := _span(r):
        return span
    end = datetime.fromisoformat(r["saved_at"]).timestamp() if r.get("saved_at") else Path(r["_path"]).stat().st_mtime
    return end - r["duration_s"], end


def _usable(r: dict) -> bool:
    return (r.get("content") == "speech" and r.get("source_type") != "messenger" and (r.get("duration_s") or 0) >= MIN_S
            and bool(r.get("_path")) and Path(r["_path"]).is_file())


def _overlap(a: dict, b: dict) -> float:
    """Shared share of the shorter track."""
    (a0, a1), (b0, b1) = _ran(a), _ran(b)
    return (min(a1, b1) - max(a0, b0)) / min(a1 - a0, b1 - b0)


def _turns(anchor: dict, track: dict) -> dict:
    try:
        return workers.ask(ANALYSIS_PYTHON, "analyse_audio.py", "--turns", anchor["_path"], track["_path"], FFMPEG, timeout=1800)
    except Exception as exc:
        warn(f"not compared: {anchor['file']} and {track['file']}", exc)
        return {}


def _proven(t: dict) -> bool:
    return bool(t) and t["match"] <= MATCH_MAX and t["next"] - t["match"] >= LEAD_MIN and t["agree"] >= AGREE_MIN


def _indexed(archive: dict) -> list[dict]:
    """Recordings of earlier runs whose original is within reach."""
    out = []
    for path, track in archive.items():
        if (track.get("duration_s") or 0) < MIN_S or not track.get("session") or not Path(path).is_file():
            continue
        try:
            report = report_file(path, track)[1]
        except (OSError, ValueError) as exc:
            warn(f"{Path(path).name} is not compared, its report could not be read", exc)
            continue
        if report.get("session"):
            out.append(dict(report, _path=path, _source_folder=str(Path(path).parent), _indexed=True))
    return out


def link(reports: list[dict], archive: dict) -> None:
    """Place every track without a clock on the track it takes turns with. Within this run it gets "_placed", which
    group_sessions follows. If the other track is already indexed, the new one gets "_joins" for join()."""
    new = [r for r in reports if _usable(r)]
    if not new or not ANALYSIS_PYTHON.exists():
        return
    known = {track_key(r) for r in reports}
    pool = new + [r for r in _indexed(archive) if _usable(r) and track_key(r) not in known]
    pairs: dict[int, list] = {}
    for i, a in enumerate(new):
        for b in pool[i + 1:]:
            if _span(a) and _span(b) or _same_device_take(a, b) or _is_copy(a, pool) or _is_copy(b, pool) or _overlap(a, b) < OVERLAP_MIN:
                continue
            # the one with a clock stays in place, else the longer one
            track, anchor = sorted((a, b), key=lambda r: (bool(_span(r)), r["duration_s"]))
            pairs.setdefault(id(track), []).append((track, anchor))
    for found in pairs.values():
        found.sort(key=lambda p: -_overlap(*p))
        heard = [(t["match"], n, t) for n, (track, anchor) in enumerate(found[:CANDIDATES]) if _proven(t := _turns(anchor, track))]
        if not heard:
            continue
        _, n, t = min(heard)
        track, anchor = found[n]
        if _span(anchor) and not track.get("_indexed"):
            track["recorded_at"] = datetime.fromtimestamp(_span(anchor)[0] + t["offset_s"]).strftime("%Y-%m-%dT%H:%M:%S")
            track["time_source"] = "sound"
        if track.get("_indexed") or anchor.get("_indexed"):
            fresh, old, offset = (anchor, track, -t["offset_s"]) if track.get("_indexed") else (track, anchor, t["offset_s"])
            fresh["_joins"] = {"path": old["_path"], "offset_s": offset}
            fresh.setdefault("tips", []).append({"code": "joined", "file": old["file"]})
            continue
        place = {"offset_s": t["offset_s"], "drift_ms_per_h": 0, "by": "turns"}
        anchors = [r for r in reports if r is anchor or _same_device_take(r, anchor)]  # its microphones share one clock
        for r in [r for r in reports if r is track or _same_device_take(r, track)]:
            r.setdefault("_placed", {}).update({track_key(a): place for a in anchors})


def join(reports: list[dict], archive: dict) -> None:
    """Add the sessions of new tracks with "_joins" to the session that is already indexed: in its reports and in the
    index. Its folder and rough cut stay as they are, someone may be editing there."""
    done = set()
    for r in reports:
        group = r.get("session") or {}
        if "_joins" not in r or group.get("id") in done:
            continue
        done.add(group.get("id"))
        path, offset = r["_joins"]["path"], r["_joins"]["offset_s"]
        old, new = ([p for p, t in archive.items() if t.get("session") == s] for s in (archive[path]["session"], group["id"]))
        try:
            saved = {p: report_file(p, archive[p]) for p in old + new}
        except (OSError, ValueError) as exc:
            warn(f"{r['file']} stays a session of its own, a report could not be read", exc)
            continue
        if missing := [p for p, (file, _) in saved.items() if not file]:
            warn(f"{r['file']} stays a session of its own, no report for {Path(missing[0]).name}")
            continue
        session = json.loads(json.dumps(saved[path][1]["session"]))
        anchor, still = track_key(saved[path][1]), {"offset_s": 0.0, "drift_ms_per_h": 0, "by": "device"}
        sync = session.get("sync") or {f: dict(still) for f in session["files"]}
        mine = group.get("sync") or {f: still for f in group["files"]}
        at = sync.get(anchor) or still
        shift = at["offset_s"] + offset - mine.get(track_key(r), still)["offset_s"]
        for f in group["files"]:
            place = mine.get(f, still)
            sync[f] = dict(place, offset_s=round(place["offset_s"] + shift, 2), by="turns", **({"part": at["part"]} if at.get("part") else {}))
        for part in [session["files"], *(p for p in session.get("parts") or [] if anchor in p)]:
            part += [f for f in group["files"] if f not in part]
        everyone = [report for _, report in saved.values()]
        session.update(sync=sync, hosts=hosts(everyone))
        if session["hosts"]:
            session["kind"] = "multitrack_podcast"
        elif session.get("kind") == "single":
            session["kind"] = "multitrack_interview" if may_be_interview(everyone) else "multitrack"
        for p, (file, report) in saved.items():
            report["session"] = session
            atomic_text(file, json.dumps(report, ensure_ascii=False, indent=2))
            archive[p].update(session=session["id"], hosts=session["hosts"], kind=timeline_kind(report))
