"""Publish the newsletter as a post on Beehiiv via API v2."""

import logging
import time
from datetime import date

import requests

import config

logger = logging.getLogger(__name__)

BEEHIIV_API_BASE = "https://api.beehiiv.com/v2"


def _build_html(newsletter_text: str) -> str:
    """Wrap plain-text newsletter in clean HTML for Beehiiv."""
    body = newsletter_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    body_html = body.replace("\n", "<br>\n")
    subscribe_url = config.BEEHIIV_SUBSCRIBE_URL
    return f"""<div style="font-family:Georgia,serif;max-width:640px;margin:0 auto;line-height:1.7;color:#1a1a1a;">
{body_html}
<hr/>
<p style="font-size:0.85em;color:#666;">
  Tu lis <strong>L'IA Pratique</strong> par Clara Fontaine.<br>
  Pas encore abonné(e) ? <a href="{subscribe_url}">Rejoins la communauté ici →</a>
</p>
</div>"""


def publish_to_beehiiv(newsletter_text: str, *, status: str = "draft") -> dict:
    """
    Create a post on Beehiiv.

    Args:
        newsletter_text: Plain-text newsletter content.
        status: "draft" to review before sending, "confirmed" to publish immediately.

    Returns:
        The Beehiiv API response dict.
    """
    today = date.today()
    week_num = today.isocalendar()[1]
    title = f"L'IA Pratique — Semaine {week_num} ({today:%d %B %Y})"

    url = f"{BEEHIIV_API_BASE}/publications/{config.BEEHIIV_PUBLICATION_ID}/posts"
    headers = {
        "Authorization": f"Bearer {config.BEEHIIV_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "title": title,
        "subtitle": "La newsletter IA de Clara Fontaine — outils, prompts et actus pour aller plus vite.",
        "content": newsletter_text,
        "content_html": _build_html(newsletter_text),
        "status": status,
        "audience": "free",
        "newsletter_id": config.BEEHIIV_PUBLICATION_ID,
    }

    logger.info("Publishing newsletter to Beehiiv (status=%s)…", status)
    for attempt in range(1, 4):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            post_id = data.get("data", {}).get("id", "unknown")
            post_url = data.get("data", {}).get("web_url", "")
            logger.info(
                "Beehiiv post created (id=%s, url=%s, status=%s)",
                post_id, post_url, status,
            )
            return data
        except requests.HTTPError as exc:
            logger.warning(
                "Beehiiv HTTP error (attempt %d/3): %s – %s",
                attempt, exc, resp.text,
            )
            if attempt < 3:
                time.sleep(2 ** attempt)
            else:
                raise
        except requests.RequestException as exc:
            logger.warning("Beehiiv request error (attempt %d/3): %s", attempt, exc)
            if attempt < 3:
                time.sleep(2 ** attempt)
            else:
                raise

    return {}
