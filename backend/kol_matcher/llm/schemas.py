"""
JSON schemas for Claude structured outputs (output_config.format.json_schema).

Kept in one place so the contract between each prompt and the code that parses its
response is easy to find and review. Field descriptions double as prompt guidance.
"""




BRAND_PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "brand_persona": {
            "type": "string",
            "description": "1-2 sentence description of the brand's tone and personality",
        },
        "target_audience": {
            "type": "object",
            "properties": {
                "age_range": {"type": "string"},
                "gender": {"type": "string"},
                "interests": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["age_range", "gender", "interests"],
            "additionalProperties": False,
        },
        "topics_keywords": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["brand_persona", "target_audience", "topics_keywords"],
    "additionalProperties": False,
}


TIKTOK_KEYWORDS_SCHEMA = {
    "type": "object",
    "properties": {
        "product_keywords": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "สูงสุด 2 คำ — เอาเฉพาะคำที่ตรงประเด็นที่สุด ไม่ใช่ทุกคำที่นึกออก คำค้นหาตรงตัวของ"
                "สินค้า/บริการ แปลจากศัพท์ทางการ/เทคนิคใน Facebook ให้เป็น"
                "ภาษาพูดที่คนไทยใช้ค้นหาบน TikTok จริง ตัวอย่างรูปแบบการแปลง (ปรับใช้ตาม"
                "ประเภทธุรกิจจริงของแบรนด์นี้ ไม่ใช่ลอกตัวอย่าง): บิวตี้ 'เซรั่มบำรุงผิวหน้าสูตรลด"
                "การอุดตันและควบคุมความมัน' -> 'เซรั่มลดสิว', 'ครีมคุมมัน' | อาหาร 'ก๋วยเตี๋ยวเรือ"
                "สูตรต้นตำรับโบราณ' -> 'ก๋วยเตี๋ยวเรือ' | ฟิตเนส 'โปรแกรมฝึกความแข็งแรงเฉพาะบุคคล' "
                "-> 'เทรนเนอร์ส่วนตัว' | อสังหาฯ 'คอนโดมิเนียมพร้อมสิ่งอำนวยความสะดวกครบครัน' "
                "-> 'คอนโดใกล้รถไฟฟ้า'"
            ),
        },
        "problem_keywords": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "สูงสุด 2 คำ — เอาเฉพาะคำที่ตรงประเด็นที่สุด ไม่ใช่ทุกคำที่นึกออก คำค้นหาปัญหาของ"
                "ลูกค้าที่สินค้า/บริการนี้ช่วยแก้ ปรับตามประเภทธุรกิจจริง เช่น "
                "บิวตี้: 'รักษาสิวผด', 'ผิวแพ้ง่าย' | ฟิตเนส: 'ลดพุงเร่งด่วน', 'ปวดหลังจากนั่งทำงาน' "
                "| การศึกษา: 'ติวสอบเข้ามหาลัย', 'อ่านหนังสือไม่รู้เรื่อง' | ยานยนต์: 'รถสตาร์ท"
                "ไม่ติด', 'แอร์รถไม่เย็น'"
            ),
        },
        "desire_keywords": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "สูงสุด 2 คำ — เอาเฉพาะคำที่ตรงประเด็นที่สุด ไม่ใช่ทุกคำที่นึกออก คำค้นหาผลลัพธ์/"
                "ความต้องการที่ลูกค้าอยากเห็นหลังใช้ ปรับตามประเภทธุรกิจจริง เช่น "
                "บิวตี้: 'หน้าใส', 'ผิวฉ่ำวาว' | อาหาร: 'อร่อยจนต้องกลับมาซ้ำ' | แฟชั่น: "
                "'แต่งตัวปังทุกวัน' | ฟิตเนส: 'หุ่นฟิตใน 30 วัน'"
            ),
        },
        "endorsement_keywords": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "สูงสุด 2 คำ — เอาเฉพาะคำที่ตรงประเด็นที่สุด ไม่ใช่ทุกคำที่นึกออก คำค้นหาที่ผสมคำ"
                "พฤติกรรม 'นักป้ายยา/รีวิว' (รีวิว, บอกต่อ, ป้ายยา, เปิดกรุ, ถูกและดี "
                "ฯลฯ) เข้ากับคำสินค้า/หมวดหมู่ของแบรนด์นี้โดยเฉพาะ เพื่อเจอ KOL ที่รีวิวจริง ไม่ใช่"
                "คนโพสต์รูปทั่วไป ตัวอย่างรูปแบบ (คำหลังต้องเป็นหมวดหมู่ของแบรนด์นี้ ไม่ใช่ลอก"
                "ตัวอย่าง): บิวตี้ 'รีวิวครีมซอง' | อาหาร 'ร้านอาหารบอกต่อ' | แฟชั่น 'เสื้อผ้าป้ายยา' "
                "| ฟิตเนส 'เปิดกรุฟิตเนส'"
            ),
        },
        "hashtags": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "สูงสุด 2 แฮชแท็ก — เอาเฉพาะแฮชแท็กที่ตรงประเด็นและฮิตจริงที่สุด ไม่ใช่ทุกอันที่นึกออก "
                "แฮชแท็กที่กำลังฮิตจริงบน TikTok ไทยในหมวดหมู่นี้ (แม็ปจากหมวดหมู่ของแบรนด์ไปยัง"
                "แฮชแท็กฮิตจริงตามประเภทธุรกิจ ไม่ใช่แปลตรงตัวจากภาษา Facebook) แต่ละอันขึ้นต้นด้วย # "
                "ตัวอย่าง: บิวตี้/คลินิก #รีวิวบิวตี้ #เรื่องผิวผิว #ของดีบอกต่อ | อาหาร #อร่อยบอกต่อ "
                "#พิกัดร้านอร่อย #นักชิมอาหาร | แฟชั่น #OOTD #แฟชั่นสายไหม | ฟิตเนส #ลดน้ำหนัก "
                "#ออกกำลังกาย"
            ),
        },
    },
    "required": ["product_keywords", "problem_keywords", "desire_keywords", "endorsement_keywords", "hashtags"],
    "additionalProperties": False,
}


CONTENT_STYLE_SCHEMA = {
    "type": "object",
    "properties": {
        "evaluations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "username": {"type": "string"},
                    "content_style_summary": {
                        "type": "string",
                        "description": "1 sentence describing this creator's content format/tone (e.g. comedic skits, calm educational reviews, fast-paced trends)",
                    },
                    "content_style_score": {
                        "type": "number",
                        "description": "0.0-1.0: how well this creator's content style/tone/format suits the brand's persona and target audience",
                    },
                    "fit_rationale": {
                        "type": "string",
                        "description": "1-2 sentence explanation (in Thai) of why this creator fits the brand, referencing their content style",
                    },
                },
                "required": ["username", "content_style_summary", "content_style_score", "fit_rationale"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["evaluations"],
    "additionalProperties": False,
}


RESONANCE_SCHEMA = {
    "type": "object",
    "properties": {
        "evaluations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "username": {"type": "string"},
                    "purchase_intent_ratio": {
                        "type": "number",
                        "description": "0.0-1.0: fraction of the given comments showing real purchase intent (asking where to buy / the price, tagging friends to buy together, asking if it genuinely works) as opposed to generic compliments (pretty/cute/nice) or unrelated chatter",
                    },
                    "resonance_notes": {
                        "type": "string",
                        "description": "1 sentence (in Thai) summarizing what commenters are actually reacting to",
                    },
                },
                "required": ["username", "purchase_intent_ratio", "resonance_notes"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["evaluations"],
    "additionalProperties": False,
}


BRAND_AFFILIATION_SCHEMA = {
    "type": "object",
    "properties": {
        "evaluations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "username": {"type": "string"},
                    "competitor_connected": {
                        "type": "boolean",
                        "description": (
                            "true if this creator's recent captions/hashtags show a likely "
                            "exclusivity tie to one of the listed competitors — repeated use of "
                            "a competitor's hashtag/name, or ambassador/long-term-partnership "
                            "language (e.g. \"พรีเซนเตอร์คนใหม่ของแบรนด์ X\", \"ขอบคุณแบรนด์ X ที่ดูแลมาตลอด\")"
                        ),
                    },
                    "connected_competitor_name": {
                        "type": "string",
                        "description": "Which listed competitor, if competitor_connected is true; empty string otherwise",
                    },
                    "genuine_reviewer": {
                        "type": "boolean",
                        "description": (
                            "true if this creator shows organic reviewer behavior: a mix of "
                            "unsponsored/lifestyle content alongside sponsored posts, and captions "
                            "that mention a product's limitations/caveats rather than only praise"
                        ),
                    },
                    "affiliation_rationale": {
                        "type": "string",
                        "description": "1 sentence (in Thai) marketing-facing reason for both classifications above",
                    },
                },
                "required": [
                    "username",
                    "competitor_connected",
                    "connected_competitor_name",
                    "genuine_reviewer",
                    "affiliation_rationale",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["evaluations"],
    "additionalProperties": False,
}
