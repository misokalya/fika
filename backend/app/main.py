
import logging
import os
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.database import engine
from app.routers import (
    audit_logs,
    auth,
    acquisition,
    fares,
    journeys,
    route_stops,
    routes,
    stops,
    transfers,
)


logger = logging.getLogger(__name__)


app = FastAPI(
    title="FIKA API",
    description="Intelligent Multimodal Route Navigation System for Tanzania",
    version="0.1.0",
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FIKA_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---------------------------------------------------------
# API Routers
# ---------------------------------------------------------

app.include_router(routes.router)
app.include_router(stops.router)
app.include_router(route_stops.router)
app.include_router(transfers.router)
app.include_router(journeys.router)
app.include_router(auth.router)
app.include_router(audit_logs.router)
app.include_router(fares.router)
app.include_router(acquisition.router)


# ---------------------------------------------------------
# Root Endpoint
# ---------------------------------------------------------

@app.get("/")
def root():
    return {
        "application": "FIKA",
        "message": "Welcome to the FIKA API",
        "version": "0.1.0",
    }


# ---------------------------------------------------------
# Application Health Check
# ---------------------------------------------------------

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "fika-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------
# Database Health Check
# ---------------------------------------------------------

@app.get("/health/db")
def database_health_check():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT
                        PostGIS_Full_Version() AS postgis,
                        current_database() AS database
                """)
            ).mappings().first()

            if result is None:
                raise RuntimeError("Database health query returned no result")

            return {
                "status": "connected",
                "database": result["database"],
                "postgis": result["postgis"],
            }

    except Exception as exc:
        logger.exception("Database health check failed")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable.",
        ) from exc
