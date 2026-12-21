from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    artifact_dir: Path = Path("artifacts")
    report_dir: Path = Path("reports")

    def resolve(self, path: Path) -> Path:
        """Relative paths start at ai-engine/, wherever the service is started from."""
        return ROOT / path
