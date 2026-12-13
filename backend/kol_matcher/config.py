"""
Central config: single source of truth for PROJECT_ROOT (so every module resolves
data/ and config/ the same way) plus settings loaded from config/*.yaml, optionally
overridden by env vars.
"""

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Loaded here (not left to each entry point) since this module's env-var overrides below
# are read at import time, which happens before main.py/CLI scripts' own load_dotenv() calls.
load_dotenv()

# The backend service root (backend/), which holds config/ and the default data/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
# Scraped data + the permanent per-brand cache. KOL_MATCHER_DATA_DIR moves it outside the
# checkout (e.g. when installed as a wheel); Docker keeps the default /app/data volume.
DATA_DIR = Path(os.getenv("KOL_MATCHER_DATA_DIR") or PROJECT_ROOT / "data").expanduser()


def _load_yaml(name: str) -> dict:
    path = CONFIG_DIR / name
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value is not None else default


_model_config = _load_yaml("model_config.yaml")
_matching_config = _load_yaml("matching_config.yaml")

# Precedence: env var > config/*.yaml > hardcoded default.
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL") or _model_config.get("claude_model", "claude-sonnet-5")

TRENDING_MIN_LIKES: int = _matching_config.get("trending_min_likes", 10_000)
TRENDING_MAX_AGE_DAYS: int = _matching_config.get("trending_max_age_days", 90)
RELIABILITY_ER_GREAT_PERCENT: float = _matching_config.get("reliability_er_great_percent", 5.0)
VIRAL_VIEW_THRESHOLD: int = _matching_config.get("viral_view_threshold", 1_000_000)

# 4 Rs thresholds — default minimum score (0-1) to count as "meeting the bar" for each R.
# Also exposed as adjustable PipelineRequest fields (kol_matcher/api/schemas.py).
RELEVANCE_THRESHOLD: float = _float_env("RELEVANCE_THRESHOLD", _matching_config.get("relevance_threshold", 0.3))
RELIABILITY_THRESHOLD: float = _float_env(
    "RELIABILITY_THRESHOLD", _matching_config.get("reliability_threshold", 0.6)
)
REACH_THRESHOLD: float = _float_env("REACH_THRESHOLD", _matching_config.get("reach_threshold", 0.3))
RESONANCE_THRESHOLD: float = _float_env("RESONANCE_THRESHOLD", _matching_config.get("resonance_threshold", 0.2))
