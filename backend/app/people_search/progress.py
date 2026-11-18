from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.people_search import PeopleSearchJob

STAGE_QUEUED = "queued"
STAGE_INITIALIZING = "initializing"
STAGE_PLANNING = "planning"
STAGE_SEARCHING = "searching"
STAGE_NORMALIZING = "normalizing"
STAGE_DEDUPLICATING = "deduplicating"
STAGE_SAVING = "saving_results"
STAGE_COMPLETED = "completed"
STAGE_FAILED = "failed"

TERMINAL_STAGES = {STAGE_COMPLETED, STAGE_FAILED}


def progress_from_config(cfg: dict[str, Any]) -> dict[str, Any]:
    raw = cfg.get("progress") if isinstance(cfg.get("progress"), dict) else {}
    return {
        "current_stage": raw.get("current_stage") or STAGE_QUEUED,
        "found_count": int(raw.get("found_count") or cfg.get("found_count") or 0),
        "processed_count": int(raw.get("processed_count") or 0),
        "provider_statuses": raw.get("provider_statuses") or {},
        "last_updated_at": raw.get("last_updated_at"),
    }


def set_job_progress(
    session: Session,
    job: PeopleSearchJob,
    cfg: dict[str, Any],
    *,
    stage: str,
    message: str | None = None,
    found_count: int | None = None,
    processed_count: int | None = None,
    provider_statuses: dict[str, str] | None = None,
) -> dict[str, Any]:
    prog = cfg.setdefault("progress", {})
    prog["current_stage"] = stage
    prog["last_updated_at"] = datetime.now(timezone.utc).isoformat()
    if found_count is not None:
        prog["found_count"] = found_count
        job.results_count = found_count
    if processed_count is not None:
        prog["processed_count"] = processed_count
    if provider_statuses is not None:
        prog["provider_statuses"] = provider_statuses
    job.config_json = json.dumps(cfg)
    if message is not None:
        job.progress_message = message
    session.commit()
    return cfg
