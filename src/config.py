from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Загружаем .env в os.environ для доступности всем библиотекам (LangSmith и др.)
PROJECT_PATH = Path(__file__).parent.parent
load_dotenv(PROJECT_PATH / ".env", override=False)

class Settings(BaseSettings):
    BASE_DIR: Path = PROJECT_PATH  # Путь к главной папке приложения

    DEBUG: bool = False

    MCP_SERVER_URL: str

    # Пути к папкам
    DATA_DIR: Path = BASE_DIR / "data"
    SESSIONS_DIR: Path = DATA_DIR / "sessions"
    MEMORY_PATH: Path = SESSIONS_DIR / "memory.sqlite3"
    MCP_SERVERS_DIR: Path = BASE_DIR / "mcpServers"

    # keys
    OPENROUTER_API_KEY: str | None = None
    FINAM_API_KEY: str | None = None
    FINAM_ACCOUNT_ID: str | None = None

    MODEL_OPTIONS: list[tuple[str, str]] = [
        # openai
        ("OpenAI GPT-5.1", "openai/gpt-5.1"),
        ("OpenAI GPT-5-mini", "openai/gpt-5-mini"),
        ("OpenAI GPT-5", "openai/gpt-5"),
        ("OpenAI GPT-5-nano", "openai/gpt-5-nano"),
        ("OpenAI GPT-5-pro", "gpt-5-pro"),
        ("OpenAI o4 mini", "openai/o4-mini-deep-research"),
        ("OpenAI o3", "openai/o3-deep-research"),

        # google
        # ("Google Gemini 2.5 Pro", "gemini-2.5-pro", "google_genai"),
        # ("Google Gemini 2.5 Flash", "gemini-2.5-flash", "google_genai"),
        # ("Google Gemini 2.0 Flash", "gemini-2.0-flash", "google_genai"),
        # ("Google Gemini 1.5 Pro", "gemini-1.5-pro", "google_genai"),

        # anthropic
        ("Anthropic Claude 4.5 Opus", "anthropic/claude-opus-4.5"),
        ("Anthropic Claude 4.5 Sonnet", "anthropic/claude-sonnet-4.5"),
        ("Anthropic Claude 4.5 Haiku", "anthropic/claude-haiku-4.5"),
    ]

    model_config = SettingsConfigDict(case_sensitive=True, env_file=BASE_DIR / ".env", env_file_encoding="utf-8",
                                      extra="ignore")


# noinspection PyArgumentList
settings = Settings()
