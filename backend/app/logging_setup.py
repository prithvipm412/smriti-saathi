import logging
from logging.handlers import RotatingFileHandler

from .config import DATA_DIR

LOG_PATH = DATA_DIR / "logs" / "app.log"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

_configured = False


def setup_logging() -> None:
    global _configured
    if _configured:
        return
    _configured = True

    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z"
    )

    file_handler = RotatingFileHandler(LOG_PATH, maxBytes=5 * 1024 * 1024, backupCount=5)
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    setup_logging()
    return logging.getLogger(name)
