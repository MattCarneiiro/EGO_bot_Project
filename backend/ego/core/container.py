from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from ego.core.config import Settings
from ego.db.session import init_db, make_engine, make_session_factory
from ego.llm import LLMProvider, build_provider
from ego.memory import MemoryStore, build_memory


@dataclass
class Container:
    """Tudo que a aplicação compartilha entre requisições."""

    settings: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    llm: LLMProvider
    memory: MemoryStore


def build_container(
    settings: Settings,
    *,
    llm: LLMProvider | None = None,
    memory: MemoryStore | None = None,
) -> Container:
    settings.ensure_dirs()
    engine = make_engine(settings.database_url)
    init_db(engine)
    return Container(
        settings=settings,
        engine=engine,
        sessions=make_session_factory(engine),
        llm=llm or build_provider(settings),
        memory=memory or build_memory(settings),
    )
