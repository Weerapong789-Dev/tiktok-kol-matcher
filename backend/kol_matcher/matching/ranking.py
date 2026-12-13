"""
Deterministic Phase 1 matching: match scraped TikTok creators against a brand's
keywords using a marketing "4 Rs" framework (Relevance, Reliability, Reach &
Retentiveness, Resonance) instead of raw follower count. See README.md.

Everything here is cheap and local (no network or LLM calls) and runs over the full
candidate pool. LLM-based refinement lives in matching/llm_scoring.py.
"""

import re
from datetime import datetime, timedelta, timezone

from kol_matcher.config import (
    REACH_THRESHOLD,
    RELEVANCE_THRESHOLD,
    RELIABILITY_ER_GREAT_PERCENT,
    RELIABILITY_THRESHOLD,
    TRENDING_MAX_AGE_DAYS,
    TRENDING_MIN_LIKES,
    VIRAL_VIEW_THRESHOLD,
)

# TikTok's public data has no reliable "creator nationality" field, so Thailand
# relevance is approximated from three weak signals (see _thailand_signal).
THAI_SCRIPT_RE = re.compile(r"[฀-๿]")  # Thai Unicode block


DEFAULT_MIN_LIKES = TRENDING_MIN_LIKES
DEFAULT_MAX_AGE_DAYS = TRENDING_MAX_AGE_DAYS
DEFAULT_VIRAL_VIEW_THRESHOLD = VIRAL_VIEW_THRESHOLD


def _thailand_signal(item: dict) -> str | None:
    """Which signal (if any) suggests this video targets a Thai audience."""
    if item.get("locationCreated") == "TH":
        return "locationCreated=TH"
    if item.get("textLanguage") == "th":
        return "textLanguage=th"
    text = item.get("text") or ""
    bio = (item.get("authorMeta") or {}).get("signature") or ""
    hashtags = " ".join(
        h.get("name", "") for h in item.get("hashtags", []) if isinstance(h, dict)
    )
    if THAI_SCRIPT_RE.search(text) or THAI_SCRIPT_RE.search(bio) or THAI_SCRIPT_RE.search(hashtags):
        return "thai_script_detected"
    return None


def filter_organic_items(items: list[dict]) -> list[dict]:
    """Drop paid TikTok ads (isAd=true) — trending search results include ads whose
    engagement is inflated by ad spend rather than organic reach."""
    return [item for item in items if not item.get("isAd")]


def filter_thai_items(items: list[dict]) -> list[dict]:
    """Keep only items with at least one Thailand signal, tagging which one matched."""
    filtered = []
    for item in items:
        signal = _thailand_signal(item)
        if signal:
            tagged = dict(item)
            tagged["_thailand_signal"] = signal
            filtered.append(tagged)
    return filtered


def _is_trending(item: dict, min_likes: int = DEFAULT_MIN_LIKES, max_age_days: int = DEFAULT_MAX_AGE_DAYS) -> bool:
    """A clip counts as trending if it has strong likes OR was posted recently."""
    if (item.get("diggCount") or 0) > min_likes:
        return True

    created = item.get("createTimeISO")
    if not created:
        return False
    try:
        created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return False
    return datetime.now(timezone.utc) - created_dt <= timedelta(days=max_age_days)


def filter_trending(
    items: list[dict], min_likes: int = DEFAULT_MIN_LIKES, max_age_days: int = DEFAULT_MAX_AGE_DAYS
) -> list[dict]:
    """Keep only clips that are trending: > min_likes likes, or posted within max_age_days."""
    return [item for item in items if _is_trending(item, min_likes, max_age_days)]


def _cover_url(item: dict) -> str | None:
    """Video cover/thumbnail image URL, used for visual content-style judging."""
    video_meta = item.get("videoMeta") or {}
    return video_meta.get("coverUrl") or video_meta.get("originalCoverUrl")


def aggregate_by_creator(items: list[dict]) -> dict[str, dict]:
    """Group scraped videos by creator (author), with per-video engagement stats."""
    creators: dict[str, dict] = {}
    for item in items:
        author = item.get("authorMeta") or {}
        author_id = author.get("id") or author.get("name")
        if not author_id:
            continue

        creator = creators.setdefault(
            author_id,
            {
                "username": author.get("name"),
                "nickname": author.get("nickName"),
                "profile_url": author.get("profileUrl")
                or (f"https://www.tiktok.com/@{author.get('name')}" if author.get("name") else None),
                "followers": author.get("fans"),
                "verified": bool(author.get("verified", False)),
                "bio": author.get("signature", ""),
                "videos": [],
                "thailand_signals": set(),
            },
        )

        creator["videos"].append(
            {
                "url": item.get("webVideoUrl"),
                "cover_url": _cover_url(item),
                "text": item.get("text", ""),
                "hashtags": [
                    h.get("name") for h in item.get("hashtags", []) if isinstance(h, dict) and h.get("name")
                ],
                "play_count": item.get("playCount") or 0,
                "engagement_rate_percent": _engagement_rate_percent(item),
            }
        )
        signal = item.get("_thailand_signal")
        if signal:
            creator["thailand_signals"].add(signal)

    return creators


def _engagement_rate_percent(item: dict) -> float:
    """Standard marketing TikTok ER% = (likes + comments + shares) / views * 100."""
    views = item.get("playCount") or 0
    if views <= 0:
        return 0.0
    likes = item.get("diggCount") or 0
    comments = item.get("commentCount") or 0
    shares = item.get("shareCount") or 0
    return (likes + comments + shares) / views * 100


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def _reach_metrics(videos: list[dict], viral_view_threshold: int) -> dict:
    """Reach & Retentiveness: median views + how often this creator hits a "viral" view count."""
    views = [v["play_count"] for v in videos]
    return {
        "median_views": _median(views),
        "viral_hit_rate": sum(1 for v in views if v >= viral_view_threshold) / len(views),
    }


def _normalize_keyword(kw: str) -> str:
    """Strip a leading '#' so a hashtag-style keyword matches both raw caption text and
    the structured hashtags list (whose "name" field never includes "#")."""
    return kw.strip().lstrip("#").lower()


def _consistency_score(videos: list[dict], keywords: list[str]) -> float:
    """Fraction of this creator's sampled videos that are individually on-topic (breadth),
    as opposed to _relevance_score's presence-anywhere check."""
    if not keywords or not videos:
        return 0.0
    on_topic = 0
    for v in videos:
        text = (v["text"] + " " + " ".join(v["hashtags"])).lower()
        if any(kw.strip() and _normalize_keyword(kw) in text for kw in keywords):
            on_topic += 1
    return on_topic / len(videos)


def _relevance_score(creator: dict, keywords: list[str]) -> float:
    """Fraction of the given keywords/hashtags that appear in this creator's bio+captions."""
    if not keywords:
        return 0.0
    haystack = (
        creator.get("bio", "")
        + " "
        + " ".join(v["text"] + " " + " ".join(v["hashtags"]) for v in creator["videos"])
    ).lower()
    hits = sum(1 for kw in keywords if kw.strip() and _normalize_keyword(kw) in haystack)
    return hits / len(keywords)


def match_score(
    kol: dict,
    relevance_weight: float,
    reliability_weight: float,
    reach_weight: float,
    resonance_weight: float = 0.0,
) -> float:
    """Weighted blend of the Rs computed so far. Shared by every phase so a re-rank after
    Phase 2/3 uses exactly the same formula; resonance only counts once it's weighted."""
    score = (
        relevance_weight * kol["relevance_r"]
        + reliability_weight * kol["reliability_r"]
        + reach_weight * kol["reach_r"]
    )
    if resonance_weight:
        score += resonance_weight * kol["resonance_score"]
    return round(score, 4)


def rank_kols(
    tiktok_items: list[dict],
    keywords: list[str],
    top_n: int = 10,
    relevance_weight: float = 0.5,
    reliability_weight: float = 0.25,
    reach_weight: float = 0.25,
    trending_only: bool = True,
    min_likes: int = DEFAULT_MIN_LIKES,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
    viral_view_threshold: int = DEFAULT_VIRAL_VIEW_THRESHOLD,
    relevance_threshold: float = RELEVANCE_THRESHOLD,
    reliability_threshold: float = RELIABILITY_THRESHOLD,
    reach_threshold: float = REACH_THRESHOLD,
    filter_below_threshold: bool = False,
) -> list[dict]:
    """Filter to trending + Thailand-signaled videos, aggregate per creator, and rank by
    3 of the 4 Rs (Relevance, Reliability, Reach & Retentiveness) — the cheap first pass,
    no LLM calls, over the full candidate pool.

    relevance_weight defaults to 0.5 (double reliability/reach) rather than an equal 1/3
    split — an equal split can let a viral-but-off-topic creator outrank genuinely
    relevant ones on reach/reliability alone.

    Pass the result to score_content_style() and then score_resonance() to complete the
    4 Rs and re-rank — kept separate since LLM/extra-scrape calls per candidate would be
    too costly across the full raw pool.

    *_threshold values set a per-R pass/fail badge on every candidate, always computed.
    filter_below_threshold=True additionally drops anyone failing reliability/reach here
    (relevance is re-checked against the more accurate post-Claude score later instead).
    """
    organic_items = filter_organic_items(tiktok_items)
    items = filter_trending(organic_items, min_likes, max_age_days) if trending_only else organic_items
    thai_items = filter_thai_items(items)
    creators = aggregate_by_creator(thai_items)

    ranked = []
    for creator in creators.values():
        videos = creator["videos"]
        avg_er_percent = sum(v["engagement_rate_percent"] for v in videos) / len(videos)
        reach = _reach_metrics(videos, viral_view_threshold)
        relevance_score = _relevance_score(creator, keywords)
        consistency_score = _consistency_score(videos, keywords)
        # Filter on both url and cover together so sample_cover_urls[i] and
        # sample_video_urls[i] stay the same video — filtering independently could
        # drift the two lists apart on a video missing just one field.
        videos_with_media = [v for v in videos if v["url"] and v["cover_url"]]
        ranked.append(
            {
                "username": creator["username"],
                "nickname": creator["nickname"],
                "profile_url": creator["profile_url"],
                "followers": creator["followers"],
                "verified": creator["verified"],
                "bio": creator["bio"],
                "thailand_signals": sorted(creator["thailand_signals"]),
                "relevance_score": round(relevance_score, 4),
                "consistency_score": round(consistency_score, 4),
                "avg_engagement_rate_percent": round(avg_er_percent, 4),
                "median_views": reach["median_views"],
                "viral_hit_rate": round(reach["viral_hit_rate"], 4),
                "sample_video_urls": [v["url"] for v in videos_with_media[:3]],
                "sample_cover_urls": [v["cover_url"] for v in videos_with_media[:2]],
                "sample_captions": [v["text"][:140] for v in videos[:2] if v["text"]],
                "video_count_sampled": len(videos),
            }
        )

    if not ranked:
        return []

    max_median_views = max(c["median_views"] for c in ranked) or 1.0
    for c in ranked:
        c["relevance_r"] = round((c["relevance_score"] + c["consistency_score"]) / 2, 4)
        # ER% -> 0-1: 0% maps to 0, the 5% "great" benchmark maps to 1.0, capped there.
        c["reliability_r"] = round(
            min(c["avg_engagement_rate_percent"] / RELIABILITY_ER_GREAT_PERCENT, 1.0), 4
        )
        median_views_norm = c["median_views"] / max_median_views
        c["reach_r"] = round((median_views_norm + c["viral_hit_rate"]) / 2, 4)
        c["match_score"] = match_score(c, relevance_weight, reliability_weight, reach_weight)
        c["meets_relevance_threshold"] = c["relevance_r"] >= relevance_threshold
        c["meets_reliability_threshold"] = c["reliability_r"] >= reliability_threshold
        c["meets_reach_threshold"] = c["reach_r"] >= reach_threshold

    if filter_below_threshold:
        ranked = [c for c in ranked if c["meets_reliability_threshold"] and c["meets_reach_threshold"]]

    ranked.sort(key=lambda c: c["match_score"], reverse=True)
    return ranked[:top_n]
