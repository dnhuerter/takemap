import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import timeline  # noqa: E402
from report_mail import calendar_card, mail_html, status_text  # noqa: E402

ARCHIVE = {
    "/rec/ZOOM0001_Tr1.WAV": {"display_name": "Person A, voice track, studio, mic 1", "session": "s1", "kind": "interview",
                              "recorded_at": "2026-11-07T10:00:00", "duration_s": 3600, "score": 4,
                              "transcript": "we talk about the harbour"},
    "/rec/ZOOM0001_Tr2.WAV": {"display_name": "Person B, voice track, studio, mic 2", "session": "s1", "kind": "interview",
                              "recorded_at": "2026-11-07T10:00:00", "duration_s": 3600, "score": 3},
    "/rec/ZOOM0001_TrLR.WAV": {"display_name": "ambience, field recorder", "session": "s1", "kind": "ambience",
                               "recorded_at": "2026-11-07T10:00:00", "duration_s": 3500},
    "/rec/memo.m4a": {"display_name": "voice memo </script>", "kind": "memo", "outdoors": True,
                      "recorded_at": "2026-11-08T19:00:00", "duration_s": 60},
    "/rec/old.wav": {"display_name": "undated", "kind": "other"},
}


class TimelineTest(unittest.TestCase):
    def test_sessions_group_tracks(self):
        ss = timeline.sessions(ARCHIVE, {"/rec/memo.m4a"})
        self.assertEqual([len(s["tracks"]) for s in ss], [3, 1, 1])
        self.assertEqual(ss[0]["kind"], "interview")  # ambience track does not recolour the session
        self.assertEqual(ss[0]["score"], 3)
        self.assertTrue(ss[1]["new"] and ss[1]["outdoors"])
        self.assertIsNone(ss[2]["at"])  # undated last
        self.assertEqual(timeline.status(ARCHIVE), {"sessions": 3, "hours": (3600 + 60) / 3600, "tracks": 5})

    def test_html_embeds_searchable_data_safely(self):
        page = timeline.html(ARCHIVE)
        self.assertIn("we talk about the harbour", page)
        self.assertNotIn("memo </script>", page)  # cannot break out of the script tag
        self.assertNotIn("/*", page.split("</style>")[1])  # every placeholder is filled
        self.assertIn("base64,AAEAAA", page)  # the typeface travels inside the page

    def test_calendar_card(self):
        card = lambda *new, **kw: calendar_card(ARCHIVE, list(new), today=date(2026, 11, 20), **kw)  # noqa: E731
        page = card("/rec/memo.m4a", lang="de")
        for part in ("<b>Okt</b>", "<b>Nov</b>", "8. Nov 2026", "Sonntag · 1 Aufnahme", "Sprachmemo", "7. Nov 2026 · 1 Aufnahme · 01:00:00", "Heute"):
            self.assertIn(part, page)
        self.assertNotIn("voice memo", page)  # kind and length only, no file or display name
        self.assertIn("20 Nov 2026", card("/rec/old.wav", lang="en"))  # new without a date: today
        self.assertEqual(card(), "")
        old = {"a": {"recorded_at": "2025-01-05", "duration_s": 60}, "b": {"recorded_at": "2026-11-07"}, "c": {"recorded_at": "2026-10-07"}}
        page = calendar_card(old, ["a"], "en", date(2026, 11, 20))  # an old card: its month and the latest one
        self.assertEqual(re.findall(r"<b>(\w+)</b>", page), ["Jan", "Nov"])
        page = calendar_card({"a": {"recorded_at": "2026-01-05"}}, ["a"], "en", date(2026, 11, 20))  # only January: December comes first
        self.assertEqual(re.findall(r"<b>(\w+)</b>", page), ["Dec", "Jan"])
        self.assertNotIn("Today", page)

    def test_status_line(self):
        project = {"documents": [{"kind": "script"}, {"kind": "plan"}],
                   "plan": [{"date": "2026-11-01"}, {"date": "2026-11-12"}]}
        text = status_text(timeline.status(ARCHIVE), project, date(2026, 11, 9), lang="en")
        self.assertEqual(text, "Archive: 3 sessions, 1.0 h, 5 tracks. Project: 1 scripts, next planned recording Thursday, 2026-11-12.")

        self.assertEqual(status_text(timeline.status(ARCHIVE), project, date(2026, 11, 9), lang="en", archive=False),
                         "Project: 1 scripts, next planned recording Thursday, 2026-11-12.")

    def test_mail_html(self):
        page = mail_html("New recording: <A>", "First.\n\n――――\n\nSecond.", timeline.status(ARCHIVE), "http://localhost:8765/timeline.html", "<table>card</table>", lang="en")
        self.assertIn("&lt;A&gt;", page)
        self.assertIn("<table>card</table>", page)
        self.assertIn('<a href="http://localhost:8765/timeline.html"', page)  # Gmail keeps http links, not file://
        self.assertIn("<hr", page)
        self.assertIn(">3</div><div style=\"font-size:14px;color:#625f58\">sessions", page)

    def test_unassigned_session(self):
        archive = {"/rec/a.m4a": {"kind": "memo", "unassigned": True, "story": "One person talks, outside in the street."},
                   "/rec/b.wav": {"kind": "ambience", "session": "s2", "unassigned": True},
                   "/rec/c.wav": {"kind": "interview", "session": "s2", "script": "E1"}}
        ss = {s["id"]: s for s in timeline.sessions(archive)}
        self.assertTrue(ss["/rec/a.m4a"]["unassigned"])
        self.assertFalse(ss["s2"]["unassigned"])  # one assigned track places the session
        self.assertEqual(ss["/rec/a.m4a"]["tracks"][0]["story"], "One person talks, outside in the street.")

    def test_headline_tells_the_story(self):
        from report_mail import headline
        self.assertEqual(headline(7, [("studio_interview", ["Person A", "Person B"], "2026-11-07T10:00:00")], lang="en"),
                         "The archive holds 7 sessions. Person A recorded a new studio interview with Person B on Saturday.")
        self.assertEqual(headline(3, [("memo", [], None)], lang="en"), "The archive holds 3 sessions. A new voice memo arrived.")
        self.assertEqual(headline(7, [("interview", ["Person A", "Person B"], "2026-11-07")], lang="de"),
                         "Das Archiv umfasst 7 Sessions. Person A hat am Samstag ein neues Interview mit Person B aufgenommen.")


if __name__ == "__main__":
    unittest.main()
