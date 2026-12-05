"""Settings from environment. One place, no defaults for secrets in code paths that matter later."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service: str
    db_dsn: str
    amqp_url: str
    log_level: str
    blob_dir: str


def load(service: str) -> Settings:
    return Settings(
        service=service,
        db_dsn=os.environ["DB_DSN"],
        amqp_url=os.environ.get("AMQP_URL", ""),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        blob_dir=os.environ.get("BLOB_DIR", ""),
    )
