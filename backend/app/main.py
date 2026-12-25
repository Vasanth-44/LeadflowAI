import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.audit import router as audit_router
from app.api.routes.auth import router as auth_router
from app.api.routes.crm import router as crm_router
from app.api.routes.intake import router as intake_router
from app.api.routes.integrations import router as integrations_router
from app.api.routes.leads import router as leads_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.outbox import router as outbox_router
from app.api.routes.qualifications import router as qualifications_router
from app.api.routes.team import router as team_router
from app.api.routes.workspace import router as workspace_router
from app.core.config import settings

logger = logging.getLogger("leadflow")

APP_VERSION = settings.app_version

app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=APP_VERSION,
    debug=settings.debug,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# Development CORS configuration.
# Restrict origins further when deploying to production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch unexpected errors and return a safe JSON 500 response."""
    logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


app.include_router(auth_router)
app.include_router(leads_router)
app.include_router(crm_router)
app.include_router(outbox_router)
app.include_router(qualifications_router)
app.include_router(workspace_router)
app.include_router(notifications_router)
app.include_router(intake_router)
app.include_router(team_router)
app.include_router(integrations_router)
app.include_router(audit_router)


@app.get("/", tags=["System"], status_code=status.HTTP_200_OK)
async def root() -> dict[str, str]:
    """Return basic service metadata for the API root endpoint."""
    return {
        "message": "Welcome to LEADFLOW AI",
        "status": "running",
        "version": APP_VERSION,
    }


@app.get("/api/v1/health", tags=["System"], status_code=status.HTTP_200_OK)
async def health_check() -> dict[str, str]:
    """Return service health status for readiness and liveness checks."""
    return {
        "status": "healthy",
        "service": "leadflow-backend",
        "version": APP_VERSION,
    }

