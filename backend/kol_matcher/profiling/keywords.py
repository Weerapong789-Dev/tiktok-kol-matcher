"""
Turn a structured brand profile into Thai TikTok search keywords/hashtags (Claude),
then clean them up. The result is what a human reviews and edits before any TikTok
search runs (the human-in-the-loop step in api/jobs.py).
"""

import json
import re

from anthropic import Anthropic
from langsmith import traceable

from kol_matcher.llm.client import MODEL, make_client, parse_json_response
from kol_matcher.llm.schemas import TIKTOK_KEYWORDS_SCHEMA
from kol_matcher.utils.cache import cache_by_brand

# Generic promotional/superlative words nobody actually types into TikTok search —
# stripped even if Claude includes them despite the prompt instruction.
PROMOTIONAL_STOPWORDS = {
    "อันดับหนึ่ง",
    "อันดับ1",
    "เบอร์หนึ่ง",
    "ยอดนิยม",
    "ราคาถูก",
    "ราคาพิเศษ",
    "โปรโมชั่น",
    "โปรโมชัน",
    "ลดราคา",
    "ของแท้",
    "แท้100%",
    "ดีที่สุด",
}


def _keep_keyword(keyword: str, brand_name: str | None) -> bool:
    """False if this keyword matches the brand's own name (mostly surfaces the
    brand's own account, not organic KOL content) or a generic promotional superlative."""
    normalized = keyword.strip().lstrip("#").lower()
    if not normalized or normalized in PROMOTIONAL_STOPWORDS:
        return False
    if brand_name:
        brand_compact = re.sub(r"\s+", "", brand_name.strip().lower())
        keyword_compact = re.sub(r"\s+", "", normalized)
        if brand_compact and brand_compact in keyword_compact:
            return False
    return True


@cache_by_brand("tiktok_keywords")
@traceable(name="extract_tiktok_keywords", run_type="chain")
def extract_tiktok_keywords(
    brand_summary: dict | str,
    client: Anthropic | None = None,
    brand_name: str | None = None,
    brand_id: str | None = None,
) -> str:
    """Ask Claude for comma-separated Thai TikTok search keywords + hashtags, translating
    how a brand describes itself on Facebook into how people actually search on TikTok.

    The prompt's examples span several industries and must not be copied verbatim, so
    one industry's vocabulary doesn't leak into another's keyword set.

    The brand-name filter, promotional stopwords and the 2-per-category cap are asked for
    in the prompt *and* re-applied here, because Claude's structured-output schema rejects
    minItems/maxItems, so the schema alone can't enforce them.

    Pass brand_name to enable the brand-name filter; pass brand_id to cache permanently.
    """
    client = client or make_client()

    summary_text = (
        brand_summary
        if isinstance(brand_summary, str)
        else json.dumps(brand_summary, ensure_ascii=False, indent=2)
    )

    brand_name_note = (
        f"\n\nชื่อแบรนด์/เพจนี้ (ห้ามใช้เป็นคีย์เวิร์ดหรือส่วนหนึ่งของคีย์เวิร์ดเด็ดขาด): {brand_name}"
        if brand_name
        else ""
    )

    prompt = (
        f"จากข้อมูลแบรนด์ต่อไปนี้:\n{summary_text}{brand_name_note}\n\n"
        "จงสกัดคีย์เวิร์ดภาษาไทยสำหรับค้นหา KOL บน TikTok โดยยึดหลัก 6 ข้อนี้อย่างเคร่งครัด:\n\n"
        "1. แปลงศัพท์ทางการ/เทคนิคจาก Facebook ให้เป็นภาษาพูดที่คนไทยใช้ค้นหาบน TikTok จริง\n"
        "2. แบ่งคีย์เวิร์ดเป็น 3 แกน: (ก) ชื่อตัวผลิตภัณฑ์/บริการตรงตัว (ข) ปัญหาของลูกค้าที่แก้ได้ "
        "(ค) ผลลัพธ์/ความต้องการที่ลูกค้าอยากเห็นหลังใช้\n"
        "3. เพิ่มคีย์เวิร์ดแบบ 'นักป้ายยา' ที่ผสมคำพฤติกรรมรีวิว/บอกต่อเข้ากับคำสินค้า/หมวดหมู่ "
        "เพื่อเจอ KOL ที่รีวิวจริง ไม่ใช่คนโพสต์รูปทั่วไป\n"
        "4. แฮชแท็กต้องเป็นแฮชแท็กที่กำลังฮิตจริงบน TikTok ไทยในหมวดหมู่นี้ ไม่ใช่แปลตรงตัวจากภาษา Facebook\n"
        "5. ห้ามใช้ชื่อแบรนด์/เพจนี้เป็นคีย์เวิร์ดหลักเด็ดขาด และห้ามมีคำโฆษณาชวนเชื่อทั่วไป "
        "เช่น อันดับหนึ่ง, ยอดนิยม, ราคาถูก, โปรโมชั่น เพราะคนทั่วไปไม่ใช้คำเหล่านี้ค้นหาบน TikTok จริง\n"
        "6. คุณภาพสำคัญกว่าปริมาณ — แต่ละหมวดให้ไม่เกิน 2 คำที่ตรงประเด็นและมีโอกาสเจอ KOL ตัวจริง"
        "มากที่สุด (รวมทั้งหมดประมาณ 10 คำ) ห้ามใส่คำที่คลุมเครือ ทั่วไปเกินไป หรือไม่น่าจะมีคนพิมพ์ค้นหา"
        "จริงบน TikTok เพียงเพื่อให้ครบจำนวน\n\n"
        "หลักการทั้ง 6 ข้อนี้ใช้ได้กับธุรกิจทุกประเภท (บิวตี้, อาหาร, แฟชั่น, ฟิตเนส, การศึกษา, "
        "อสังหาริมทรัพย์, ยานยนต์, บริการ, สินค้าเทคโนโลยี ฯลฯ) ตัวอย่างคำในแต่ละหมวดที่ให้มาเป็นเพียง"
        "ตัวอย่างรูปแบบการคิดเท่านั้น ห้ามลอกคำตัวอย่างมาใช้ตรงๆ ถ้าธุรกิจนี้ไม่ตรงกับตัวอย่าง — ให้วิเคราะห์"
        "จากข้อมูลแบรนด์จริงด้านบนแล้วสร้างคีย์เวิร์ดที่เหมาะกับประเภทธุรกิจนี้โดยเฉพาะ"
    )

    response = client.messages.create(
        model=MODEL,
        # 5 categories x several Thai keywords each, plus json_schema overhead, can
        # exceed smaller budgets and get cut off mid-string (invalid JSON).
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
        output_config={"format": {"type": "json_schema", "schema": TIKTOK_KEYWORDS_SCHEMA}},
    )

    result = parse_json_response(response)

    max_per_category = 2
    all_keywords = (
        result["product_keywords"][:max_per_category]
        + result["problem_keywords"][:max_per_category]
        + result["desire_keywords"][:max_per_category]
        + result["endorsement_keywords"][:max_per_category]
        + result["hashtags"][:max_per_category]
    )

    seen: set[str] = set()
    filtered: list[str] = []
    for kw in all_keywords:
        kw = kw.strip()
        normalized = kw.lstrip("#").lower()
        if not _keep_keyword(kw, brand_name) or normalized in seen:
            continue
        seen.add(normalized)
        filtered.append(kw)

    return ", ".join(filtered)


def parse_keywords_string(keywords_str: str) -> list[str]:
    """Split extract_tiktok_keywords()'s comma-separated string into a list, stripping
    whitespace and dropping blanks. Shared by every caller that needs the list form."""
    return [kw.strip() for kw in keywords_str.split(",") if kw.strip()]
