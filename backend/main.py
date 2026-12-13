"""AegisNet — AI Control Plane. FastAPI Application Entry Point."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from prometheus_client import make_asgi_app
from config import settings
from database import init_db, async_session
from auth import bootstrap_admin_key
from routes import chat, models, logs, analytics, health, benchmarks, workflows


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: optional dev table creation, then first-run admin key bootstrap."""
    if settings.auto_create_tables:
        await init_db()
    try:
        async with async_session() as db:
            generated = await bootstrap_admin_key(db, settings.admin_api_key)
    except Exception as e:
        raise RuntimeError(
            "Database is not ready. Run `alembic upgrade head` (or set AUTO_CREATE_TABLES=true "
            f"for local development). Cause: {e}"
        ) from e
    if generated:
        banner = "=" * 64
        print(f"\n{banner}\nAegisNet first run: admin API key (shown once, save it now):\n\n  {generated}\n\n"
              f"Create more keys with: python manage.py create-key <name> --role developer\n{banner}\n", flush=True)
    yield


app = FastAPI(
    title="AegisNet",
    description="Universal AI Control Plane — route, monitor, and secure AI model access.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,  # bearer tokens only; no cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(chat.router)
app.include_router(workflows.router)
app.include_router(models.router)
app.include_router(logs.router)
app.include_router(analytics.router)
app.include_router(health.router)
app.include_router(benchmarks.router)

# Prometheus metrics
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


@app.get("/")
async def root():
    return {
        "name": "AegisNet",
        "version": "0.1.0",
        "description": "Universal AI Control Plane",
        "docs": "/docs",
    }
