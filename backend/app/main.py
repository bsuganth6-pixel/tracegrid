"""TRACEGRID FastAPI application entry point.

Run: uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.v1 import api_router
from app.config import Settings, settings
from app.database import close_db
from app.observability import (
    CONTENT_TYPE_LATEST,
    PROMETHEUS_AVAILABLE,
    MetricsMiddleware,
    RequestIdMiddleware,
    configure_logging,
    generate_latest,
    get_request_id,
)
from app.schemas.common import FieldError, ProblemDetail

log = structlog.get_logger(__name__)

_ERROR_TITLES = {
    401: ("authentication-required", "Authentication Required"),
    403: ("authorization-failed", "Authorization Failed"),
    404: ("not-found", "Not Found"),
    409: ("conflict", "Conflict"),
    422: ("validation-error", "Validation Error"),
    429: ("rate-limited", "Rate Limited"),
    500: ("internal-error", "Internal Server Error"),
    503: ("service-unavailable", "Service Unavailable"),
}


def problem_response(
    request: Request,
    status: int,
    detail: str,
    errors: Optional[list[FieldError]] = None,
) -> JSONResponse:
    slug, title = _ERROR_TITLES.get(status, ("internal-error", "Error"))
    body = ProblemDetail(
        type=f"https://tracegrid.example.com/errors/{slug}",
        title=title,
        status=status,
        detail=detail,
        instance=request.url.path,
        errors=errors,
        request_id=get_request_id(),
    )
    return JSONResponse(status_code=status, content=body.model_dump(exclude_none=True))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    log.info("application_startup", app=app.title, version=__version__)
    yield
    log.info("application_shutdown")
    await close_db()


def create_app(cfg: Optional[Settings] = None) -> FastAPI:
    cfg = cfg or settings
    app = FastAPI(
        title=cfg.APP_NAME,
        version=__version__,
        docs_url=cfg.DOCS_URL,
        redoc_url=cfg.REDOC_URL,
        openapi_url=cfg.OPENAPI_URL,
        lifespan=lifespan,
    )

    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.BACKEND_CORS_ORIGINS,
        allow_credentials=cfg.ALLOW_CREDENTIALS,
        allow_methods=cfg.ALLOW_METHODS,
        allow_headers=cfg.ALLOW_HEADERS,
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem_response(request, exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            FieldError(
                field=".".join(str(p) for p in err["loc"] if p != "body") or "body",
                code=str(err["type"]),
                message=str(err["msg"]),
            )
            for err in exc.errors()
        ]
        return problem_response(request, 422, "Request validation failed", errors)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_exception", path=request.url.path)
        return problem_response(request, 500, "Internal server error")

    app.include_router(api_router, prefix=cfg.API_PREFIX)

    @app.get("/", tags=["root"])
    async def root() -> dict:
        return {
            "name": cfg.APP_NAME,
            "version": __version__,
            "docs": cfg.DOCS_URL,
            "health": f"{cfg.API_PREFIX}/health",
        }

    @app.get("/metrics", tags=["monitoring"])
    async def metrics(request: Request) -> Response:
        if not cfg.PROMETHEUS_METRICS_ENABLED:
            return problem_response(request, 404, "Metrics disabled")
        if not PROMETHEUS_AVAILABLE or generate_latest is None:
            return JSONResponse(status_code=503, content={"detail": "prometheus-client not installed"})
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.DEBUG)
