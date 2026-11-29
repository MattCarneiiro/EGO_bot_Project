from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["fake", "gemini", "anthropic", "ollama"]
MemoryBackendName = Literal["inmemory", "solipsys"]

DEFAULT_MODELS: dict[str, str] = {
    "fake": "fake",
    "gemini": "gemini-3.8-flash",
    "anthropic": "claude-sonnet-5-5",
    "ollama": "llama3.1",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EGO_", env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")

    llm_provider: LLMProviderName = "fake"
    llm_model: str = ""
    # Modelo reserva quando o principal está sobrecarregado (hoje só no Gemini).
    llm_fallback_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # solipsys: busca por sentido + palavra exata, persistente (baixa ~220 MB no 1º uso).
    # inmemory: só palavra-chave, sem download, some ao reiniciar (testes).
    memory_backend: MemoryBackendName = "solipsys"
    embedding_model: str = ""  # vazio = modelo multilíngue padrão do Solipsys
    # Cache dos modelos de embedding. Caminho curto de propósito: no Windows,
    # caminhos com mais de 260 caracteres quebram o download do modelo.
    models_dir: Path = Path.home() / ".cache" / "ego" / "models"

    @field_validator("models_dir", "persona_file", mode="before")
    @classmethod
    def _blank_is_default(cls, v, info):
        """Variável vazia no .env vira o padrão (e não a pasta atual)."""
        if isinstance(v, str) and not v.strip():
            return cls.model_fields[info.field_name].default
        return v

    # Chat
    persona_file: Path | None = None  # markdown com a personalidade; vazio = padrão
    chat_history_messages: int = 12  # quantas mensagens anteriores vão para o modelo
    chat_max_tool_steps: int = 5  # limite de rodadas de ferramentas por resposta
    chat_initial_hits: int = 6  # trechos buscados antes de chamar o modelo

    cors_origins: list[str] = ["http://localhost:5173"]

    @property
    def resolved_model(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]

    @property
    def database_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'ego.db').as_posix()}"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def memory_dir(self) -> Path:
        return self.data_dir / "memory"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
