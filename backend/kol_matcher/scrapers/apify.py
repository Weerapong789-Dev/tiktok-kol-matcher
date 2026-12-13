"""Shared Apify helpers for the scrapers: run an actor, read its dataset, save CLI output."""

import json
import os
from pathlib import Path

from apify_client import ApifyClient

from kol_matcher.config import DATA_DIR

OUTPUT_DIR = DATA_DIR / "outputs"


def dataset_id_from_run(run) -> str:
    """apify-client 2.x returns the run as a plain dict (camelCase REST keys); 3.x returns a
    Pydantic model. requirements.txt pins 3.x, but both shapes are handled so the helper
    keeps working if the pin is loosened or downgraded."""
    if isinstance(run, dict):
        return run["defaultDatasetId"]
    return run.default_dataset_id


def run_actor(client: ApifyClient, actor_id: str, run_input: dict) -> list[dict]:
    """Run an actor to completion and return every item from its default dataset."""
    run = client.actor(actor_id).call(run_input=run_input)
    return list(client.dataset(dataset_id_from_run(run)).iterate_items())


def apify_client_from_env() -> ApifyClient:
    """Build a client from APIFY_API_TOKEN, exiting with a setup hint if it's missing (CLI use)."""
    api_token = os.getenv("APIFY_API_TOKEN")
    if not api_token:
        raise SystemExit("APIFY_API_TOKEN is not set. Copy .env.example to .env and fill it in.")
    return ApifyClient(api_token)


def save_json_output(items: list[dict], filename: str) -> Path:
    """Write scraped items to data/outputs/<filename> for the standalone scraper CLIs."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / filename
    out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
