"""
Search TikTok for candidate KOLs/videos using the Apify actor
`clockworks/tiktok-scraper`, biased toward Thailand and toward trending clips.

"Thailand-only" is approximated three ways (TikTok's search API has no hard country
filter): a `proxyCountryCode: "TH"` scrape, Thai-language search queries, and a
stricter post-filter downstream in matching/ranking.py.

"Trending" (scrape_trending_tiktok) means: > `min_likes` likes, OR posted within
`date_filter`. The actor can't apply both filters in one run, so this runs two scoped
searches and merges + dedupes the results.

fetch_video_comments() and fetch_creator_recent_posts() re-scrape specific known
videos/creators (for Resonance scoring / brand-affiliation detection) — meant to run
only on a small shortlist, never the full search results.

Usage:
    python -m kol_matcher.scrapers.tiktok_scraper --keywords "คลินิกความงาม,ทรีทเมนต์หน้าใส" --limit 60
    python -m kol_matcher.scrapers.tiktok_scraper --hashtags "beautyclinic,skincare" --limit 60
    python -m kol_matcher.scrapers.tiktok_scraper --keywords "..." --min-likes 5000 --date-filter LAST_6_MONTHS

Requires APIFY_API_TOKEN to be set in the environment (see .env.example).
"""

import argparse
import re

from apify_client import ApifyClient
from dotenv import load_dotenv

from kol_matcher.config import TRENDING_MIN_LIKES
from kol_matcher.scrapers.apify import apify_client_from_env, run_actor, save_json_output
from kol_matcher.utils.cache import cache_by_brand

ACTOR_ID = "clockworks/tiktok-scraper"

# Allowed values for the actor's videoSearchDateFilter input field.
DATE_FILTERS = ("ALL_TIME", "PAST_24_HOURS", "PAST_WEEK", "PAST_MONTH", "LAST_3_MONTHS", "LAST_6_MONTHS")

# resultsPerPage applies per search query, not to the whole run, so total results grow
# with the keyword count — sizing it to the shortlist actually being built avoids
# over-fetching a flat, keyword-count-blind amount every time.
MIN_RESULTS_PER_PAGE = 15
MAX_RESULTS_PER_PAGE = 40

# Only metadata is needed; downloading media would add cost and time to every actor run.
NO_MEDIA_DOWNLOADS = {
    "shouldDownloadVideos": False,
    "shouldDownloadCovers": False,
    "shouldDownloadSubtitles": False,
    "shouldDownloadSlideshowImages": False,
}


def results_per_page_for_shortlist(top_n: int) -> int:
    """~2x the final shortlist size (top_n), giving downstream filters (isAd removal,
    Thailand-signal filtering, aggregation) enough headroom to still clear top_n
    distinct creators. Bounded to [MIN_RESULTS_PER_PAGE, MAX_RESULTS_PER_PAGE]."""
    return max(MIN_RESULTS_PER_PAGE, min(2 * top_n, MAX_RESULTS_PER_PAGE))


def _base_run_input(
    keywords: list[str] | None,
    hashtags: list[str] | None,
    results_per_page: int,
    proxy_country_code: str,
) -> dict:
    if not keywords and not hashtags:
        raise ValueError("Provide at least one of keywords or hashtags")

    run_input = {
        "resultsPerPage": results_per_page,
        "searchSection": "/video",
        "videoSearchSorting": "MOST_RELEVANT",
        "proxyCountryCode": proxy_country_code,
        **NO_MEDIA_DOWNLOADS,
    }
    if keywords:
        run_input["searchQueries"] = keywords
    if hashtags:
        run_input["hashtags"] = hashtags
    return run_input


def _run_actor(client: ApifyClient, run_input: dict) -> list[dict]:
    # The actor reports per-query failures (e.g. no results) as items with an errorCode.
    return [item for item in run_actor(client, ACTOR_ID, run_input) if not item.get("errorCode")]


@cache_by_brand(
    "tiktok_search",
    key_fn=lambda p: {
        "keywords": p["keywords"],
        "hashtags": p["hashtags"],
        "results_per_page": p["results_per_page"],
        "proxy_country_code": p["proxy_country_code"],
    },
)
def scrape_tiktok(
    client: ApifyClient,
    keywords: list[str] | None = None,
    hashtags: list[str] | None = None,
    results_per_page: int = 60,
    proxy_country_code: str = "TH",
    brand_id: str | None = None,
) -> list[dict]:
    """Search TikTok by keyword and/or hashtag, biased toward Thailand via a TH proxy.

    Pass brand_id to cache the result permanently; brand_id=None (default) disables caching.
    """
    run_input = _base_run_input(keywords, hashtags, results_per_page, proxy_country_code)
    return _run_actor(client, run_input)


@cache_by_brand(
    "tiktok_trending",
    key_fn=lambda p: {
        "keywords": p["keywords"],
        "hashtags": p["hashtags"],
        "results_per_page": p["results_per_page"],
        "proxy_country_code": p["proxy_country_code"],
        "min_likes": p["min_likes"],
        "date_filter": p["date_filter"],
    },
)
def scrape_trending_tiktok(
    client: ApifyClient,
    keywords: list[str] | None = None,
    hashtags: list[str] | None = None,
    results_per_page: int = 60,
    proxy_country_code: str = "TH",
    min_likes: int = TRENDING_MIN_LIKES,
    date_filter: str = "LAST_3_MONTHS",
    brand_id: str | None = None,
) -> list[dict]:
    """Search TikTok for trending clips: > min_likes likes, OR posted within date_filter.
    Runs two scoped actor calls and merges + dedupes by video id, since the actor can't
    apply both filters in a single run. Pass brand_id to cache permanently."""
    if date_filter not in DATE_FILTERS:
        raise ValueError(f"date_filter must be one of {DATE_FILTERS}")

    base_input = _base_run_input(keywords, hashtags, results_per_page, proxy_country_code)
    high_likes_input = {**base_input, "leastDiggs": min_likes}
    recent_input = {**base_input, "videoSearchDateFilter": date_filter}

    seen_ids = set()
    merged = []
    for run_input in (high_likes_input, recent_input):
        for item in _run_actor(client, run_input):
            video_id = item.get("id") or item.get("webVideoUrl")
            if video_id in seen_ids:
                continue
            seen_ids.add(video_id)
            merged.append(item)

    return merged


def _dataset_id_from_url(url: str) -> str | None:
    """Extract the Apify dataset ID from a dataset URL, e.g.
    https://api.apify.com/v2/datasets/<id>/items?... -> <id>."""
    match = re.search(r"/datasets/([A-Za-z0-9]+)", url)
    return match.group(1) if match else None


def fetch_video_comments(
    client: ApifyClient,
    video_urls: list[str],
    top_level_comments: int = 20,
    max_replies: int = 0,
    proxy_country_code: str = "TH",
) -> dict[str, list[dict]]:
    """Re-scrape specific known video URLs with comments enabled. Returns
    {video_url: [comment_item, ...]}. Comments come back as a separate per-video Apify
    dataset, costing an extra actor run — call only on a small shortlist.

    Not cached by brand_id: which video_urls get passed in varies run to run, so a
    brand-scoped cache here risks returning comments for the wrong video.
    matching.llm_scoring.score_resonance (the caller) is cached as a whole instead.
    """
    if not video_urls:
        return {}

    run_input = {
        "postURLs": video_urls,
        "commentsPerPost": top_level_comments,
        "topLevelCommentsPerPost": top_level_comments,
        "maxRepliesPerComment": max_replies,
        "proxyCountryCode": proxy_country_code,
        **NO_MEDIA_DOWNLOADS,
    }
    items = _run_actor(client, run_input)

    comments_by_url: dict[str, list[dict]] = {}
    for item in items:
        video_url = item.get("webVideoUrl")
        comments_dataset_url = item.get("commentsDatasetURL")
        if not video_url or not comments_dataset_url:
            continue
        dataset_id = _dataset_id_from_url(comments_dataset_url)
        if not dataset_id:
            continue
        comments_by_url[video_url] = list(client.dataset(dataset_id).iterate_items())

    return comments_by_url


def fetch_creator_recent_posts(
    client: ApifyClient,
    usernames: list[str],
    posts_per_creator: int = 20,
    proxy_country_code: str = "TH",
) -> dict[str, list[dict]]:
    """Scrape each creator's own recent post history (captions + hashtags) — used by
    matching.llm_scoring.detect_brand_affiliations to scan for competitor mentions and
    organic-vs-sponsored review patterns. Uses the actor's profile-scrape input
    (`profiles`) rather than a keyword/hashtag search.

    Runs one actor call per username rather than batching them into one `profiles`
    list — whether the actor's `resultsPerPage` caps per-profile or across a batched run
    is unverified, so one profile per call avoids silently starving later usernames.

    Returns {username: [video_item, ...]}; a username with no posts is simply absent
    from the result rather than raising.
    """
    posts_by_username: dict[str, list[dict]] = {}
    for username in usernames:
        run_input = {
            "profiles": [username],
            "resultsPerPage": posts_per_creator,
            "proxyCountryCode": proxy_country_code,
            **NO_MEDIA_DOWNLOADS,
        }
        items = _run_actor(client, run_input)
        if items:
            posts_by_username[username] = items

    return posts_by_username


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Search TikTok for trending clips (Thailand-biased) via Apify")
    parser.add_argument("--keywords", default="", help="Comma-separated search keywords")
    parser.add_argument("--hashtags", default="", help="Comma-separated hashtags (no #)")
    parser.add_argument("--limit", type=int, default=60, help="Max results to fetch per scoped search")
    parser.add_argument("--min-likes", type=int, default=TRENDING_MIN_LIKES, help="Trending threshold: minimum like count")
    parser.add_argument(
        "--date-filter",
        default="LAST_3_MONTHS",
        choices=DATE_FILTERS,
        help="Trending threshold: posted within this window",
    )
    parser.add_argument(
        "--no-trending-filter",
        action="store_true",
        help="Disable trending filtering and do a plain relevance search instead",
    )
    parser.add_argument(
        "--brand-id", default=None, help="Cache namespace (default: derived from the first keyword/hashtag)"
    )
    parser.add_argument("--no-cache", action="store_true", help="Skip the local cache and force a fresh search")
    args = parser.parse_args()

    client = apify_client_from_env()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    hashtags = [h.strip().lstrip("#") for h in args.hashtags.split(",") if h.strip()]
    if not keywords and not hashtags:
        raise SystemExit("Pass --keywords and/or --hashtags (comma-separated).")

    slug = (keywords + hashtags)[0].replace(" ", "_")
    brand_id = None if args.no_cache else (args.brand_id or slug)

    if args.no_trending_filter:
        print(f"Searching TikTok (TH proxy) for keywords={keywords} hashtags={hashtags} (limit={args.limit})...")
        items = scrape_tiktok(
            client, keywords=keywords, hashtags=hashtags, results_per_page=args.limit, brand_id=brand_id
        )
    else:
        print(
            f"Searching trending TikTok clips (TH proxy, likes>{args.min_likes} OR "
            f"posted within {args.date_filter}) for keywords={keywords} hashtags={hashtags}..."
        )
        items = scrape_trending_tiktok(
            client,
            keywords=keywords,
            hashtags=hashtags,
            results_per_page=args.limit,
            min_likes=args.min_likes,
            date_filter=args.date_filter,
            brand_id=brand_id,
        )
    print(f"Fetched {len(items)} video(s).")

    out_path = save_json_output(items, f"{slug}_tiktok.json")
    print(f"Saved results to {out_path}")


if __name__ == "__main__":
    main()
