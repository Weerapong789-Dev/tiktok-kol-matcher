"""
Permanent local JSON cache for scrape/LLM results, keyed by brand ID — never expires on
its own. Each entry is stored at data/cache/<brand_id>/<cache_name>.json.

Bypass the cache for a single call via use_cache=False (web API) / --no-cache (CLI) /
brand_id=None (library calls), or wipe a brand's cache entirely with clear_cache().

Each entry also stores the "cache key" it was computed with (see cache_by_brand's
key_fn) — if a later call's key doesn't match what's stored, it's treated as a miss and
recomputed, so a changed request parameter (e.g. tiktok_min_likes) can't silently return
a result computed under different parameters.
"""

import functools
import inspect
import json
import shutil
from pathlib import Path

from kol_matcher.config import DATA_DIR

CACHE_DIR = DATA_DIR / "cache"


def _safe_brand_dir(brand_id: str) -> str:
    """Sanitize brand_id into a filesystem-safe directory name."""
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in brand_id) or "_"


def _cache_path(brand_id: str, cache_name: str) -> Path:
    return CACHE_DIR / _safe_brand_dir(brand_id) / f"{cache_name}.json"


def _read_entry(brand_id: str, cache_name: str) -> dict | None:
    """Return the raw {"key": ..., "value": ...} envelope if present, else None. Fails
    open (returns None) on a decode error or an unrecognized file shape."""
    path = _cache_path(brand_id, cache_name)
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(entry, dict) or "value" not in entry:
        return None
    return entry


def get_cached(brand_id: str, cache_name: str):
    """Return the cached value for (brand_id, cache_name) if present, else None. Ignores
    the stored cache key — for callers that want "whatever was last computed"."""
    entry = _read_entry(brand_id, cache_name)
    return entry["value"] if entry is not None else None


def set_cached(brand_id: str, cache_name: str, data, cache_key=None) -> Path:
    """Write data (must be JSON-serializable) to the cache for (brand_id, cache_name),
    tagged with cache_key so a later call with a different key is treated as a miss."""
    path = _cache_path(brand_id, cache_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"key": cache_key, "value": data}
    path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def clear_cache(brand_id: str) -> bool:
    """Delete every cached entry for brand_id. Returns True if anything was removed."""
    path = CACHE_DIR / _safe_brand_dir(brand_id)
    if not path.exists():
        return False
    shutil.rmtree(path)
    return True


def cached_or_compute(brand_id: str | None, cache_name: str, compute_fn, cache_key=None):
    """Return the cached (brand_id, cache_name) value if stored under the same cache_key,
    else call compute_fn() (no arguments — wrap with a lambda to bind arguments), cache
    its result, and return it. If brand_id is falsy, caching is skipped and compute_fn()
    always runs. A cache_key mismatch is treated like a miss: recompute and overwrite."""
    if not brand_id:
        return compute_fn()

    entry = _read_entry(brand_id, cache_name)
    if entry is not None and entry.get("key") == cache_key:
        return entry["value"]

    result = compute_fn()
    set_cached(brand_id, cache_name, result, cache_key=cache_key)
    return result


def cache_by_brand(cache_name: str, key_fn=None):
    """Decorator: cache a function's return value under (brand_id, cache_name), scoped to
    a cache key so a call with different arguments (per key_fn) isn't served a stale
    result.

    The decorated function must accept `brand_id` as a keyword argument and return
    JSON-serializable data; omitting brand_id (or passing None) skips caching entirely.

    key_fn, if given, receives a dict of the wrapped function's bound parameters (via
    inspect.signature) and returns a JSON-serializable value identifying what the result
    depends on beyond brand_id, e.g.:

        key_fn=lambda p: {"min_likes": p["min_likes"], "date_filter": p["date_filter"]}

    Omit it for functions whose result is fully determined by brand_id alone.
    """

    def decorator(func):
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            params = bound.arguments

            brand_id = params.get("brand_id")
            cache_key = key_fn(params) if key_fn else None
            return cached_or_compute(brand_id, cache_name, lambda: func(*args, **kwargs), cache_key=cache_key)

        return wrapper

    return decorator
