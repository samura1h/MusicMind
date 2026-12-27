from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import delete, select

from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import AppError, not_found
from app.integrations import lastfm
from app.models import ExternalAccount, ImportJob, Listen
from app.schemas import LastfmIn
from app.services import analytics
from app.workers import queue

router = APIRouter(tags=["integrations"])
Provider = Literal["lastfm"]


async def _account(db: DB, user_id: str, provider: str) -> ExternalAccount | None:
    return await db.scalar(select(ExternalAccount).where(
        ExternalAccount.user_id == user_id, ExternalAccount.provider == provider))


async def _start_import(db: DB, user_id: str, provider: str) -> ImportJob:
    fresh = datetime.now(UTC) - timedelta(minutes=30)  # an older unfinished job is considered dead
    job = await db.scalar(select(ImportJob).where(
        ImportJob.user_id == user_id, ImportJob.provider == provider,
        ImportJob.status.in_(["queued", "running"]), ImportJob.started_at > fresh))
    if job is None:
        job = ImportJob(user_id=user_id, provider=provider)
        db.add(job)
        await db.commit()
        await db.refresh(job)
        await queue.enqueue("run_import", job.id)
    return job


def _job(job: ImportJob) -> dict:
    return {"id": job.id, "provider": job.provider, "status": job.status, "total": job.items_total,
            "done": job.items_done, "error": job.error}


@router.post("/integrations/lastfm", status_code=202)
async def connect_lastfm(data: LastfmIn, me: Writer, db: DB):
    name = (await lastfm.user_info(data.username)).get("name") or data.username
    account = await _account(db, me.id, "lastfm")
    if account is None:
        account = ExternalAccount(user_id=me.id, provider="lastfm")
        db.add(account)
    elif account.external_username.lower() != name.lower():
        await db.execute(delete(Listen).where(Listen.user_id == me.id, Listen.source == "lastfm"))
        account.last_sync_at = None
    account.external_username = name
    await db.commit()
    return _job(await _start_import(db, me.id, "lastfm"))


@router.post("/integrations/{provider}/import", status_code=202)
async def start_import(provider: Provider, me: Writer, db: DB):
    if await _account(db, me.id, provider) is None:
        raise AppError(409, "not_connected", "Спершу підключіть сервіс")
    return _job(await _start_import(db, me.id, provider))


@router.get("/import-jobs/{job_id}")
async def import_job(job_id: str, me: CurrentUser, db: DB):
    job = await db.get(ImportJob, job_id)
    if job is None or job.user_id != me.id:
        raise not_found()
    return _job(job)


@router.delete("/integrations/{provider}", status_code=204)
async def disconnect(provider: Provider, me: Writer, db: DB):
    """Removes the connection and the imported history."""
    account = await _account(db, me.id, provider)
    if account:
        await db.delete(account)
    await db.execute(delete(Listen).where(Listen.user_id == me.id, Listen.source == provider))
    await db.commit()
    await analytics.recompute_profile(db, me.id)
