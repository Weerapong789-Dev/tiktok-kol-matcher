"""
FastAPI web API for the TikTok KOL Matcher pipeline — the backend a web UI talks to.

Run locally:
    uvicorn kol_matcher.api.main:app --reload --port 8000

POST /api/pipeline starts Phase A as a background job and returns immediately; poll
GET /api/jobs/{job_id} for progress. See jobs.py for the two-phase job store; the
interactive endpoint reference is served at /docs.
"""

import os
from contextlib import asynccontextmanager

from apify_client import ApifyClient
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from kol_matcher.api.jobs import Job, create_job, get_job, run_pipeline_phase_a, run_pipeline_phase_b, try_start_phase_b
from kol_matcher.api.schemas import BrandSnapshot, JobCreated, JobStatus, KeywordApprovalRequest, PipelineRequest
from kol_matcher.llm.client import make_client
from kol_matcher.profiling import parse_keywords_string
from kol_matcher.utils.cache import clear_cache, get_cached
from kol_matcher.utils.logging_setup import setup_logging
from kol_matcher.utils.urls import brand_id_from_url

CACHE_STAGE_NAMES = (
    "facebook_page",
    "facebook_posts",
    "brand_profile",
    "tiktok_keywords",
    "tiktok_trending",
    "kol_content_style",
    "kol_resonance",
    "kol_brand_affiliations",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    setup_logging()

    apify_token = os.getenv("APIFY_API_TOKEN")
    if not apify_token:
        raise RuntimeError("APIFY_API_TOKEN is not set. Copy .env.example to .env and fill it in.")
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")

    # Built once and reused — both clients are thin, connection-reusing HTTP wrappers.
    app.state.apify_client = ApifyClient(apify_token)
    app.state.claude_client = make_client()

    yield


app = FastAPI(title="TikTok KOL Matcher API", lifespan=lifespan)

# Configurable for a web UI running on a different origin during local dev (e.g. Vite on
# localhost:5173). Restrict CORS_ORIGINS in any non-local deployment — "*" is a permissive
# default meant for local development only.
_cors_origins = os.getenv("CORS_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _cors_origins == "*" else [o.strip() for o in _cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _job_to_status(job: Job) -> JobStatus:
    return JobStatus(
        job_id=job.job_id,
        brand_id=job.brand_id,
        status=job.status,
        stage=job.stage,
        error=job.error,
        stages=job.stages,
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/pipeline", response_model=JobCreated, status_code=202)
def start_pipeline(req: PipelineRequest, background_tasks: BackgroundTasks) -> JobCreated:
    """Kick off Phase A (Facebook scrape through TikTok keyword extraction) as a
    background job. Returns immediately with a job_id — poll GET /api/jobs/{job_id}.
    Pauses at status "awaiting_approval"; submit POST
    /api/jobs/{job_id}/approve-keywords to run Phase B."""
    brand_id = brand_id_from_url(req.facebook_url)
    job = create_job(brand_id)
    background_tasks.add_task(run_pipeline_phase_a, job.job_id, req, app.state.apify_client, app.state.claude_client)
    return JobCreated(job_id=job.job_id, status=job.status, brand_id=brand_id)


@app.post("/api/jobs/{job_id}/approve-keywords", response_model=JobStatus, status_code=202)
def approve_keywords(job_id: str, body: KeywordApprovalRequest, background_tasks: BackgroundTasks) -> JobStatus:
    """Human-in-the-loop gate: submit the (possibly edited) keyword list to resume a job
    paused at "awaiting_approval", kicking off Phase B. 404 if the job doesn't exist;
    409 if it isn't currently awaiting approval. try_start_phase_b makes the
    check-and-transition atomic against concurrent requests for the same job_id."""
    job, error_kind = try_start_phase_b(job_id)
    if job is None:
        if error_kind == "not_found":
            raise HTTPException(status_code=404, detail=f"No job with id {job_id!r}")
        raise HTTPException(status_code=409, detail=f"Job {job_id!r} is {error_kind!r}, not awaiting_approval")

    background_tasks.add_task(
        run_pipeline_phase_b, job_id, body.keywords, app.state.apify_client, app.state.claude_client
    )
    return _job_to_status(job)


@app.get("/api/jobs/{job_id}", response_model=JobStatus)
def get_job_status(job_id: str) -> JobStatus:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"No job with id {job_id!r}")
    return _job_to_status(job)


@app.get("/api/brands/{brand_id}", response_model=BrandSnapshot)
def get_brand_snapshot(brand_id: str) -> BrandSnapshot:
    """Return whatever is currently cached for this brand, per pipeline stage — reads the
    permanent cache only, never triggers new scraping or Claude calls. Used to redisplay
    a past run (e.g. History) without re-running the pipeline."""
    stages = {name: get_cached(brand_id, name) for name in CACHE_STAGE_NAMES}
    # tiktok_keywords is cached as a raw comma-separated string (profiling/keywords.py) —
    # split it here so BrandSnapshot.tiktok_keywords is consistently list[str].
    if stages.get("tiktok_keywords"):
        stages["tiktok_keywords"] = parse_keywords_string(stages["tiktok_keywords"])
    return BrandSnapshot(brand_id=brand_id, **stages)


@app.delete("/api/brands/{brand_id}/cache", status_code=204)
def delete_brand_cache(brand_id: str) -> None:
    """Clear the permanent cache for this brand, forcing the next run to scrape/call
    Claude fresh. Maps to the CLI scripts' --no-cache flag."""
    clear_cache(brand_id)
