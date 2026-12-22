from pydantic import BaseModel
from typing import Any


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: int | None = None
    result: Any | None = None
