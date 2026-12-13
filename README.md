# TikTok KOL Matcher (Thailand)

<!-- After creating the GitHub repo, replace <your-github-username>/<repo-name> in the CI badge. -->
[![CI](https://github.com/<your-github-username>/<repo-name>/actions/workflows/ci.yml/badge.svg)](https://github.com/<your-github-username>/<repo-name>/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

*TikTok KOL Matcher (web UI: KOL Scout Pro)*

An AI-assisted pipeline that takes a brand's Facebook page and returns an explainable
shortlist of Thai TikTok creators (KOLs) who fit that brand. Each recommendation comes with
a one-line rationale and a per-dimension score, not only a single number.

<!-- Screenshots: use a demo/own brand page and blur creator handles, names, and video
     thumbnails. Never commit real personal data or private brand info. -->
![Ranked KOL shortlist with 4 Rs scores](docs/images/04-results-shortlist.png)

<details>
<summary><strong>More screenshots</strong></summary>

| Start an analysis | Review AI-suggested keywords |
| --- | --- |
| ![New analysis form](docs/images/01-new-analysis.png) | ![Keyword review step](docs/images/02-keyword-review.png) |
| **Track both pipeline phases** | **Browse history** |
| ![Pipeline progress](docs/images/03-pipeline-progress.png) | ![Analysis history](docs/images/05-history.png) |

</details>

*Screenshots are from a real run; brand and creator identities are blurred.*

## Highlights

- **Structured LLM outputs, checked defensively:** every Claude call uses a JSON schema
  (`llm/schemas.py`), and scores the schema can't bound are clamped to 0–1 in code.
- **Deterministic core, LLM on the shortlist:** Phase 1 ranking (`matching/ranking.py`) is
  pure Python and unit-tested without API keys; Claude refines only the shortlist.
- **Human in the loop:** the job pauses so a person can edit AI-suggested search keywords
  before any TikTok scraping runs.
- **SSRF guard on image fetches:** scraped image URLs are resolved and fetched only if every
  address is public (`llm/client.py`).
- **CSV formula-injection escaping:** exported cells that start with `=`, `+`, `-` or `@` are
  neutralized, since rationales are LLM text derived from scraped content.
- **Parameter-keyed caching and atomic job state:** cache entries are invalidated when request
  parameters change, and the keyword-approval transition is lock-protected against
  duplicate approval requests.

## The problem

Finding the right creators for a brand entering a new market is slow, manual work. Follower
counts are a weak signal, audience demographics are behind paid platforms, and the marketer
has to understand the brand *and* the local creator scene. This project automates the
first pass:

1. **Understand the brand.** Claude reads the Facebook page's About/slogan text plus recent
   post captions and thumbnails (vision) and produces a structured brand profile.
2. **Find candidates.** Claude proposes Thai-language search keywords. A human reviews and
   edits them, and TikTok is then searched for trending content through a Thai proxy.
3. **Rank with the "4 Rs".** Creators are scored on Relevance, Reliability, Reach &
   Retentiveness, and (optionally) Resonance instead of raw follower count.
4. **Present a shortlist.** A web UI shows each creator's profile link, scores, pass/fail
   badges, and match rationale, with CSV export for outreach.

## Architecture

```
Facebook Page URL
      │
      ├─▶ Apify facebook-pages-scraper  ──▶ page profile (About, followers, category, ...)
      └─▶ Apify facebook-posts-scraper  ──▶ recent posts (captions, timestamps, thumbnails)
                      │
                      ▼
      build_brand_context() → profile_brand() (Claude) → extract_tiktok_keywords() (Claude)
                      │
                      ▼
      ═══ human-in-the-loop: job pauses at status "awaiting_approval" ═══
      User reviews/edits keywords → POST /api/jobs/{job_id}/approve-keywords
                      │
                      ▼
      scrape_trending_tiktok() (Apify clockworks/tiktok-scraper, TH proxy)
                      ▼
      rank_kols()               Phase 1: Relevance (keyword), Reliability, Reach
                      ▼
      score_content_style()     Phase 2: Claude vision refines Relevance (tone/style fit)
                      ▼
      score_resonance()         Phase 3 (optional): Claude reads real comments
                      ▼
      detect_brand_affiliations()  (optional): flags likely competitor exclusivity
                      ▼
      Ranked KOL list → FastAPI → React web UI / CSV export
```

**Components**

| Layer | Location | Notes |
| --- | --- | --- |
| Scrapers | `backend/kol_matcher/scrapers/` | Facebook page, Facebook posts, TikTok search/comments/creator posts via Apify actors |
| Brand profiling | `backend/kol_matcher/profiling/` | `brand_profile.py`: Claude brand profile with vision over post thumbnails. `keywords.py`: Thai TikTok keywords for human review |
| Matching | `backend/kol_matcher/matching/` | `ranking.py`: deterministic Phase 1 filters and 4 Rs scoring (no network). `llm_scoring.py`: Claude-based Phases 2 and 3 |
| LLM | `backend/kol_matcher/llm/` | `client.py`: shared Anthropic client (LangSmith-wrapped), image fetch with an SSRF guard. `schemas.py`: JSON schemas for Claude structured outputs |
| API | `backend/kol_matcher/api/` | FastAPI app, in-memory two-phase job store, Pydantic schemas |
| Utilities | `backend/kol_matcher/utils/` | Permanent per-brand JSON cache (`backend/data/cache/<brand_id>/`), dates, URLs, logging setup |
| Config | `backend/config/*.yaml`, `backend/kol_matcher/config.py` | Model name, thresholds, logging; env vars override yaml |
| Web UI | `frontend/` | React + Vite + TypeScript, one folder per screen in `src/features/`, polls the job API |

### The 4 Rs

| R | What it measures | Phase |
| --- | --- | --- |
| **Relevance** | Keyword/niche overlap, then tone-of-voice fit judged by Claude (vision) | 1 + 2 |
| **Reliability** | Engagement rate, (likes + comments + shares) / views, scaled against a 5% benchmark | 1 |
| **Reach & Retentiveness** | Median views plus share of videos above a viral-view threshold | 1 |
| **Resonance** | Share of real comments showing purchase intent vs. generic praise | 3 (optional) |

`match_score` is a weighted blend of whichever Rs have been computed, with Relevance
weighted 0.5 by default. Each R also gets a configurable `meets_*_threshold` pass/fail
badge. Brand-affiliation tags are informational only and never change `match_score`.

## Tech stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic, PyYAML
- **AI:** Anthropic Claude API (structured outputs, vision), optional LangSmith tracing
- **Data collection:** Apify (`apify/facebook-pages-scraper`, `apify/facebook-posts-scraper`, `clockworks/tiktok-scraper`)
- **Frontend:** React 18, TypeScript, Vite
- **Packaging:** Docker, Docker Compose, nginx (static frontend)

## Setup

### Prerequisites

- An [Apify](https://apify.com) account and API token
- An [Anthropic](https://www.anthropic.com) API key
- Docker, **or** Python 3.11+ and Node 20+

### Environment variables

```bash
cp .env.example .env
```

Then fill in placeholders only. Never commit `.env`.

```dotenv
APIFY_API_TOKEN=your-apify-token
ANTHROPIC_API_KEY=your-anthropic-api-key
```

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `APIFY_API_TOKEN` | Yes | — | Runs the Apify scraping actors |
| `ANTHROPIC_API_KEY` | Yes | — | Claude API calls |
| `CLAUDE_MODEL` | No | `claude_model` in `backend/config/model_config.yaml` | Claude model for every pipeline step |
| `RELEVANCE_THRESHOLD` / `RELIABILITY_THRESHOLD` / `REACH_THRESHOLD` / `RESONANCE_THRESHOLD` | No | `backend/config/matching_config.yaml` | Default 4 Rs pass/fail thresholds (0–1); also adjustable per request |
| `CORS_ORIGINS` | No | `*` | Comma-separated allowed origins; restrict for any non-local deployment |
| `LOG_LEVEL` | No | `INFO` (from `backend/config/logging_config.yaml`) | Backend log level, e.g. `DEBUG` |
| `KOL_MATCHER_DATA_DIR` | No | `backend/data` | Where scraped data and the per-brand cache are stored. Docker always uses the `/app/data` volume |
| `FACEBOOK_PAGE_URL` | No | — | Default page URL for the scraper CLIs |
| `API_BASE_URL` | No | `http://localhost:8000` | API address used by `examples/api_client_example.py` |
| `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT` | No | tracing off | Optional LLM call tracing |
| `BACKEND_PORT` / `FRONTEND_PORT` | No | `8000` / `5173` | Host ports published by Docker Compose |
| `VITE_API_BASE_URL` | No | `http://localhost:${BACKEND_PORT}` | API URL baked into the web UI at build time (Compose build arg, or `frontend/.env` for `npm run dev`) |

Precedence: environment variable > `backend/config/*.yaml` > hardcoded default in
`backend/kol_matcher/config.py`. The backend loads the root `.env` automatically, and
Docker Compose reads it for both the backend container and the port/URL settings above.
Other tunables (trending thresholds, viral view count, engagement benchmark) live in
`backend/config/matching_config.yaml` only.

### Run with Docker Compose (recommended)

```bash
docker compose up --build -d
# Web UI:   http://localhost:5173       (FRONTEND_PORT)
# API docs: http://localhost:8000/docs  (BACKEND_PORT)
```

### Run locally without Docker

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # or: pip install -e ".[dev]"
uvicorn kol_matcher.api.main:app --reload --port 8000      # terminal 1

cd frontend && npm install && npm run dev   # terminal 2, from the repo root → http://localhost:5173
```

Backend commands run from `backend/`, which puts the `kol_matcher` package on the
import path with no install step. `requirements-dev.txt` adds `pytest`, `ruff` and `httpx`
(the last is only for `examples/api_client_example.py`).

`kol_matcher/config.py` finds `config/` and the default `data/` relative to the `backend/`
folder. From a built (non-editable) wheel, set `KOL_MATCHER_DATA_DIR` to a writable
directory; the YAML files aren't packaged, so their settings fall back to the matching
code defaults in `config.py` (environment overrides still apply).

### Tests and lint

```bash
cd backend
pytest        # smoke tests: imports, API routes, deterministic ranking (no API keys needed)
ruff check .
cd ../frontend && npm run build   # type-check + production build
```

## Usage

**Web UI:** paste a Facebook page URL, review/edit the suggested TikTok keywords, then
browse the ranked creators and export selected ones to CSV.

**REST API:**

```bash
# Start Phase A (Facebook scrape → brand profile → suggested keywords)
curl -X POST http://localhost:8000/api/pipeline \
  -H "Content-Type: application/json" \
  -d '{"facebook_url": "https://www.facebook.com/<YourBrandPage>", "tiktok_top_n": 10}'

# Poll until status is "awaiting_approval"
curl http://localhost:8000/api/jobs/<job_id>

# Approve (optionally edited) keywords to run Phase B
curl -X POST http://localhost:8000/api/jobs/<job_id>/approve-keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["keyword one", "keyword two"]}'
```

| Endpoint | Purpose |
| --- | --- |
| `POST /api/pipeline` | Start a job (Phase A) |
| `POST /api/jobs/{job_id}/approve-keywords` | Submit reviewed keywords (Phase B) |
| `GET /api/jobs/{job_id}` | Job status and partial results |
| `GET /api/brands/{brand_id}` | Cached results for a brand (no new scraping) |
| `DELETE /api/brands/{brand_id}/cache` | Delete a brand's cached data |
| `GET /health` | Health check |

Optional request fields include `run_resonance`, `competitor_names`, per-R thresholds,
`filter_below_threshold`, and `use_cache`. See the interactive docs at `/docs`.

**Command line:**

```bash
cd backend

# Full pipeline, synchronous, no API server (auto-approves suggested keywords)
python -m examples.run_pipeline_cli https://www.facebook.com/<YourBrandPage> --resonance

# Drive the running API like a client would
python -m examples.api_client_example https://www.facebook.com/<YourBrandPage>

# Individual scrapers
python -m kol_matcher.scrapers.facebook_page_scraper --url https://www.facebook.com/<YourBrandPage> --limit 20
python -m kol_matcher.scrapers.tiktok_scraper --keywords "keyword one,keyword two" --limit 60
```

Results are cached permanently per brand in `backend/data/cache/<brand_id>/` (gitignored).
Re-running a brand reuses the cache until you pass `--no-cache` / `use_cache=false` or
call the cache `DELETE` endpoint.

## Project structure

```
.
├── backend/                     # Python service root (run backend commands from here)
│   ├── kol_matcher/
│   │   ├── config.py            # paths + settings (env > yaml > defaults)
│   │   ├── scrapers/            # Apify ingestion: Facebook page/posts, TikTok
│   │   ├── profiling/           # brand_profile.py, keywords.py (human-reviewed)
│   │   ├── matching/            # ranking.py (deterministic), llm_scoring.py (Claude)
│   │   ├── llm/                 # client.py, schemas.py (structured-output contracts)
│   │   ├── api/                 # FastAPI app, job store, request/response models
│   │   └── utils/               # cache, dates, URLs, logging setup
│   ├── config/                  # model name, matching thresholds, logging
│   ├── examples/                # CLI pipeline run and API client example
│   ├── tests/                   # pytest smoke tests
│   ├── pyproject.toml           # packaging, ruff and pytest config
│   ├── requirements.txt, requirements-dev.txt
│   └── Dockerfile
├── frontend/                    # React + Vite + TypeScript UI
│   ├── src/
│   │   ├── features/            # one folder per screen: new-analysis, keyword-review,
│   │   │                        #   progress, results, history
│   │   ├── components/          # shared UI: header, brand profile card, 4 Rs bar/legend
│   │   ├── api/                 # typed API client + response types
│   │   └── utils/               # formatting, recent-brands storage
│   └── Dockerfile
├── docs/images/                 # README screenshots
├── .github/workflows/ci.yml     # ruff + pytest + frontend build on push/PR
├── docker-compose.yml
├── LICENSE                      # MIT
└── .env.example
```

## Limitations

- **"Thailand only" is approximate.** TikTok exposes no reliable creator-nationality field;
  filtering combines `locationCreated`, `textLanguage`, and Thai-script detection.
- **No audience demographics.** Age/gender data requires TikTok Creator Marketplace API
  access; Reach & Retentiveness is a proxy from public data.
- **Phase 1 relevance is keyword matching**, so an off-phrasing but relevant creator can be
  cut before Claude sees them in Phase 2.
- **LLM judgments are not facts.** Content-style, resonance, and brand-affiliation results
  come from a limited sample of captions, thumbnails, and comments (no video audio).
- **Prototype infrastructure.** Jobs live in memory (lost on restart, single worker), there
  is no authentication or rate limiting, and CORS defaults to `*`.
- **Tests are smoke-level only:** imports, API routes and deterministic ranking. The
  scraping and Claude phases aren't covered by automated tests.
- **Thailand-specific defaults** (TH proxy, Thai prompts and keywords) are hardcoded.
- Only Facebook is analysed for brand understanding; website analysis is not implemented.

## Ethics, privacy, and disclaimer

- Only **public** Facebook and TikTok data is collected; no login-gated content.
- Scraped data, including public commenter content, is stored locally in `data/cache/`
  until deleted. It is excluded from version control.
- Resonance uses comments only in aggregate (an intent ratio and a short summary).
- Treat Thailand filtering and brand-affiliation tags as research leads for a human to
  verify. Don't use them to reject or publicly label creators.
- Facebook's and TikTok's Terms of Service restrict automated scraping. This is a
  personal portfolio/demo project. A production system should use official APIs
  (Facebook Graph API, TikTok for Business / Creator Marketplace).
- You are responsible for your own Apify and Anthropic usage costs.

## Acknowledgements

- [Apify](https://apify.com) actors for Facebook and TikTok data collection
- [Anthropic Claude API](https://www.anthropic.com) for brand profiling and content evaluation
- [LangSmith](https://smith.langchain.com) for optional tracing
