"""
ทดสอบการตรวจลิงก์ (app/services/link_analyzer.py) และการรวมผลเข้ากับ /analyze

กติกาที่ต้องคงไว้: ผลจากลิงก์เพิ่มระดับเตือนได้อย่างเดียว ไม่แตะค่าความน่าจะเป็นของโมเดล
"""
import socket

import pytest

from app.services import link_analyzer
from app.services.link_analyzer import analyze_links, registrable_domain

NORMAL = {"subject": "Meeting", "body_content": "Hi team, attaching the minutes from today's meeting. See you on Friday."}
PHISHING = {
    "subject": "Security alert",
    "body_content": "Urgent: your account has been suspended. Please verify your identity immediately "
                    "and confirm your password at http://secure-update-login.com within 24 hours.",
}


def categories(report):
    return {i["category"]: i["phrases"] for i in report.indicators}


@pytest.mark.parametrize("host, expected", [
    ("id.exampleshop.co.th", "exampleshop.co.th"),     # suffix 2 ชั้นของไทย ต้องไม่ได้ co.th
    ("a.b.example.com", "example.com"),
    ("www.example.ac.th", "example.ac.th"),
    ("185.23.44.10", "185.23.44.10"),
])
def test_registrable_domain(host, expected):
    assert registrable_domain(host) == expected


def test_domain_lookup_never_touches_the_network(monkeypatch):
    """โปรเจคห้ามออกอินเทอร์เน็ต: ตัวหาโดเมนต้องใช้รายการที่ติดมากับแพ็กเกจเท่านั้น"""
    def refuse(*args, **kwargs):
        raise AssertionError("พยายามเชื่อมต่อเครือข่าย")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    fresh = link_analyzer._make_extractor()          # ตัวใหม่ ยังไม่เคยโหลดรายการ
    assert fresh("id.exampleshop.co.th").suffix == "co.th"


def test_link_text_showing_another_domain_is_strong_signal():
    report = analyze_links("support@examplestore.com", "Please review your account.",
                           [("www.examplestore.com/account", "https://examplestore.account-check.net/verify")])
    assert categories(report)["link_text_mismatch"] == ["examplestore.com → account-check.net"]
    assert report.escalate


def test_plain_url_link_with_same_text_is_not_flagged():
    """Gmail แสดง URL ธรรมดาเป็นลิงก์ที่ข้อความกับปลายทางตรงกัน ต้องไม่ถูกนับว่าหลอก"""
    url = "https://www.examplebank.co.th/login"
    report = analyze_links("noreply@examplebank.co.th", f"Sign in at {url}", [(url, url)])
    assert report.indicators == []
    assert not report.escalate


@pytest.mark.parametrize("text", ["Reset password", "กดที่นี่", "report.pdf", "Node.js guide"])
def test_link_text_that_is_not_a_domain_is_ignored(text):
    report = analyze_links(None, "", [(text, "https://other.example.net/x")])
    assert "link_text_mismatch" not in categories(report)


@pytest.mark.parametrize("href", ["http://185.23.44.10/login", "http://[2001:db8::1]/login"])
def test_ip_address_link_is_strong_signal(href):
    report = analyze_links(None, "", [("Sign in", href)])
    assert "ip_address_link" in categories(report)
    assert report.escalate


def test_provider_redirect_wrappers_are_unwrapped():
    """ต้องตรวจที่ปลายทางจริง ไม่ใช่ตัวกลางของ Gmail หรือ Outlook"""
    gmail = "https://www.google.com/url?q=https://examplestore.account-check.net/v&sa=D"
    outlook = ("https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2F185.23.44.10%2Flogin"
               "&data=05%7C01")
    report = analyze_links(None, "", [("examplestore.com", gmail), ("Sign in", outlook)])
    found = categories(report)
    assert found["link_text_mismatch"] == ["examplestore.com → account-check.net"]
    assert found["ip_address_link"] == ["185.23.44.10"]


def test_weak_signals_are_reported_but_do_not_escalate():
    report = analyze_links("billing@examplesaas.com", "", [
        ("View invoice", "https://click.examplemailer.net/ls/click?upn=1"),   # โดเมนติดตามการคลิก
        ("Track", "https://bit.ly/abc"),
        ("ร้านค้า", "https://xn--o3cw4h.example.com/"),
    ])
    found = categories(report)
    assert set(found) == {"shortened_link", "punycode_link", "link_sender_mismatch"}
    assert not report.escalate


def test_sender_mismatch_needs_every_link_to_be_foreign():
    report = analyze_links("Example Bank <alerts@examplebank.com>", "", [
        ("Statement", "https://www.examplebank.com/statement"),
        ("Help", "https://help.examplehelpdesk.com/"),
    ])
    assert "link_sender_mismatch" not in categories(report)


def test_non_web_links_are_ignored():
    report = analyze_links(None, "", [("support@examplebank.com", "mailto:support@examplebank.com"),
                                      ("Call us", "tel:+6621234567")])
    assert report.indicators == []


def test_link_signal_raises_safe_to_suspicious_without_touching_model_output(client):
    plain = client.post("/api/v1/analyze", json=NORMAL).json()
    assert plain["risk_level"] == "safe"

    tricked = dict(NORMAL, links=[{"text": "examplebank.com", "href": "http://185.23.44.10/login"}])
    res = client.post("/api/v1/analyze", json=tricked).json()
    assert res["risk_level"] == "suspicious"
    # ค่าจากโมเดลต้องเหมือนเดิมทุกตัว ระดับเตือนเท่านั้นที่เปลี่ยน
    assert res["risk_score"] == plain["risk_score"]
    assert res["is_phishing"] is False and res["classification"] == "legitimate"
    found = {i["category"] for i in res["indicators"]}
    assert {"link_text_mismatch", "ip_address_link"} <= found
    # ชื่อโดเมนปลายทางไม่ได้อยู่ในข้อความอีเมล จึงต้องไม่ถูกส่งไปไฮไลต์
    assert not [h for h in res["highlights"] if h["reason"] in link_analyzer.LINK_CATEGORIES]
    # ถูกเตือนเพราะลิงก์อย่างเดียว โมเดลไม่ได้มองว่าเนื้อหาเสี่ยง จึงต้องไม่ไฮไลต์คำจากโมเดล
    assert res["suspicious_keywords"] == []
    assert not [h for h in res["highlights"] if h["reason"] == "model_keyword"]


def test_matching_links_never_lower_the_risk(client):
    """ลิงก์ตรงกับผู้ส่งไม่ได้แปลว่าปลอดภัย (โดเมนหน้าตาคล้ายของจริงทำแบบนี้ได้เสมอ)"""
    plain = client.post("/api/v1/analyze", json=PHISHING).json()
    url = "http://secure-update-login.com/verify"
    with_links = dict(PHISHING, sender="it@secure-update-login.com", links=[{"text": url, "href": url}])
    res = client.post("/api/v1/analyze", json=with_links).json()
    assert res["risk_level"] == plain["risk_level"] == "dangerous"
    assert res["risk_score"] == plain["risk_score"]


def test_old_extension_without_links_still_works(client):
    """ส่วนขยายรุ่นก่อนไม่ส่ง links มา ต้องยังใช้ได้ และยังตรวจ URL ที่พิมพ์ไว้ในเนื้อหาได้"""
    body = dict(NORMAL, body_content=NORMAL["body_content"] + " Minutes: http://185.23.44.10/minutes")
    res = client.post("/api/v1/analyze", json=body)
    assert res.status_code == 200
    assert "ip_address_link" in {i["category"] for i in res.json()["indicators"]}


def test_too_many_links_are_rejected(client):
    links = [{"text": "x", "href": f"https://example.com/{i}"} for i in range(201)]
    assert client.post("/api/v1/analyze", json=dict(NORMAL, links=links)).status_code == 422
