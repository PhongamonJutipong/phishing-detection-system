"""
ทดสอบชั้นตัดสินระดับเตือนที่อยู่ถัดจากโมเดล (decisions.md ข้อ 18)

  - เกณฑ์ "อันตราย" แยกตามภาษาจาก model_metadata.json
  - ผู้ส่งที่ผู้ใช้เชื่อถือ: ทางเดียวที่ระบบยอมลดระดับ และต้องลิงก์ทุกอันอยู่ในโดเมนของผู้ส่งเท่านั้น

ทุกข้อต้องไม่แตะ risk_score และ is_phishing ซึ่งเป็นผลของโมเดล
"""
import pytest

from app.config import settings
from app.services.phishing_analyzer import decision_threshold_for

PHISHING = {
    "subject": "Security alert",
    "sender": "Example Bank <security@mail.examplebank.com>",
    "body_content": "Urgent: your account has been suspended. Please verify your identity immediately "
                    "and confirm your password within 24 hours.",
}


class _Model:
    def __init__(self, metadata):
        self.metadata = metadata


@pytest.mark.parametrize("metadata, expected", [
    ({"decision_threshold": 0.72}, 0.72),
    ({}, 0.5),                                   # โมเดลรุ่นเก่าไม่มีค่านี้ ใช้ min_risk_threshold
    ({"decision_threshold": "0.7"}, 0.5),        # ค่าผิดชนิด ไม่เชื่อ
    ({"decision_threshold": 0.1}, 0.31),         # ต่ำกว่าเกณฑ์สีเหลือง ต้องดันขึ้น ไม่งั้นสีเหลืองหาย
])
def test_decision_threshold_from_metadata(metadata, expected):
    assert decision_threshold_for(_Model(metadata)) == pytest.approx(expected)


def test_per_language_threshold_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "per_language_threshold", False)
    assert decision_threshold_for(_Model({"decision_threshold": 0.72})) == settings.min_risk_threshold


# อีเมลไทยที่มีอักษรละตินปนเกินเกณฑ์ 15% ทั้งสองภาษา และทั้งสองโมเดลรู้จักคำในอีเมล
THAI_WITH_ENGLISH = {
    "subject": "แจ้งเตือนด่วน บัญชีของคุณถูกระงับ",
    "sender": "alerts@examplebank.co.th",
    "body_content": "กรุณายืนยันตัวตนทันที please verify your account password immediately",
}


def test_thai_email_with_english_is_judged_by_the_thai_model(client):
    """decisions.md ข้อ 25: โมเดลอังกฤษไม่เคยเห็นข้อความไทยตอนเทรน จึงไม่ให้ตัดสินอีเมลไทย"""
    res = client.post("/api/v1/analyze", json=THAI_WITH_ENGLISH).json()
    assert res["language"] == "th"
    assert set(res["language_scores"]) == {"th"}


def test_max_routing_from_the_original_uc04_is_still_available(client, monkeypatch):
    monkeypatch.setattr(settings, "language_routing", "max")
    res = client.post("/api/v1/analyze", json=THAI_WITH_ENGLISH).json()
    assert set(res["language_scores"]) == {"en", "th"}


def test_thai_first_falls_back_when_the_thai_model_knows_no_word(client):
    """มีอักษรไทยถึงเกณฑ์แต่โมเดลไทยไม่รู้จักคำใดเลย ต้องให้โมเดลอังกฤษอ่าน ไม่ใช่ให้คะแนน 0 โดยไม่ได้อ่านเนื้อหา"""
    email = {"subject": "", "body_content": "ทุเรียนหมอนทอง please verify your account password immediately"}
    res = client.post("/api/v1/analyze", json=email).json()
    assert res["language"] == "en"
    assert "no_known_terms" not in {i["category"] for i in res["indicators"]}


def test_language_threshold_decides_level_and_is_phishing(client, registry, monkeypatch):
    # ต้องใช้อีเมลที่คะแนนไม่ชิดเพดาน เพราะเกณฑ์ถูกจำกัดไว้ไม่เกิน 0.99
    candidates = ["Please verify your account", "Confirm your password", "Your account will be suspended",
                  "Click here to claim your free gift card", PHISHING["body_content"]]
    picked = None
    for body in candidates:
        res = client.post("/api/v1/analyze", json={"subject": "", "body_content": body}).json()
        if res["is_phishing"] and res["risk_score"] < 0.98:
            picked, base = body, res
            break
    assert picked, "ไม่มีอีเมลตัวอย่างที่คะแนนอยู่ระหว่าง 0.5 ถึง 0.98"
    assert base["risk_level"] == "dangerous" and base["decision_threshold"] == 0.5

    # ยกเกณฑ์ภาษาอังกฤษให้สูงกว่าคะแนนของอีเมลนี้ ต้องเหลือแค่สีเหลือง
    above = round(base["risk_score"] + 0.01, 4)
    monkeypatch.setitem(registry.models["en"].metadata, "decision_threshold", above)
    res = client.post("/api/v1/analyze", json={"subject": "", "body_content": picked}).json()
    assert res["decision_threshold"] == pytest.approx(above)
    assert res["risk_score"] == base["risk_score"]
    assert res["is_phishing"] is False and res["risk_level"] == "suspicious"


def test_response_reports_sender_registrable_domain(client):
    res = client.post("/api/v1/analyze", json=PHISHING).json()
    assert res["sender_domain"] == "examplebank.com"


def _post(client, **extra):
    return client.post("/api/v1/analyze", json={**PHISHING, **extra}).json()


def test_trusted_sender_with_links_on_own_domain_is_lowered_to_safe(client):
    base = _post(client)
    res = _post(client, trusted_sender=True,
                links=[{"text": "Sign in", "href": "https://www.examplebank.com/login"}])
    assert res["risk_level"] == "safe"
    assert res["indicators"][0] == {"category": "trusted_sender", "phrases": ["examplebank.com"]}
    # ผลของโมเดลต้องเหมือนเดิม ลดแค่ระดับที่แสดง
    assert res["risk_score"] == base["risk_score"] and res["is_phishing"] is True


def test_trusted_sender_without_links_is_lowered(client):
    """เช่นอีเมล OTP ความเสี่ยงที่เหลือ (หลอกให้โทร/โอน) ถูกเตือนไว้ในข้อความรายละเอียด"""
    assert _post(client, trusted_sender=True)["risk_level"] == "safe"


@pytest.mark.parametrize("href", [
    "https://examplebank.account-check.net/verify",   # ปลอมช่อง From แล้วลิงก์ไปที่อื่น
    "http://185.23.44.10/login",                       # ลิงก์เป็นเลข IP
    "https://bit.ly/abc",                              # ลิงก์ย่อ ไม่รู้ปลายทาง
])
def test_trusted_sender_is_not_applied_when_links_leave_the_domain(client, href):
    res = _post(client, trusted_sender=True, links=[{"text": "Sign in", "href": href}])
    assert res["risk_level"] == "dangerous"
    assert res["indicators"][0]["category"] == "trusted_sender_not_applied"


def test_lookalike_domain_gets_nothing_from_trust_of_the_real_one(client):
    """ส่วนขยายส่ง trusted_sender ตามรายชื่อในเครื่อง โดเมนหน้าตาคล้ายจึงมาเป็น false และไม่ได้ลดระดับ"""
    res = _post(client, sender="security@examplebank-secure.com", trusted_sender=False,
                links=[{"text": "Sign in", "href": "https://www.examplebank-secure.com/login"}])
    assert res["risk_level"] == "dangerous"
    assert not {i["category"] for i in res["indicators"]} & {"trusted_sender", "trusted_sender_not_applied"}


def test_trusted_flag_without_sender_address_does_nothing(client):
    res = _post(client, sender=None, trusted_sender=True)
    assert res["risk_level"] == "dangerous"
