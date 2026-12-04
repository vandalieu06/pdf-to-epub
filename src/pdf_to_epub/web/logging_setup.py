"""File logging for the local web UI."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "pdf_to_epub"
LOG_FILE = "web.log"
HANDLER_NAME = "pdf-to-epub-web-file"
_MAX_BYTES = 2 * 1024 * 1024
_BACKUPS = 5


def configure_logging(log_dir: Path, level: int = logging.INFO) -> Path:
    """Create ``<log_dir>/web.log`` and attach a rotating handler.

    The function is idempotent: calling it again replaces the handler that this
    module created before, without duplicating lines.
    """
    directory = Path(log_dir).expanduser()
    if not directory.is_absolute():
        directory = (Path.cwd() / directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    log_path = directory / LOG_FILE

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    for handler in list(logger.handlers):
        if getattr(handler, "name", "") == HANDLER_NAME:
            logger.removeHandler(handler)
            handler.close()

    handler = RotatingFileHandler(
        log_path,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUPS,
        encoding="utf-8",
    )
    handler.name = HANDLER_NAME
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(handler)
    logger.propagate = True
    return log_path
