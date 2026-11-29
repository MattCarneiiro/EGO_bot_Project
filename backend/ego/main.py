import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ego import __version__
from ego.api.annotation_routes import router as annotation_router
from ego.api.chat_routes import router as chat_router
from ego.api.proposal_routes import router as proposal_router
from ego.api.routes import router
from ego.core.config import get_settings
from ego.core.container import Container, build_container
from ego.services.sources import SourceService

log = logging.getLogger("ego")

# Logs do EGO e do Solipsys no terminal (o uvicorn só configura os dele).
for _name in ("ego", "solipsys"):
    _logger = logging.getLogger(_name)
    if not _logger.handlers:
        _handler = logging.StreamHandler()
        _handler.setFormatter(logging.Formatter("%(levelname)s:     [%(name)s] %(message)s"))
        _logger.addHandler(_handler)
        _logger.setLevel(logging.INFO)


def create_app(container: Container | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        c = container or build_container(get_settings())
        app.state.container = c
        with c.sessions() as db:
            reindexed, removed = SourceService(db, c.memory, c.settings.files_dir).sync_memory()
        log.info(
            "EGO pronto: llm=%s/%s memória=%s (%d fontes reindexadas, %d removidas do índice)",
            c.llm.name,
            c.llm.model,
            c.memory.name,
            reindexed,
            removed,
        )
        yield
        c.engine.dispose()
        if close := getattr(c.memory, "close", None):
            close()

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
    app.include_router(annotation_router)
    app.include_router(proposal_router)
    return app


app = create_app()
