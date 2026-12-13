"""
End-to-end example: run the full KOL-matching pipeline from the command line,
without going through the FastAPI service.

Useful for local debugging, cron jobs, or anywhere a synchronous one-shot run
is easier to reason about than the async job-based API in kol_matcher/api/main.py.

Usage:
    python -m examples.run_pipeline_cli https://www.facebook.com/<YourBrandPage>
    python -m examples.run_pipeline_cli <url> --resonance
    python -m examples.run_pipeline_cli <url> --competitors "CompetitorA,CompetitorB"
"""

import argparse

from anthropic import Anthropic
from dotenv import load_dotenv

from kol_matcher.llm.client import make_client
from kol_matcher.matching import detect_brand_affiliations, rank_kols, score_content_style, score_resonance
from kol_matcher.profiling import build_brand_context, extract_tiktok_keywords, profile_brand
from kol_matcher.scrapers.apify import apify_client_from_env
from kol_matcher.scrapers.facebook_page_scraper import scrape_facebook_page
from kol_matcher.scrapers.facebook_posts_scraper import scrape_facebook_posts
from kol_matcher.scrapers.tiktok_scraper import scrape_trending_tiktok
from kol_matcher.utils.logging_setup import setup_logging
from kol_matcher.utils.urls import brand_id_from_url


def run(
    facebook_url: str,
    brand_id: str,
    run_resonance: bool = False,
    competitor_names: list[str] | None = None,
    shortlist_size: int = 5,
) -> None:
    competitor_names = competitor_names or []
    apify_client = apify_client_from_env()
    claude_client: Anthropic = make_client()

    page_items = scrape_facebook_page(apify_client, facebook_url, brand_id=brand_id)
    post_items = scrape_facebook_posts(apify_client, facebook_url, results_limit=30, brand_id=brand_id)

    context = build_brand_context(page_items[0], post_items, brand_id=brand_id)
    profile = profile_brand(context, claude_client, brand_id=brand_id)
    print("Brand profile:", profile)

    keywords_str = extract_tiktok_keywords(
        profile, claude_client, brand_name=context.get("page_name"), brand_id=brand_id
    )
    keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
    print("TikTok keywords:", keywords)

    tiktok_items = scrape_trending_tiktok(apify_client, keywords=keywords, brand_id=brand_id)
    ranked = rank_kols(tiktok_items, keywords, top_n=10)
    ranked = score_content_style(ranked, profile, claude_client, brand_id=brand_id)

    # Phase 3 (Resonance) and Phase 3b (brand-affiliation detection) both operate on the
    # same smaller shortlist and, if both run, feed into the same result list — same
    # cost-control shape as kol_matcher/api/jobs.py::run_pipeline_phase_a/_phase_b.
    final_kols = ranked
    if run_resonance or competitor_names:
        final_kols = ranked[:shortlist_size]

        if run_resonance:
            final_kols = score_resonance(final_kols, apify_client, claude_client, brand_id=brand_id)

        if competitor_names:
            final_kols = detect_brand_affiliations(
                final_kols, apify_client, competitor_names, claude_client, brand_id=brand_id
            )

    print(f"\nTop {len(final_kols)} KOL(s) for {brand_id}:")
    for kol in final_kols:
        tags = []
        if kol.get("competitor_connected"):
            tags.append(f"COMPETITOR:{kol.get('connected_competitor_name')}")
        if kol.get("genuine_reviewer"):
            tags.append("GENUINE_REVIEWER")
        tag_str = f" [{', '.join(tags)}]" if tags else ""
        print(f"  {kol['username']:<20} match_score={kol['match_score']:.3f}{tag_str}")


if __name__ == "__main__":
    load_dotenv()
    setup_logging()

    parser = argparse.ArgumentParser(description="Run the full KOL-matching pipeline from the CLI")
    parser.add_argument("facebook_url", help="Brand's Facebook page URL")
    parser.add_argument("--resonance", action="store_true", help="Run Phase 3 (Resonance)")
    parser.add_argument(
        "--competitors", default="", help="Comma-separated competitor brand names — runs brand-affiliation detection"
    )
    parser.add_argument("--shortlist-size", type=int, default=5, help="Phase 3/3b shortlist size")
    args = parser.parse_args()

    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()]
    run(
        args.facebook_url,
        brand_id=brand_id_from_url(args.facebook_url),
        run_resonance=args.resonance,
        competitor_names=competitors,
        shortlist_size=args.shortlist_size,
    )
