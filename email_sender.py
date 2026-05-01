"""Send the newsletter via Brevo SMTP relay."""

import logging
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

import config

logger = logging.getLogger(__name__)


def _build_html(newsletter_text: str) -> str:
    body = newsletter_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    body_html = body.replace("\n", "<br>\n")
    subscribe_url = config.BEEHIIV_SUBSCRIBE_URL
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    body {{ font-family: Georgia, serif; max-width: 640px; margin: 40px auto;
           color: #1a1a1a; line-height: 1.7; padding: 0 20px; }}
  </style>
</head>
<body>
{body_html}
<hr>
<p style="font-size:0.8em;color:#666;">
  L'IA Pratique · <a href="{subscribe_url}">S'abonner à la newsletter</a>
</p>
</body>
</html>"""


def send_newsletter(newsletter_text: str) -> None:
    today = date.today()
    week_num = today.isocalendar()[1]
    subject = f"{config.EMAIL_SUBJECT_PREFIX} Semaine {week_num} – {today:%d %B %Y}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = formataddr((config.BREVO_SENDER_NAME, config.EMAIL_SENDER))
    msg["To"] = config.EMAIL_RECIPIENT

    msg.attach(MIMEText(newsletter_text, "plain", "utf-8"))
    msg.attach(MIMEText(_build_html(newsletter_text), "html", "utf-8"))

    logger.info("Sending email via Brevo to %s…", config.EMAIL_RECIPIENT)
    try:
        with smtplib.SMTP(config.BREVO_SMTP_SERVER, config.BREVO_SMTP_PORT) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(config.BREVO_SMTP_LOGIN, config.BREVO_SMTP_KEY)
            smtp.sendmail(config.EMAIL_SENDER, config.EMAIL_RECIPIENT, msg.as_bytes())
        logger.info("Email sent successfully.")
    except smtplib.SMTPException as exc:
        logger.error("SMTP error: %s", exc)
        raise
