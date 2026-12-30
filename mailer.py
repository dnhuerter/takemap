"""Sending mail: sender and server, the project's tag in the subject, mails kept for the next run when the server is away."""
from __future__ import annotations

import base64
import json
import os
import re
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path

import config
import recall_delivery
from problems import warn
from report_mail import plain_html
from storage import atomic_text

PROJECT_NAME = config.get("AVMAPPER_PROJECT_NAME")  # mail subject tag; also from the config file, so Recall sees it
PROJECT_TITLE = config.get("AVMAPPER_PROJECT_TITLE")  # full project name: subject "Title (TAG): ..." instead of "[takemap · TAG] ..."
if os.environ.get("AVMAPPER_SHARED_FOLDER_ID") or os.environ.get("AVMAPPER_LOCAL_ONLY") == "1":  # the title belongs to the local project
    PROJECT_TITLE = ""
SMTP_SERVER = config.get("AVMAPPER_SMTP_SERVER", "PODCAST_HELPER_SMTP_SERVER", default="smtp.gmail.com")
SMTP_PORT = int(config.get("AVMAPPER_SMTP_PORT", "PODCAST_HELPER_SMTP_PORT", default="465"))
EMAIL_SENDER = config.get("AVMAPPER_EMAIL_SENDER", "PODCAST_HELPER_EMAIL_SENDER")
EMAIL_PASSWORD = config.get("AVMAPPER_EMAIL_PASSWORD", "PODCAST_HELPER_EMAIL_PASSWORD")
EMAIL_RECEIVER = config.get("AVMAPPER_EMAIL_RECEIVER", "PODCAST_HELPER_EMAIL_RECEIVER", default=EMAIL_SENDER)


def subject_line(subject: str) -> str:
    """The project's tag in the subject, so Recall answers a reply from that project's index only (search.mine)."""
    if PROJECT_NAME and PROJECT_TITLE:
        return re.sub(r"^\[takemap\]\s*", f"{PROJECT_TITLE} ({PROJECT_NAME}): ", subject)
    return subject.replace("[takemap]", f"[takemap · {PROJECT_NAME}]") if PROJECT_NAME else subject


def send_email(subject: str, body: str, picture: bytes | None = None, html_body: str | None = None,
               to: str | None = None, *,
               message_id: str | None = None) -> bool:
    to = to or EMAIL_RECEIVER
    if not (SMTP_SERVER and EMAIL_SENDER and EMAIL_PASSWORD and to):
        print("Note: email skipped, AVMAPPER_EMAIL_SENDER / _PASSWORD / _RECEIVER not set.")
        return False
    msg = EmailMessage()
    # The incoming subject of a Recall reply already carries the correct project tag.
    msg["Subject"] = subject if message_id else subject_line(subject)
    if message_id:
        msg["Message-ID"] = message_id
    msg["From"] = EMAIL_SENDER
    msg["To"] = to
    msg.set_content(body)
    html_body = html_body or plain_html(body)  # no mail as a bare text dump
    if html_body:  # same text in the look of the timeline page, with the picture inline
        msg.add_alternative(html_body, subtype="html")
        if picture:
            msg.get_payload()[1].add_related(picture, "image", "png", cid="<timeline>")
    accepted = False
    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=60) as smtp:
            smtp.login(EMAIL_SENDER, EMAIL_PASSWORD)
            try:
                refused = smtp.send_message(msg)
            except OSError as exc:
                # A definite SMTP rejection can be retried. A lost connection needs reconciliation.
                if message_id and (isinstance(exc, smtplib.SMTPServerDisconnected)
                                   or not isinstance(exc, smtplib.SMTPException)):
                    raise recall_delivery.DeliveryUnknown from exc
                raise
            accepted = True  # raises if nobody was accepted; a resend would reach the others twice
            if refused:
                warn(f"mail refused for {len(refused)} of the receivers")
    except (OSError, ValueError) as exc:
        # SMTP may fail on QUIT after the server has already accepted the message.
        warn("mail transport error", exc)
    return accepted


def send_or_keep(cache: Path, subject: str, body: str, picture: bytes | None = None, html_body: str | None = None) -> None:
    """Send a mail that is only written once. If the server is unreachable, keep it for the next run."""
    if send_email(subject, body, picture, html_body) or not (EMAIL_SENDER and EMAIL_PASSWORD and EMAIL_RECEIVER):
        return
    pack = lambda data: base64.b64encode(data).decode() if data else None  # noqa: E731
    atomic_text(cache / "mail-outbox" / f"{time.time_ns()}.json", json.dumps(
        {"subject": subject, "body": body, "picture": pack(picture), "html": html_body}))


def resend_mails(cache: Path) -> None:
    for path in sorted((cache / "mail-outbox").glob("*.json")):
        mail = json.loads(path.read_text(encoding="utf-8"))
        picture = base64.b64decode(mail["picture"]) if mail["picture"] else None
        if not send_email(mail["subject"].replace("[avmapper]", "[takemap]"), mail["body"], picture, mail["html"]):
            return
        path.unlink()
