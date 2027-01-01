from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    database_url: str = "sqlite+aiosqlite:///./agent.db"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    ollama_url: str = "http://localhost:11434/api/chat"
    ollama_model: str = "llama3.2"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    max_actions: int = 30
    action_timeout_ms: int = 8000
    navigation_timeout_ms: int = 15000
    headless: bool = True


settings = Settings()
