"""Publish social posts to Buffer via the Buffer API v1."""

import logging
import time

import requests

import config

logger = logging.getLogger(__name__)

BUFFER_API_BASE = "https://api.bufferapp.com/1"


def _fetch_all_profile_ids() -> list[str]:
    """Auto-discover all connected Buffer profile IDs."""
    url = f"{BUFFER_API_BASE}/profiles.json"
    try:
        resp = requests.get(
            url,
            params={"access_token": config.BUFFER_ACCESS_TOKEN},
            timeout=15,
        )
        resp.raise_for_status()
        profiles = resp.json()
        ids = [p["id"] for p in profiles if p.get("id")]
        logger.info("Buffer: found %d connected profile(s): %s", len(ids), ids)
        return ids
    except Exception as exc:
        logger.error("Could not fetch Buffer profiles: %s", exc)
        return []


def _resolve_profile_ids(post_index: int, all_ids: list[str]) -> list[str]:
    """
    Map post index to the right profile IDs.

    If BUFFER_PROFILE_IDS is set in .env, use that mapping.
    Otherwise, send everything to all connected profiles.

    Posts 0, 2, 4 → X/Twitter
    Posts 1, 3    → LinkedIn
    """
    # Manual override via .env
    if config.BUFFER_PROFILE_IDS:
        twitter_ids = [p for p in config.BUFFER_PROFILE_IDS
                       if "twitter" in p.lower() or "x" in p.lower()] \
                      or [config.BUFFER_PROFILE_IDS[0]]
        linkedin_ids = [p for p in config.BUFFER_PROFILE_IDS
                        if "linkedin" in p.lower()] \
                       or [config.BUFFER_PROFILE_IDS[-1]]
        return twitter_ids if post_index in (0, 2, 4) else linkedin_ids

    # Auto-discovery: split profiles by service_type
    # Buffer profile objects expose a "service" field (twitter, linkedin…)
    return all_ids  # fallback: send to all


def _fetch_profiles_with_service() -> dict[str, list[str]]:
    """Return {'twitter': [id, …], 'linkedin': [id, …]} from Buffer API."""
    url = f"{BUFFER_API_BASE}/profiles.json"
    result: dict[str, list[str]] = {"twitter": [], "linkedin": [], "other": []}
    try:
        resp = requests.get(
            url,
            params={"access_token": config.BUFFER_ACCESS_TOKEN},
            timeout=15,
        )
        resp.raise_for_status()
        for profile in resp.json():
            service = profile.get("service", "other").lower()
            pid = profile.get("id", "")
            if not pid:
                continue
            if service in ("twitter", "x"):
                result["twitter"].append(pid)
            elif service == "linkedin":
                result["linkedin"].append(pid)
            else:
                result["other"].append(pid)
        logger.info(
            "Buffer profiles — Twitter: %s | LinkedIn: %s | Other: %s",
            result["twitter"], result["linkedin"], result["other"],
        )
    except Exception as exc:
        logger.error("Could not fetch Buffer profiles: %s", exc)
    return result


def _post_to_buffer(text: str, profile_ids: list[str], retry: int = 3) -> dict:
    url = f"{BUFFER_API_BASE}/updates/create.json"
    payload = {
        "text": text,
        "profile_ids[]": profile_ids,
        "access_token": config.BUFFER_ACCESS_TOKEN,
    }
    for attempt in range(1, retry + 1):
        try:
            resp = requests.post(url, data=payload, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.HTTPError as exc:
            logger.warning("Buffer HTTP error (attempt %d/%d): %s – %s",
                           attempt, retry, exc, resp.text)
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
    return {}


def publish_social_posts(posts: list[str]) -> None:
    """Publish up to 5 social posts to Buffer, auto-routing by platform."""
    if not posts:
        logger.warning("No social posts to publish.")
        return

    # Auto-discover profiles grouped by service
    profiles = _fetch_profiles_with_service()
    twitter_ids = profiles["twitter"] or profiles["other"]
    linkedin_ids = profiles["linkedin"] or profiles["other"]

    # Fallback: if nothing found at all, abort
    if not twitter_ids and not linkedin_ids:
        logger.error("No Buffer profiles found. Check BUFFER_ACCESS_TOKEN.")
        return

    mapping = {
        0: twitter_ids,   # POST 1 – X thread
        1: linkedin_ids,  # POST 2 – LinkedIn article
        2: twitter_ids,   # POST 3 – X tweet
        3: linkedin_ids,  # POST 4 – LinkedIn list
        4: twitter_ids,   # POST 5 – X engagement
    }

    for i, post in enumerate(posts):
        label = f"POST {i + 1}"
        ids = mapping.get(i, twitter_ids)
        try:
            logger.info("Queuing %s to Buffer profile(s) %s…", label, ids)
            result = _post_to_buffer(post, ids)
            update_ids = [u.get("id") for u in result.get("updates", [])]
            logger.info("%s queued (Buffer update IDs: %s)", label, update_ids)
        except Exception as exc:
            logger.error("Failed to queue %s: %s", label, exc)

    logger.info("All %d social posts processed.", len(posts))
