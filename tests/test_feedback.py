import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_new_recordings as scan  # noqa: E402
import drive  # noqa: E402
from report_mail import episode_title, feedback_digest, feedback_mail  # noqa: E402


def c(content, quote="", window="[02:02 - 02:16]", resolved=False, sec=122.0):
    return dict(author="Anna Example", content=content, quote=quote, window=window, resolved=resolved, sort_sec=sec)


class FeedbackTest(unittest.TestCase):
    def test_digest_keeps_what_the_receiver_needs(self):
        entries = [
            c("SOUND: echo here", "Some passage"),
            c("SOUND: echo here", "Some passage"),  # same comment in another script copy
            c("SOUND: echo here & credits sound at the end", "Some passage"),  # longer wording wins
            c("SOUND: old idea", "x", resolved=True),
            c("Memo für Anna: rework", "y"),  # memo to herself
            c("Hinweis für Bob: do not record yet", "z"),  # for someone else
            c("Hinweis für Chris: check this", "w"),  # for the receiver
            c("Aussprache: English", "Swiss-Air", window="ca. [00:00 - 01:00]", sec=0),
        ]
        items = feedback_digest(entries, receiver="Chris")
        self.assertEqual([(i["kind"], i["text"]) for i in items],
                         [("sound", "echo here & credits sound at the end"), ("pronunciation", "English"),
                          ("note", "check this")])
        subject, text, html = feedback_mail("Kopie von Kopie von Show!_S01E02 (Pilot): Test", items, "de")
        self.assertEqual(subject, "[takemap] 3 neue Kommentare zu Episode 2: Test")
        self.assertIn("Anna hat das Skript von Episode 2 kommentiert: „Test“.\nAnna hat 3 neue Kommentare geschrieben.", text)
        self.assertIn("- 02:02  echo here", text)
        self.assertIn("- Swiss-Air: English\n", text)  # a guessed time is not shown, a short quote leads
        self.assertIn("Swiss-Air", html)

    def test_mail_says_who_when_and_which_episode(self):
        entries = [dict(c("Aussprache englisch", "West Harbour"), created="2027-02-07T18:00:00"),
                   dict(c("Aussprache: https://example.com/a", "Brandal"), created="2027-02-06T18:00:00"),
                   dict(c("https://example.com/b", "Linden"), created="2027-02-06T18:00:00"),
                   dict(c("Aussprache: englisch", "Brandal"), created="2027-02-06T18:00:00"),
                   c("Aussprache:", "Nordkap"), c("Aussprache: Beides englisch", "Nordkap."),
                   c("Können wir hier ruhigere Sounds nehmen?", "Section 1"),
                   # to the host, in three ways: none of them is for the receiver
                   c("@Kim -> das ergänze ich noch", "[x]"), c("Kim, kannst du die Marker prüfen?", "West"),
                   c("@team@example.com Kim, anbei der nächste Teil", "Section 9"), c("@team@example.com das ist der letzte Part", "Section 14"),
                   c("@Chris bitte prüfen", "Section 3"), c("Hier, ab dieser Stelle, langsamer", "Section 4")]
        items = feedback_digest(entries, receiver="Chris")
        self.assertEqual([(i["kind"], i["text"]) for i in items], [
            ("sound", "Können wir hier ruhigere Sounds nehmen?"), ("pronunciation", "englisch"),
            ("pronunciation", "https://example.com/a\nenglisch"), ("pronunciation", "Beides englisch"),
            ("note", "https://example.com/b"), ("note", "@Chris bitte prüfen"), ("note", "Hier, ab dieser Stelle, langsamer")])
        name = "Kopie von ABC!_S02E07 (Pilot): Glück am Meer.txt"
        subject, text, html = feedback_mail(name, items, "de", "https://example.com/doc", date(2027, 2, 8))
        self.assertEqual(subject, "[takemap] 8 neue Kommentare zu Episode 7: Glück am Meer")
        self.assertIn("Anna hat zuletzt gestern, am Sonntag, den 07.02., das Skript von Episode 7 kommentiert: „Glück am Meer“", text)
        self.assertIn('„Glück am Meer“ (<a href="https://example.com/doc"', html)
        self.assertNotIn(">https://", html)  # a word to click, never a bare address
        self.assertIn("Anna commented on the script of episode 7 yesterday, Sunday, 2027-02-07: “Glück am Meer”",
                      feedback_mail(name, items[1:2], "en", today=date(2027, 2, 8))[1])
        self.assertEqual(len(feedback_digest(entries)), 11)  # receiver unknown: nothing is hidden

    def test_a_new_folder_makes_no_old_comment_new(self):
        comment = lambda i: {"id": i, "content": f"note {i}", "createdTime": "2027-02-07T10:00:00Z"}  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.multiple(scan, FEEDBACK_STATE_FILE=Path(tmp) / "state.json", notify_macos=mock.Mock(),
                                    transcribe_with_segments=mock.Mock(return_value=[])), \
                mock.patch.object(drive, "fetch_doc_comments") as fetch, mock.patch.object(scan, "notify_feedback_email") as mail:
            script = {"id": "doc", "name": "ABC S01 E02 Test"}
            for folder, ids in (("one", ["a"]), ("two", ["a", "b"]), ("three", ["a", "b"])):
                fetch.return_value = [comment(i) for i in ids]
                scan.sync_episode_feedback(None, script, Path(tmp) / folder, Path("x.wav"), script_text="x")
            self.assertEqual([[e["id"] for e in call.args[1]] for call in mail.call_args_list], [["a"], ["b"]])
            self.assertIn("note a", (Path(tmp) / "two" / "Feedback_Marker.txt").read_text())  # the folder still gets all of them

    def test_episode_title(self):
        self.assertEqual(episode_title("2026-12-17_Copy of Show__S01E02"), "Show S01E02")


if __name__ == "__main__":
    unittest.main()


class CrumbsTest(unittest.TestCase):
    def test_path_becomes_folder_trail(self):
        from report_mail import crumbs
        out = crumbs("Folder: /Users/x/Work/1. Edit/2 Edit/2026-12-17_Copy of Show__S01E02")
        self.assertIn("1. Edit", out)
        self.assertIn("<b>Show S01E02</b>", out)
        self.assertNotIn(">Work<", out)  # only the last folders are shown, the full path is in the tooltip
