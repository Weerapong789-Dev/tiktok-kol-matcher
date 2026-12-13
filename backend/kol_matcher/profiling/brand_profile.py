"""
Facebook brand profiling: combines About/slogan info with recent post text and
thumbnails into a single context, then uses Claude to produce a structured brand
profile.

Usage is tracked via LangSmith (opt-in through LANGSMITH_* env vars — see
.env.example).
"""

import json

from anthropic import Anthropic
from langsmith import traceable

from kol_matcher.llm.client import MODEL, fetch_image_as_base64, make_client, parse_json_response
from kol_matcher.llm.schemas import BRAND_PROFILE_SCHEMA
from kol_matcher.utils.cache import cache_by_brand

ABOUT_FIELDS = ("about", "description", "intro", "tagline", "info", "categories")
POST_TEXT_FIELDS = ("text", "message", "content", "caption", "postText")
# Claude's vision input only accepts images, so video content is analyzed via its thumbnail.
THUMBNAIL_FIELDS = ("thumbnailUrl", "thumbnail", "videoThumbnailUrl", "coverUrl", "imageUrl", "picture", "media", "attachments")


def _first_present(item: dict, fields: tuple[str, ...]) -> str | None:
    for field in fields:
        value = item.get(field)
        if value:
            return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return None


def _first_image_url(item: dict, fields: tuple[str, ...]) -> str | None:
    """Find a usable thumbnail/cover image URL, unwrapping list/dict attachment shapes."""
    for field in fields:
        value = item.get(field)
        if isinstance(value, str) and value.startswith("http"):
            return value
        if isinstance(value, list) and value and isinstance(value[0], dict):
            value = value[0]
        if isinstance(value, dict):
            # A nested "url" is often a Facebook webpage link, not an image — only
            # fall back to it if no thumbnail-specific field is present.
            url = value.get("thumbnail") or value.get("thumbnailUrl") or value.get("url")
            if isinstance(url, str) and url.startswith("http"):
                return url
    return None


@cache_by_brand(
    "brand_context",
    key_fn=lambda p: {
        "max_posts": p["max_posts"],
        "max_images": p["max_images"],
        "post_count": len(p["post_items"]),
    },
)
@traceable(name="build_brand_context", run_type="tool")
def build_brand_context(
    page_item: dict,
    post_items: list[dict],
    max_posts: int = 20,
    max_images: int = 10,
    brand_id: str | None = None,
) -> dict:
    """Combine About/slogan info with the text and video thumbnails of the most recent posts.

    Thumbnails are downloaded here (not left as URLs) because Claude's URL-based image
    source is blocked by some hosts' robots.txt (e.g. Facebook's CDN) — see
    fetch_image_as_base64. Pass brand_id to cache the result permanently.
    """
    about = {field: page_item[field] for field in ABOUT_FIELDS if page_item.get(field)}

    post_texts = []
    thumbnail_blocks = []
    for post in post_items[:max_posts]:
        text = _first_present(post, POST_TEXT_FIELDS)
        if text:
            post_texts.append(text)
        if len(thumbnail_blocks) < max_images:
            url = _first_image_url(post, THUMBNAIL_FIELDS)
            if url:
                block = fetch_image_as_base64(url)
                if block:
                    thumbnail_blocks.append(block)

    return {
        "page_name": page_item.get("pageName") or page_item.get("name") or page_item.get("title"),
        "about": about,
        "recent_posts": post_texts,
        "post_thumbnails": thumbnail_blocks,
    }


@cache_by_brand("brand_profile")
@traceable(name="profile_brand", run_type="chain")
def profile_brand(context: dict, client: Anthropic | None = None, brand_id: str | None = None) -> dict:
    """Ask Claude to infer brand persona, target audience, and topics/keywords.

    Post video thumbnails, if present, are included as images so Claude can factor in
    visual/video content, not just caption text. Pass brand_id to cache permanently.
    """
    client = client or make_client()

    text_block = (
        f"Page name: {context.get('page_name')}\n\n"
        f"About:\n{json.dumps(context.get('about', {}), ensure_ascii=False, indent=2)}\n\n"
        "Recent posts:\n" + "\n---\n".join(context.get("recent_posts", []))
    )

    content = [{"type": "text", "text": text_block}]

    thumbnail_blocks = context.get("post_thumbnails", [])
    if thumbnail_blocks:
        content.append(
            {"type": "text", "text": "\nThumbnails from the posts' videos/images (for visual context):"}
        )
        content.extend(thumbnail_blocks)

    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=(
            "You are a marketing analyst profiling a Thai business from its Facebook "
            "page. Infer brand persona, target audience, and main topics/keywords from "
            "the About text, slogan/tagline, recent post captions, and any post "
            "thumbnail images provided."
        ),
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": BRAND_PROFILE_SCHEMA}},
    )

    return parse_json_response(response)
