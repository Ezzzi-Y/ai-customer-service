from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from time import perf_counter

from fastapi import Depends, FastAPI, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import agent_tickets, user_tickets
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_db, init_db

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("初始化数据库表")
    init_db()
    logger.info("应用启动完成")
    yield
    logger.info("应用关闭")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        started_at = perf_counter()
        response = None
        try:
            response = await call_next(request)
            return response
        finally:
            duration_ms = (perf_counter() - started_at) * 1000
            status_code = response.status_code if response else 500
            logger.info(
                "request method=%s path=%s status=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                status_code,
                duration_ms,
            )

    @app.get("/health")
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}

    app.include_router(user_tickets.router)
    app.include_router(agent_tickets.router)
    return app


app = create_app()
