"""
pipeline.py — ETL Orchestrator
Wires together extract → transform → load.
Supports:
  - Scheduled runs (APScheduler, daily at 06:00 UTC)
  - One-shot run via --run-once flag
  - Email alerts on failure (optional, via SMTP settings in .env)
"""

import sys
import os
import logging
import smtplib
import traceback
from email.mime.text import MIMEText
from datetime import datetime

from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

# Add src to path so imports work when called from project root
sys.path.insert(0, os.path.dirname(__file__))

from extract import extract_all
from transform import transform, save_processed
from load import load

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(os.path.dirname(__file__), "..", "pipeline.log")),
    ],
)
logger = logging.getLogger(__name__)


# ── Email alert (optional) ────────────────────────────────────────────────────

def send_alert(subject: str, body: str):
    """Send an email alert if SMTP credentials are configured."""
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASSWORD")
    alert_to  = os.getenv("ALERT_EMAIL")

    if not all([smtp_host, smtp_user, smtp_pass, alert_to]):
        logger.warning("SMTP not configured — skipping email alert")
        return

    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = alert_to

        with smtplib.SMTP(smtp_host, int(os.getenv("SMTP_PORT", 587))) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [alert_to], msg.as_string())

        logger.info(f"Alert email sent to {alert_to}")
    except Exception as e:
        logger.error(f"Failed to send alert email: {e}")


# ── Core ETL job ──────────────────────────────────────────────────────────────

def run_etl():
    """
    Execute the full ETL pipeline:
      1. Extract from World Bank API
      2. Transform with Pandas
      3. Load into PostgreSQL
    """
    start = datetime.utcnow()
    logger.info("=" * 60)
    logger.info(f"Pipeline started at {start.isoformat()}")
    logger.info("=" * 60)

    try:
        # ── Step 1: Extract ──────────────────────────────────────────
        logger.info("STEP 1/3 — Extracting data from World Bank API...")
        raw_records = extract_all()

        if not raw_records:
            raise ValueError("Extraction returned no records — check API connectivity.")

        logger.info(f"Extracted {len(raw_records)} raw records")

        # ── Step 2: Transform ────────────────────────────────────────
        logger.info("STEP 2/3 — Transforming data...")
        clean_df = transform(raw_records)
        processed_path = save_processed(clean_df)
        logger.info(f"Transformed {len(clean_df)} clean rows → saved to {processed_path}")

        # ── Step 3: Load ─────────────────────────────────────────────
        logger.info("STEP 3/3 — Loading into PostgreSQL...")
        load(clean_df)

        elapsed = (datetime.utcnow() - start).total_seconds()
        logger.info(f"Pipeline completed successfully in {elapsed:.1f}s")
        logger.info("=" * 60)

    except Exception as e:
        elapsed = (datetime.utcnow() - start).total_seconds()
        error_msg = traceback.format_exc()
        logger.error(f"Pipeline FAILED after {elapsed:.1f}s:\n{error_msg}")

        send_alert(
            subject="[ALERT] World Bank BI Pipeline Failed",
            body=f"Pipeline failed at {datetime.utcnow().isoformat()}\n\n{error_msg}",
        )
        raise  # re-raise so APScheduler logs the failure


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if "--run-once" in sys.argv:
        # Single immediate run (used in Docker, CI, or manual testing)
        logger.info("Running pipeline once (--run-once flag detected)")
        run_etl()
    else:
        # Scheduled mode: run immediately once, then daily at 06:00 UTC
        logger.info("Starting scheduler (daily at 06:00 UTC). Press Ctrl+C to stop.")
        scheduler = BlockingScheduler(timezone="UTC")

        # Run once immediately on start
        scheduler.add_job(run_etl, "date", id="initial_run",
                          run_date=datetime.utcnow().replace(second=0, microsecond=0))

        # Then daily at 06:00 UTC
        scheduler.add_job(
            run_etl,
            CronTrigger(hour=6, minute=0, timezone="UTC"),
            id="daily_run",
            max_instances=1,
            misfire_grace_time=3600,
        )

        logger.info("Scheduler configured:")
        for job in scheduler.get_jobs():
            logger.info(f"  Job '{job.id}' — next run: {job.next_run_time}")

        try:
            scheduler.start()
        except KeyboardInterrupt:
            logger.info("Scheduler stopped by user.")
            scheduler.shutdown()
