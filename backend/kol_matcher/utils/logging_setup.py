"""Apply config/logging_config.yaml via logging.config.dictConfig.

Call setup_logging() once, early (see kol_matcher/api/main.py's lifespan for the API entry
point). LOG_LEVEL (e.g. DEBUG), if set, overrides the root and handler levels from the
YAML; without the YAML file, falls back to logging.basicConfig at LOG_LEVEL or INFO.
"""

import logging.config
import os

import yaml

from kol_matcher.config import CONFIG_DIR


def setup_logging() -> None:
    level = os.getenv("LOG_LEVEL", "").strip().upper() or None
    path = CONFIG_DIR / "logging_config.yaml"
    if not path.exists():
        logging.basicConfig(level=level or logging.INFO)
        return
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if level:
        config.setdefault("root", {})["level"] = level
        for handler in config.get("handlers", {}).values():
            handler["level"] = level
    logging.config.dictConfig(config)
