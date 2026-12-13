"""
In-memory background job store for the FastAPI web API (kol_matcher/api/main.py).

The full pipeline is too slow for a single synchronous HTTP request, so jobs run in
a background thread; the API returns a job_id immediately and the client polls
GET /jobs/{job_id} for progress and results.

Runs in two phases with a human-in-the-loop gate between them:
- Phase A (run_pipeline_phase_a) — Facebook scrape through TikTok keyword extraction.
  Ends with status "awaiting_approval" for a marketing user to review/edit the
  AI-suggested keywords before any TikTok scraping happens.
- Phase B (run_pipeline_phase_b) — TikTok search through the 4 Rs matching pipeline,
  triggered by POST /api/jobs/{job_id}/approve-keywords.

This is a plain in-memory dict — job state does not survive a restart and isn't
shared across worker processes. Fine for a prototype; swap for a Redis/DB-backed
queue (Celery, RQ) for multi-worker or restart-safe deployment.
"""

import threading
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Any

from anthropic import Anthropic
from apify_client import ApifyClient

from kol_matcher.api.schemas import PipelineRequest
from kol_matcher.matching import detect_brand_affiliations, rank_kols, score_content_style, score_resonance
from kol_matcher.profiling import build_brand_context, extract_tiktok_keywords, parse_keywords_string, profile_brand
from kol_matcher.scrapers.facebook_page_scraper import scrape_facebook_page
from kol_matcher.scrapers.facebook_posts_scraper import scrape_facebook_posts
from kol_matcher.scrapers.tiktok_scraper import results_per_page_for_shortlist, scrape_trending_tiktok


@dataclass
class Job:
    job_id: str
    brand_id: str
    status: str = "queued"  # queued | running | awaiting_approval | done | failed
    stage: str | None = None
    error: str | None = None
    stages: dict[str, Any] = field(default_factory=dict)
    # Carried from Phase A to Phase B — not exposed via the API (JobStatus doesn't serialize these).
    request: PipelineRequest | None = None
    profile: dict | None = None


JOBS: dict[str, Job] = {}

# Guards the check-then-set in try_start_phase_b so two concurrent approve-keywords
# requests for the same job can't both pass the status check and double-schedule
# Phase B. One global lock (not per-job) since this is called rarely per job.
_jobs_lock = threading.Lock()


def create_job(brand_id: str) -> Job:
    job = Job(job_id=str(uuid.uuid4()), brand_id=brand_id)
    JOBS[job.job_id] = job
    return job


def get_job(job_id: str) -> Job | None:
    return JOBS.get(job_id)


def try_start_phase_b(job_id: str) -> tuple[Job | None, str | None]:
    """Atomically check-and-transition a job from "awaiting_approval" to "running" for
    Phase B. Returns (job, None) on success. Returns (None, "not_found") if job_id
    doesn't exist, or (None, <current status>) otherwise — caller maps these to
    404/409 respectively (see api/main.py::approve_keywords)."""
    with _jobs_lock:
        job = JOBS.get(job_id)
        if job is None:
            return None, "not_found"
        if job.status != "awaiting_approval":
            return None, job.status
        job.status = "running"
        job.stage = "searching_tiktok"
        return job, None


def run_pipeline_phase_a(job_id: str, req: PipelineRequest, apify_client: ApifyClient, claude_client: Anthropic) -> None:
    """Facebook scrape through TikTok keyword extraction, then pause for human review.
    Ends with job.status = "awaiting_approval" (not "done") — the caller must submit
    POST /api/jobs/{job_id}/approve-keywords to trigger run_pipeline_phase_b."""
    job = JOBS[job_id]
    job.request = req
    brand_id = job.brand_id if req.use_cache else None

    try:
        job.status = "running"

        job.stage = "scraping_facebook_page"
        page_items = scrape_facebook_page(apify_client, req.facebook_url, brand_id=brand_id)
        if not page_items:
            raise ValueError("Facebook page scrape returned no data — check the URL and Apify token.")
        job.stages["facebook_page"] = page_items[0]

        job.stage = "scraping_facebook_posts"
        post_items = scrape_facebook_posts(
            apify_client, req.facebook_url, req.facebook_posts_limit, brand_id=brand_id
        )
        job.stages["facebook_posts"] = post_items

        job.stage = "building_brand_context"
        context = build_brand_context(page_items[0], post_items, brand_id=brand_id)

        job.stage = "profiling_brand"
        profile = profile_brand(context, claude_client, brand_id=brand_id)
        job.stages["brand_profile"] = profile
        job.profile = profile

        job.stage = "extracting_tiktok_keywords"
        keywords_str = extract_tiktok_keywords(
            profile, claude_client, brand_name=context.get("page_name"), brand_id=brand_id
        )
        keywords = parse_keywords_string(keywords_str)
        job.stages["tiktok_keywords"] = keywords

        job.status = "awaiting_approval"
        job.stage = "awaiting_keyword_approval"

    except Exception as exc:
        job.status = "failed"
        job.error = f"{exc.__class__.__name__}: {exc}"
        traceback.print_exc()


def run_pipeline_phase_b(
    job_id: str, keywords: list[str], apify_client: ApifyClient, claude_client: Anthropic
) -> None:
    """TikTok search through the 4 Rs matching pipeline, using a human-approved keyword
    list. Requires Phase A to have completed first (reads job.request/job.profile)."""
    job = JOBS[job_id]
    req = job.request
    profile = job.profile
    brand_id = job.brand_id if req.use_cache else None

    try:
        job.status = "running"
        job.stages["tiktok_keywords"] = keywords

        job.stage = "searching_tiktok"
        tiktok_items = scrape_trending_tiktok(
            apify_client,
            keywords=keywords,
            results_per_page=results_per_page_for_shortlist(req.tiktok_top_n),
            min_likes=req.tiktok_min_likes,
            date_filter=req.tiktok_date_filter,
            brand_id=brand_id,
        )

        job.stage = "ranking_kols"
        ranked = rank_kols(
            tiktok_items,
            keywords,
            top_n=req.tiktok_top_n,
            relevance_threshold=req.relevance_threshold,
            reliability_threshold=req.reliability_threshold,
            reach_threshold=req.reach_threshold,
            filter_below_threshold=req.filter_below_threshold,
        )

        job.stage = "scoring_content_style"
        ranked = score_content_style(
            ranked,
            profile,
            claude_client,
            relevance_threshold=req.relevance_threshold,
            filter_below_threshold=req.filter_below_threshold,
            brand_id=brand_id,
        )
        job.stages["ranked_kols"] = ranked

        if req.run_resonance or req.competitor_names:
            shortlist = ranked[: req.resonance_top_n]

            if req.run_resonance:
                job.stage = "scoring_resonance"
                shortlist = score_resonance(
                    shortlist,
                    apify_client,
                    claude_client,
                    resonance_threshold=req.resonance_threshold,
                    filter_below_threshold=req.filter_below_threshold,
                    brand_id=brand_id,
                )

            if req.competitor_names:
                job.stage = "detecting_brand_affiliations"
                shortlist = detect_brand_affiliations(
                    shortlist, apify_client, req.competitor_names, claude_client, brand_id=brand_id
                )

            job.stages["final_kols"] = shortlist

        job.status = "done"
        job.stage = "complete"

    except Exception as exc:
        job.status = "failed"
        job.error = f"{exc.__class__.__name__}: {exc}"
        traceback.print_exc()
