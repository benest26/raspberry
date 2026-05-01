"""Send the newsletter via Gmail using SMTP + App Password."""

import logging
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import config

logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def _build_html(newsletter_text: str) -> str:
    """Wrap plain-text newsletter in minimal HTML for email clients."""
    # Convert newlines to <br> and wrap in a readable container
    body = newsletter_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    body_html = body.replace("\n", "<br>\n")
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    body {{ font-family: Georgia, serif; max-width: 640px; margin: 40px auto;
           color: #1a1a1a; line-height: 1.7; padding: 0 20px; }}
    p {{ margin: 0 0 1em; }}
  </style>
</head>
<body>
{body_html}
<hr>
<p style="font-size:0.8em;color:#666;">
  L'IA Pratique · <a href="https://iapratique-fr.beehiiv.com">iapratique-fr.beehiiv.com</a>
</p>
</body>
</html>"""


def send_newsletter(newsletter_text: str) -> None:
    """Send the newsletter to the configured recipient."""
    today = date.today()
    # ISO week number for the subject line
    week_num = today.isocalendar()[1]
    subject = f"{config.GMAIL_SUBJECT_PREFIX} Semaine {week_num} – {today:%d %B %Y}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.GMAIL_SENDER
    msg["To"] = config.GMAIL_RECIPIENT

    part_plain = MIMEText(newsletter_text, "plain", "utf-8")
    part_html = MIMEText(_build_html(newsletter_text), "html", "utf-8")
    msg.attach(part_plain)
    msg.attach(part_html)

    logger.info(
        "Sending email to %s (subject: %s)…", config.GMAIL_RECIPIENT, subject
    )
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(config.GMAIL_SENDER, config.GMAIL_APP_PASSWORD)
            smtp.sendmail(
                config.GMAIL_SENDER,
                config.GMAIL_RECIPIENT,
                msg.as_bytes(),
            )
        logger.info("Email sent successfully.")
    except smtplib.SMTPException as exc:
        logger.error("SMTP error while sending email: %s", exc)
        raise
