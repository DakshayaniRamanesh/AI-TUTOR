"""Versioned, trusted-local development API for the common Python backend."""

from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.domain.reasoning.math_parser import parse_math
from backend.domain.reasoning.math_validator import validate_transition
from shared.contracts.common import StableId
from shared.contracts.reasoning import ValidationResult


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Capabilities(BaseModel):
    api_version: Literal["v1"] = "v1"
    reasoning_validation: Literal["available_locally"] = "available_locally"
    tutor: Literal["not_exposed", "available_locally"] = "not_exposed"
    ocr: Literal["not_exposed"] = "not_exposed"
    graph: Literal["not_exposed"] = "not_exposed"
    media: Literal["not_exposed", "owned_jobs"] = "not_exposed"
    provider_configuration: Literal["not_inspected"] = "not_inspected"
    provider_availability: Literal["not_checked"] = "not_checked"


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    previous_text: str
    current_text: str
    step_id: StableId = "dummy_id"


class ErrorResponse(BaseModel):
    detail: str


def _require_local_origin(request: Request) -> None:
    # No CORS is enabled. Reject cross-origin browser writes and form submissions.
    origin = request.headers.get("origin")
    if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(status_code=403, detail="Cross-origin requests are not supported.")

def _require_local_json(request: Request) -> None:
    _require_local_origin(request)
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Content-Type must be application/json.")


def create_app(tutor_service=None, workspace_service=None, *, media_exposed=False) -> FastAPI:
    app = FastAPI(title="Kestrel Local API", version="1.0.0", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # The default validation response can echo submitted values.
        return JSONResponse(status_code=422, content={"detail": "Invalid request payload."})

    @app.get("/api/v1/health")
    def health() -> Health:
        return Health()

    @app.get("/api/v1/capabilities")
    def capabilities() -> Capabilities:
        return Capabilities(
            tutor="available_locally" if tutor_service is not None else "not_exposed",
            media="owned_jobs" if media_exposed else "not_exposed",
        )

    @app.post(
        "/api/v1/reasoning/validate",
        dependencies=[Depends(_require_local_json)],
        responses={status: {"model": ErrorResponse} for status in (403, 415, 422, 500)},
    )
    def validate(payload: ValidateRequest) -> ValidationResult:
        try:
            result = validate_transition(
                parse_math(payload.previous_text), parse_math(payload.current_text), payload.step_id
            )
            # The legacy catch-all embeds exception text in its UNKNOWN explanation.
            # Treat that operational failure differently from a mathematical UNKNOWN.
            if (result.explanation or "").startswith("Validation failed:"):
                raise RuntimeError("Reasoning engine failed")
            return result
        except Exception:
            raise HTTPException(status_code=500, detail="Validation could not be completed.") from None

    if tutor_service is not None:
        from backend.api.tutor import register_tutor_route
        register_tutor_route(app, tutor_service, _require_local_json)

    if workspace_service is not None:
        from backend.api.owned_workspace import register_workspace_routes
        register_workspace_routes(app, workspace_service, _require_local_json)

    return app
