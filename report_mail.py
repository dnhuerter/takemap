"""Readable mail text per recording, in English or German (AVMAPPER_MAIL_LANG=en|de)."""
from __future__ import annotations

import calendar
import html
import math
import re
from collections import Counter
from datetime import date, datetime

import config
import timeline
from detection import _track_base, advice, code, light, parse_name, reads_script, track_key

LANG = config.get("AVMAPPER_MAIL_LANG", default="en")

TEXT = {
    "en": {
        "kind": {"studio": "a studio recording", "field_recorder": "a field recording", "voice_memo": "a voice memo",
                 "messenger": "a messenger voice message", "remote": "a remote recording",
                 "camera": "camera audio", "unknown": "a recording of unknown origin"},
        "app": {"whatsapp": "a WhatsApp voice message", "telegram": "a Telegram voice message",
                "signal": "a Signal voice message", "imessage": "an iMessage audio message",
                "iphone_memo": "an iPhone voice memo", "android_recorder": "an Android recording",
                "riverside": "a Riverside remote recording", "zencastr": "a Zencastr remote recording",
                "squadcast": "a SquadCast remote recording", "cleanfeed": "a Cleanfeed remote recording",
                "zoom": "a Zoom call recording", "teams": "a Teams call recording"},
        "place": {"small_room": "a small room or studio", "hall": "a hall or large room", "public_space": "a public indoor space",
                  "outdoors_urban": "outdoors in the city", "outdoors_nature": "outdoors in nature"},
        "reverb": {"dry": "fairly dry", "reverberant": "reverberant", "very_reverberant": "very reverberant"},
        "score": {5: "very good", 4: "good", 3: "usable"}, "score_low": "poor",
        "date": lambda w: f" from {w[:10]}",
        "probably": "Probably {kind}{dev}{date}.",
        "ambience": "Probably ambience without speech{dev}{date}", "audible": ", audible: {sounds}.",
        "session": "Part of {kind}, together with {others}", "session_ambience": "; ambience track: {files}.",
        "interview": "a multitrack interview", "podcast": "a multitrack podcast recording", "multitrack": "a multitrack session",
        "synced": "Lined up across devices: {items}.", "by_clock": " (by the clocks only)", "by_turns": " (by who speaks when, to about a second)", "drift": ", drift {d} ms/h",
        "quality": "Quality {word}", "sounds_like": "Sounds", "like": " like {place}",
        "cut_off": "May end mid-sentence.", "complete": "The last sentence sounds complete.",
        "script_part": "part {n} of the script for {episode}", "passage": "It covers the script {a} {b}.",
        "from": ("from the start", "from about {:.0%}"), "to": ("to the end", "to about {:.0%}"),
        "script": "Matches the script “{name}”", "literal": " and follows it almost word for word",
        "partly": " and follows it to {pct}", "name_only": " (matched by file name only).",
        "no_script": "No script assigned", "no_match": "no script name matches",
        "story_people": "Here {n} people talk", "story_one": "One person talks",
        "story_voices": " (by pitch {items})", "story_reg": {"high": ("one woman", "{k} women"), "low": ("one man", "{k} men")},
        "story_and": " and ", "story_first": ", first {a}", "story_then": ", then {b}", "story_alone": ", {a}",
        "where": {"small_room": "indoors in a small room", "hall": "in a hall", "public_space": "in a public indoor space",
                  "outdoors_urban": "outside in the street", "outdoors_nature": "outdoors in nature"},
        "tie": "tie between {names}", "new": "New recording “{file}”", "tip": "Heads-up: ",
        "folder": "I created the folder for you: {path}", "folder_added": "Added to the existing episode folder: {path}", "folder_error": "Folder missing: {error}",
        "weekdays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "update": "Update on the recording from {day}: new files have landed.",
        "update_nodate": "New files have landed.",
        "podcast_files": "The {device} files belong to a podcast recording: {n} voice tracks are there ({tracks}).",
        "interview_files": "The {device} files belong to an interview: {n} voice tracks are there ({tracks})",
        "planned_interview": "The {device} belong{s} to {the} interview{place}: {tracks} {are} there",
        "files": ("file", "files"), "belong": ("s", ""), "the": ("an", "the planned"),
        "dn": {"content": {"speech": "voice track", "ambience": "ambience"}, "other": "recording",
               "source": {"studio": "studio", "field_recorder": "field recorder", "voice_memo": "voice memo",
                          "messenger": "messenger", "remote": "remote", "camera": "camera"}, "mic": "mic {n}",
               "addition": {"retake": "retake", "part": "part"}},
        "track_of": "{name}'s track ({track})", "are": ["is", "are"], "at": " at {place}",
        "ambience_ok": ", and the ambience runs alongside and is complete ({file}).",
        "ambience_short": ", but the ambience is shorter than the interview ({file}).",
        "no_ambience": ", no ambience track.",
        "track_quality": "Sound: {items}.", "take": "Take {take}, {over} {why}.",
        "light": {"green": "🟢", "yellow": "🟡", "red": "🔴"},
        "light_why": {"very_reverberant": "is very reverberant", "reverberant": "is reverberant", "snr": "is noisy",
                      "noise_floor": "is noisy", "bleed": "picks up the other mics", "dnsmos": "sounds dull",
                      "level_spread": "jumps in level"}, "device_files": "the", "lead": "In front: {items}.",
        "voices": "Voices: {items}.", "voice_n": "voice {n}",
        "unread": ("I could not read one recording and will try again on the next run.",
                   "I could not read {n} recordings and will try again on the next run."),
        "no_text": ("One recording could not be transcribed, so it has no text.",
                    "{n} recordings could not be transcribed, so they have no text."),
        "folder_done": "[takemap · {name}] Your project is transcribed",
        "folder_open": "[takemap · {name}] Not finished yet",
        "folder_empty": "[takemap · {name}] No recordings found",
        "folder_count": "{done} of {total} recordings are transcribed.",
        "folder_again": "{n} are still open. Start the folder again and I go on from there.",
        "folder_unsorted": "All {total} recordings are transcribed, but sorting them stopped with an error. That is why the app "
                           "does not show the transcripts yet. They are saved, nothing has to be transcribed again.",
        "folder_access": "Either the folder is empty or macOS does not let Python read it.",
        "stopped_subject": "[takemap] Run stopped",
        "stopped": "takemap stopped its run because of this problem:\n\n{reason}\n\n"
                   "Your recordings are untouched. The next run tries again. Details are in launchd.err.log.\n",
        "missed_subject": "[takemap] Planned recording missing",
        "missed": "Heads-up: no recording has arrived for {what} on {day}{time}. Was it moved, or is the upload still pending?",
        "missed_kind": {"interview": "the planned interview", "host": "the planned host recording"},
        "missed_any": "the planned recording", "missed_time": " at {time}",
        "drives_subject": "[takemap] External drive not connected",
        "drive_away": "Heads-up: the drive “{name}” has not been connected since {day}. It holds {n} recording(s) from the "
                      "archive; they stay in the index and searchable, plug the drive in to open them.",
        "head_archive": "The archive holds {n} sessions.", "head_archive_one": "The archive holds one session.", "head_who": "{a} recorded {what}{with_}{day}.",
        "head_none": "{what} arrived{day}.", "head_with": " with {b}", "head_day": " on {day}", "head_and": " and ",
        "head_more": "And {n} more sessions.",
        "head_kind": {"interview": "a new interview", "podcast": "a new podcast recording", "studio_interview": "a new studio interview", "studio": "a new studio recording",
                      "field": "a new field recording", "memo": "a new voice memo", "ambience": "a new ambience recording",
                      "whatsapp": "a new WhatsApp message", "other": "a new recording"},
        "kicker": "takemap · archive update · {when}", "figures": ("sessions", "hours of material", "tracks"),
        "open_timeline": "Open the whole archive as a timeline",
        "status": "Archive: {sessions} sessions, {hours:.1f} h, {tracks} tracks.",
        "status_project": " Project: {scripts} scripts", "status_next": ", next planned recording {day}",
        "subject_one": "[takemap] New recording: {file}", "subject_many": "[takemap] {n} new recordings",
        "tips": {
            "noise_floor": "noise floor {value} dBFS (target ≤ {limit:.0f}): check gain staging, denoise with DeepFilterNet if needed",
            "snr": "little distance between voice and noise: move the mic closer, DeepFilterNet if needed",
            "reverb": "the room is clearly audible: get closer to the mic or treat the room, de-reverb in the edit if needed",
            "disturbance": "outside noise ({sounds}): listen to that passage before editing",
            "level_spread": "voice level varies a lot: keep a constant distance to the mic, clip gain or leveler in the edit",
            "missing_tracks": "the interview was planned with {planned} tracks, only {found} arrived",
            "mobile_long": "phone/messenger audio, {minutes} min long: fine for short inserts, not for long stretches on air",
            "joined": "belongs to {file}: the two take turns speaking. Lined up to about a second, the existing rough cut stays as it is",
            "second_script": "a second script is read in this recording: {script}",
            "unclosed": "the file was never closed properly and holds {seconds} s. Check that nothing is missing",
            "remote": "remote interview: check the guest's mic",
            "bleed": "{source} bleeds into {tracks} (only {db} dB apart): check gating or phase in the edit",
            "remote_local": "local recording of the same length found ({files}), use it as double-ender if it sounds better",
            "remote_no_local": "no local recording of the guest found, ask for a double-ender if possible",
            "double_ender": "the local recording {file} lines up with it: place it {offset_s} s in, clocks drift {drift_ms_per_h} ms per hour",
            "voice_bleed": "{source}'s voice is clearly on {tracks} too ({seconds} s): check gating in the edit",
            "second_voice": "a second voice on {source} ({seconds} s): two people on one mic?",
            "parts": "the recorder was stopped in between: the {parts} parts sit one after the other in the rough cut, in recording order",
            "camera_reference": "camera audio: kept as reference and backup for syncing, not as the main track",
            "plan_ambiguous": "the file name fits several planned recordings ({options}): which one is it?",
            "plan_unknown_day": "the file name says {day}, but the plan has no recording that day: was it moved?",
            "memory_guess": "probably {name}{role} ({confidence} %): {why}. Is that right?",
            "script_not_recorded": "{script} is ready to record, no take yet",
            "script_missing_voice": "{script}: the part of {name} is not recorded yet",
            "script_missing_section": "{script}: \"{section}\" is not spoken yet",
            "plan_conflict": "the plan has {name} as {plan}, {source} says {seen}: the plan counts",
        },
        "why": {"zoom": "usual Zoom recorder", "tascam": "usual Tascam", "field_recorder": "usual field recorder",
                "rode": "usual Røde", "lavalier": "usual lavalier", "smartphone": "usual phone", "camera": "usual camera",
                "studio": "usual studio", "voice_memo": "usual voice memo", "outdoors": "outside as usual",
                "indoors": "indoors as usual", "low": "low voice", "high": "high voice"},
        "roles": {"host": ", host", "guest": ", guest", "voice": ", speaker", None: "",
        },
    },
    "de": {
        "kind": {"studio": "eine Studioaufnahme", "field_recorder": "eine Feldaufnahme", "voice_memo": "ein Sprachmemo",
                 "messenger": "eine Messenger-Sprachnachricht", "remote": "eine Remote-Aufnahme",
                 "camera": "Kameraton", "unknown": "eine Aufnahme unbekannter Herkunft"},
        "app": {"whatsapp": "eine WhatsApp-Sprachnachricht", "telegram": "eine Telegram-Sprachnachricht",
                "signal": "eine Signal-Sprachnachricht", "imessage": "eine iMessage-Audionachricht",
                "iphone_memo": "ein iPhone-Sprachmemo", "android_recorder": "eine Android-Aufnahme",
                "riverside": "eine Riverside-Remote-Aufnahme", "zencastr": "eine Zencastr-Remote-Aufnahme",
                "squadcast": "eine SquadCast-Remote-Aufnahme", "cleanfeed": "eine Cleanfeed-Remote-Aufnahme",
                "zoom": "eine Zoom-Call-Aufnahme", "teams": "eine Teams-Call-Aufnahme"},
        "place": {"small_room": "kleinem Raum oder Studio", "hall": "Halle oder großem Raum", "public_space": "öffentlichem Innenraum",
                  "outdoors_urban": "draußen in der Stadt", "outdoors_nature": "draußen in der Natur"},
        "reverb": {"dry": "eher trocken", "reverberant": "verhallt", "very_reverberant": "stark verhallt"},
        "score": {5: "sehr gut", 4: "gut", 3: "brauchbar"}, "score_low": "schwach",
        "date": lambda w: f" vom {w[8:10]}.{w[5:7]}.{w[:4]}",
        "probably": "Vermutlich {kind}{dev}{date}.",
        "ambience": "Vermutlich eine Atmo ohne Sprache{dev}{date}", "audible": ", zu hören: {sounds}.",
        "session": "Teil {kind}, zusammen mit {others}", "session_ambience": "; Atmo-Spur: {files}.",
        "interview": "eines mehrspurigen Interviews", "podcast": "einer mehrspurigen Podcast-Aufnahme", "multitrack": "einer Mehrspur-Session",
        "synced": "Geräteübergreifend angelegt: {items}.", "by_clock": " (nur nach Uhrzeit)", "by_turns": " (danach, wer wann spricht, auf etwa eine Sekunde)", "drift": ", Drift {d} ms/h",
        "quality": "Qualität {word}", "sounds_like": "Klingt", "like": " nach {place}",
        "cut_off": "Endet möglicherweise mitten im Satz.", "complete": "Der letzte Satz klingt vollständig.",
        "script_part": "Teil {n} des Skripts zu {episode}", "passage": "Eingesprochen ist das Skript {a} {b}.",
        "from": ("vom Anfang", "von etwa {:.0%}"), "to": ("bis zum Ende", "bis etwa {:.0%}"),
        "script": "Passt zum Skript „{name}“", "literal": " und folgt ihm fast wörtlich",
        "partly": " und folgt ihm zu {pct}", "name_only": " (nur über den Dateinamen zugeordnet).",
        "no_script": "Kein Skript zugeordnet", "no_match": "kein Skriptname passt",
        "story_people": "Hier sprechen {n} Leute", "story_one": "Hier spricht eine Person",
        "story_voices": " (der Stimmlage nach {items})", "story_reg": {"high": ("eine Frau", "{k} Frauen"), "low": ("ein Mann", "{k} Männer")},
        "story_and": " und ", "story_first": ", erst {a}", "story_then": ", dann {b}", "story_alone": ", {a}",
        "where": {"small_room": "drinnen in einem kleinen Raum", "hall": "in einer Halle", "public_space": "in einem öffentlichen Innenraum",
                  "outdoors_urban": "draußen auf der Straße", "outdoors_nature": "draußen im Grünen"},
        "tie": "Gleichstand zwischen {names}", "new": "Neue Aufnahme „{file}“", "tip": "Heads-up: ",
        "folder": "Ich habe dir den Ordner angelegt: {path}", "folder_added": "Liegt im bestehenden Folgenordner: {path}", "folder_error": "Ordner fehlt: {error}",
        "weekdays": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
        "update": "Update zur Aufnahme vom {day}: Neue Files sind gelandet.",
        "update_nodate": "Neue Files sind gelandet.",
        "podcast_files": "Die {device}-Dateien gehören zu einer Podcast-Aufnahme: {n} Sprecherspuren sind da ({tracks}).",
        "interview_files": "Die {device}-Dateien gehören zu einem Interview: {n} Sprecherspuren sind da ({tracks})",
        "planned_interview": "Die {device} gehör{s} {the} Interview{place}: {tracks} {are} da",
        "files": ("Datei", "Dateien"), "belong": ("t", "en"), "the": ("zu einem", "zum geplanten"),
        "dn": {"content": {"speech": "Sprecherspur", "ambience": "Atmo"}, "other": "Aufnahme",
               "source": {"studio": "Studio", "field_recorder": "Feldrekorder", "voice_memo": "Sprachmemo",
                          "messenger": "Messenger", "remote": "Remote", "camera": "Kamera"}, "mic": "Mic {n}",
               "addition": {"retake": "Retake", "part": "Teil"}},
        "track_of": "die Spur von {name} ({track})", "are": ["ist", "sind"], "at": " in {place}",
        "ambience_ok": ", die Atmo läuft mit und ist komplett ({file}).",
        "ambience_short": ", aber die Atmo ist kürzer als das Interview ({file}).",
        "no_ambience": ", keine Atmo-Spur.",
        "track_quality": "Ton: {items}.", "take": "{take} nehmen, {over} {why}.",
        "light": {"green": "🟢", "yellow": "🟡", "red": "🔴"},
        "light_why": {"very_reverberant": "hallt stark", "reverberant": "hallt", "snr": "rauscht", "noise_floor": "rauscht",
                      "bleed": "hat Übersprechen", "dnsmos": "klingt dumpf", "level_spread": "schwankt im Pegel"}, "device_files": "", "lead": "Im Vordergrund: {items}.",
        "voices": "Stimmen: {items}.", "voice_n": "Stimme {n}",
        "unread": ("Eine Aufnahme konnte ich nicht lesen, ich versuche es beim nächsten Lauf wieder.",
                   "{n} Aufnahmen konnte ich nicht lesen, ich versuche es beim nächsten Lauf wieder."),
        "no_text": ("Eine Aufnahme ließ sich nicht transkribieren und hat deshalb keinen Text.",
                    "{n} Aufnahmen ließen sich nicht transkribieren und haben deshalb keinen Text."),
        "folder_done": "[takemap · {name}] Dein Projekt ist transkribiert",
        "folder_open": "[takemap · {name}] Noch nicht fertig",
        "folder_empty": "[takemap · {name}] Keine Aufnahmen gefunden",
        "folder_count": "{done} von {total} Aufnahmen sind transkribiert.",
        "folder_again": "{n} sind noch offen. Starte den Ordner noch einmal, dann mache ich dort weiter.",
        "folder_unsorted": "Alle {total} Aufnahmen sind transkribiert, aber beim Zuordnen gab es einen Fehler. Deshalb zeigt die App "
                           "die Transkripte noch nicht. Sie sind gespeichert, nichts muss neu transkribiert werden.",
        "folder_access": "Entweder ist der Ordner leer, oder macOS lässt Python ihn nicht lesen.",
        "stopped_subject": "[takemap] Lauf angehalten",
        "stopped": "takemap hat den Lauf wegen dieses Problems angehalten:\n\n{reason}\n\n"
                   "Deine Aufnahmen sind unverändert. Der nächste Lauf versucht es wieder. Details stehen in launchd.err.log.\n",
        "missed_subject": "[takemap] Geplante Aufnahme fehlt",
        "missed": "Heads-up: Für {what} am {day}{time} ist noch keine Aufnahme da. Wurde sie verschoben, oder fehlt nur der Upload?",
        "missed_kind": {"interview": "das geplante Interview", "host": "die geplante Moderation"},
        "missed_any": "die geplante Aufnahme", "missed_time": " um {time} Uhr",
        "drives_subject": "[takemap] Externe Platte nicht angeschlossen",
        "drive_away": "Heads-up: Die Platte „{name}“ war seit {day} nicht mehr angeschlossen. Darauf liegen {n} Aufnahme(n) "
                      "aus dem Archiv; sie bleiben im Index und auffindbar, zum Öffnen die Platte anschließen.",
        "head_archive": "Das Archiv umfasst {n} Sessions.", "head_archive_one": "Das Archiv umfasst eine Session.", "head_who": "{a} hat{day} {what}{with_} aufgenommen.",
        "head_none": "Neu{day}: {what}.", "head_with": " mit {b}", "head_day": " am {day}", "head_and": " und ",
        "head_more": "Dazu {n} weitere Sessions.",
        "head_kind": {"interview": "ein neues Interview", "podcast": "eine neue Podcast-Aufnahme", "studio_interview": "ein neues Studio-Interview",
                      "studio": "eine neue Studioaufnahme", "field": "eine neue Feldaufnahme", "memo": "ein neues Sprachmemo",
                      "ambience": "eine neue Atmo", "whatsapp": "eine neue WhatsApp-Nachricht", "other": "eine neue Aufnahme"},
        "kicker": "takemap · Archiv-Update · {when}", "figures": ("Sessions", "Stunden Material", "Spuren"),
        "open_timeline": "Das ganze Archiv als Zeitleiste öffnen",
        "status": "Archiv: {sessions} Sessions, {hours:.1f} h, {tracks} Spuren.",
        "status_project": " Projekt: {scripts} Skripte", "status_next": ", nächste geplante Aufnahme {day}",
        "subject_one": "[takemap] Neue Aufnahme: {file}", "subject_many": "[takemap] {n} neue Aufnahmen",
        "tips": {
            "noise_floor": "Grundrauschen {value} dBFS (Ziel ≤ {limit:.0f}): Gain-Staging prüfen, im Schnitt notfalls mit DeepFilterNet entrauschen",
            "snr": "wenig Abstand zwischen Stimme und Rauschen: Mikro näher an die Quelle, ggf. DeepFilterNet",
            "reverb": "Raum ist deutlich hörbar: näher ans Mikro oder Raum dämpfen, im Schnitt ggf. De-Reverb",
            "disturbance": "Störgeräusch von außen ({sounds}): Stelle vor dem Schnitt anhören",
            "level_spread": "Stimme schwankt stark im Pegel: Abstand zum Mikro konstant halten, im Schnitt Clip-Gain/Leveler",
            "missing_tracks": "Interview war mit {planned} Spuren geplant, nur {found} ist da",
            "mobile_long": "Handy-/Messenger-Audio, {minutes} Min. lang: gut für kurze Einspieler, nicht für lange Strecken sendefähig",
            "joined": "gehört zu {file}: Beide sprechen abwechselnd. Auf etwa eine Sekunde angelegt, der vorhandene Rohschnitt bleibt unverändert",
            "second_script": "in dieser Aufnahme wird noch ein zweites Skript gelesen: {script}",
            "unclosed": "die Datei wurde nie sauber abgeschlossen und enthält {seconds} s. Bitte prüfen, ob etwas fehlt",
            "remote": "Remote-Interview: Mikro des Gastes prüfen",
            "bleed": "{source} spricht in {tracks} über (nur {db} dB Abstand): im Schnitt Gate oder Phase prüfen",
            "remote_local": "lokale Aufnahme gleicher Länge gefunden ({files}), als Double-Ender nutzen, wenn sie besser klingt",
            "remote_no_local": "keine lokale Aufnahme des Gastes gefunden, wenn möglich Double-Ender anfragen",
            "double_ender": "die lokale Aufnahme {file} passt dazu: bei {offset_s} s anlegen, die Uhren driften {drift_ms_per_h} ms pro Stunde",
            "voice_bleed": "die Stimme von {source} ist deutlich auch auf {tracks} ({seconds} s): im Schnitt Gate prüfen",
            "second_voice": "eine zweite Stimme auf {source} ({seconds} s): zwei Personen an einem Mikro?",
            "parts": "der Recorder wurde zwischendurch gestoppt: die {parts} Teile liegen im Rohschnitt in Aufnahmereihenfolge hintereinander",
            "camera_reference": "Kameraton: dient als Referenz und Backup zum Anlegen, nicht als Hauptspur",
            "plan_ambiguous": "der Dateiname passt zu mehreren geplanten Aufnahmen ({options}): welche ist es?",
            "plan_unknown_day": "im Dateinamen steht {day}, laut Plan gab es an dem Tag keine Aufnahme: wurde sie verschoben?",
            "memory_guess": "vermutlich {name}{role} ({confidence} %): {why}. Stimmt das?",
            "script_not_recorded": "{script} ist aufnahmebereit, aber noch ohne Take",
            "script_missing_voice": "{script}: der Part von {name} ist noch nicht aufgenommen",
            "script_missing_section": "{script}: „{section}“ ist noch nicht eingesprochen",
            "plan_conflict": "laut Plan ist {name} {plan}, {source} sagt {seen}: der Plan gilt",
        },
        "why": {"zoom": "üblicher Zoom-Rekorder", "tascam": "übliches Tascam", "field_recorder": "üblicher Feldrekorder",
                "rode": "übliches Røde", "lavalier": "übliches Ansteckmikro", "smartphone": "übliches Handy",
                "camera": "übliche Kamera", "studio": "übliches Studio", "voice_memo": "übliches Sprachmemo",
                "outdoors": "wie meist draußen", "indoors": "wie meist drinnen", "low": "tiefe Stimme", "high": "hohe Stimme"},
        "roles": {"host": ", Host", "guest": ", Gast", "voice": ", Sprecher:in", None: "",
        },
    },
}


def _fmt(template: str, item: dict) -> str:
    return template.format(**{k: ", ".join(map(str, v)) if isinstance(v, list) else v for k, v in item.items() if k != "code"})


def marks(rep: dict, person: str | None = None, lang: str = LANG) -> list[dict]:
    """What the rough cut shows on a track, in file time: where it was recorded (a region per place),
    who speaks when (turns of 3 s or more, pauses under 3 s bridged) and the heads-ups at the spot where it is
    worst (noise, reverb, disturbance); file-wide ones such as the noise floor at the start."""
    t, dur, out = TEXT[lang], rep.get("duration_s") or 0, []
    changes = rep.get("place_changes") or []
    for i, (start, code) in enumerate(changes):
        end = changes[i + 1][0] if i + 1 < len(changes) else dur
        out.append({"kind": "place", "code": code, "start": start, "end": end, "text": t["where"][code][:1].upper() + t["where"][code][1:]})
    for i, v in enumerate(rep.get("_voices") or []):
        sp = (rep.get("speakers") or [])[i] if i < len(rep.get("speakers") or []) else {}
        label = sp.get("name") or (person if i == 0 else None) or t["voice_n"].format(n=i + 1)
        turns: list[list[float]] = []
        for a, b in v.get("spans") or []:
            if turns and a - turns[-1][1] < 3:
                turns[-1][1] = b
            else:
                turns.append([a, b])
        out += [{"kind": "speaker", "start": a, "end": b, "text": label} for a, b in turns if b - a >= 3]
    out += [{"kind": "note", "start": x.get("at", 0.0), "text": _fmt(t["tips"][x["code"]], x)}
            for x in rep.get("tips") or [] if x.get("code") in t["tips"]]
    if rep.get("cut_off"):
        out.append({"kind": "note", "start": max(0.0, dur - 1), "text": t["cut_off"].rstrip(".")})
    return out


def display_name(rep: dict, person: dict | None = None, lang: str = LANG) -> str:
    """Readable track name for index, mail and folders, e.g. "Person A, voice track, studio, mic 1".
    The original file keeps its name and place; this name only points to it."""
    t = TEXT[lang]["dn"]
    add = rep.get("name_parts") or {}
    mic = re.fullmatch(r"(?:tr|mic|ch)(\d+)", _track(rep["file"]).lower())
    parts = [(person or {}).get("name"), t["content"].get(rep.get("content"), t["other"]),
             t["source"].get(rep.get("source_type")), t["mic"].format(n=int(mic.group(1))) if mic else None,
             f"{t['addition']['part']} {int(add['part'])}" if add.get("part") else t["addition"].get(add.get("addition"))]
    return ", ".join(p for p in parts if p)


def story(rep: dict, t: dict) -> str | None:
    """Plain words for a recording nobody assigned yet: how many talk, which voices, where it moves.
    E.g. "Here 3 people talk (by pitch one woman and 2 men), first indoors in a small room, then outside in the street." """
    sp, pl = rep.get("speakers") or [], [p for p in rep.get("places") or [] if p in t["where"]]
    if not sp and not pl:
        return None
    line = (t["story_one"] if len(sp) == 1 else t["story_people"].format(n=len(sp))) if sp else ""
    regs = [s.get("register") for s in sp]
    items = [(one if k == 1 else many.format(k=k)) for reg, (one, many) in t["story_reg"].items() if (k := regs.count(reg))]
    if items and len(sp) > 1:
        line += t["story_voices"].format(items=t["story_and"].join(items))
    if pl:
        w = [t["where"][p] for p in pl]
        line += (t["story_first"].format(a=w[0]) + "".join(t["story_then"].format(b=b) for b in w[1:])) if len(w) > 1 \
            else t["story_alone"].format(a=w[0])
    return (line.lstrip(", ")[:1].upper() + line.lstrip(", ")[1:] + ".") if line else None


def script_part(reps: list[dict], lang: str = LANG) -> str | None:
    """"part 2 of the script for S5E6", if that is what this session is."""
    speech = next((r for r in reps if r.get("content") == "speech"), None)
    parts = (speech or {}).get("name_parts") or {}
    if not (parts.get("part") and parts.get("code") and reads_script(reps)):
        return None
    return TEXT[lang]["script_part"].format(n=int(parts["part"]), episode=code(parts["code"]))


def headline(sessions: int, new: list[tuple], lang: str = LANG) -> str:
    """Top of the update mail as a story: "The archive holds 7 sessions. Person A recorded a new studio interview
    with Person B on Saturday." new = [(kind, people in track order, recorded_at)], kind as on the timeline
    (plus "studio_interview"), optionally with the words to use instead (script_part). The first person is the one who recorded, the others are with them."""
    t = TEXT[lang]
    out = [t["head_archive_one" if sessions == 1 else "head_archive"].format(n=sessions)]
    for kind, people, when, *words in new[:3]:
        what = next(filter(None, words), None) or t["head_kind"].get(kind, t["head_kind"]["other"])
        day = t["head_day"].format(day=t["weekdays"][date.fromisoformat(when[:10]).weekday()]) if when else ""
        if people:
            with_ = t["head_with"].format(b=t["head_and"].join(people[1:])) if people[1:] else ""
            out.append(t["head_who"].format(a=people[0], what=what, with_=with_, day=day))
        else:
            line = t["head_none"].format(what=what, day=day)
            out.append(line[0].upper() + line[1:])
    if len(new) > 3:
        out.append(t["head_more"].format(n=len(new) - 3))
    return " ".join(out)


def subject(files: list[str], lang: str = LANG) -> str:
    t = TEXT[lang]
    return t["subject_one"].format(file=files[0]) if len(files) == 1 else t["subject_many"].format(n=len(files))


def missed_text(entries: list[dict], lang: str = LANG) -> tuple[str, str]:
    """Subject and body for planned appointments without a recording (project_docs.missed_recordings)."""
    t = TEXT[lang]
    lines = [t["missed"].format(what=t["missed_kind"].get(e.get("kind"), t["missed_any"])
                                + (t["at"].format(place=e["location"]) if e.get("location") else ""),
                                day=_day(e["date"], t, lang),
                                time=t["missed_time"].format(time=e["time"]) if e.get("time") else "")
             for e in entries]
    return t["missed_subject"], "\n\n".join(lines) + "\n"


def drives_text(drives: list[dict], lang: str = LANG) -> tuple[str, str]:
    """Subject and body for known external drives that have been unplugged a while (sources.update_memory)."""
    t = TEXT[lang]
    lines = [t["drive_away"].format(name=d["name"], day=_day(d["last_seen"], t, lang), n=d["recordings"]) for d in drives]
    return t["drives_subject"], "\n\n".join(lines) + "\n"


def unread_text(unread: int, no_text: int, lang: str = LANG) -> str:
    """The one line about recordings that gave trouble. Empty if there were none."""
    t = TEXT[lang]
    return " ".join(t[key][n > 1].format(n=n) for key, n in (("unread", unread), ("no_text", no_text)) if n)


def stopped_text(reason: str, lang: str = LANG) -> tuple[str, str]:
    """Subject and body for the operator when an error ended the run (problems.announce_stop)."""
    return TEXT[lang]["stopped_subject"], TEXT[lang]["stopped"].format(reason=reason)


def folder_text(name: str, total: int, done: int, left: int, stopped: bool, lang: str = LANG) -> tuple[str, str]:
    """Subject and body when a background folder ends (background.py). done: with a transcript, left: not indexed."""
    t = TEXT[lang]
    if (left or stopped) and total and done == total:
        key, lines = "folder_open", [t["folder_unsorted"].format(total=total)]
    elif left or stopped:
        key, lines = "folder_open", [t["folder_count"].format(done=done, total=total), t["folder_again"].format(n=left)]
    elif not total:
        key, lines = "folder_empty", [t["folder_access"]]
    else:
        key, lines = "folder_done", [t["folder_count"].format(done=done, total=total), unread_text(0, total - done, lang)]
    return t[key].format(name=name), " ".join(filter(None, lines))


def status_text(archive_status: dict, project: dict, today: date, lang: str = LANG, archive: bool = True) -> str:
    """Archive and project status line for every update mail (archive=False: project part only, the HTML mail shows figures)."""
    t = TEXT[lang]
    out = t["status"].format(**archive_status) if archive else ""
    scripts = sum(d.get("kind") == "script" for d in project.get("documents") or [])
    upcoming = sorted(e["date"] for e in project.get("plan") or [] if e.get("date") and e["date"] >= today.isoformat())
    if scripts or upcoming:
        out = (out + t["status_project"].format(scripts=scripts)).lstrip() + (t["status_next"].format(day=_day(upcoming[0], t, lang))
                                                              if upcoming else "") + "."
    return out


def crumbs(escaped: str) -> str:
    """Local paths in mail text as a calm folder trail ("1. Edit › 2 Edit › Show S01E02") instead of one long string;
    the full path stays in the tooltip. Takes text that is already HTML-escaped."""
    def trail(m: re.Match) -> str:
        parts = [x.strip() for x in m.group(0).rstrip(" .").split("/") if x.strip()]
        shown = parts[-3:-1] + [episode_title(parts[-1])] if parts else []
        chips = ' <span style="color:#a5a196">›</span> '.join(shown[:-1] + [f"<b>{shown[-1]}</b>"]) if shown else ""
        return (f'<span title="{m.group(0)}" style="display:inline-block;background:{SAND};border-radius:6px;'
                f'padding:2px 8px;font-size:13px;color:{INK}">📁 {chips}</span>')
    escaped = re.sub(r"(?:Link: )?(https?://[^\s<]+)", lambda m: f'<a href="{m.group(1)}" style="color:{RED}">'
                     + "Link</a>", escaped)  # a word to click, never a bare URL
    return re.sub(r"/(?:Users|Volumes|home)/[^\n<]+", trail, escaped)  # shortcut: a path runs to the end of its line


def update_summary(kinds: list[str], count: int, lang: str = LANG) -> tuple[str, str]:
    de = lang == "de"
    single = {
        "interview": ("Ein Interview.", "One interview."),
        "studio_interview": ("Ein Studiointerview.", "One studio interview."),
        "podcast": ("Eine Podcast-Aufnahme.", "One podcast recording."),
        "studio": ("Eine Studioaufnahme.", "One studio recording."),
        "ambience": ("Eine Atmo.", "One ambience recording."),
        "field": ("Eine Reportage.", "One field recording."),
        "memo": ("Ein Sprachmemo.", "One voice memo."),
        "whatsapp": ("Eine WhatsApp-Nachricht.", "One WhatsApp message."),
        "other": ("Eine Aufnahme.", "One recording."),
    }
    first = (single.get(kinds[0], single["other"])[0 if de else 1] if len(kinds) == 1
             else f"{len(kinds)} Sessions." if de else f"{len(kinds)} sessions.")
    if de:
        second = {1: "Eine neue Datei.", 2: "Zwei neue Dateien.", 3: "Drei neue Dateien."}.get(count, f"{count} neue Dateien.")
    else:
        second = {1: "One new file.", 2: "Two new files.", 3: "Three new files."}.get(count, f"{count} new files.")
    return first, second


SANS = "'Schibsted Grotesk','Helvetica Neue',Helvetica,Arial,sans-serif"  # the app's typeface where it is installed
INK, RED, SAND, PAPER, LINE, SOFT = "#161614", "#be2616", "#e6e1d3", "#f3f0e7", "#c3bfb5", "#625f58"  # as in macos/web/style.css
SHEET, CREAM, MID, FAINT, KNOWN = "#1f5638", "#f3f0e7", "#c0cabc", "#6c8f78", "#8fae9a"  # the calendar card, as in macos/web/calendar.css

CALENDAR_TEXT = {
    "en": {"months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), "days": "MTWTFSS", "count": ("1 recording", "{n} recordings"),
           "new": "New", "known": "Already there", "many": "Several in one day", "today": "Today", "more": "and {n} more"},
    "de": {"months": "Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split(), "days": "MDMDFSS", "count": ("1 Aufnahme", "{n} Aufnahmen"),
           "new": "Neu", "known": "Schon da", "many": "Mehrere an einem Tag", "today": "Heute", "more": "und {n} weitere"},
}


def shell(content: str, aside: str = "", lang: str = LANG) -> str:
    """The frame of every mail, in the look of the Mac app: sand header, paper, one typeface, few lines."""
    return f"""<!DOCTYPE html><html lang="{html.escape(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>@media only screen and (max-width:640px) {{
.fold {{display:block!important;width:auto!important;border-left:0!important}} .quiet {{display:none!important}} .takes {{padding:0 22px 16px 28px!important}}
.pad {{padding-left:19px!important;padding-right:19px!important}} .heading {{font-size:32px!important}}
}}</style></head><body style="margin:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{PAPER}"><tr><td align="center">
<table role="presentation" width="720" cellpadding="0" cellspacing="0" style="max-width:720px;width:100%;color:{INK};font:16px/1.5 {SANS};overflow-wrap:anywhere">
<tr><td class="pad" bgcolor="{SAND}" style="padding:13px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="font:bold 20px/1 {SANS};letter-spacing:-.8px;color:{INK}">takemap</td>
<td align="right" style="font:14px/1 {SANS};color:{SOFT}">{html.escape(aside)}</td></tr></table></td></tr>
<tr><td class="pad" style="padding:32px 32px 44px">{content}</td></tr></table></td></tr></table></body></html>"""


def heading(text: str) -> str:
    return (f'<h1 class="heading" style="font:bold 40px/1.05 {SANS};letter-spacing:-1.6px;color:{INK};margin:0 0 24px">'
            f'{html.escape(text)}</h1>')


def paragraphs(body: str) -> str:
    return "".join(f'<hr style="border:0;border-top:1px solid {LINE};margin:26px 0">' if p.startswith("――") else
                   f'<p style="margin:0 0 16px">{crumbs(html.escape(p)).replace(chr(10), "<br>")}</p>'
                   for p in body.strip().split("\n\n") if p.strip())


def _clock(seconds: float) -> str:
    return f"{int(seconds // 3600):02}:{int(seconds // 60 % 60):02}:{int(seconds % 60):02}"


def _circle(size: int, style: str, text: object = "") -> str:
    return (f'<div style="width:{size}px;height:{size}px;border-radius:50%;margin:0 auto;font:bold 12px/{size}px {SANS};'
            f'text-align:center;color:{SHEET};{style}">{text}</div>')


def calendar_card(archive: dict, new: list[str], lang: str = LANG, today: date | None = None) -> str:
    """The app's recording calendar for a mail: two months, the new sessions bright, and the latest new day as a list.
    Tables and round boxes instead of a picture: sharp at any size, and shown when a mail program blocks images.
    shortcut: Outlook with the Word engine shows no circles, draw a picture again if a customer uses it."""
    t, today = CALENDAR_TEXT[lang], today or date.today()
    days: dict[date, list[dict]] = {}
    for s in timeline.sessions(archive, set(new)):
        if s["at"] or s["new"]:  # a new one without a date counts as today
            days.setdefault(date.fromisoformat(s["at"][:10]) if s["at"] else today, []).append(s)
    fresh = {d for d, ss in days.items() if any(s["new"] for s in ss)}
    if not fresh:
        return ""
    count = lambda ss: t["count"][len(ss) > 1].format(n=len(ss))  # noqa: E731
    total = lambda ss: sum(s["duration_s"] for s in ss)  # noqa: E731
    named = lambda d: f"{d.day}{'.' if lang == 'de' else ''} {t['months'][d.month - 1]} {d.year}"  # noqa: E731

    def cell(d: date) -> str:
        ss = days.get(d)
        if ss:  # sized as in the app: the area grows with the length and is full at six hours
            size = round(max(16 if len(ss) > 1 else 8, min(22, 8 + 14 * math.sqrt(total(ss) / 21600))))
            mark = _circle(size, f"background:{CREAM if d in fresh else KNOWN}", len(ss) if len(ss) > 1 else "")
            return f'<td height="24" title="{named(d)} · {count(ss)} · {_clock(total(ss))}">{mark}</td>'
        dot = _circle(4, f"border:1px solid {FAINT};box-sizing:border-box") if d > today else _circle(3, f"background:{MID}")
        if d == today:
            dot = _circle(20, f"border:1px solid {CREAM};box-sizing:border-box")
        return f'<td height="24">{dot}</td>'

    def month(year: int, m: int) -> str:
        weeks = "".join("<tr>" + "".join(cell(date(year, m, n)) if n else '<td height="24"></td>' for n in week) + "</tr>"
                        for week in calendar.monthcalendar(year, m))
        letters = "".join(f'<td width="24" height="24" align="center" style="font-size:11px;color:{MID}">{x}</td>' for x in t["days"])
        return (f'<td class="fold{"" if any((d.year, d.month) == (year, m) for d in fresh) else " quiet"}" style="vertical-align:top;padding:22px 20px 16px 20px">'
                f'<div style="font-size:15px;line-height:20px;padding:0 0 4px 8px"><b>{t["months"][m - 1]}</b> <span style="color:{MID}">{year}</span></div>'
                f'<table role="presentation" width="168" cellpadding="0" cellspacing="0" style="line-height:1"><tr>{letters}</tr>{weeks}</table></td>')

    # Months with new recordings first, even for an import from a much older card.
    used = {(d.year, d.month): d in fresh for d in sorted(days, key=lambda d: d in fresh)}
    shown = sorted(sorted(used, key=lambda k: (used[k], k))[-2:])
    if len(shown) == 1:
        year, m = shown[0]
        shown.insert(0, (year, m - 1) if m > 1 else (year - 1, 12))

    latest = max(fresh)
    takes = [s for s in days[latest] if s["new"]]
    rows = ""
    for s in takes[:4]:
        first = archive[s["tracks"][0]["original"]]
        kind = timeline.CATEGORIES[timeline.recording_kind({**first, "kind": s["kind"]})][1 if lang == "de" else 2]
        episode = code(s["tracks"][0]["episode"] or "")
        rows += (f'<tr><td style="padding:3px 0">{html.escape(" · ".join(filter(None, [kind, episode])))}</td>'
                 f'<td align="right" style="padding:3px 0;font-size:14px;color:{MID}">{_clock(s["duration_s"])}</td></tr>')
    if len(takes) > 4:
        rows += f'<tr><td colspan="2" style="padding:3px 0;color:{MID}">{t["more"].format(n=len(takes) - 4)}</td></tr>'
    weekday = TEXT[lang]["weekdays"][latest.weekday()]
    panel = (f'<div style="font:bold 22px/1.1 {SANS};letter-spacing:-.5px">{named(latest)}</div>'
             f'<div style="font-size:14px;color:{MID};padding:4px 0 8px">{weekday} · {count(takes)}</div>'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font:15px/21px {SANS};color:{CREAM}">{rows}</table>')

    signs = [(_circle(12, f"background:{CREAM}"), t["new"])]
    seen = [d for d in days if (d.year, d.month) in shown]
    if any(d not in fresh for d in seen):
        signs.append((_circle(12, f"background:{KNOWN}"), t["known"]))
    if any(len(days[d]) > 1 for d in seen):
        signs.append((_circle(16, f"background:{CREAM}", 2), t["many"]))
    if (today.year, today.month) in shown and today not in days:
        signs.append((_circle(14, f"border:1px solid {CREAM};box-sizing:border-box"), t["today"]))
    key = "".join(f'<span style="display:inline-block;white-space:nowrap;margin-right:18px"><span style="display:inline-block;'
                  f'vertical-align:middle;margin-right:7px">{sign}</span>{word}</span>' for sign, word in signs)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{SHEET}" style="background:{SHEET};color:{CREAM};'
            f'font:16px/1.5 {SANS};border-radius:6px 6px 28px 28px;margin-top:26px"><tr>{"".join(month(*k) for k in shown)}'
            f'<td class="fold takes" width="100%" style="vertical-align:top;padding:22px 22px 16px 20px;border-left:1px dashed {FAINT}">{panel}</td></tr>'
            f'<tr><td colspan="3" style="border-top:1px dashed {FAINT};padding:10px 22px 14px 28px;font-size:13px;color:{MID}">{key}</td></tr></table>')


def mail_html(title: str, body: str, figures: dict, timeline_url: str, card: str, lang: str = LANG,
              extra: str = "", *, summary: tuple[str, str] | None = None) -> str:
    """The update mail: what is new above the calendar (calendar_card), then the check list, the sessions and the archive in figures."""
    t, e = TEXT[lang], html.escape
    de = lang == "de"
    hours = f"{figures['hours']:.1f}"
    nums = (figures["sessions"], hours.replace(".", ",") if de else hours, figures["tracks"])
    cells = "".join(f'<td width="33%" style="padding:18px 8px 0 0;vertical-align:top"><div style="font:bold 28px/1.1 {SANS};'
                    f'letter-spacing:-1px">{n}</div><div style="font-size:14px;color:{SOFT}">{e(lab)}</div></td>'
                    for n, lab in zip(nums, t["figures"]))
    example = "„Welche Folgen sind gemastert?“" if de else "“Which episodes are mastered?”"
    reply = ("Antworte auf diese Mail, um im Projekt zu suchen, zum Beispiel:" if de else
             "Reply to this email to search the project, for example:")
    link = (f'<div style="margin-top:16px"><a href="{e(timeline_url)}" style="color:{RED};text-decoration:none">'
            f'{"In der Zeitleiste öffnen" if de else "Open the timeline"} &nbsp;→</a></div>') if timeline_url else ""
    lead = (f'<div style="font:bold 24px/1.2 {SANS};letter-spacing:-.6px;margin:0 0 12px"><span style="color:{RED}">{e(summary[0])}</span>'
            f'<br>{e(summary[1])}</div>') if summary else ""
    return shell(f"""{heading("Was ist dazugekommen?" if de else "What’s new in the archive?")}
{lead}<div>{e(title)}</div>{link}{card}
<div style="border-top:1px solid {LINE};margin:28px 0 26px"></div>
{extra}{paragraphs(body)}<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid {LINE};margin-top:26px"><tr>{cells}</tr></table>
<p style="margin:28px 0 0;color:{SOFT}">{reply}<br><span style="color:{INK}">{example}</span></p>""", f"{datetime.now():%d.%m.%Y, %H:%M}", lang)


def mail_text(rep: dict, ws: dict, link: str, lang: str = LANG) -> str:
    """A short readable paragraph per recording instead of a data dump."""
    t = TEXT[lang]
    when = rep.get("recorded_at")
    date = t["date"](when) if when else ""
    dev = f" ({rep['device']})" if rep.get("device") else ""
    if rep.get("content") == "ambience":
        sounds = ", ".join(lb for lb, _ in rep.get("sounds") or [])
        first = t["ambience"].format(dev=dev, date=date) + (t["audible"].format(sounds=sounds) if sounds else ".")
    else:
        kind = t["app"].get(rep.get("source_app")) or t["kind"].get(rep.get("source_type"), t["kind"]["unknown"])
        first = t["probably"].format(kind=kind, dev=dev, date=date)
    out = [first]
    parts = rep.get("name_parts") or {}
    if parts.get("code"):
        show, season, episode = parts["code"].split()
        label = (f"{show} · Staffel {int(season[1:])}, Folge {int(episode[1:])}" if lang == "de"
                 else f"{show} · Season {int(season[1:])}, episode {int(episode[1:])}")
        if parts.get("part"):
            label += (" · Teil " if lang == "de" else " · Part ") + str(parts["part"])
        out.insert(0, label)

    g = rep.get("session") or {}
    if g.get("kind") and g["kind"] != "single":
        shown = g.get("display_names") or {}
        others = ", ".join(shown.get(f, f) for f in g["files"] if f != track_key(rep))
        kind = t.get(g["kind"].removeprefix("multitrack_"), t["multitrack"])
        out.append(t["session"].format(kind=kind, others=others) +
                   (t["session_ambience"].format(files=", ".join(shown.get(f, f) for f in g["ambience"])) if g.get("ambience") else "."))

    q, r = rep.get("quality"), rep.get("room")
    if lt := light(rep):
        word = t["score"].get(q["score"], t["score_low"])
        out.append(t["quality"].format(word=f"{t['light'][lt['light']]} {word}") + (f", {t['light_why'][lt['why']]}." if lt["why"] else "."))
    if r and (r.get("place") or r.get("reverb")):
        place = t["place"].get(r.get("place")) if r.get("place") else None
        reverb = t["reverb"].get(r.get("reverb")) if r.get("reverb") else None
        out.append(t["sounds_like"] + (t["like"].format(place=place) if place else "") + ("," if place and reverb else "")
                   + (f" {reverb}" if reverb else "") + ".")
    if len(rep.get("speakers") or []) >= 2:
        out.append(t["voices"].format(items=", ".join(f"{s['name'] or t['voice_n'].format(n=i + 1)} {s['share']:.0%}"
                                                       for i, s in enumerate(rep["speakers"]))))
    if rep.get("content") == "speech":
        out.append({True: t["cut_off"], False: t["complete"]}.get(rep.get("cut_off")))

    fid = rep.get("script_fidelity")
    if rep.get("script"):
        how = t["literal"] if fid and fid >= 0.85 else t["partly"].format(pct=f"{fid:.0%}") if fid else ""
        if parts.get("code") and fid is not None:
            how = f". Textähnlichkeit mit dem Transkript {fid:.0%}" if lang == "de" else f". Transcript similarity {fid:.0%}"
        out.append(t["script"].format(name=rep["script"]) + how +
                   (t["name_only"] if rep.get("stage") == "C" and fid is None else "."))
        a, b = rep.get("script_passage") or (0, 1)
        if reads_script([rep]) and (a > .1 or b < .9):  # a script starts with notes and ends with sources
            out.append(t["passage"].format(a=t["from"][a > .1].format(a), b=t["to"][b < .9].format(b)))
    else:
        reason = rep.get("reason") or {}
        why = t["tie"].format(names=", ".join(reason["names"])) if reason.get("code") == "tie" else t["no_match"]
        if parts.get("code") and reason.get("code") != "tie":
            out.append("Für diese Folge habe ich kein passendes Skript gefunden." if lang == "de"
                       else "I couldn't find a matching script for this episode.")
        else:
            out.append(f"{t['no_script']}: {why}.")
        out.append(story(rep, t))

    lines = [t["new"].format(file=rep.get("display_name") or rep.get("file")), "", "\n".join(x for x in out if x), ""]
    if rep.get("tips"):  # one sentence per line, no bullets (Denis): skimmable, not a paragraph
        lines += [_heads(t, [_fmt(t["tips"][x["code"]], x) for x in rep["tips"]]), ""]
    if link:
        lines.append(f"Link: {link}")
    if ws:  # empty for shared projects: no paths on this Mac in a customer's mail
        lines.append(t["folder_error"].format(error=ws["error"]) if ws.get("error") else
                     t["folder_added" if ws.get("added") else "folder"].format(path=ws.get("episode_dir")))
    return "\n".join(lines)


def _heads(t: dict, items: list[str]) -> str:
    """Heads-up line, then each point as its own short sentence."""
    return t["tip"].rstrip() + "\n" + "\n".join(i[:1].upper() + i[1:].rstrip(".") + "." for i in items)


def _day(when: str, t: dict, lang: str) -> str:
    d = date.fromisoformat(when[:10])
    return f"{t['weekdays'][d.weekday()]}, " + (t["date"](when).replace(" vom ", "").strip() if lang == "de" else when[:10])


def _track(name: str) -> str:
    """Short track label: ZOOM0001_Tr1.WAV → Tr1 (whole name if there is no track suffix)."""
    stem = name.rsplit(".", 1)[0]
    return stem[len(_track_base(name)):].lstrip("_- ") or name


def session_text(reps: list[dict], ws: dict, links: list[str], lang: str = LANG, plan: dict | None = None) -> str:
    """One update per session. Interviews get no script check: scripts only matter for host/narration takes.
    plan = project_docs.plan_check() result: names per track and what is missing."""
    t, plan = TEXT[lang], plan or {}
    g = reps[0].get("session") or {}
    shown = {track_key(r): r["display_name"] for r in reps if r.get("display_name")}
    filenames = {track_key(r): r["file"] for r in reps}
    lab = lambda f: f"“{shown[f]}”" if f in shown else _track(filenames.get(f, f))  # noqa: E731
    sync = [f"{lab(f)} {s['offset_s']:+.2f} s" + (t["drift"].format(d=s["drift_ms_per_h"]) if s.get("drift_ms_per_h") else "")
            + t.get(f"by_{s['by']}", "") for f, s in (g.get("sync") or {}).items() if s["by"] not in ("reference", "device")]
    sync_line = t["synced"].format(items="; ".join(sync)) if sync else ""
    if g.get("kind") not in ("multitrack_interview", "multitrack_podcast") and plan.get("kind") != "interview":
        return "\n\n".join([mail_text(r, ws, link, lang) for r, link in zip(reps, links)] + ([sync_line] if sync_line else []))
    when = next((r["recorded_at"] for r in reps if r.get("recorded_at")), None)
    voices = [r for r in reps if r.get("content") == "speech"]
    amb = [r for r in reps if r.get("content") == "ambience"]
    dev = next((r["device"] for r in reps if r.get("device")), "") or ""
    out = [t["update"].format(day=_day(when, t, lang)) if when else t["update_nodate"]]
    names = plan.get("names") or {}
    show = g.get("kind") == "multitrack_podcast"
    if show:
        line = t["podcast_files"].format(device=dev or "Studio", n=len(voices), tracks=", ".join(lab(track_key(r)) for r in voices))
    elif names:
        place = (plan.get("entry") or {}).get("location")
        tracks = [lab(track_key(r)) if track_key(r) in shown or track_key(r) not in names
                  else t["track_of"].format(name=names[track_key(r)]["name"], track=_track(r["file"])) for r in voices]
        files = t["files"][len(reps) > 1]
        line = t["planned_interview"].format(device=f"{dev}{'-' if lang == 'de' else ' '}{files}" if dev else files,
                                             s=t["belong"][len(reps) > 1], place=t["at"].format(place=place) if place else "",
                                             tracks=" & ".join(tracks), are=t["are"][len(voices) > 1],
                                             the=t["the"][(plan.get("entry") or {}).get("matched_by") not in ("script", "memory")])
    else:
        line = t["interview_files"].format(device=dev or "Zoom", n=len(voices), tracks=", ".join(lab(track_key(r)) for r in voices))
    if show:
        pass  # a show in the studio needs no ambience
    elif amb:
        longest = max(r.get("duration_s") or 0 for r in voices) if voices else 0
        short = (amb[0].get("duration_s") or 0) < longest - 1
        line += t["ambience_short" if short else "ambience_ok"].format(file=lab(track_key(amb[0])))
    else:
        line += t["no_ambience"]
    out.append(line)
    # a traffic light per track and, with two mics on one voice, which to take: advice, not measurements
    items = [f"{lab(track_key(r))} {t['light'][lt['light']]}" + (f" {t['light_why'][lt['why']]}" if lt["why"] else "")
             for r in voices if (lt := light(r, g.get("bleed")))]
    if items:
        out.append(t["track_quality"].format(items=", ".join(items)))
    out += [t["take"].format(take=lab(a["take"]), over=lab(a["over"]), why=t["light_why"][a["why"]])
            for a in advice(voices, g.get("bleed"))]
    if sync_line:
        out.append(sync_line)
    if g.get("lead_share"):
        out.append(t["lead"].format(items=", ".join(f"{lab(f)} {v:.0%}" for f, v in g["lead_share"].items())))
    r0 = next((r.get("room") for r in voices if r.get("room")), None)
    if r0 and (r0.get("place") or r0.get("reverb")):
        place = t["place"].get(r0.get("place")) if r0.get("place") else None
        reverb = t["reverb"].get(r0.get("reverb")) if r0.get("reverb") else None
        out.append(t["sounds_like"] + (t["like"].format(place=place) if place else "") + ("," if place and reverb else "")
                   + (f" {reverb}" if reverb else "") + ".")
    cut = [lab(track_key(r)) for r in voices if r.get("cut_off")]
    if voices and all(r.get("cut_off") is False for r in voices):
        out.append(t["complete"])
    lines = [" ".join(out[:1]), "", "\n".join(out[1:]), ""]
    heads = [_fmt(t["tips"][x["code"]], x) for x in plan.get("missing") or []]
    heads += [_fmt(t["tips"][x["code"]], dict(x, source=lab(x["source"]), tracks=[lab(f) for f in x["tracks"]]))
              for x in g.get("bleed") or []]
    heads += [f"{lab(track_key(r))}: " + _fmt(t["tips"][x["code"]], x) for r in reps for x in r.get("tips") or []]
    if cut:
        heads.insert(0, f"{', '.join(cut)}: " + t["cut_off"].rstrip(".").lower())
    if heads:
        lines += [_heads(t, heads), ""]
    lines += [f"Link: {link}" for link in links if link]
    if ws:  # empty for shared projects: no paths on this Mac in a customer's mail
        lines.append(t["folder_error"].format(error=ws["error"]) if ws.get("error") else t["folder_added" if ws.get("added") else "folder"].format(path=ws.get("episode_dir")))
    return "\n".join(lines)


FEEDBACK_TEXT = {
    "en": {"subject": "[takemap] {comments} on {script}", "n": ("1 new comment", "{n} new comments"), "one": "one new comment",
           "episode": "episode {n}", "script": "the script", "script_of": "the script of {episode}",
           "commented": "{who} commented on {script}{day}: “{title}”", "wrote": "{who} wrote {comments}", "wrote_more": "{who} {n}",
           "days": (" today, {day}", " yesterday, {day}", " on {day}"), "latest": ", most recently{day}", "and": " and ",
           "new": "These are the new ones. Done and private notes and messages to others are left out.",
           "more": "All points with timecodes are in Feedback_Marker.txt in the edit folder.",
           "headings": {"sound": "Sound", "pronunciation": "Pronunciation", "note": "Notes"}},
    "de": {"subject": "[takemap] {comments} zu {script}", "n": ("1 neuer Kommentar", "{n} neue Kommentare"), "one": "einen neuen Kommentar",
           "episode": "Episode {n}", "script": "das Skript", "script_of": "das Skript von {episode}",
           "commented": "{who} {has}{day} {script} kommentiert: „{title}“", "wrote": "{who} hat {comments} geschrieben", "wrote_more": "{who} {n}",
           "days": (" heute, am {day},", " gestern, am {day},", " am {day}"), "latest": " zuletzt{day}", "and": " und ",
           "new": "Das sind die neuen. Erledigtes, private Notizen und Nachrichten an andere sind raus.",
           "more": "Alle Punkte mit Timecode stehen in Feedback_Marker.txt im Edit-Ordner.",
           "headings": {"sound": "Sound", "pronunciation": "Aussprache", "note": "Hinweise"}},
}
_KINDS = {"sound": "sound", "ton": "sound", "musik": "sound", "music": "sound",
          "aussprache": "pronunciation", "pronunciation": "pronunciation"}
_ABOUT_SOUND = re.compile(r"\b(?:sounds?|klang\w*|drones?|musikbett|soundscape)\b", re.I)  # an unlabelled wish for the sound


def episode_title(folder: str) -> str:
    """'2026-12-17_Kopie von Kopie von Show__S05E08 _Test_' -> 'Show S05E08 Test'"""
    name = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", folder)
    name = re.sub(r"\b(?:Kopie von|Copy of)\s+", "", name, flags=re.I)
    return re.sub(r"\s+", " ", name.replace("_", " ")).strip()


def _norm(s: str | None) -> str:
    return re.sub(r"\W+", " ", s or "").strip().lower()


def _addressees(entries: list[dict], receiver: str) -> tuple[set[str], set[str]]:
    """First names and mail addresses that comments are addressed to and that are not the receiver's."""
    names = {_norm(n) for e in entries for n in re.findall(r"(?<!\S)@([^\W\d_]+)(?![\w.@-])", e.get("content") or "")}
    names |= {_norm((e.get(k) or "").split(" ")[0]) for e in entries for k in ("author", "for")}
    names -= {_norm(receiver.split(" ")[0]), ""}
    # "@team@example.com Kim, here is ...": that mailbox is Kim's
    boxes = {m[1].lower() for e in entries for m in re.finditer(r"(?<!\S)@([\w.+-]+@[\w.-]+\w)\s+([^\W\d_]+),", e.get("content") or "")
             if _norm(m[2]) in names}
    return names, boxes


def feedback_digest(entries: list[dict], receiver: str = "") -> list[dict]:
    """Script comments as the receiver needs them: one per point (the same comment in every script copy counts once),
    without resolved ones and without notes meant for someone else; sorted by kind, then time."""
    out: list[dict] = []
    names, boxes = _addressees(entries, receiver) if receiver else (set(), set())
    for e in entries:
        if e.get("resolved"):
            continue
        content = (e.get("content") or "").strip()
        called = {c.lower() for c in re.findall(r"(?<!\S)@([\w.+-]+(?:@[\w.-]+\w)?)", content)}
        if m := re.match(r"([^\W\d_]+),", content):  # "Kim, can you check ..."
            called.add(_norm(m[1]))
        if called & (names | boxes) and _norm(receiver.split(" ")[0]) not in called:
            continue
        m = re.match(r"^([^:\n]{1,40}):(?!//)\s*(.*)$", content, re.S)
        label, text = (m.group(1).strip(), m.group(2).strip()) if m else ("", content)
        to = re.search(r"\b(?:für|for)\s+(\w+)", label, re.I)
        if to and (_norm(to.group(1)) == _norm((e.get("author") or "").split(" ")[0]) or  # a memo to oneself
                   (receiver and _norm(to.group(1)) != _norm(receiver.split(" ")[0]))):  # meant for someone else
            continue
        kind = _KINDS.get(_norm(label).split(" ")[0] if label else "")
        if not kind and (m := re.match(r"(aussprache|pronunciation)\b[\s:.,-]*", content, re.I)):  # "Aussprache englisch"
            kind, text = "pronunciation", content[m.end():]
        kind = kind or ("sound" if _ABOUT_SOUND.search(content) else "note")
        q, n = _norm(e.get("quote"))[:120], _norm(text)
        twins = [o for o in out if _norm(o.get("quote"))[:120] == q]
        same = next((o for o in twins  # one copy may say a bit more than another
                     if _norm(o["text"]).startswith(n) or n.startswith(_norm(o["text"]))), None)
        word = next((o for o in twins if q and kind == o["kind"] == "pronunciation"), None)
        if same is None and word:  # a second hint on the same word: one line for the word
            word.update(text=f"{word['text']}\n{text}", comments=word["comments"] + 1)
        elif same is None:
            out.append(dict(e, kind=kind, text=text, comments=1))
        elif len(text) > len(same["text"]):
            same.update(e, kind=kind, text=text)
    order = list(FEEDBACK_TEXT["en"]["headings"])
    return sorted(out, key=lambda e: (order.index(e["kind"]), float(e.get("sort_sec") or 0)))


def _time(e: dict) -> str:
    w = e.get("window") or ""
    return "" if w.startswith("ca.") else w.strip("[]").split(" - ")[0]  # a guessed window is no help in the DAW


def _short(s: str, n: int = 90) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def _commented(items: list[dict], today: date, lang: str) -> str:
    """When the comments were written, as said aloud: "yesterday, Sunday, 2027-02-07"."""
    t = FEEDBACK_TEXT[lang]
    days = sorted({date.fromisoformat(i["created"][:10]) for i in items if i.get("created")})
    if not days:
        return ""
    name = TEXT[lang]["weekdays"][days[-1].weekday()]
    day = f"{name}, den {days[-1]:%d.%m.}" if lang == "de" else f"{name}, {days[-1]}"
    ago = (today - days[-1]).days
    out = t["days"][min(ago, 2) if ago >= 0 else 2].format(day=day)
    return t["latest"].format(day=out) if len(days) > 1 else out


def feedback_mail(script: str, items: list[dict], lang: str = LANG, link: str = "", today: date | None = None) -> tuple[str, str, str]:
    """Subject, plain text and HTML: who commented which script when and how much, then one clear list per kind."""
    t, e = FEEDBACK_TEXT[lang], html.escape
    parts = parse_name(re.sub(r"\.(?:txt|md|docx?|gdoc|rtf|odt|pdf|pages)$", "", script, flags=re.I))
    title = re.sub(r"^\([^)]*\)[\s:–-]*", "", parts["title"] or episode_title(script)).strip()
    episode = t["episode"].format(n=int(parts["code"].split()[2][1:])) if parts["code"] else ""
    many = lambda n: t["n"][n > 1].format(n=n)  # noqa: E731
    wrote = Counter()
    for i in items:
        wrote[(i.get("author") or "").split(" ")[0] or "?"] += i.get("comments", 1)
    (first, most), *others = wrote.most_common()
    total = sum(wrote.values())
    comments = many(most) if most > 1 else t["one"]
    who = t["and"].join(filter(None, [", ".join(list(wrote)[:-1]), list(wrote)[-1]]))
    intro = t["commented"].format(who=who, has="haben" if others else "hat", day=_commented(items, today or date.today(), lang),
                                  script=t["script_of"].format(episode=episode) if episode else t["script"], title=title)
    count = ", ".join([t["wrote"].format(who=first, comments=comments)] + [t["wrote_more"].format(who=w, n=n) for w, n in others]) + "."
    headline_ = many(total)[:1].upper() + many(total)[1:]
    text = [intro + (f" ({link})." if link else "."), count, t["new"], ""]
    anchor = f' (<a href="{e(link)}" style="color:{RED}">Link</a>)' if link else ""
    rows = f'<p style="margin:0 0 6px">{e(intro)}{anchor}.</p><p style="margin:0 0 6px">{e(count)}</p><p style="margin:0">{e(t["new"])}</p>'
    for k in t["headings"]:
        group = [i for i in items if i["kind"] == k]
        if not group:
            continue
        text.append(t["headings"][k])
        rows += f'<h2 style="font:bold 20px/1.2 {SANS};letter-spacing:-.4px;margin:32px 0 10px">{e(t["headings"][k])}</h2>'
        for i in group:
            tm, q = _time(i), _short(i.get("quote"), 70).strip("\"“”„ ")
            word = q.rstrip(".,;:") if k == "pronunciation" and len(q) <= 30 else ""  # the quoted word itself: lead with it
            q = "" if word else q
            said = word + (": " if word and i["text"] else "") + i["text"].replace("\n", " · " if word else "\n")
            text.append(f"- {tm + '  ' if tm else ''}{said}" + (f"\n  „{q}“" if q else ""))
            shown = crumbs(e(said[len(word):])).replace(chr(10), "<br>")
            rows += (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                     f'style="border-top:1px solid {LINE};font:16px/1.5 {SANS};color:{INK}"><tr>'
                     f'<td width="60" style="padding:10px 0;vertical-align:top;color:{SOFT}">{e(tm)}</td>'
                     f'<td style="padding:10px 0">{f"<b>{e(word)}</b>" if word else ""}{shown}'
                     + (f'<div style="font-size:14px;color:{SOFT};margin-top:3px">„{e(q)}“</div>' if q else "")
                     + "</td></tr></table>")
        text.append("")
    text.append(t["more"])
    rows += f'<p style="margin:30px 0 0;font-size:14px;color:{SOFT}">{e(t["more"])}</p>'
    about = ": ".join(filter(None, [episode, title]))
    return (t["subject"].format(comments=many(total), script=about), "\n".join(text) + "\n",
            shell(heading(headline_) + rows, f"{datetime.now():%d.%m.%Y, %H:%M}", lang))


def plain_html(body: str) -> str:
    """Any text-only mail (Recall answers, missed recordings, drives) in the calm look, paths as folder trails."""
    return shell(paragraphs(body))
