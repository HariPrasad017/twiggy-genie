import asyncio
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.database import db_session, init_db, wait_for_db
from app.mcp_server import mcp_router
from app.routers import auth, chat, commerce
from app.seed import seed_database
from app.services.order_simulator import order_simulator_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("twiggy_genie")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    wait_for_db()
    init_db()
    with db_session() as conn:
        stats = seed_database(conn)
        logger.info("Database ready: %s", stats)

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(order_simulator_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        await sim_task


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Twiggy Genie AI Food-Ordering Platform & MCP Server",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )

    @app.get("/health", tags=["Health"])
    @app.get("/api/health", tags=["Health"])
    def health():
        with db_session() as conn:
            restaurants_count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
            dishes_count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "restaurants": restaurants_count,
            "dishes": dishes_count,
        }

    app.include_router(auth.router)
    app.include_router(commerce.router)
    app.include_router(chat.router)
    app.include_router(mcp_router)
    return app


app = create_app()
