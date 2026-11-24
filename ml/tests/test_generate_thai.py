"""
ตัวสร้างอีเมลภาษาไทยจำลอง (ml/generate_thai_synthetic.py) — ตรวจคุณภาพที่เคยพลาดตอนพัฒนา

ข้อที่เทสต์นี้กันไว้ ล้วนเจอจริงจากการอ่านผลลัพธ์รุ่นแรก:
  - ผู้พูดเพศเดียวกันทั้งฉบับ (เดิมมี "สวัสดีครับ ... ขอบคุณค่ะ" และ "ส่งสลิปให้ผม ... ค่ะ")
  - "นะค่ะ" ซึ่งเป็นการเขียนผิด ต้องเป็น "นะคะ"
"""
import importlib.util
import re
from collections import Counter
from pathlib import Path

import pytest

from common.text_cleaning import detect_language

_spec = importlib.util.spec_from_file_location(
    "ml_generate_thai", Path(__file__).resolve().parents[1] / "generate_thai_synthetic.py"
)
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

# ช่วงอักษรเดียวกับ ml/preprocess.py (_OTHER_SCRIPT_RANGES) โครงงานรองรับแค่ไทยและอังกฤษ
_OTHER = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in (
    (0x4E00, 0x9FFF), (0x3040, 0x30FF), (0xAC00, 0xD7AF), (0x0400, 0x04FF),
    (0x0600, 0x06FF), (0x0590, 0x05FF), (0x0900, 0x097F))) + "]")


@pytest.fixture(scope="module")
def rows():
    return gen.generate(3000, seed=1)


def test_same_seed_gives_identical_output():
    assert gen.generate(200, seed=5) == gen.generate(200, seed=5)


def test_every_family_and_both_labels_appear(rows):
    families = Counter(r["family"] for r in rows)
    assert set(families) == set(gen.FAMILIES)
    labels = Counter(r["label"] for r in rows)
    assert 0.35 < labels[1] / len(rows) < 0.55


def test_texts_are_unique_and_fully_filled(rows):
    texts = [r["text"] for r in rows]
    assert len(set(texts)) == len(texts)
    assert not [t for t in texts if "{" in t or "}" in t]


def test_only_thai_and_english_and_detected_as_thai(rows):
    assert not [r["text"] for r in rows if _OTHER.search(r["text"])]
    assert all(detect_language(r["text"]) == "th" for r in rows)


def test_speaker_gender_is_consistent_within_each_email(rows):
    def particles(text):
        text = text.replace("คะแนน", "")  # คำว่า "คะแนน" มีตัว คะ อยู่ ไม่ใช่คำลงท้าย
        return "ครับ" in text, "ค่ะ" in text or "คะ" in text

    mixed = [r["text"] for r in rows if all(particles(r["text"]))]
    assert mixed == []
    assert not [r["text"] for r in rows if "ผม" in r["text"] and "ดิฉัน" in r["text"]]


def test_no_misspelled_feminine_particle(rows):
    assert not [r["text"] for r in rows if "นะค่ะ" in r["text"]]


def test_every_topic_has_both_sides():
    """หัวข้อต้องบอกคำตอบไม่ได้: หน่วยงานแต่ละประเภทต้องมีทั้งอีเมลฟิชชิงและอีเมลปกติ"""
    sides: dict[str, set[int]] = {}
    for spec in gen.FAMILIES.values():
        sides.setdefault(spec["org"] or "person", set()).add(spec["label"])
    one_sided = {org for org, labels in sides.items() if labels != {0, 1}}
    # police มีแต่ฝั่งฟิชชิงโดยธรรมชาติ (หน่วยงานจริงไม่ติดต่อเรื่องคดีทางอีเมล)
    assert one_sided <= {"police"}
