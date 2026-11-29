from ego.core.config import Settings
from ego.memory.base import ChunkIn, MemoryStore, SearchHit

__all__ = ["ChunkIn", "MemoryStore", "SearchHit", "build_memory"]


def build_memory(settings: Settings) -> MemoryStore:
    match settings.memory_backend:
        case "inmemory":
            from ego.memory.inmemory import InMemoryStore

            return InMemoryStore()
        case "solipsys":
            from ego.memory.solipsys_store import SolipsysMemory

            return SolipsysMemory(
                settings.memory_dir,
                model=settings.embedding_model or None,
                models_dir=settings.models_dir,
            )
    raise ValueError(f"Memória desconhecida: {settings.memory_backend}")
