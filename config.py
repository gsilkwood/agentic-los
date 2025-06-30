"""Configuration settings for the Agentic LOS system."""
import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # API Keys
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    langfuse_public_key: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    langfuse_host: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    
    # Application
    app_name: str = "Agentic LOS"
    app_version: str = "1.0.0"
    debug: bool = os.getenv("DEBUG", "True").lower() == "true"
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    
    # Database
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./agentic_los.db")
    
    # Vector Store
    vector_store_path: str = os.getenv("VECTOR_STORE_PATH", "./vector_store")
    embeddings_model: str = os.getenv("EMBEDDINGS_MODEL", "text-embedding-ada-002")
    
    # Document Processing
    ocr_language: str = os.getenv("OCR_LANGUAGE", "eng")
    max_file_size_mb: int = int(os.getenv("MAX_FILE_SIZE_MB", "50"))
    
    # Rules and Guidelines
    rules_path: str = "./rules"
    
    class Config:
        env_file = ".env"


settings = Settings() 