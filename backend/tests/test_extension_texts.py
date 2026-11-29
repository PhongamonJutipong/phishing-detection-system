"""
ทุกประเภทสัญญาณ (indicator) ที่หลังบ้านส่งได้ ต้องมีข้อความอธิบายในส่วนขยายครบทั้งไทยและอังกฤษ

ถ้าเพิ่มสัญญาณใหม่แล้วลืมเพิ่มข้อความ หน้าต่างรายละเอียดจะแสดงชื่อคีย์ดิบ เช่น indicator_xxx
เทสต์นี้อยู่ฝั่ง pytest เพราะต้องอ่านทั้งโค้ด Python และ extension/i18n.js พร้อมกัน
"""
import re
from pathlib import Path

from app.services.link_analyzer import LINK_CATEGORIES
from app.services.phishing_analyzer import PERSUASION_PATTERNS
from app.services.safe_browsing import SAFE_BROWSING_CATEGORIES

I18N_JS = Path(__file__).resolve().parents[2] / "extension" / "i18n.js"

# หมวดที่ phishing_analyzer.py ใส่เองโดยไม่ผ่านตารางข้างบน
EXTRA_CATEGORIES = {"no_known_terms", "trusted_sender", "trusted_sender_not_applied", "sender_links_consistent", "sender_verified"}


def _indicator_keys(block: str) -> set[str]:
    return set(re.findall(r"^\s*indicator_(\w+)\s*:", block, flags=re.MULTILINE))


def test_every_backend_indicator_has_thai_and_english_text():
    source = I18N_JS.read_text(encoding="utf-8")
    th_start, en_start = source.index("\n  th: {"), source.index("\n  en: {")
    th, en = _indicator_keys(source[th_start:en_start]), _indicator_keys(source[en_start:])

    emitted = set(PERSUASION_PATTERNS) | set(LINK_CATEGORIES) | EXTRA_CATEGORIES | SAFE_BROWSING_CATEGORIES
    assert emitted - th == set(), "ไม่มีข้อความภาษาไทย"
    assert emitted - en == set(), "ไม่มีข้อความภาษาอังกฤษ"
