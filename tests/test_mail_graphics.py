import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_new_recordings as scan
import mailer
import report_mail
import timeline


class MailGraphicsTest(unittest.TestCase):
    def test_file_minutes_and_session_time_are_distinct(self):
        archive = {"a": dict(kind="interview", duration_s=120, session="a", device="one"),
                   "b": dict(kind="interview", duration_s=90, session="a", device="two"),
                   "c": dict(kind="memo", source_app="whatsapp", duration_s=10),
                   "d": dict(kind="memo", duration_s=20), "e": dict(kind="studio")}
        rows = timeline.distribution(archive, "de")
        self.assertEqual([r["label"] for r in rows], ["Interview", "Sprachmemo", "WhatsApp"])
        self.assertEqual(rows[0]["devices"], [[120], [90]])
        self.assertEqual(sum(r["seconds"] for r in rows), 240)
        self.assertEqual(timeline.status(archive)["hours"] * 3600, 150)
        self.assertEqual(timeline.distribution(archive)[1]["label"], "Voice memo")
        self.assertEqual(timeline.distribution({"a": {"duration_s": 0}}), [])

    def test_mail_escapes_text_and_works_without_a_calendar(self):
        archive = {"a": dict(kind="field", duration_s=12)}
        html = report_mail.mail_html("<example>", "A & B", timeline.status(archive), "", "", "de")
        for part in ("&lt;example&gt;", "A &amp; B"):
            self.assertIn(part, html)
        self.assertNotIn("cid:", html)
        self.assertNotIn("localhost", html)

    def test_update_mail_shows_the_calendar_and_hides_shared_paths(self):
        report = dict(file="one.wav", content="speech", source_type="messenger", source_app="whatsapp",
                      duration_s=120, recorded_at="2026-03-01T10:00:00")
        item = dict(file=dict(id="file", name="one.wav"), original="one", report=report)
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(
                mailer, EMAIL_SENDER="a@example.com", EMAIL_RECEIVER="b@example.com", EMAIL_PASSWORD="dummy",
                SMTP_SERVER="example.com"), \
                patch.multiple(scan, CACHE_DIR=Path(tmp), SHARED_FOLDER_ID="team"), \
                patch.object(mailer.smtplib, "SMTP_SSL") as smtp:
            scan.notify_new_recordings([item], {"one": report})
        mail = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertIn("WhatsApp", mail.get_body(("plain",)).get_content())
        html = mail.get_body(("html",)).get_content()
        self.assertNotIn("localhost", html)
        self.assertIn(">Mar</b>", html)
        self.assertIn("1 Mar 2026 · 1 recording · 00:02:00", html)
        self.assertNotIn("cid:", html)
        self.assertNotIn("wirklich", html)
        self.assertNotIn("really", html)
