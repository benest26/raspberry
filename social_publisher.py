"""Publish social posts to Buffer via the Buffer API v1."""

import logging
import time
from typing import Optional

import requests

import config

logger = logging.getLogger(__name__)

BUFFER_API_BASE = "https://api.bufferapp.com/1"


# ── Helpers ────────────────────────────────────────────────────────────────

def _post_to_buffer(
    text: str,
    profile_ids: list[str],
    *,
    now: bool = False,
    retry: int = 3,
) -> dict:
    """
    Create a Buffer update for the given profile IDs.

    Args:
        text: Post body.
        profile_ids: List of Buffer profile IDs to publish to.
        now: If True, publish immediately; otherwise add to queue.
        retry: Number of retries on transient HTTP errors.
    """
    url = f"{BUFFER_API_BASE}/updates/create.json"
    payload = {
        "text": text,
        "profile_ids[]": profile_ids,
        "access_token": config.BUFFER_ACCESS_TOKEN,
    }
    if now:
        payload["now"] = "true"

    for attempt in range(1, retry + 1):
        try:
            resp = requests.post(url, data=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            logger.debug("Buffer response: %s", data)
            return data
        except requests.HTTPError as exc:
            logger.warning(
                "Buffer HTTP error (attempt %d/%d): %s – %s",
                attempt, retry, exc, resp.text,
            )
            if attempt < retry:
                time.sleep(2 ** attempt)
            else:
                raise
        except requests.RequestException as exc:
            logger.warning("Buffer request error (attempt %d/%d): %s", attempt, retry, exc)
            if attempt < retry:
                time.sleep(2 ** attempt)
            else:
                raise

    return {}  # unreachable


def _profile_ids_for_post(post_index: int) -> list[str]:
    """
    Return the Buffer profile IDs appropriate for a given post index (0-based).

    Mapping:
      0 → POST 1  X thread          → twitter profiles
      1 → POST 2  LinkedIn article  → linkedin profiles
      2 → POST 3  X tweet           → twitter profiles
      3 → POST 4  LinkedIn list     → linkedin profiles
      4 → POST 5  X engagement      → twitter profiles

    If only one set of profile IDs is configured, all posts go there.
    """
    all_ids = config.BUFFER_PROFILE_IDS
    if not all_ids:
        raise ValueError(
            "BUFFER_PROFILE_IDS is empty. "
            "Add at least one Buffer profile ID to your .env file."
        )

    # If a single list of IDs is provided, send everything there
    if len(all_ids) == 1:
        return all_ids

    # Attempt a simple split: odd posts → twitter (index 0), even → linkedin (index 1+)
    twitter_ids = [p for p in all_ids if "twitter" in p.lower() or "x" in p.lower()] or [all_ids[0]]
    linkedin_ids = [p for p in all_ids if "linkedin" in p.lower()] or [all_ids[-1]]

    # Posts 0, 2, 4 are X; posts 1, 3 are LinkedIn
    if post_index in (0, 2, 4):
        return twitter_ids
    return linkedin_ids


# ── Public API ─────────────────────────────────────────────────────────────

def publish_social_posts(posts: list[str]) -> None:
    """
    Publish up to 5 social posts to Buffer.

    Each post is queued unless config.BUFFER_PUBLISH_NOW is truthy.
    """
    if not posts:
        logger.warning("No social posts to publish.")
        return

    for i, post in enumerate(posts):
        label = f"POST {i + 1}"
        try:
            ids = _profile_ids_for_post(i)
            logger.info("Queuing %s to Buffer profile(s) %s…", label, ids)
            result = _post_to_buffer(post, ids)
            update_ids = [u.get("id") for u in result.get("updates", [])]
            logger.info("%s queued (Buffer IDs: %s)", label, update_ids)
        except Exception as exc:
            # Log error but continue publishing remaining posts
            logger.error("Failed to queue %s: %s", label, exc)

    logger.info("All %d social posts processed.", len(posts))
