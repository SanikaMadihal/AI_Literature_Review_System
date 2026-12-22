from __future__ import annotations
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError as PydanticValidationError
import asyncpg

from shared.exceptions import LLMUnavailableError, LLMParseError, ValidationError as CustomValidationError


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(LLMUnavailableError)
    async def llm_unavailable_handler(request: Request, exc: LLMUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "LLM_UNAVAILABLE",
                    "message": str(exc)
                }]
            }
        )

    @app.exception_handler(LLMParseError)
    async def llm_parse_handler(request: Request, exc: LLMParseError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "LLM_PARSE_ERROR",
                    "message": str(exc)
                }]
            }
        )

    @app.exception_handler(asyncpg.PostgresError)
    async def postgres_error_handler(request: Request, exc: asyncpg.PostgresError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "DATABASE_ERROR",
                    "message": "An internal database error occurred."
                }]
            }
        )

    @app.exception_handler(CustomValidationError)
    async def custom_validation_error_handler(request: Request, exc: CustomValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "VALIDATION_ERROR",
                    "message": str(exc)
                }]
            }
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for error in exc.errors():
            loc = " -> ".join(str(x) for x in error.get("loc", []))
            details.append({
                "field": loc,
                "message": error.get("msg", "")
            })
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "REQUEST_VALIDATION_ERROR",
                    "message": "Invalid request fields.",
                    "details": details
                }]
            }
        )

    @app.exception_handler(PydanticValidationError)
    async def pydantic_validation_error_handler(request: Request, exc: PydanticValidationError) -> JSONResponse:
        details = []
        for error in exc.errors():
            loc = " -> ".join(str(x) for x in error.get("loc", []))
            details.append({
                "field": loc,
                "message": error.get("msg", "")
            })
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "data": None,
                "meta": {},
                "errors": [{
                    "code": "SCHEMA_VALIDATION_ERROR",
                    "message": "Schema validation failed.",
                    "details": details
                }]
            }
        )
