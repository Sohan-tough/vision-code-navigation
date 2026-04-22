"""
config.py – central settings object loaded from .env
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openai_api_key: str = ""
    embedding_model: str = "all-MiniLM-L6-v2"
    index_dir: str = "./index_store"
    ocr_backend: str = "tesseract"        # "easyocr" | "tesseract"
    chunk_size: int = 300                  # tokens per code chunk
    top_k: int = 8                         # FAISS neighbours

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
