from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import auth, conversations, users, websocket
from app.core.config import _INSECURE_KEY_MARKERS, settings
from app.db.session import Base, engine


def _has_insecure_key() -> bool:
    return any(marker in settings.SECRET_KEY for marker in _INSECURE_KEY_MARKERS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Security validation on startup: refuse to run production with a
    # placeholder signing key (an attacker who knows the default key can
    # mint valid JWTs).
    if settings.APP_ENV == "production" and _has_insecure_key():
        raise RuntimeError(
            "SECURITY ERROR: SECRET_KEY is a placeholder value and APP_ENV is "
            "production. Set the SECRET_KEY environment variable to a strong "
            "random value before starting the service."
        )

    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Real-Time Chat Platform",
    lifespan=lifespan,
    # Disable OpenAPI docs in production (information disclosure hardening)
    docs_url="/docs" if settings.APP_ENV != "production" else None,
    redoc_url="/redoc" if settings.APP_ENV != "production" else None,
)

# CORS: permit cross-origin API access without credentials (the API is
# authenticated via a JWT in the Authorization header or query param, not
# cookies, so no credential-scoping is required). Configure allowed origins
# explicitly if a known frontend is deployed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(conversations.router, prefix="/api/v1")
app.include_router(websocket.router)


@app.get("/health")
def health():
    return {"status": "ok"}
