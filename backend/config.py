"""Application configuration. Secrets come from the environment only (see CLAUDE.md)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # .env lives at the project root (one level above this backend/ dir).
    # env_ignore_empty=True so an empty ANTHROPIC_API_KEY env var in the shell
    # doesn't shadow the value in .env.
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        extra="ignore",
        env_ignore_empty=True,
    )

    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    backend_port: int = 8000

    # Filesystem locations
    models_zoo_dir: Path = BASE_DIR / "models_zoo"
    seed_dir: Path = BASE_DIR / "seed"
    reports_dir: Path = BASE_DIR / "_reports"
    jobs_dir: Path = BASE_DIR / "_jobs"
    database_url: str = f"sqlite:///{BASE_DIR / 'neupro_studio.db'}"

    @property
    def has_anthropic_key(self) -> bool:
        return bool(self.anthropic_api_key.strip())


settings = Settings()

# Ensure runtime directories exist.
for _d in (settings.reports_dir, settings.jobs_dir):
    _d.mkdir(parents=True, exist_ok=True)
