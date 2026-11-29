from ego.core.config import Settings
from ego.memory.base import ChunkIn, MemoryStore, SearchHit

__all__ = ["ChunkIn", "MemoryStore", "SearchHit", "build_memory"]


def build_memory(settings: Settings) -> MemoryStore:
    match settings.memory_backend:
        case "inmemory":
            from ego.memory.inmemory import InMemoryStore

            return InMemoryStore()
        case "solipsys":
            raise NotImplementedError(
                "Adaptador Solipsys ainda não existe: a lib precisa de "
                "substituir/apagar trechos por fonte. Use EGO_MEMORY_BACKEND=inmemory."
            )
    raise ValueError(f"Memória desconhecida: {settings.memory_backend}")
