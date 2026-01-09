"""Logging configuration for ArduPilot Vision.

Provides centralized logging setup with file rotation and formatting.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


_loggers: dict[str, logging.Logger] = {}


def setup_logger(
    name: str = "ardupilot_vision",
    level: str = "INFO",
    log_file: Optional[str] = None,
    max_size_mb: int = 10,
    backup_count: int = 5,
    log_format: Optional[str] = None,
) -> logging.Logger:
    """Set up and configure a logger.

    Args:
        name: Logger name (typically the module name)
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file. If None, logs only to console.
        max_size_mb: Maximum log file size in MB before rotation
        backup_count: Number of backup files to keep
        log_format: Custom log format string

    Returns:
        Configured logger instance
    """
    if name in _loggers:
        return _loggers[name]

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Don't propagate to root logger to avoid duplicate messages
    logger.propagate = False

    # Default format
    if log_format is None:
        log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    formatter = logging.Formatter(log_format)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler (if specified)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_size_mb * 1024 * 1024,
            backupCount=backup_count,
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    _loggers[name] = logger
    return logger


def get_logger(name: str = "ardupilot_vision") -> logging.Logger:
    """Get an existing logger or create a new one with default settings.

    Args:
        name: Logger name

    Returns:
        Logger instance
    """
    if name in _loggers:
        return _loggers[name]

    # Return a basic logger with default settings
    return setup_logger(name)


def configure_from_settings(settings) -> logging.Logger:
    """Configure logging from a Settings object.

    Args:
        settings: Settings instance with logging configuration

    Returns:
        Configured root logger
    """
    logging_config = settings.get_section("logging")

    return setup_logger(
        name="ardupilot_vision",
        level=settings.log_level,
        log_file=logging_config.get("file_path"),
        max_size_mb=logging_config.get("max_size_mb", 10),
        backup_count=logging_config.get("backup_count", 5),
        log_format=logging_config.get("format"),
    )


class LoggerMixin:
    """Mixin class that provides logging capability to other classes."""

    @property
    def logger(self) -> logging.Logger:
        """Get logger for this class."""
        name = f"ardupilot_vision.{self.__class__.__name__}"
        return get_logger(name)
