"""
ทดสอบ API ตาม UC-04 / UC-05 / UC-06 ด้วยโมเดลขนาดเล็กของจริง (ดู conftest.py)
"""
import pytest

from app.config import settings
from app.db.database import SessionLocal
from app.db.database_manager import DatabaseManager
from app.db.models import DetectionModel, DetectionResult, Email, FeatureVector, TfidfFeature, TokenizedWord

EN_PHISHING = {
    "subject": "Security alert",
    "body_content": "Urgent: your account has been suspended. Please verify your identity immediately "
                    "and confirm your password at http://secure-update-login.com within 24 hours.",
}
EN_NORMAL = {"subject": "Meeting", "body_content": "Hi team, attaching the minutes from today's meeting. See you on Friday."}
TH_PHISHING = {
    "subject": "[แจ้งเตือนด่วน] บัญชีของคุณถูกระงับชั่วคราว",
    "body_content": "กรุณายืนยันตัวตนและกรอกรหัสผ่านภายใน 24 ชั่วโมง มิฉะนั้นบัญชีจะถูกปิดถาวร http://verify-login.com",
}


def test_api_root_returns_ok(client):
    resp = client.get("/api")
    assert resp.status_code == 200
    assert "message" in resp.json()


def test_no_web_pages_or_account_endpoints_are_served(client):
    """ระบบให้บริการเฉพาะ API สำหรับส่วนขยาย ไม่มีหน้าเว็บและระบบบัญชีผู้ใช้แล้ว"""
    for path in ["/", "/scan", "/dashboard", "/login", "/api/v1/auth/config", "/api/v1/auth/me"]:
        assert client.get(path).status_code == 404, f"{path} ต้องไม่มีแล้ว"
    for path in ["/api/v1/auth/register", "/api/v1/auth/login"]:
        assert client.post(path, json={}).status_code == 404, f"{path} ต้องไม่มีแล้ว"


def test_health_reports_models_and_database(client):
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["models_loaded"] == ["en", "th"]
    assert body["database"] == "ok"


def test_model_info_lists_each_language(client):
    body = client.get("/api/v1/model-info").json()
    assert body["available"] is True
    assert set(body["models"]) == {"en", "th"}


def test_analyze_english_phishing(client):
    resp = client.post("/api/v1/analyze", json=EN_PHISHING)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["language"] == "en"
    assert data["is_phishing"] is True
    assert data["classification"] == "phishing"
    assert data["risk_level"] == "dangerous"
    assert 50 <= data["risk_percentage"] <= 100
    assert data["suspicious_keywords"], "ควรมีคำเสี่ยงจากโมเดลสำหรับไฮไลต์"
    categories = {i["category"] for i in data["indicators"]}
    assert {"urgency", "credential_request", "suspicious_link"} <= categories
    assert data["result_id"]


def test_analyze_english_normal_email_is_safe(client):
    data = client.post("/api/v1/analyze", json=EN_NORMAL).json()
    assert data["is_phishing"] is False
    assert data["risk_level"] in {"safe", "suspicious"}


def test_analyze_thai_phishing_uses_thai_model(client):
    data = client.post("/api/v1/analyze", json=TH_PHISHING).json()
    assert data["language"] == "th"
    assert "th" in data["language_scores"]
    assert data["is_phishing"] is True


def test_analyze_rejects_blank_body(client):
    resp = client.post("/api/v1/analyze", json={"subject": "x", "body_content": "   "})
    assert resp.status_code == 422


def test_analyze_returns_503_when_no_model(client, tmp_path):
    from app.main import app
    from app.ml.model_registry import ModelRegistry, get_model_registry

    empty = ModelRegistry(str(tmp_path))
    empty.load_all()
    app.dependency_overrides[get_model_registry] = lambda: empty
    resp = client.post("/api/v1/analyze", json=EN_PHISHING)
    assert resp.status_code == 503
    assert resp.json()["code"] == "MODEL_UNAVAILABLE"


def test_scan_is_saved_per_erd_and_content_is_not_duplicated(client, monkeypatch):
    """ตารางที่ 3.9-3.14 ตาม ER diagram — ตรวจในโหมดเก็บข้อมูลวิจัยที่เปิดการเก็บครบทุกตาราง"""
    monkeypatch.setattr(settings, "store_email_content", True)
    monkeypatch.setattr(settings, "store_nlp_artifacts", True)

    client.post("/api/v1/analyze", json=EN_PHISHING)
    client.post("/api/v1/analyze", json=EN_PHISHING)

    with SessionLocal() as db:
        assert db.query(Email).count() == 1                  # UC-04 ทางเลือก 7.1: ไม่บันทึกเนื้อหาซ้ำ
        assert db.query(DetectionResult).count() == 2        # แต่บันทึกประวัติการสแกนทุกครั้ง
        assert db.query(DetectionModel).count() == 1
        assert db.query(TokenizedWord).count() > 0
        assert db.query(TfidfFeature).count() > 0
        assert db.query(FeatureVector).count() > 0

        email = db.query(Email).one()
        assert "suspended" not in email.body_encrypted      # เก็บแบบเข้ารหัส
        assert "suspended" in DatabaseManager(db).decrypt(email.body_encrypted)


def test_privacy_defaults_keep_no_content_and_no_per_email_words(client):
    """
    ค่าเริ่มต้นต้องไม่เก็บเนื้อหาอีเมลและไม่เก็บคำรายอีเมล
    แต่ยังต้องบันทึกผลการตรวจเพื่อใช้ดูสถิติได้
    """
    assert client.post("/api/v1/analyze", json=EN_PHISHING).status_code == 200

    with SessionLocal() as db:
        assert db.query(DetectionResult).count() == 1
        assert db.query(Email).one().body_encrypted is None
        # คำรายอีเมลคือช่องทางที่ทำให้ประกอบเนื้อหากลับได้ ต้องไม่มีเลยโดยค่าเริ่มต้น
        assert db.query(TokenizedWord).count() == 0
        assert db.query(TfidfFeature).count() == 0
        assert db.query(FeatureVector).count() == 0


def test_body_hash_is_keyed_so_it_cannot_be_matched_by_plain_sha256(client):
    """body_hash ต้องเป็น HMAC ที่มีกุญแจ ไม่ใช่ SHA-256 ธรรมดาที่ผู้อื่นคำนวณเทียบได้"""
    import hashlib

    client.post("/api/v1/analyze", json=EN_PHISHING)
    plain = hashlib.sha256(
        f"{EN_PHISHING['subject']}||{EN_PHISHING['body_content']}".encode("utf-8")
    ).hexdigest()

    with SessionLocal() as db:
        assert db.query(Email).one().body_hash != plain


def test_retention_deadline_is_recorded_and_expired_rows_are_purged(client, monkeypatch):
    """ข้อมูลต้องมีวันหมดอายุ และ purge_expired ต้องลบแถวที่เลยกำหนดออกจริง"""
    from datetime import datetime, timedelta, timezone

    client.post("/api/v1/analyze", json=EN_PHISHING)

    with SessionLocal() as db:
        email = db.query(Email).one()
        assert email.expires_at is not None
        # ย้อนวันหมดอายุให้เป็นอดีต เพื่อจำลองข้อมูลที่เลยกำหนดเก็บแล้ว
        email.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()

    with SessionLocal() as db:
        assert DatabaseManager(db).purge_expired()["deleted_emails"] == 1
        assert db.query(Email).count() == 0
        assert db.query(DetectionResult).count() == 0


def test_purge_all_expired_keeps_going_until_nothing_is_left(client):
    """การลบตอนเริ่มระบบและการลบตามรอบต้องลบจนหมด ไม่ใช่แค่ชุดแรก"""
    from datetime import datetime, timedelta, timezone

    for i in range(5):
        client.post("/api/v1/analyze", json=dict(EN_PHISHING, body_content=f"{EN_PHISHING['body_content']} ref {i}"))
    with SessionLocal() as db:
        for email in db.query(Email).all():
            email.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()

    with SessionLocal() as db:
        assert DatabaseManager(db).purge_all_expired(batch_size=2) == {"deleted_emails": 5, "remaining": 0}
        assert db.query(Email).count() == 0


def test_stats_count_dangerous_from_the_recorded_classification(client):
    """
    เกณฑ์อันตรายแยกตามภาษา (เช่น อังกฤษ 0.62) คะแนน 0.55 ที่ระบบตัดสินว่าไม่ใช่ฟิชชิงตอนตรวจ
    ต้องถูกนับเป็น "มีโอกาสเสี่ยง" ไม่ใช่ "อันตราย" เหมือนตอนเทียบกับ 0.5 ตายตัว
    """
    from decimal import Decimal

    with SessionLocal() as db:
        model = DetectionModel(model_name="naive_bayes_en", algorithm="Multinomial Naive Bayes")
        db.add(model)
        db.flush()
        for i, (probability, classification) in enumerate(((0.55, "legitimate"), (0.9, "phishing"), (0.1, "legitimate"))):
            email = Email(body_hash=f"stats-test-{i}")
            db.add(email)
            db.flush()
            db.add(DetectionResult(phishing_probability=Decimal(str(probability)), classification=classification,
                                   email_id=email.email_id, model_id=model.model_id))
        db.commit()
        stats = DatabaseManager(db).get_feedback_data()
    assert stats["risk_levels"] == {"dangerous": 1, "suspicious": 1, "safe": 1}


def test_unrecognised_text_is_not_reported_as_dangerous(client):
    """
    ข้อความที่ไม่มีคำใดอยู่ในคลังคำของโมเดลเลย ต้องไม่ถูกตัดสินว่าอันตราย

    เดิม predict_proba คืนค่า prior ของคลาส (ราว 55%) ซึ่งสูงกว่าเกณฑ์อันตราย
    ทำให้ภาษาอื่น ตัวเลขล้วน และคำที่ไม่เคยเห็น ถูกเตือนว่าอันตรายทั้งหมด
    """
    # โครงงานรองรับเฉพาะภาษาไทยและอังกฤษ จึงไม่ใช้ภาษาอื่นเป็นตัวอย่างทดสอบ
    # ใช้ตัวเลขล้วนกับคำที่ไม่มีความหมายแทน ซึ่งให้ผลเดียวกันคือเวกเตอร์ว่าง
    for text in [
        "12345 67890 11111 22222 33333",        # ตัวเลขล้วน ไม่มีคำให้ตัด
        "zzzz qqqq xxxx wwww vvvv",             # อักษรละตินที่ไม่ใช่คำ
        "ฃฃฃ ฅฅฅ ฆฆฆ ฏฏฏ ฑฑฑ",                  # อักษรไทยที่ไม่ประกอบเป็นคำ
    ]:
        body = client.post("/api/v1/analyze", json={"body_content": text}).json()
        assert body["risk_level"] != "dangerous", f"{text!r} ถูกตัดสินว่าอันตราย"
        assert body["is_phishing"] is False
        # ต้องบอกผู้ใช้ด้วยว่าทำไมถึงไม่มีผล ไม่ใช่เงียบ ๆ แล้วดูเหมือนยืนยันว่าปลอดภัย
        assert any(i["category"] == "no_known_terms" for i in body["indicators"])


def test_analyze_is_rate_limited(client, monkeypatch):
    """/analyze เปิดสาธารณะ ต้องมีเพดานคำขอกันการยิงถล่ม"""
    from app.api.rate_limit import analyze_limiter

    monkeypatch.setattr(analyze_limiter, "limit", 3)
    analyze_limiter.reset()

    codes = [client.post("/api/v1/analyze", json=EN_NORMAL).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3:] == [429, 429]

    analyze_limiter.reset()


def test_rate_limiter_does_not_store_raw_ip(client):
    """คีย์ที่ใช้นับต้องเป็นค่าแฮช ไม่ใช่ IP ดิบ"""
    from app.api.rate_limit import analyze_limiter

    analyze_limiter.reset()
    client.post("/api/v1/analyze", json=EN_NORMAL)
    keys = list(analyze_limiter._hits)
    assert keys and all("testclient" not in k and "127.0.0.1" not in k for k in keys)
    analyze_limiter.reset()


class TestRealClientIp:
    """
    หา IP จริงของผู้ใช้เมื่อมีตัวคั่น (reverse proxy / Cloudflare Tunnel)

    ใช้ Request ปลอมแทนการยิงผ่าน client เพราะ TestClient ตั้ง IP ของคู่สนทนาเองไม่ได้
    """

    @staticmethod
    def _request(peer: str, headers: dict[str, str] | None = None):
        from fastapi import Request

        raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
        return Request({"type": "http", "client": (peer, 1234), "headers": raw})

    def test_uses_peer_ip_when_no_proxy_configured(self):
        """ค่าเริ่มต้นคือไม่เชื่อ header ใดเลย (trusted_proxies ว่าง)"""
        from app.api import rate_limit

        req = self._request("203.0.113.9", {"CF-Connecting-IP": "198.51.100.7"})
        assert rate_limit._client_ip(req) == "203.0.113.9"

    def test_header_from_untrusted_peer_is_ignored(self, monkeypatch):
        """
        สำคัญที่สุด: ผู้โจมตีที่ไม่ได้อยู่ในรายการต้องปลอม header ไม่ได้

        ถ้าข้อนี้พัง ผู้โจมตีจะใส่ IP สุ่มทุกคำขอแล้วข้าม rate limit ได้ทั้งหมด
        """
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("127.0.0.1"))
        req = self._request("203.0.113.9", {"CF-Connecting-IP": "198.51.100.7"})
        assert rate_limit._client_ip(req) == "203.0.113.9"

    def test_header_from_trusted_peer_is_used(self, monkeypatch):
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("127.0.0.1"))
        req = self._request("127.0.0.1", {"CF-Connecting-IP": "198.51.100.7"})
        assert rate_limit._client_ip(req) == "198.51.100.7"

    def test_trusted_cidr_range(self, monkeypatch):
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("172.16.0.0/12"))
        req = self._request("172.18.0.5", {"CF-Connecting-IP": "198.51.100.7"})
        assert rate_limit._client_ip(req) == "198.51.100.7"

    def test_takes_leftmost_of_forwarded_list(self, monkeypatch):
        """X-Forwarded-For มีได้หลายค่า ตัวซ้ายสุดคือผู้ใช้"""
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("127.0.0.1"))
        monkeypatch.setattr(settings, "real_ip_header", "X-Forwarded-For")
        req = self._request("127.0.0.1", {"X-Forwarded-For": "198.51.100.7, 203.0.113.9"})
        assert rate_limit._client_ip(req) == "198.51.100.7"

    @pytest.mark.parametrize("bad", ["", "   ", "not-an-ip", "999.999.999.999", "198.51.100.7; DROP TABLE"])
    def test_falls_back_when_header_is_unusable(self, monkeypatch, bad):
        """ตัวคั่นที่เชื่อถือได้ส่งค่าเพี้ยนมา ต้องถอยไปใช้ IP ของตัวคั่น ไม่ใช่เอาค่าขยะไปทำคีย์"""
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("127.0.0.1"))
        req = self._request("127.0.0.1", {"CF-Connecting-IP": bad})
        assert rate_limit._client_ip(req) == "127.0.0.1"

    def test_malformed_trusted_proxies_setting_trusts_nobody(self):
        """ค่าตั้งผิดรูปแบบต้องกลายเป็น 'ไม่เชื่อใคร' ไม่ใช่ 'เชื่อทุกคน'"""
        from app.api import rate_limit

        assert rate_limit._parse_trusted_proxies("ไม่ใช่ไอพี, , 10.0.0.300") == []

    def test_users_behind_proxy_get_separate_buckets(self, monkeypatch):
        """ปัญหาที่การแก้นี้ตั้งใจแก้: ผู้ใช้หลังตัวคั่นต้องไม่ไปรวมตัวนับถังเดียวกัน"""
        from app.api import rate_limit

        monkeypatch.setattr(rate_limit, "_TRUSTED_PROXIES", rate_limit._parse_trusted_proxies("127.0.0.1"))
        keys = {
            rate_limit._client_key(self._request("127.0.0.1", {"CF-Connecting-IP": ip}))
            for ip in ("198.51.100.1", "198.51.100.2", "198.51.100.3")
        }
        assert len(keys) == 3


def test_purge_endpoint_requires_admin_token(client):
    assert client.post("/api/v1/data/purge").status_code == 401
    resp = client.post("/api/v1/data/purge", headers={"X-Admin-Token": "test-admin-token"})
    assert resp.status_code == 200
    assert "deleted_emails" in resp.json()


def test_admin_endpoints_require_token(client):
    assert client.get("/api/v1/stats").status_code == 401
    resp = client.get("/api/v1/stats", headers={"X-Admin-Token": "test-admin-token"})
    assert resp.status_code == 200
    assert "total_scans" in resp.json()

    # ต้องมีระดับความเสี่ยงและรายการล่าสุด แต่ไม่มีเนื้อหาหรือผู้ส่ง
    client.post("/api/v1/analyze", json=EN_PHISHING)
    stats = client.get("/api/v1/stats", headers={"X-Admin-Token": "test-admin-token"}).json()
    assert sum(stats["risk_levels"].values()) == stats["total_scans"] >= 1
    recent = stats["recent_scans"][0]
    assert set(recent) == {"scan_time", "probability", "classification", "risk_level", "language"}
    assert recent["language"] == "en"
    assert recent["scan_time"].endswith("+00:00")
    reload = client.post("/api/v1/model/reload", headers={"X-Admin-Token": "test-admin-token"})
    assert reload.status_code == 200
