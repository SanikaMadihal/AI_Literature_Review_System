from celery import Celery
from pydantic import ValidationError
from pydantic_settings.exceptions import SettingsError

from shared.config import Settings
from shared.logging import configure_logging, get_logger


def load_settings() -> Settings:
    try:
        return Settings()
    except (SettingsError, ValidationError):
        raise RuntimeError(
            "Worker configuration is missing or invalid. Check required "
            "environment variables and their formats."
        ) from None


settings = load_settings()

configure_logging(settings)
logger = get_logger("worker.celery")

app = Celery(
    "literature_intelligence_worker",
    broker=str(settings.redis_url),
    backend=str(settings.redis_url),
    include=[
        "services.worker.tasks.ingest_task",
        "services.worker.tasks.embed_task",
        "services.worker.tasks.analysis_task",
        "services.worker.tasks.review_task",
    ],
)


app.conf.task_serializer = "json"
app.conf.result_serializer = "json"
app.conf.accept_content = ["json"]
app.conf.task_ignore_result = False
app.conf.result_expires = 3600
app.conf.worker_send_task_events = True

logger.info("celery.initialized")
