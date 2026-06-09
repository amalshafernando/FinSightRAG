from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path


class AppConfig(BaseSettings):
    # API Keys
    gemma_api_key: str = Field(..., env="gemma_api_key")
    
    # LangChain Tracing
    langchain_tracing_v2: bool = Field(False, env="LANGCHAIN_TRACING_V2")
    
    # Paths for data storage
    raw_data_path: Path = Field(Path("data/raw"), env="RAW_DATA_PATH")
    processed_data_path: Path = Field(Path("data/processed"), env="PROCESSED_DATA_PATH")
    chroma_db_path: Path = Field(Path("chroma_db"), env="CHROMA_DB_PATH")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Example usage
config = AppConfig()