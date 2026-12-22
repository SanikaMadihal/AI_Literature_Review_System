import structlog
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from shared.config import Settings
from shared.exceptions import (
    ApplicationError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    UnprocessableEntityError,
    ValidationError,
)
from shared.logging import configure_logging, get_logger
from services.api.presentation.routers.analysis import router as analysis_router
from services.api.presentation.routers.exports import router as exports_router
from services.api.presentation.routers.jobs import router as jobs_router
from services.api.presentation.routers.papers import router as papers_router
from services.api.presentation.routers.reviews import router as reviews_router
from services.api.presentation.routers.search import router as search_router


from services.api.presentation.middleware import RateLimitMiddleware
from services.api.presentation.exception_handlers import register_exception_handlers


def get_settings() -> Settings:
    return Settings()


app = FastAPI(
    title="Literature Intelligence API",
    version="0.1.0",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
)

app.add_middleware(RateLimitMiddleware, limit=100, window=60)
register_exception_handlers(app)

app.include_router(papers_router)
app.include_router(search_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(reviews_router, prefix="/api/v1")
app.include_router(exports_router, prefix="/api/v1")
app.include_router(jobs_router)



@app.on_event("startup")
async def startup_event() -> None:
    settings = get_settings()
    configure_logging(settings)
    logger = get_logger("api")
    logger.info("startup.complete", environment=settings.app_env)


@app.get("/api/v1", response_model=dict)
async def root() -> dict:
    return {
        "data": {"message": "Literature Intelligence API is running"},
        "meta": {},
        "errors": [],
    }


@app.get("/health", response_model=dict)
async def health_check_plain() -> dict:
    return {
        "status": "ok",
        "data": {
            "status": "ok",
        },
        "meta": {},
        "errors": [],
    }


@app.get("/api/v1/health", response_model=dict)
async def health_check_v1() -> dict:
    return {
        "status": "ok",
        "data": {
            "status": "ok",
        },
        "meta": {},
        "errors": [],
    }


@app.get("/api/v1/healthz", response_model=dict)

async def health_check(settings: Settings = Depends(get_settings)) -> dict:
    return {
        "data": {
            "status": "ok",
            "environment": settings.app_env,
            "version": app.version,
        },
        "meta": {},
        "errors": [],
    }


@app.exception_handler(ApplicationError)
async def application_exception_handler(request: Request, exc: ApplicationError) -> JSONResponse:
    if isinstance(exc, NotFoundError):
        status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, ConflictError):
        status_code = status.HTTP_409_CONFLICT
    elif isinstance(exc, ValidationError):
        status_code = status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, UnprocessableEntityError):
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    elif isinstance(exc, ExternalServiceError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR

    logger = get_logger("api.errors")
    logger.error("application.error", error=str(exc), path=request.url.path, status_code=status_code)

    return JSONResponse(
        status_code=status_code,
        content={
            "data": None,
            "meta": {},
            "errors": [{"type": exc.__class__.__name__, "message": str(exc)}],
        },
    )
