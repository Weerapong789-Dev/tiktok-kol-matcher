"""
Example: drive the FastAPI service (kol_matcher/api/main.py) as a web UI would —
start a pipeline job, poll through Phase A, auto-approve the AI-suggested keywords
unchanged (this is a non-interactive script — a real UI would let a human edit them
first — see README.md's Pipeline section), then poll through Phase B until it finishes.

Start the server first:
    uvicorn kol_matcher.api.main:app --reload --port 8000

Then run this script (set API_BASE_URL if the API isn't at http://localhost:8000):
    python -m examples.api_client_example https://www.facebook.com/<YourBrandPage>
"""

import os
import sys
import time

import httpx
from dotenv import load_dotenv

load_dotenv()
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")


def _poll_until(client: httpx.Client, job_id: str, terminal_statuses: tuple[str, ...]) -> dict:
    while True:
        resp = client.get(f"/api/jobs/{job_id}")
        resp.raise_for_status()
        status = resp.json()
        print(f"  status={status['status']} stage={status['stage']}")

        if status["status"] in terminal_statuses:
            return status
        time.sleep(3)


def run(facebook_url: str) -> None:
    with httpx.Client(base_url=API_BASE, timeout=30) as client:
        resp = client.post("/api/pipeline", json={"facebook_url": facebook_url})
        resp.raise_for_status()
        job = resp.json()
        print(f"Started job {job['job_id']} for brand {job['brand_id']} (Phase A)")

        # Phase A ends at "awaiting_approval", not "done" — the human-in-the-loop
        # keyword review gate. This script has no
        # human to ask, so it approves the AI's suggestion exactly as-is.
        status = _poll_until(client, job["job_id"], ("awaiting_approval", "failed"))
        if status["status"] == "failed":
            print("Phase A failed:", status["error"])
            return

        keywords = status["stages"]["tiktok_keywords"]
        print(f"\nAI-suggested keywords (auto-approving unchanged): {keywords}")
        resp = client.post(f"/api/jobs/{job['job_id']}/approve-keywords", json={"keywords": keywords})
        resp.raise_for_status()
        print("Approved — Phase B starting\n")

        status = _poll_until(client, job["job_id"], ("done", "failed"))
        if status["status"] == "failed":
            print("Phase B failed:", status["error"])
            return

        ranked_kols = status["stages"].get("ranked_kols", [])
        print(f"\nTop {len(ranked_kols)} KOL(s):")
        for kol in ranked_kols:
            print(f"  {kol['username']:<20} match_score={kol['match_score']:.3f}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    run(sys.argv[1])
