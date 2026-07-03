from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./legal_chatbot.db"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4.1"
    openai_ocr_model: str = "gpt-4.1"
    document_roots: str = Field(default="attachfile001 (1)/Phu luc/Phu luc I.pdf")
    retrieval_top_k: int = 8
    chunk_max_chars: int = 2500
    chunk_overlap_chars: int = 350

    @property
    def document_root_list(self) -> list[str]:
        return [item.strip() for item in self.document_roots.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
