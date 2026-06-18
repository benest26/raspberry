"""Central configuration – all values come from environment / .env file."""

import os
from dotenv import load_dotenv

load_dotenv()


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(f"Required environment variable '{key}' is not set.")
    return value


# ── Anthropic ──────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY: str = _require("ANTHROPIC_API_KEY")

# ── Google Sheets ──────────────────────────────────────────────────────────
GOOGLE_SERVICE_ACCOUNT_FILE: str = os.getenv(
    "GOOGLE_SERVICE_ACCOUNT_FILE", "credentials/service_account.json"
)
GOOGLE_SHEET_ID: str = os.getenv(
    "GOOGLE_SHEET_ID", "1S3HroOZf7ictkMbd4CuhzFdOltYvN7VWpg-1_nHKRJg"
)
GOOGLE_SHEET_NAME: str = os.getenv("GOOGLE_SHEET_NAME", "Feuille 1")

# Articles are expected in columns A-G (rows 2+, row 1 = headers)
ARTICLES_RANGE: str = f"'{GOOGLE_SHEET_NAME}'!A2:G"
# Newsletter is written to column H, same rows
NEWSLETTER_COL: str = "H"

# ── Email (Brevo SMTP) ─────────────────────────────────────────────────────
BREVO_SMTP_SERVER: str = os.getenv("BREVO_SMTP_SERVER", "smtp-relay.brevo.com")
BREVO_SMTP_PORT: int = int(os.getenv("BREVO_SMTP_PORT", "587"))
BREVO_SMTP_LOGIN: str = _require("BREVO_SMTP_LOGIN")
BREVO_SMTP_KEY: str = _require("BREVO_SMTP_KEY")
BREVO_SENDER_NAME: str = os.getenv("BREVO_SENDER_NAME", "Clara Fontaine – L'IA Pratique")

EMAIL_SENDER: str = os.getenv("GMAIL_SENDER", "clarafontaine.iapratique@gmail.com")
EMAIL_RECIPIENT: str = os.getenv("GMAIL_RECIPIENT", "b.jabelin@gmail.com")
EMAIL_SUBJECT_PREFIX: str = "[L'IA Pratique]"

# ── Buffer ─────────────────────────────────────────────────────────────────
BUFFER_ACCESS_TOKEN: str = os.getenv("BUFFER_ACCESS_TOKEN", "")
_raw_profile_ids: str = os.getenv("BUFFER_PROFILE_IDS", "")
BUFFER_PROFILE_IDS: list[str] = [p.strip() for p in _raw_profile_ids.split(",") if p.strip()]

# ── Beehiiv ───────────────────────────────────────────────────────────────
BEEHIIV_API_KEY: str = _require("BEEHIIV_API_KEY")
BEEHIIV_PUBLICATION_ID: str = os.getenv(
    "BEEHIIV_PUBLICATION_ID", "pub_59bf1c85-07b7-4397-a759-d88c1c364418"
)
BEEHIIV_SUBSCRIBE_URL: str = "https://iapratique-fr.beehiiv.com/subscribe"
BEEHIIV_BASE_URL: str = "https://iapratique-fr.beehiiv.com"

# ── Relevance AI (optional) ────────────────────────────────────────────────
RELEVANCE_AI_REGION: str = os.getenv("RELEVANCE_AI_REGION", "d7b62b")
RELEVANCE_AI_PROJECT: str = os.getenv(
    "RELEVANCE_AI_PROJECT", "c9b20117-4eba-40cd-b963-72f1427d71f8"
)
RELEVANCE_AI_API_KEY: str = os.getenv("RELEVANCE_AI_API_KEY", "")
RELEVANCE_AGENT_SOCIAL_ID: str = os.getenv(
    "RELEVANCE_AGENT_SOCIAL_ID", "3c6516c0-15ae-483b-add0-7f65216140ba"
)

# ── Scheduler ──────────────────────────────────────────────────────────────
SCHEDULER_TIMEZONE: str = os.getenv("SCHEDULER_TIMEZONE", "Europe/Paris")
