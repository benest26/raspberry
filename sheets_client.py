"""Google Sheets read/write using a service-account credential."""

import logging
from datetime import date
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

_ARTICLE_HEADERS = [
    "titre",        # A
    "url",          # B
    "source",       # C
    "date",         # D
    "resume",       # E
    "categorie",    # F
    "tags",         # G
]


def _get_service():
    creds = service_account.Credentials.from_service_account_file(
        config.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def fetch_articles() -> list[dict[str, Any]]:
    """Return all non-empty article rows from the sheet as dicts."""
    service = _get_service()
    try:
        result = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=config.GOOGLE_SHEET_ID, range=config.ARTICLES_RANGE)
            .execute()
        )
    except HttpError as exc:
        logger.error("Google Sheets read error: %s", exc)
        raise

    rows = result.get("values", [])
    articles: list[dict[str, Any]] = []
    for row in rows:
        # Pad row to 7 columns so zip never drops keys
        padded = row + [""] * (len(_ARTICLE_HEADERS) - len(row))
        article = dict(zip(_ARTICLE_HEADERS, padded))
        if any(article.values()):  # skip fully empty rows
            articles.append(article)

    logger.info("Fetched %d articles from Google Sheets", len(articles))
    return articles


def save_newsletter(newsletter_text: str, row_index: int = 2) -> None:
    """Write the newsletter HTML/text to column H of the given row."""
    service = _get_service()
    cell = f"'{config.GOOGLE_SHEET_NAME}'!{config.NEWSLETTER_COL}{row_index}"
    body = {"values": [[newsletter_text]]}
    try:
        service.spreadsheets().values().update(
            spreadsheetId=config.GOOGLE_SHEET_ID,
            range=cell,
            valueInputOption="RAW",
            body=body,
        ).execute()
        logger.info("Newsletter saved to %s", cell)
    except HttpError as exc:
        logger.error("Google Sheets write error: %s", exc)
        raise


def find_newsletter_row() -> int:
    """
    Return the first empty row in column H (starting at 2) so each week
    the newsletter is appended rather than overwriting the previous one.
    """
    service = _get_service()
    col_range = f"'{config.GOOGLE_SHEET_NAME}'!H2:H"
    try:
        result = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=config.GOOGLE_SHEET_ID, range=col_range)
            .execute()
        )
    except HttpError as exc:
        logger.error("Google Sheets read error (column H): %s", exc)
        raise

    existing = result.get("values", [])
    return len(existing) + 2  # +2 because we start at row 2
