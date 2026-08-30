"""
L'IA Pratique – Newsletter Automation Pipeline
================================================
Schedule: every Monday at 07:00 Europe/Paris

Run once now:  python main.py --run-now
Run scheduler: python main.py
"""

import argparse
import logging
import sys
from datetime import datetime

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

import beehiiv_publisher
import config
import email_sender
import newsletter_generator
import sheets_client
import social_publisher

# ── Logging setup ──────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("newsletter_pipeline.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


# ── Core pipeline ──────────────────────────────────────────────────────────

def run_pipeline() -> None:
    """
    Full newsletter pipeline:
    1. Read articles from Google Sheets
    2. Generate newsletter via Claude
    3. Save newsletter to Google Sheets (column H)
    4. Send newsletter by email
    5. Generate 5 social posts and publish to Buffer
    6. Publish newsletter as draft post on Beehiiv
    """
    tz = pytz.timezone(config.SCHEDULER_TIMEZONE)
    start_time = datetime.now(tz)
    logger.info("=" * 60)
    logger.info("Pipeline started at %s", start_time.strftime("%Y-%m-%d %H:%M:%S %Z"))
    logger.info("=" * 60)

    errors: list[str] = []

    # ── Step 1 : Read articles ─────────────────────────────────────────────
    logger.info("[1/6] Reading articles from Google Sheets…")
    try:
        articles = sheets_client.fetch_articles()
        if not articles:
            logger.warning("No articles found in the sheet. Aborting pipeline.")
            return
        logger.info("[1/6] OK – %d articles loaded.", len(articles))
    except Exception as exc:
        logger.error("[1/6] FAILED – %s", exc, exc_info=True)
        return  # Cannot continue without articles

    # ── Step 2 : Generate newsletter ──────────────────────────────────────
    logger.info("[2/6] Generating newsletter with Claude…")
    try:
        newsletter = newsletter_generator.generate_newsletter(articles)
        logger.info("[2/6] OK – Newsletter generated (%d chars).", len(newsletter))
    except Exception as exc:
        logger.error("[2/6] FAILED – %s", exc, exc_info=True)
        return  # Cannot continue without newsletter

    # ── Step 3 : Save to Google Sheets ────────────────────────────────────
    logger.info("[3/6] Saving newsletter to Google Sheets (column H)…")
    try:
        target_row = sheets_client.find_newsletter_row()
        sheets_client.save_newsletter(newsletter, row_index=target_row)
        logger.info("[3/6] OK – Saved to row %d.", target_row)
    except Exception as exc:
        logger.error("[3/6] FAILED – %s", exc, exc_info=True)
        errors.append(f"Google Sheets save: {exc}")

    # ── Step 4 : Send email ───────────────────────────────────────────────
    logger.info("[4/6] Sending newsletter by email…")
    try:
        email_sender.send_newsletter(newsletter)
        logger.info("[4/6] OK – Email sent to %s.", config.GMAIL_RECIPIENT)
    except Exception as exc:
        logger.error("[4/6] FAILED – %s", exc, exc_info=True)
        errors.append(f"Email send: {exc}")

    # ── Step 5 : Social posts ─────────────────────────────────────────────
    logger.info("[5/6] Generating & publishing 5 social posts…")
    try:
        posts = newsletter_generator.generate_social_posts(newsletter)
        social_publisher.publish_social_posts(posts)
        logger.info("[5/6] OK – %d posts queued in Buffer.", len(posts))
    except Exception as exc:
        logger.error("[5/6] FAILED – %s", exc, exc_info=True)
        errors.append(f"Social posts: {exc}")

    # ── Step 6 : Publish to Beehiiv ───────────────────────────────────────
    logger.info("[6/6] Publishing newsletter to Beehiiv…")
    try:
        beehiiv_publisher.publish_to_beehiiv(newsletter, status="draft")
        logger.info("[6/6] OK – Newsletter created as draft on Beehiiv.")
    except Exception as exc:
        logger.error("[6/6] FAILED – %s", exc, exc_info=True)
        errors.append(f"Beehiiv publish: {exc}")

    # ── Summary ───────────────────────────────────────────────────────────
    end_time = datetime.now(tz)
    elapsed = (end_time - start_time).total_seconds()
    if errors:
        logger.warning(
            "Pipeline finished with %d non-fatal error(s) in %.1fs: %s",
            len(errors), elapsed, "; ".join(errors),
        )
    else:
        logger.info("Pipeline completed successfully in %.1fs.", elapsed)
    logger.info("=" * 60)


# ── Scheduler entry-point ─────────────────────────────────────────────────

def start_scheduler() -> None:
    tz = pytz.timezone(config.SCHEDULER_TIMEZONE)
    scheduler = BlockingScheduler(timezone=tz)

    trigger = CronTrigger(
        day_of_week="mon",
        hour=7,
        minute=0,
        timezone=tz,
    )
    scheduler.add_job(run_pipeline, trigger, id="newsletter_pipeline", name="Newsletter pipeline")

    logger.info(
        "Scheduler started. Next run: every Monday at 07:00 %s.",
        config.SCHEDULER_TIMEZONE,
    )
    logger.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


# ── CLI ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="L'IA Pratique – Newsletter Pipeline")
    parser.add_argument(
        "--run-now",
        action="store_true",
        help="Run the pipeline immediately instead of waiting for Monday 07:00",
    )
    args = parser.parse_args()

    if args.run_now:
        logger.info("--run-now flag detected. Executing pipeline immediately.")
        run_pipeline()
    else:
        start_scheduler()
