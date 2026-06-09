# pyrefly: ignore [missing-import]
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from typing import Optional

class Settings(BaseSettings):
    gemma_api_key: str
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: Optional[str] = None
    supabase_key: Optional[str] = None
    EMBED_MODEL_NAME: str = "nomic-ai/nomic-embed-text-v1.5"
    EMBED_DEVICE: str = "cpu"

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        extra="ignore"
    )
    
    # add to Settings class in app/config.py (optional)
    @property
    def SUPABASE_KEY_RESOLVED(self) -> str:
        return self.supabase_key or self.SUPABASE_SERVICE_KEY or ""



settings = Settings()