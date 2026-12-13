"""Pydantic request/response models for the FastAPI web API (kol_matcher/api/main.py).

Pipeline outputs (brand profile, KOL records, ...) come from the `matching/` and
`profiling/` packages, whose exact field sets evolve as those modules change — modeling
every field here would mean keeping two schemas in sync by hand. Structural fields
(job id, status, stage, error) are strictly typed; the pipeline's own output is passed
through as `dict`/`list[dict]` instead of being re-declared.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from kol_matcher.config import (
    REACH_THRESHOLD,
    RELEVANCE_THRESHOLD,
    RELIABILITY_THRESHOLD,
    RESONANCE_THRESHOLD,
    TRENDING_MIN_LIKES,
)
from kol_matcher.scrapers.tiktok_scraper import DATE_FILTERS

JobStatusValue = Literal["queued", "running", "awaiting_approval", "done", "failed"]


class PipelineRequest(BaseModel):
    """Starts Phase A only (Facebook scrape -> brand profile -> TikTok keywords). The
    job then pauses at status "awaiting_approval" for a human to review/edit the
    AI-suggested keywords before Phase B (TikTok search + 4 Rs matching) runs — see
    POST /api/jobs/{job_id}/approve-keywords."""

    facebook_url: str = Field(..., description="Brand's Facebook page URL")
    facebook_posts_limit: int = Field(30, ge=1, le=200, description="Max Facebook posts to scrape")
    tiktok_top_n: int = Field(10, ge=1, le=50, description="Phase 1 shortlist size")
    tiktok_min_likes: int = Field(TRENDING_MIN_LIKES, ge=0, description="Trending threshold: minimum like count")
    tiktok_date_filter: Literal[DATE_FILTERS] = Field("LAST_3_MONTHS", description="Trending threshold: posted within this window")  # type: ignore[valid-type]
    run_resonance: bool = Field(
        False, description="Run Phase 3 (Resonance) — costs an extra Apify actor run per sampled video"
    )
    resonance_top_n: int = Field(
        5, ge=1, le=20, description="How many top KOLs to run Phase 3 (Resonance + brand-affiliation check) on"
    )
    competitor_names: list[str] = Field(
        default_factory=list,
        description=(
            "The brand's main competitor names. If non-empty, runs brand-affiliation "
            "detection on the final shortlist (competitor-exclusivity + genuine-reviewer "
            "tags) — costs an extra Apify actor run + Claude call, same cost tier as "
            "run_resonance. Empty list (default) skips this check entirely."
        ),
    )
    use_cache: bool = Field(True, description="Reuse the permanent local cache (never expires on its own); false forces a fresh run")

    relevance_threshold: float = Field(
        RELEVANCE_THRESHOLD, ge=0, le=1, description="Minimum relevance_r (0-1) to count as meets_relevance_threshold"
    )
    reliability_threshold: float = Field(
        RELIABILITY_THRESHOLD, ge=0, le=1, description="Minimum reliability_r (0-1) to count as meets_reliability_threshold"
    )
    reach_threshold: float = Field(
        REACH_THRESHOLD, ge=0, le=1, description="Minimum reach_r (0-1) to count as meets_reach_threshold"
    )
    resonance_threshold: float = Field(
        RESONANCE_THRESHOLD, ge=0, le=1, description="Minimum resonance_score (0-1) to count as meets_resonance_threshold — only applies if run_resonance is true"
    )
    filter_below_threshold: bool = Field(
        False,
        description=(
            "Every KOL always gets meets_*_threshold pass/fail badges. When true, KOLs "
            "failing any threshold that's been checked so far are dropped from the "
            "results entirely instead of just being badged — reliability/reach in Phase "
            "1, relevance again (more accurately) in Phase 2, resonance in Phase 3 if run."
        ),
    )


class JobCreated(BaseModel):
    job_id: str
    status: JobStatusValue
    brand_id: str


class JobStatus(BaseModel):
    job_id: str
    brand_id: str
    status: JobStatusValue
    stage: str | None = None
    error: str | None = None
    stages: dict[str, Any] = Field(default_factory=dict, description="Partial results, keyed by pipeline stage")


class KeywordApprovalRequest(BaseModel):
    """Body for POST /api/jobs/{job_id}/approve-keywords — the human-in-the-loop gate
    between Phase A and Phase B. keywords replaces stages.tiktok_keywords outright (the
    AI-suggested list is a starting point, not a requirement — the caller may add,
    remove, or leave every keyword untouched); Phase B searches TikTok with exactly
    what's submitted here, nothing merged in from the original AI suggestion."""

    keywords: list[str] = Field(..., min_length=1, description="Final keyword/hashtag list to search TikTok with")

    @field_validator("keywords")
    @classmethod
    def _strip_and_drop_blanks(cls, keywords: list[str]) -> list[str]:
        """Guards against a direct API call sending blank/whitespace-only entries
        straight through as literal empty-string TikTok search queries."""
        cleaned = [kw.strip() for kw in keywords if kw.strip()]
        if not cleaned:
            raise ValueError("keywords must contain at least one non-blank entry")
        return cleaned


class BrandSnapshot(BaseModel):
    """Whatever is currently cached for a brand, per pipeline stage — no new scraping/LLM calls."""

    brand_id: str
    facebook_page: Any | None = None
    facebook_posts: Any | None = None
    brand_profile: Any | None = None
    tiktok_keywords: Any | None = None
    tiktok_trending: Any | None = None
    kol_content_style: Any | None = None
    kol_resonance: Any | None = None
    kol_brand_affiliations: Any | None = None
