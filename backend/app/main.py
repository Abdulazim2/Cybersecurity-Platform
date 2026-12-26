from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import CORS_ORIGINS, ENABLE_API_DOCS
from app.database.connection import SessionLocal, test_database_connection

from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.api.factories import router as factories_router
from app.api.network_events import router as network_events_router
from app.api.data_upload import router as data_upload_router
from app.api.predictions import router as predictions_router
from app.api.dashboard import router as dashboard_router
from app.api.roles import router as roles_router
from app.api.sensors import router as sensors_router
from app.api.notifications import router as notifications_router
from app.api.ml import router as ml_router
from app.api.risk import router as risk_router
from app.api.alerts import router as alerts_router
from app.api.privacy import router as privacy_router
from app.api.live_ingestion import router as live_ingestion_router
from app.services.company import refuse_multiple_companies
from app.services.ml_inference_service import (
    MLModelUnavailableError,
    get_model_adapter,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        refuse_multiple_companies(db)

    # Load the ML model once at startup instead of on the first request.
    # A broken model never stops the API: /ml/status reports "error".
    try:
        get_model_adapter()
    except MLModelUnavailableError:
        pass

    yield


app = FastAPI(
    lifespan=lifespan,
    title="AI Cybersecurity Monitoring Platform",
    description="Backend API for Industrial Cybersecurity Monitoring",
    version="1.0.0",
    docs_url="/docs" if ENABLE_API_DOCS else None,
    redoc_url="/redoc" if ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_API_DOCS else None,
)

# Configure CORS for the frontend (origins come from CORS_ORIGINS).
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Sensor-Token"],
    expose_headers=["X-Total-Count"],
)


# The interactive docs load scripts and styles from a CDN, so they get a
# looser CSP than the JSON API, which never serves active content.
DOCS_PATHS = ("/docs", "/redoc")
API_CSP = "default-src 'none'; frame-ancestors 'none'"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)

    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)

    if not request.url.path.startswith(DOCS_PATHS):
        response.headers.setdefault("Content-Security-Policy", API_CSP)
        # API responses carry security data: never cache them.
        response.headers.setdefault("Cache-Control", "no-store")

    if request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains"
        )

    return response


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(factories_router)
app.include_router(live_ingestion_router)
app.include_router(sensors_router)
app.include_router(network_events_router)
app.include_router(data_upload_router)
app.include_router(predictions_router)
app.include_router(dashboard_router)
app.include_router(roles_router)
app.include_router(notifications_router)
app.include_router(ml_router)
app.include_router(risk_router)
app.include_router(alerts_router)
app.include_router(privacy_router)


@app.get("/")
def home():
    return {
        "message": "Cybersecurity Platform Backend is Running",
        "status": "Online"
    }


@app.get("/health")
def health_check():
    database_status = "Connected"

    try:
        test_database_connection()
    except Exception:
        database_status = "Disconnected"

    overall_status = (
        "Healthy" if database_status == "Connected" else "Degraded"
    )

    return {
        "status": overall_status,
        "service": "Backend API",
        "database": database_status,
        "last_check": datetime.now(timezone.utc).isoformat()
    }
