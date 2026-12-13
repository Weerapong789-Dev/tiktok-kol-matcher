"""
Scrape individual posts from a Facebook page using the Apify actor
`apify/facebook-posts-scraper`.

Note: `apify/facebook-pages-scraper` (see facebook_page_scraper.py) only returns
page profile info (about, followers, category, ...) — one record per page.
To get individual posts, this dedicated posts actor is required instead.

Usage:
    python -m kol_matcher.scrapers.facebook_posts_scraper
    python -m kol_matcher.scrapers.facebook_posts_scraper --url https://www.facebook.com/<YourBrandPage> --limit 30

Requires APIFY_API_TOKEN to be set in the environment (see .env.example).
"""

import argparse
import os

from apify_client import ApifyClient
from dotenv import load_dotenv

from kol_matcher.scrapers.apify import apify_client_from_env, run_actor, save_json_output
from kol_matcher.utils.cache import cache_by_brand
from kol_matcher.utils.dates import sort_by_latest
from kol_matcher.utils.urls import brand_id_from_url

ACTOR_ID = "apify/facebook-posts-scraper"


@cache_by_brand(
    "facebook_posts",
    key_fn=lambda p: {"page_url": p["page_url"], "results_limit": p["results_limit"]},
)
def scrape_facebook_posts(
    client: ApifyClient, page_url: str, results_limit: int = 30, brand_id: str | None = None
) -> list[dict]:
    """Scrape a Facebook page's posts. Pass brand_id (e.g. the page slug) to cache the
    result permanently — a repeat call for the same brand_id skips Apify entirely.
    brand_id=None (default) disables caching."""
    run_input = {"startUrls": [{"url": page_url}], "resultsLimit": results_limit}
    return sort_by_latest(run_actor(client, ACTOR_ID, run_input))


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Scrape a Facebook page's posts via Apify")
    parser.add_argument("--url", default=os.getenv("FACEBOOK_PAGE_URL"), help="Facebook page URL")
    parser.add_argument("--limit", type=int, default=30, help="Max number of posts to fetch")
    parser.add_argument("--no-cache", action="store_true", help="Skip the local cache and force a fresh scrape")
    args = parser.parse_args()

    client = apify_client_from_env()
    if not args.url:
        raise SystemExit("No page URL provided. Pass --url or set FACEBOOK_PAGE_URL in .env.")

    brand_id = None if args.no_cache else brand_id_from_url(args.url)
    print(f"Scraping posts from {args.url} (limit={args.limit})...")
    items = scrape_facebook_posts(client, args.url, args.limit, brand_id=brand_id)
    print(f"Fetched {len(items)} post(s), sorted newest-first.")

    out_path = save_json_output(items, f"{brand_id_from_url(args.url)}_facebook_posts.json")
    print(f"Saved results to {out_path}")


if __name__ == "__main__":
    main()
