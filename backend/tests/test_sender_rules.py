"""
กฎ "ผู้ส่งและลิงก์สอดคล้อง" (decisions.md ข้อ 28)

ลด log-odds ของโมเดล 4.0 เมื่อผู้ส่งเป็นองค์กรที่รู้จักและลิงก์ทุกอันไปเว็บของผู้ส่ง ต้องไม่แตะผลของโมเดล
และต้องไม่ชนะ Google Safe Browsing หรือการตรวจลิงก์หลอก
"""
import math

import pytest

from app.services import sender_rules
from app.services.sender_rules import known_org_domains, sender_links_consistent, shift_log_odds

KNOWN = frozenset({"examplebank.com"})


@pytest.mark.parametrize("sender_domain, urls, reward, expected", [
    ("examplebank.com", ["https://www.examplebank.com/security"], False, True),
    ("examplebank.com", ["https://www.examplebank.com/a", "https://www.facebook.com/examplebank"], False, True),
    ("examplebank.com", ["https://www.examplebank.com/a", "https://play.google.com/store/apps"], False, True),
    ("examplebank.com", [], False, False),                                            # ไม่มีลิงก์ = ไม่มีหลักฐาน
    ("examplebank.com", ["https://www.facebook.com/examplebank"], False, False),      # ไม่มีลิงก์ไปเว็บผู้ส่งเลย
    ("examplebank.com", ["https://www.examplebank.com/a", "https://login-check.example/"], False, False),
    ("examplebank.com", ["https://www.examplebank.com/a", "https://bit.ly/abc"], False, False),
    ("examplebank.com", ["https://www.examplebank.com/a", "http://185.23.44.10/x"], False, False),
    ("examplebank.com", ["https://www.examplebank.com/a", "https://docs.google.com/forms/x"], False, False),
    ("examplebank.com", ["https://www.examplebank.com/a"], True, False),                # มีคำเสนอผลประโยชน์
    ("examplebank-secure.com", ["https://examplebank-secure.com/a"], False, False),     # ไม่อยู่ในรายชื่อ
    ("gmail.com", ["https://gmail.com/"], False, False),                                # อีเมลฟรี
    (None, ["https://www.examplebank.com/a"], False, False),
])
def test_rule_conditions(sender_domain, urls, reward, expected):
    assert sender_links_consistent(sender_domain, urls, reward, known=KNOWN) is expected


def test_shift_log_odds():
    assert shift_log_odds(0.9, -4.0) == pytest.approx(1 / (1 + math.exp(-(math.log(9) - 4))))
    assert shift_log_odds(0.0, -4.0) == 0.0          # โมเดลไม่ได้อ่านเนื้อหา คงไว้
    assert 0.99 < shift_log_odds(1.0, -4.0) <= 1.0   # ไม่ล้มเมื่อความน่าจะเป็นเป็น 1 พอดี


def test_shipped_list_comes_from_tranco_without_platforms_or_freemail():
    """ไฟล์ต้องติดไปกับแพ็กเกจ (pyproject package-data) ไม่งั้นกฎไม่ทำงานใน Docker โดยไม่มีข้อความเตือน"""
    domains = known_org_domains()
    assert len(domains) > 9000
    assert "paypal.com" in domains
    assert not {"google.com", "gmail.com", "github.io", "sharepoint.com"} & domains


# ---------- รวมเข้ากับ /analyze ----------
ALERT = {
    "subject": "Security alert",
    "sender": "Example Bank <security@examplebank.com>",
    "body_content": "Your account password was changed. If this was not you, verify your account immediately "
                    "and review your security settings within 24 hours.",
}
OWN_LINK = [{"text": "Review activity", "href": "https://www.examplebank.com/security"}]
ORDER = {"safe": 0, "suspicious": 1, "dangerous": 2}


@pytest.fixture()
def known_bank(monkeypatch):
    monkeypatch.setattr(sender_rules, "known_org_domains", lambda: KNOWN)


def _analyze(client, **extra):
    return client.post("/api/v1/analyze", json={**ALERT, **extra}).json()


def test_rule_lowers_only_the_level_and_says_why(client, known_bank, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "sender_consistency_rule", False)
    off = _analyze(client, links=OWN_LINK)
    monkeypatch.setattr(settings, "sender_consistency_rule", True)
    on = _analyze(client, links=OWN_LINK)

    assert on["risk_score"] == off["risk_score"] and on["is_phishing"] == off["is_phishing"]
    assert ORDER[on["risk_level"]] <= ORDER[off["risk_level"]]
    assert {"category": "sender_links_consistent", "phrases": ["examplebank.com"]} in on["indicators"]
    assert not any(i["category"] == "sender_links_consistent" for i in off["indicators"])
    assert not [h for h in on["highlights"] if h["reason"] == "sender_links_consistent"]


def test_link_to_another_site_keeps_the_rule_off(client, known_bank):
    res = _analyze(client, links=OWN_LINK + [{"text": "Verify", "href": "https://examplebank-verify.example/login"}])
    assert not any(i["category"] == "sender_links_consistent" for i in res["indicators"])


def test_link_text_mismatch_still_raises_the_level(client, known_bank):
    """ข้อความลิงก์แสดงเว็บอื่นแต่ปลายทางเป็นเว็บผู้ส่ง: กฎลดคะแนนทำงาน แต่ตัวตรวจลิงก์ยังยกเป็นเหลืองได้"""
    res = _analyze(client, links=[{"text": "otherbank.com", "href": "https://www.examplebank.com/security"}])
    assert res["risk_level"] in {"suspicious", "dangerous"}


def test_safe_browsing_always_wins(client, known_bank):
    from app.main import app
    from app.services.safe_browsing import SafeBrowsingClient, full_hash, get_safe_browsing

    listed = full_hash("examplebank.com/")

    def fake_fetch(prefixes, timeout):
        import base64
        hits = [{"fullHash": base64.b64encode(listed).decode(), "fullHashDetails": [{"threatType": "SOCIAL_ENGINEERING"}]}]
        return {"fullHashes": hits if listed[:4] in prefixes else [], "cacheDuration": "300s"}

    app.dependency_overrides[get_safe_browsing] = lambda: SafeBrowsingClient("test-key", fetch=fake_fetch)
    try:
        res = _analyze(client, links=OWN_LINK)
    finally:
        app.dependency_overrides.pop(get_safe_browsing, None)
    assert res["risk_level"] == "dangerous"
    categories = [i["category"] for i in res["indicators"]]
    assert "safe_browsing_match" in categories and "sender_links_consistent" not in categories
