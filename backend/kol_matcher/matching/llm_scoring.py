"""
LLM-based scoring phases that run on the shortlist from ranking.rank_kols().

Phase 2 (score_content_style) and Phase 3 (score_resonance) call Claude and run only on
the shortlist to control cost, each re-ranking as they add a dimension.
detect_brand_affiliations() is a separate, optional check (not a 5th R — never
touches match_score).
"""

import json
import warnings

from anthropic import Anthropic
from apify_client import ApifyClient
from langsmith import traceable

from kol_matcher.config import RELEVANCE_THRESHOLD, RESONANCE_THRESHOLD
from kol_matcher.llm.client import MODEL, fetch_image_as_base64, make_client, parse_json_response
from kol_matcher.llm.schemas import BRAND_AFFILIATION_SCHEMA, CONTENT_STYLE_SCHEMA, RESONANCE_SCHEMA
from kol_matcher.matching.ranking import match_score
from kol_matcher.scrapers.tiktok_scraper import fetch_creator_recent_posts, fetch_video_comments
from kol_matcher.utils.cache import cache_by_brand

# score_content_style/score_resonance/detect_brand_affiliations each ask Claude for one
# JSON evaluation per candidate; a flat max_tokens truncates mid-JSON once the (user-
# adjustable) shortlist is large enough, so size the budget to the item count instead.
BASE_EVALUATION_TOKENS = 1024
PER_ITEM_EVALUATION_TOKENS = 500
MAX_EVALUATION_TOKENS = 24000


def _max_tokens_for_evaluations(item_count: int) -> int:
    return min(BASE_EVALUATION_TOKENS + PER_ITEM_EVALUATION_TOKENS * item_count, MAX_EVALUATION_TOKENS)


def _clamp_unit(value) -> float:
    """Clamp to [0, 1]: the json_schema can't enforce a numeric min/max on Claude's scores."""
    return round(max(0.0, min(1.0, float(value))), 4)


def _evaluate_creators(
    client: Anthropic, content: list[dict], schema: dict, ranked_kols: list[dict], phase: str, defaults: str
) -> dict[str, dict]:
    """Send one batched per-creator evaluation request and return {username: evaluation}.
    Warns (rather than failing the whole phase) when Claude omits or misnames a creator;
    callers then fall back to their own defaults for that creator."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=_max_tokens_for_evaluations(len(ranked_kols)),
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    )
    evaluations = {e["username"]: e for e in parse_json_response(response)["evaluations"]}

    missing = [kol["username"] for kol in ranked_kols if kol["username"] not in evaluations]
    if missing:
        warnings.warn(
            f"{phase}: Claude's response didn't include an evaluation for "
            f"{len(missing)} creator(s) (username mismatch or omission): {missing}. "
            f"They default to {defaults}.",
            stacklevel=3,
        )
    return evaluations


# clockworks/tiktok-scraper doesn't publish a comment object's schema, so this is an
# educated guess — extend if a real deployment's comments use a different field name.
COMMENT_TEXT_FIELDS = ("text", "comment", "content", "commentText", "cmtText")


@cache_by_brand(
    "kol_content_style",
    key_fn=lambda p: {
        "usernames": sorted(kol["username"] for kol in p["ranked_kols"]),
        "relevance_threshold": p["relevance_threshold"],
        "filter_below_threshold": p["filter_below_threshold"],
    },
)
@traceable(name="score_content_style", run_type="chain")
def score_content_style(
    ranked_kols: list[dict],
    brand_profile: dict,
    client: Anthropic | None = None,
    relevance_weight: float = 0.5,
    reliability_weight: float = 0.25,
    reach_weight: float = 0.25,
    relevance_threshold: float = RELEVANCE_THRESHOLD,
    filter_below_threshold: bool = False,
    max_images_per_creator: int = 2,
    brand_id: str | None = None,
) -> list[dict]:
    """Judge each shortlisted creator's content style/tone fit against the brand, then
    re-rank. This refines Relevance (tone-of-voice is part of Relevance, not a 4th axis)
    using sample captions + video cover thumbnails sent to Claude as images.

    Folds content_style_score into relevance_r = avg(relevance_score, consistency_score,
    content_style_score) and recomputes match_score. Re-checks meets_relevance_threshold
    against the updated relevance_r, so filter_below_threshold drops failing candidates
    against this more accurate, Claude-informed signal.

    Pass brand_id to cache permanently; brand_id=None (default) disables caching. Runs
    only on the shortlist from rank_kols() — a vision call per candidate is too costly
    across the full raw pool.
    """
    if not ranked_kols:
        return ranked_kols

    client = client or make_client()

    content = [
        {
            "type": "text",
            "text": (
                f"Brand profile:\n{json.dumps(brand_profile, ensure_ascii=False, indent=2)}\n\n"
                "For each of the following TikTok creators, look at their sample video "
                "captions and cover thumbnails, and evaluate how well their content "
                "style/format/tone fits this brand and its target audience."
            ),
        }
    ]
    for kol in ranked_kols:
        content.append(
            {
                "type": "text",
                "text": (
                    f"\n---\nCreator: {kol['username']}\n"
                    f"Bio: {kol.get('bio', '')}\n"
                    f"Sample captions: {kol.get('sample_captions', [])}"
                ),
            }
        )
        for url in kol.get("sample_cover_urls", [])[:max_images_per_creator]:
            block = fetch_image_as_base64(url)
            if block:
                content.append(block)

    evaluations = _evaluate_creators(
        client, content, CONTENT_STYLE_SCHEMA, ranked_kols, "score_content_style", "content_style_score=0.0"
    )

    for kol in ranked_kols:
        evaluation = evaluations.get(kol["username"], {})
        kol["content_style_summary"] = evaluation.get("content_style_summary", "")
        kol["content_style_score"] = _clamp_unit(evaluation.get("content_style_score", 0.0))
        kol["match_rationale"] = evaluation.get("fit_rationale", "")
        kol["relevance_r"] = round(
            (kol["relevance_score"] + kol["consistency_score"] + kol["content_style_score"]) / 3, 4
        )
        kol["match_score"] = match_score(kol, relevance_weight, reliability_weight, reach_weight)
        kol["meets_relevance_threshold"] = kol["relevance_r"] >= relevance_threshold

    if filter_below_threshold:
        ranked_kols = [k for k in ranked_kols if k["meets_relevance_threshold"]]

    ranked_kols.sort(key=lambda c: c["match_score"], reverse=True)
    return ranked_kols


def _comment_text(comment: dict) -> str | None:
    for field in COMMENT_TEXT_FIELDS:
        value = comment.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


@cache_by_brand(
    "kol_resonance",
    key_fn=lambda p: {
        "usernames": sorted(kol["username"] for kol in p["ranked_kols"]),
        "comments_per_video": p["comments_per_video"],
        "resonance_threshold": p["resonance_threshold"],
        "filter_below_threshold": p["filter_below_threshold"],
    },
)
@traceable(name="score_resonance", run_type="chain")
def score_resonance(
    ranked_kols: list[dict],
    tiktok_client: ApifyClient,
    client: Anthropic | None = None,
    comments_per_video: int = 20,
    relevance_weight: float = 0.5,
    reliability_weight: float = 1 / 6,
    reach_weight: float = 1 / 6,
    resonance_weight: float = 1 / 6,
    resonance_threshold: float = RESONANCE_THRESHOLD,
    filter_below_threshold: bool = False,
    brand_id: str | None = None,
) -> list[dict]:
    """4th R — Resonance: what are commenters actually reacting to? Fetches real comments
    from each creator's top sample video and asks Claude to estimate the fraction showing
    genuine purchase intent vs. generic compliments/unrelated chatter, then recomputes
    match_score as a relevance-weighted blend of all 4 Rs and re-sorts.

    Costs an extra Apify actor run (fetch_video_comments) plus one Claude call — run only
    on a small final shortlist. Pass brand_id to cache the whole result permanently;
    brand_id=None (default) disables caching.
    """
    if not ranked_kols:
        return ranked_kols

    client = client or make_client()

    sample_urls = [kol["sample_video_urls"][0] for kol in ranked_kols if kol.get("sample_video_urls")]
    comments_by_url = fetch_video_comments(tiktok_client, sample_urls, top_level_comments=comments_per_video)

    content = [
        {
            "type": "text",
            "text": (
                "For each TikTok creator below, look at real comments on one of their "
                "sample videos and estimate what fraction show genuine purchase intent "
                "(asking where to buy, the price, tagging friends to buy together, asking "
                "if a product genuinely works) as opposed to generic compliments (pretty/"
                "cute/nice) or unrelated chatter."
            ),
        }
    ]
    for kol in ranked_kols:
        video_url = kol["sample_video_urls"][0] if kol.get("sample_video_urls") else None
        comments = comments_by_url.get(video_url, []) if video_url else []
        comment_texts = [t for t in (_comment_text(c) for c in comments) if t][:comments_per_video]
        content.append(
            {
                "type": "text",
                "text": (
                    f"\n---\nCreator: {kol['username']}\nComments:\n"
                    + "\n".join(comment_texts or ["(no comments available)"])
                ),
            }
        )

    evaluations = _evaluate_creators(
        client, content, RESONANCE_SCHEMA, ranked_kols, "score_resonance", "resonance_score=0.0"
    )

    for kol in ranked_kols:
        evaluation = evaluations.get(kol["username"], {})
        kol["resonance_notes"] = evaluation.get("resonance_notes", "")
        kol["resonance_score"] = _clamp_unit(evaluation.get("purchase_intent_ratio", 0.0))
        kol["match_score"] = match_score(kol, relevance_weight, reliability_weight, reach_weight, resonance_weight)
        kol["meets_resonance_threshold"] = kol["resonance_score"] >= resonance_threshold

    if filter_below_threshold:
        ranked_kols = [k for k in ranked_kols if k["meets_resonance_threshold"]]

    ranked_kols.sort(key=lambda c: c["match_score"], reverse=True)
    return ranked_kols


def _compiled_captions_and_hashtags(posts: list[dict], max_posts: int = 20) -> tuple[list[str], list[str]]:
    """Flatten a creator's recent posts into a (captions, hashtag names) pair."""
    recent = posts[:max_posts]
    captions = [p.get("text", "") for p in recent if p.get("text")]
    hashtags = sorted(
        {h.get("name", "") for p in recent for h in p.get("hashtags", []) if isinstance(h, dict) and h.get("name")}
    )
    return captions, hashtags


@cache_by_brand(
    "kol_brand_affiliations",
    key_fn=lambda p: {
        "usernames": sorted(kol["username"] for kol in p["ranked_kols"]),
        "competitor_names": sorted(p["competitor_names"]),
    },
)
@traceable(name="detect_brand_affiliations", run_type="chain")
def detect_brand_affiliations(
    ranked_kols: list[dict],
    tiktok_client: ApifyClient,
    competitor_names: list[str],
    client: Anthropic | None = None,
    posts_per_creator: int = 20,
    brand_id: str | None = None,
) -> list[dict]:
    """Marketing eligibility check, not a 5th R (never touches match_score): scans each
    shortlisted creator's recent post history for competitor_connected (likely exclusivity
    with a named competitor) and genuine_reviewer (organic review behavior vs. reading
    every sponsor's script) — flags for a human's own judgment call, never auto-excludes.

    Costs an extra Apify actor run (fetch_creator_recent_posts) plus one Claude call — run
    only on a small final shortlist. Pass brand_id to cache permanently. competitor_names
    is required (empty list is a no-op).
    """
    if not ranked_kols or not competitor_names:
        return ranked_kols

    client = client or make_client()

    usernames = [kol["username"] for kol in ranked_kols]
    posts_by_username = fetch_creator_recent_posts(tiktok_client, usernames, posts_per_creator=posts_per_creator)

    content = [
        {
            "type": "text",
            "text": (
                f"คู่แข่งหลักของแบรนด์นี้: {', '.join(competitor_names)}\n\n"
                "สำหรับแต่ละครีเอเตอร์ด้านล่าง วิเคราะห์แคปชันและแฮชแท็กจากคลิปย้อนหลังเพื่อบอกว่า:\n"
                "1. ครีเอเตอร์คนนี้ 'ติดพันธมิตร/สัญญา' กับคู่แข่งรายใดรายหนึ่งข้างต้นหรือไม่ "
                "(สังเกตจากแฮชแท็ก/ชื่อแบรนด์คู่แข่งซ้ำๆ, คำว่า 'พรีเซนเตอร์', 'แบรนด์แอมบาสเดอร์', "
                "'ขอบคุณแบรนด์ X ที่ดูแลมาตลอด' ฯลฯ)\n"
                "2. ครีเอเตอร์คนนี้เป็น 'นักรีวิวที่แท้จริง' หรือไม่ (มีคลิปรีวิวแบบออร์แกนิก/ซื้อเองใช้เอง "
                "ปนกับคลิปสปอนเซอร์ ไม่ได้พูดแต่ด้านดีอย่างเดียว มีการพูดถึงข้อจำกัด/ข้อแนะนำเพิ่มเติมด้วย)"
            ),
        }
    ]
    for kol in ranked_kols:
        captions, hashtags = _compiled_captions_and_hashtags(
            posts_by_username.get(kol["username"], []), posts_per_creator
        )
        content.append(
            {
                "type": "text",
                "text": (
                    f"\n---\nCreator: {kol['username']}\n"
                    f"Captions: {captions or ['(ไม่มีข้อมูลคลิปย้อนหลัง)']}\n"
                    f"Hashtags: {hashtags or ['(ไม่มีข้อมูลแฮชแท็ก)']}"
                ),
            }
        )

    evaluations = _evaluate_creators(
        client, content, BRAND_AFFILIATION_SCHEMA, ranked_kols, "detect_brand_affiliations", "competitor_connected=False, genuine_reviewer=False"
    )

    for kol in ranked_kols:
        evaluation = evaluations.get(kol["username"], {})
        kol["competitor_connected"] = bool(evaluation.get("competitor_connected", False))
        kol["connected_competitor_name"] = evaluation.get("connected_competitor_name") or ""
        kol["genuine_reviewer"] = bool(evaluation.get("genuine_reviewer", False))
        kol["affiliation_rationale"] = evaluation.get("affiliation_rationale", "")

    return ranked_kols
