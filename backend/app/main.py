import logging
import os
import threading
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.features.routes.laws import router as laws_router
from app.features.routes.rag import router as rag_router, warm_up

# -------------------------------------------------
# Load environment variables
# -------------------------------------------------
load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Indian Legal AI")
DEBUG = os.getenv("DEBUG", "False") == "True"
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")

# -------------------------------------------------
# Logging
# -------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    force=True,
)

logger = logging.getLogger(__name__)

# -------------------------------------------------
# Lifespan
# -------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # In the background, so the server starts accepting requests at once.
    threading.Thread(target=warm_up, daemon=True).start()
    yield


# -------------------------------------------------
# FastAPI App Configuration
# -------------------------------------------------
app = FastAPI(
    title=APP_NAME,
    description="Indian Legal AI backend services",
    version=APP_VERSION,
    debug=DEBUG,

    # App lifecycle
    lifespan=lifespan,

    # OpenAPI metadata
    terms_of_service="https://indianlegalai.com/terms",
    contact={
        "name": "Indian Legal AI Support",
        "url": "https://indianlegalai.com/support",
        "email": "support@indianlegalai.com",
    },
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    },

    # Swagger / OpenAPI URLs
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


# -------------------------------------------------
# Security Headers Middleware
# -------------------------------------------------
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


# The list of laws is 240 KB of text. Streamed answers are left alone.
app.add_middleware(GZipMiddleware, minimum_size=1000)

if not DEBUG:
    app.add_middleware(HTTPSRedirectMiddleware)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        "localhost",
        "127.0.0.1",
    ],
)

# -------------------------------------------------
# CORS Configuration
# -------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------------------------------
# Global Exception Handler
# -------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "details": str(exc) if DEBUG else None,
        },
    )


# -------------------------------------------------
# Custom Swagger / OpenAPI Configuration
# -------------------------------------------------
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=APP_NAME,
        version=app.version,
        description="Indian Legal AI backend services",
        terms_of_service=app.terms_of_service,
        contact=app.contact,
        license_info=app.license_info,
        routes=app.routes,    )

    # Optional: API Logo in Swagger
    openapi_schema["info"]["x-logo"] = {
        "url": "https://indianlegalai.com/logo.png"
    }

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


# -------------------------------------------------
# Media
# -------------------------------------------------

MEDIA_DIR = "media/profile_images"
os.makedirs(MEDIA_DIR, exist_ok=True)

# Serve media folder
app.mount("/media", StaticFiles(directory="media"), name="media")

# -------------------------------------------------
# API Routers
# -------------------------------------------------
api_router = APIRouter(prefix="/api", tags=["API"])


@api_router.get("/health")
def health_check():
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")
app.include_router(rag_router, prefix="/api/v1")
app.include_router(laws_router, prefix="/api/v1")


