import logging
from typing import Optional

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.apple import AppleClient, RealAppleClient
from app.config import Settings, get_settings
from app.db import Base, make_engine
from app.routers import auth, children, weeks
from app.security import SlidingWindowLimiter, make_fernet
from app.timeutil import Clock


def create_app(
    settings: Optional[Settings] = None,
    apple_client: Optional[AppleClient] = None,
    clock: Optional[Clock] = None,
) -> FastAPI:
    """App factory. Run with: uvicorn app.main:create_app --factory"""
    settings = settings or get_settings()
    settings.validate_for_runtime()
    logging.basicConfig(level=logging.INFO)

    engine = make_engine(settings.database_url)
    # V1: create tables on startup. Switch to Alembic before the first schema change in prod.
    Base.metadata.create_all(engine)

    app = FastAPI(title="周计 WeekPlan API", version="0.1.0")
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    app.state.apple_client = apple_client or RealAppleClient(settings)
    app.state.clock = clock or Clock()
    app.state.fernet = make_fernet(settings.secret_key)
    app.state.pair_limiter = SlidingWindowLimiter(settings.pairing_max_attempts, settings.pairing_window_seconds)

    app.include_router(auth.router)
    app.include_router(children.router)
    app.include_router(weeks.router)

    @app.get("/healthz", tags=["ops"])
    def healthz():
        return {"status": "ok"}

    return app
