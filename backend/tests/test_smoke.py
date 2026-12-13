"""Smoke tests: every module imports, the API exposes its routes, and the deterministic
parts of the pipeline behave as documented. No API keys or network access needed."""

import importlib
import pkgutil

import pytest

import kol_matcher
from kol_matcher.matching import rank_kols
from kol_matcher.profiling import parse_keywords_string
from kol_matcher.utils.urls import brand_id_from_url

ALL_MODULES = [m.name for m in pkgutil.walk_packages(kol_matcher.__path__, prefix="kol_matcher.")]


@pytest.mark.parametrize("module_name", ALL_MODULES)
def test_module_imports(module_name):
    importlib.import_module(module_name)


def test_api_routes_registered():
    from kol_matcher.api.main import app

    routes = {(method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ()}
    assert {
        ("GET", "/health"),
        ("POST", "/api/pipeline"),
        ("POST", "/api/jobs/{job_id}/approve-keywords"),
        ("GET", "/api/jobs/{job_id}"),
        ("GET", "/api/brands/{brand_id}"),
        ("DELETE", "/api/brands/{brand_id}/cache"),
    } <= routes


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.facebook.com/ExampleBrand", "ExampleBrand"),
        ("https://www.facebook.com/ExampleBrand/?ref=page_internal", "ExampleBrand"),
        ("https://www.facebook.com/ExampleBrand/", "ExampleBrand"),
    ],
)
def test_brand_id_from_url(url, expected):
    assert brand_id_from_url(url) == expected


def test_parse_keywords_string_strips_and_drops_blanks():
    assert parse_keywords_string(" skincare , ,#serum,  ") == ["skincare", "#serum"]


def _video(author: str, caption: str, views: int, likes: int, **extra) -> dict:
    return {
        "authorMeta": {"id": author, "name": author, "fans": 50_000, "signature": ""},
        "text": caption,
        "playCount": views,
        "diggCount": likes,
        "commentCount": 100,
        "shareCount": 50,
        "webVideoUrl": f"https://www.tiktok.com/@{author}/video/1",
        "locationCreated": "TH",
        **extra,
    }


def test_rank_kols_filters_and_ranks_deterministically():
    items = [
        _video("on_topic", "รีวิว skincare routine", views=200_000, likes=20_000),
        _video("off_topic", "funny cat video", views=2_000_000, likes=150_000),
        _video("advertiser", "skincare sale", views=500_000, likes=40_000, isAd=True),
        _video("not_thai", "skincare tips", views=300_000, likes=30_000, locationCreated="US", textLanguage="en"),
    ]

    ranked = rank_kols(items, keywords=["skincare"], top_n=10)
    usernames = [kol["username"] for kol in ranked]

    assert "advertiser" not in usernames  # paid ads are dropped
    assert "not_thai" not in usernames  # no Thailand signal
    assert usernames[0] == "on_topic"  # relevance outweighs raw reach
    assert set(usernames) == {"on_topic", "off_topic"}
    assert all(kol["profile_url"] for kol in ranked)
    scores = [kol["match_score"] for kol in ranked]
    assert scores == sorted(scores, reverse=True)


def test_match_score_matches_inline_formula():
    from kol_matcher.matching.ranking import match_score

    kol = {"relevance_r": 0.7319, "reliability_r": 0.4127, "reach_r": 0.9033, "resonance_score": 0.2861}
    three_rs = round(0.5 * kol["relevance_r"] + 0.25 * kol["reliability_r"] + 0.25 * kol["reach_r"], 4)
    four_rs = round(
        0.5 * kol["relevance_r"] + 1 / 6 * kol["reliability_r"] + 1 / 6 * kol["reach_r"] + 1 / 6 * kol["resonance_score"],
        4,
    )
    assert match_score(kol, 0.5, 0.25, 0.25) == three_rs
    assert match_score(kol, 0.5, 1 / 6, 1 / 6, 1 / 6) == four_rs


def test_parse_json_response_reads_first_text_block():
    from types import SimpleNamespace

    from kol_matcher.llm.client import parse_json_response

    response = SimpleNamespace(
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text='{"evaluations": []}')]
    )
    assert parse_json_response(response) == {"evaluations": []}


@pytest.mark.parametrize("run", [{"defaultDatasetId": "ds1"}, type("Run", (), {"default_dataset_id": "ds1"})()])
def test_run_actor_handles_both_apify_client_run_shapes(run):
    from types import SimpleNamespace

    from kol_matcher.scrapers.apify import run_actor

    client = SimpleNamespace(
        actor=lambda actor_id: SimpleNamespace(call=lambda run_input: run),
        dataset=lambda dataset_id: SimpleNamespace(iterate_items=lambda: iter([{"dataset": dataset_id}])),
    )
    assert run_actor(client, "some/actor", {}) == [{"dataset": "ds1"}]


def test_log_level_env_overrides_yaml(monkeypatch):
    import logging

    from kol_matcher.utils.logging_setup import setup_logging

    monkeypatch.setenv("LOG_LEVEL", "debug")
    setup_logging()
    assert logging.getLogger().level == logging.DEBUG
    monkeypatch.delenv("LOG_LEVEL")
    setup_logging()
    assert logging.getLogger().level == logging.INFO  # back to logging_config.yaml


def test_data_dir_env_override(tmp_path):
    import os
    import subprocess
    import sys

    # config is read at import time, so check it in a fresh interpreter.
    env = {**os.environ, "KOL_MATCHER_DATA_DIR": str(tmp_path)}
    out = subprocess.run(
        [sys.executable, "-c", "from kol_matcher.config import DATA_DIR; print(DATA_DIR)"],
        env=env, capture_output=True, text=True, check=True, cwd=os.path.dirname(os.path.dirname(__file__)),
    )
    assert out.stdout.strip() == str(tmp_path)


def test_api_min_likes_default_follows_config():
    from kol_matcher.api.schemas import PipelineRequest
    from kol_matcher.config import TRENDING_MIN_LIKES

    assert PipelineRequest(facebook_url="https://www.facebook.com/ExampleBrand").tiktok_min_likes == TRENDING_MIN_LIKES
