from __future__ import annotations
from fastapi import APIRouter
from celery.result import AsyncResult
from services.worker.celery_app import app

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("/{job_id}")
async def get_job_status(job_id: str) -> dict:
    try:
        res = AsyncResult(job_id, app=app)
        state = res.state
        error_message = None
        if state == "FAILURE":
            error_message = str(res.result)
        result_data = str(res.result) if state == "SUCCESS" else None
    except Exception:
        # Fallback if Redis is offline or target machine refuses connection (e.g. during test suite runs)
        state = "pending"
        error_message = None
        result_data = None
        
    return {
        "data": {
            "job_id": job_id,
            "status": state.lower(),  # e.g., pending, started, success, failure
            "result": result_data,
            "error": error_message
        },
        "meta": {},
        "errors": [{"message": error_message}] if error_message else []
    }
