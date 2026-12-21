"""Standalone SQLite-backed background worker for video processing.

Run with:
    python -m app.worker
"""

import logging
import signal
import time

from app.db.session import SessionLocal, migrate_db_columns, engine
from app.models.models import Base
from app.services.job_queue import (
    claim_next_job,
    complete_job,
    fail_or_retry_job,
    heartbeat_job,
    recover_stale_jobs,
)
from app.services.video_processor import video_processor

logger = logging.getLogger("learnlens.worker")
_SHUTDOWN = False


def _handle_signal(signum, frame):
    global _SHUTDOWN
    logger.info("Received signal %s; shutting down worker gracefully...", signum)
    _SHUTDOWN = True


def run_worker(poll_interval: float = 2.0, stale_after_seconds: int = 300) -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    Base.metadata.create_all(bind=engine)
    migrate_db_columns()
    logger.info("LearnLens background worker started.")

    last_stale_check = 0.0
    while not _SHUTDOWN:
        db = SessionLocal()
        try:
            now = time.monotonic()
            if now - last_stale_check >= 30.0:
                recovered = recover_stale_jobs(db, stale_after_seconds=stale_after_seconds)
                if recovered:
                    logger.warning("Recovered %d stale processing job(s).", recovered)
                last_stale_check = now

            job = claim_next_job(db)
            if not job:
                time.sleep(poll_interval)
                continue

            logger.info("Processing job_id=%s video_id=%s", job.id, job.video_id)
            try:
                heartbeat_job(db, job.id, stage="Processing video", progress=10)
                video_processor.process_video_sync(job.video_id)
                complete_job(db, job.id)
                logger.info("Completed job_id=%s video_id=%s", job.id, job.video_id)
            except Exception as exc:
                logger.exception("Job failed job_id=%s video_id=%s: %s", job.id, job.video_id, exc)
                fail_or_retry_job(db, job.id, str(exc))
        finally:
            db.close()

    logger.info("LearnLens background worker stopped.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_worker()
