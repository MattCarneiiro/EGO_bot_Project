import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ego import __version__
from ego.api.chat_routes import router as chat_router
from ego.api.routes import router
from ego.core.config import get_settings
from ego.core.container import Container, build_container
from ego.services.sources import SourceService

log = logging.getLogger("ego")


def create_app(container: Container | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        c = container or build_container(get_settings())
        app.state.container = c
        with c.sessions() as db:
            n = SourceService(db, c.memory, c.settings.files_dir).reindex_all()
        log.info(
            "EGO pronto: llm=%s/%s memória=%s (%d trechos)",
            c.llm.name,
            c.llm.model,
            c.memory.name,
            n,
        )
        yield
        c.engine.dispose()

    settings = container.settings if container else get_settings()
    app = FastAPI(title="EGO", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    app.include_router(chat_router)
    return app


app = create_app()
