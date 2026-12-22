from typing import Any


def get_job_status_use_case(job_id: str) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "status": "pending",
        "progress": 0,
        "result": None,
    }
