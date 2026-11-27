
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routes import router


# =========================================================
# APPLICATION CONFIGURATION
# =========================================================

app = FastAPI(
    title="CodeNebula API",
    description=(
        "Independent Python backend for analyzing "
        "software architecture, code complexity "
        "and module dependencies."
    ),
    version="1.0.0",
)


# =========================================================
# CORS CONFIGURATION
# =========================================================

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


app.add_middleware(
    CORSMiddleware,

    allow_origins=ALLOWED_ORIGINS,

    allow_credentials=False,

    allow_methods=[
        "GET",
        "POST",
    ],

    allow_headers=[
        "Content-Type",
    ],
)


# =========================================================
# API ROUTES
# =========================================================

app.include_router(router)


# =========================================================
# ROOT ENDPOINT
# =========================================================

@app.get(
    "/",
    include_in_schema=False,
)
def root():

    return {
        "application": "CodeNebula",
        "status": "running",
        "documentation": "/docs",
        "health_check": "/api/health",
        "analysis_endpoint": "/api/analyze",
    }
