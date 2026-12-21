"""SQLite-backed persistent job queue with atomic claiming, heartbeats, and stale-job recovery."""

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.models import ProcessingJob


ACTIVE_JOB_STATUSES = ("queued", "processing", "retry_scheduled")
CLAIMABLE_JOB_STATUSES = ("queued", "retry_scheduled")


def enqueue_job(
    db: Session,
    video_id: int,
    user_id: Optional[int] = None,
    max_retries: int = 3,
) -> ProcessingJob:
    """Enqueue a video processing job if no active job already exists for the video."""
    existing = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.video_id == video_id,
            ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .order_by(ProcessingJob.id.desc())
        .first()
    )
    if existing:
        return existing

    job = ProcessingJob(
        video_id=video_id,
        user_id=user_id,
        status="queued",
        current_stage="Queued for processing",
        progress_percent=0,
        retry_count=0,
        max_retries=max_retries,
        last_heartbeat_at=datetime.utcnow(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def claim_next_job(db: Session) -> Optional[ProcessingJob]:
    """Atomically claim the next queued or retry_scheduled job."""
    now = datetime.utcnow()
    candidates = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.status.in_(CLAIMABLE_JOB_STATUSES))
        .order_by(ProcessingJob.created_at.asc(), ProcessingJob.id.asc())
        .limit(5)
        .all()
    )
    for candidate in candidates:
        stmt = (
            update(ProcessingJob)
            .where(
                ProcessingJob.id == candidate.id,
                ProcessingJob.status.in_(CLAIMABLE_JOB_STATUSES),
            )
            .values(
                status="processing",
                started_at=candidate.started_at or now,
                last_heartbeat_at=now,
                current_stage="Claimed by worker",
            )
        )
        result = db.execute(stmt)
        db.commit()
        if result.rowcount == 1:
            db.refresh(candidate)
            return candidate
    return None


def heartbeat_job(
    db: Session,
    job_id: int,
    stage: Optional[str] = None,
    progress: Optional[int] = None,
) -> None:
    """Update worker heartbeat timestamp and optional stage/progress."""
    values = {"last_heartbeat_at": datetime.utcnow()}
    if stage is not None:
        values["current_stage"] = stage
    if progress is not None:
        values["progress_percent"] = progress
    db.execute(
        update(ProcessingJob).where(ProcessingJob.id == job_id).values(**values)
    )
    db.commit()


def complete_job(db: Session, job_id: int) -> None:
    """Mark a job as completed."""
    now = datetime.utcnow()
    db.execute(
        update(ProcessingJob)
        .where(ProcessingJob.id == job_id)
        .values(
            status="completed",
            progress_percent=100,
            current_stage="Completed",
            ended_at=now,
            last_heartbeat_at=now,
        )
    )
    db.commit()


def fail_or_retry_job(db: Session, job_id: int, error_message: str) -> str:
    """Increment retry_count and schedule retry if below max_retries, else mark failed."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job:
        return "failed"

    now = datetime.utcnow()
    job.retry_count = (job.retry_count or 0) + 1
    job.error_message = error_message[:2000]
    job.last_heartbeat_at = now

    if job.retry_count < (job.max_retries or 3):
        job.status = "retry_scheduled"
        job.current_stage = f"Retry scheduled ({job.retry_count}/{job.max_retries})"
    else:
        job.status = "failed"
        job.current_stage = "Failed"
        job.ended_at = now

    db.commit()
    return job.status


def recover_stale_jobs(db: Session, stale_after_seconds: int = 300) -> int:
    """Re-queue processing jobs whose heartbeat has gone stale."""
    cutoff = datetime.utcnow() - timedelta(seconds=stale_after_seconds)
    stale_jobs = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.status == "processing",
            ProcessingJob.last_heartbeat_at < cutoff,
        )
        .all()
    )
    recovered = 0
    for job in stale_jobs:
        fail_or_retry_job(db, job.id, "Worker heartbeat timed out; recovered for retry")
        recovered += 1
    return recovered
