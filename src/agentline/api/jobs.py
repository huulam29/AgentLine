"""Background AI jobs and their settings (agentline.jobs; Settings > General > Background AI).

GET  /jobs?limit=&status=   {jobs: [{id, kind, subject, status, attempts, interactive, cost_usd,
                            error, reason, created_at, started_at, finished_at, ...}] (newest
                            first), background: GET /background}
POST /jobs/{id}/cancel      cancel a queued or running job; {job}. 404 when there is none
GET  /background            [background] settings + spent_today_usd + env_off
PUT  /background            {daily_budget_usd?, triage?, reviews?}
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import jobs
from agentline.errors import ValidationError


class BackgroundBody(BaseModel):
    daily_budget_usd: float | None = None
    triage: bool | None = None
    reviews: bool | None = None


def create_jobs_router(app: Any, files: Any, runner: jobs.JobRunner) -> APIRouter:
    router = APIRouter()

    @router.get("/jobs")
    def list_jobs(limit: int = 50, status: str | None = None) -> dict[str, Any]:
        if status is not None and status not in jobs.STATUSES:
            raise HTTPException(422, f"status must be one of {', '.join(jobs.STATUSES)}")
        items = runner.list(max(1, min(limit, 500)), status)
        return {
            "jobs": [jobs.job_dict(j) for j in items],
            "background": jobs.status(app, files.config),
        }

    @router.post("/jobs/{job_id}/cancel")
    async def cancel(job_id: str) -> dict[str, Any]:
        job = await asyncio.to_thread(runner.cancel, job_id)
        if job is None:
            raise HTTPException(404, f"no job {job_id}")
        return {"job": jobs.job_dict(job)}

    @router.get("/background")
    def get_background() -> dict[str, Any]:
        return jobs.status(app, files.config)

    @router.put("/background")
    async def put_background(body: BackgroundBody) -> dict[str, Any]:
        from agentline.api.settings import config_path
        from agentline.config import Config

        path = config_path(files.config)
        try:
            await asyncio.to_thread(jobs.save, path, body.model_dump(exclude_none=True))
        except ValidationError as e:
            raise HTTPException(400, str(e)) from None
        files.config = Config.load(path)
        files.changed("background AI settings")
        return jobs.status(app, files.config)

    return router
