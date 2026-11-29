from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["fake", "gemini", "anthropic", "ollama"]
MemoryBackendName = Literal["inmemory", "solipsys"]

DEFAULT_MODELS: dict[str, str] = {
    "fake": "fake",
    "gemini": "gemini-3-flash-preview",
    "anthropic": "claude-sonnet-5-5",
    "ollama": "llama3.1",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EGO_", env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")

    llm_provider: LLMProviderName = "fake"
    llm_model: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    memory_backend: MemoryBackendName = "inmemory"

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

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
