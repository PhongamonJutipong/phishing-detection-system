"""
ตัวตรวจลิงก์กับ Google Safe Browsing (decisions.md ข้อ 27)

ค่าที่คาดหวังของการแปลง URL นิพจน์ host/path และค่าแฮช คัดลอกมาจากเอกสารของ Google
(developers.google.com/safe-browsing/v4/urls-hashing และ reference/Local.Database) ห้ามแก้ให้ตรงกับโค้ด
ถ้าเทสต์ล้ม แปลว่าโค้ดผิด ไม่ใช่ค่าที่คาดหวังผิด เทสต์ทั้งไฟล์ไม่ต่ออินเทอร์เน็ต
"""
import base64

import pytest

from app.services.safe_browsing import (
    MAX_CACHE_SECONDS,
    SafeBrowsingClient,
    SafeBrowsingUnavailable,
    canonicalize,
    full_hash,
    parse_response,
    url_expressions,
)

GOOGLE_CANONICALIZATION_VECTORS = [
    ("http://host/%25%32%35", "http://host/%25"),
    ("http://host/%25%32%35%25%32%35", "http://host/%25%25"),
    ("http://host/%2525252525252525", "http://host/%25"),
    ("http://host/asdf%25%32%35asd", "http://host/asdf%25asd"),
    ("http://host/%%%25%32%35asd%%", "http://host/%25%25%25asd%25%25"),
    ("http://www.google.com/", "http://www.google.com/"),
    ("http://%31%36%38%2e%31%38%38%2e%39%39%2e%32%36/%2E%73%65%63%75%72%65/%77%77%77%2E%65%62%61%79%2E%63%6F%6D/",
     "http://168.188.99.26/.secure/www.ebay.com/"),
    ("http://195.127.0.11/uploads/%20%20%20%20/.verify/.eBaysecure=updateuserdataxplimnbqmn-xplmvalidateinfoswqpcmlx=hgplmcx/",
     "http://195.127.0.11/uploads/%20%20%20%20/.verify/.eBaysecure=updateuserdataxplimnbqmn-xplmvalidateinfoswqpcmlx=hgplmcx/"),
    ("http://host%23.com/%257Ea%2521b%2540c%2523d%2524e%25f%255E00%252611%252A22%252833%252944_55%252B",
     "http://host%23.com/~a!b@c%23d$e%25f^00&11*22(33)44_55+"),
    ("http://3279880203/blah", "http://195.127.0.11/blah"),
    ("http://www.google.com/blah/..", "http://www.google.com/"),
    ("www.google.com/", "http://www.google.com/"),
    ("www.google.com", "http://www.google.com/"),
    ("http://www.evil.com/blah#frag", "http://www.evil.com/blah"),
    ("http://www.GOOgle.com/", "http://www.google.com/"),
    ("http://www.google.com.../", "http://www.google.com/"),
    ("http://www.google.com/foo\tbar\rbaz\n2", "http://www.google.com/foobarbaz2"),
    ("http://www.google.com/q?", "http://www.google.com/q?"),
    ("http://www.google.com/q?r?", "http://www.google.com/q?r?"),
    ("http://www.google.com/q?r?s", "http://www.google.com/q?r?s"),
    ("http://evil.com/foo#bar#baz", "http://evil.com/foo"),
    ("http://evil.com/foo;", "http://evil.com/foo;"),
    ("http://evil.com/foo?bar;", "http://evil.com/foo?bar;"),
    (b"http://\x01\x80.com/", "http://%01%80.com/"),
    ("http://notrailingslash.com", "http://notrailingslash.com/"),
    ("http://www.gotaport.com:1234/", "http://www.gotaport.com/"),
    ("  http://www.google.com/  ", "http://www.google.com/"),
    ("http:// leadingspace.com/", "http://%20leadingspace.com/"),
    ("http://%20leadingspace.com/", "http://%20leadingspace.com/"),
    ("%20leadingspace.com/", "http://%20leadingspace.com/"),
    ("https://www.securesite.com/", "https://www.securesite.com/"),
    ("http://host.com/ab%23cd", "http://host.com/ab%23cd"),
    ("http://host.com//twoslashes?more//slashes", "http://host.com/twoslashes?more//slashes"),
]


@pytest.mark.parametrize("url, expected", GOOGLE_CANONICALIZATION_VECTORS)
def test_canonicalization_matches_every_google_vector(url, expected):
    assert canonicalize(url) == expected


@pytest.mark.parametrize("url, expected", [
    ("http://a.b.c/1/2.html?param=1", [
        "a.b.c/1/2.html?param=1", "a.b.c/1/2.html", "a.b.c/", "a.b.c/1/",
        "b.c/1/2.html?param=1", "b.c/1/2.html", "b.c/", "b.c/1/",
    ]),
    ("http://a.b.c.d.e.f.g/1.html", [
        "a.b.c.d.e.f.g/1.html", "a.b.c.d.e.f.g/", "c.d.e.f.g/1.html", "c.d.e.f.g/",
        "d.e.f.g/1.html", "d.e.f.g/", "e.f.g/1.html", "e.f.g/", "f.g/1.html", "f.g/",
    ]),
    ("http://1.2.3.4/1/", ["1.2.3.4/1/", "1.2.3.4/"]),
])
def test_expressions_match_google_examples(url, expected):
    assert url_expressions(canonicalize(url)) == expected


def test_expressions_never_exceed_thirty():
    url = "http://a.b.c.d.e.f.g/1/2/3/4/5/6/page.html?x=1"
    assert len(url_expressions(canonicalize(url))) == 30


def test_full_hash_matches_google_vectors():
    assert full_hash("a.example.com/").hex() == "291bc5421f1cd54d99afcc55d166e2b9fe42447025895bf09dd41b2110a687dc"
    assert full_hash("b.example.com/").hex() == "1d32c5084a360e58f1b87109637a6810acad97a861a7769e8f1841410d2a960c"
    assert full_hash("y.example.com/")[:4].hex() == "f7a502e5"


def test_other_ip_spellings_and_no_host():
    assert canonicalize("http://0xC37F000B/") == "http://195.127.0.11/"
    assert canonicalize("http://0303.0177.0.013/") == "http://195.127.0.11/"
    assert canonicalize("http://195.127.11/") == "http://195.127.0.11/"
    assert canonicalize("http://256.1.1.1/") == "http://256.1.1.1/"   # เกินช่วง ไม่ใช่ IP ใช้ตามเดิม
    assert canonicalize("http://user:pw@Example.com:8080/a") == "http://example.com/a"
    assert canonicalize("http:///nohost") is None
    assert canonicalize("http://[::1]/") is None


# ---------- ตัวเรียก API (ใช้ fetch ปลอม ไม่ออกอินเทอร์เน็ต) ----------
def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class FakeGoogle:
    """จำลอง hashes.search: เก็บรายการค่าแฮชอันตราย ตอบเฉพาะค่าที่ขึ้นต้นด้วย prefix ที่ถูกถาม"""

    def __init__(self, listed: dict[str, list[dict]] | None = None, cache="300s"):
        self.listed = {full_hash(expr): details for expr, details in (listed or {}).items()}
        self.cache = cache
        self.requests: list[list[bytes]] = []
        self.fail = False

    def __call__(self, prefixes, timeout):
        if self.fail:
            raise SafeBrowsingUnavailable("URLError")
        self.requests.append(list(prefixes))
        hits = [{"fullHash": _b64(d), "fullHashDetails": det}
                for d, det in self.listed.items() if d[:4] in set(prefixes)]
        return {"fullHashes": hits, "cacheDuration": self.cache}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


PHISHING = [{"threatType": "SOCIAL_ENGINEERING"}]


def _client(google, clock=None, **kwargs):
    return SafeBrowsingClient("test-key", fetch=google, clock=clock or Clock(), **kwargs)


def test_listed_link_is_reported_with_its_host_and_threat_type():
    google = FakeGoogle({"evil.example/": PHISHING})
    matches = _client(google).check(["https://login.evil.example/verify?u=1", "https://docs.example.org/a"])
    assert [(m.host, m.threat_type) for m in matches] == [("login.evil.example", "SOCIAL_ENGINEERING")]


def test_only_four_byte_prefixes_are_sent_never_the_url():
    google = FakeGoogle()
    _client(google).check(["https://login.evil.example/verify?u=1"])
    sent = [p for request in google.requests for p in request]
    assert sent and all(isinstance(p, bytes) and len(p) == 4 for p in sent)
    assert len(sent) == len(set(sent)) <= 30


def test_canary_frame_only_unknown_and_unrequested_types_are_ignored():
    google = FakeGoogle({
        "a.example/": [{"threatType": "SOCIAL_ENGINEERING", "attributes": ["CANARY"]}],
        "b.example/": [{"threatType": "SOCIAL_ENGINEERING", "attributes": ["FRAME_ONLY"]}],
        "c.example/": [{"threatType": "SOMETHING_NEW"}],
        "d.example/": [{"threatType": "UNWANTED_SOFTWARE"}],
    })
    urls = ["http://a.example/", "http://b.example/", "http://c.example/", "http://d.example/"]
    assert _client(google).check(urls) == []


def test_results_are_cached_including_misses_but_not_past_thirty_minutes():
    clock = Clock()
    google = FakeGoogle({"evil.example/": PHISHING}, cache="86400s")
    client = _client(google, clock)
    urls = ["http://evil.example/", "http://fine.example/"]
    assert len(client.check(urls)) == 1
    assert len(client.check(urls)) == 1
    assert len(google.requests) == 1, "ผลทั้งที่พบและไม่พบต้องถูกเก็บ ไม่ถามซ้ำ"
    clock.now += MAX_CACHE_SECONDS + 1
    assert len(client.check(urls)) == 1
    assert len(google.requests) == 2, "แม้ Google ให้เก็บ 1 วัน ต้องถามใหม่หลัง 30 นาที"


def test_failure_raises_instead_of_reporting_safe():
    google = FakeGoogle()
    google.fail = True
    with pytest.raises(SafeBrowsingUnavailable):
        _client(google).check(["http://evil.example/"])


def test_no_request_when_there_is_nothing_to_check():
    google = FakeGoogle()
    assert _client(google).check(["", "http:///nohost"]) == []
    assert google.requests == []


def test_parse_response_accepts_both_base64_alphabets_and_bad_values():
    digest = full_hash("evil.example/")
    urlsafe = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    duration, entries = parse_response({
        "fullHashes": [
            {"fullHash": urlsafe, "fullHashDetails": [{"threatType": "MALWARE"}]},
            {"fullHash": "not base64!", "fullHashDetails": [{"threatType": "MALWARE"}]},
        ],
        "cacheDuration": "3.5s",
    })
    assert duration == 3.5
    assert entries == [(digest, "MALWARE")]
    assert parse_response({}) == (0.0, [])


# ---------- รวมเข้ากับ /analyze ----------
NORMAL = {"subject": "Meeting", "body_content": "Hi team, attaching the minutes from today's meeting. See you on Friday."}
LISTED = "https://login.evil.example/verify"


@pytest.fixture()
def use_google(client):
    """แทนตัวตรวจจริงด้วย FakeGoogle ที่มี evil.example อยู่ในรายการฟิชชิง"""
    from app.main import app
    from app.services.safe_browsing import get_safe_browsing

    google = FakeGoogle({"evil.example/": PHISHING})
    app.dependency_overrides[get_safe_browsing] = lambda: _client(google)
    yield google
    app.dependency_overrides.pop(get_safe_browsing, None)


def test_listed_link_makes_a_safe_email_dangerous_without_touching_model_output(client, use_google):
    plain = client.post("/api/v1/analyze", json=NORMAL).json()
    res = client.post("/api/v1/analyze", json=dict(NORMAL, links=[{"text": "minutes", "href": LISTED}])).json()
    assert plain["risk_level"] == "safe"
    assert res["risk_level"] == "dangerous"
    assert res["risk_score"] == plain["risk_score"]
    assert res["is_phishing"] is False and res["classification"] == "legitimate"
    assert res["indicators"][0] == {"category": "safe_browsing_match", "phrases": ["login.evil.example"]}
    assert not [h for h in res["highlights"] if h["reason"].startswith("safe_browsing")]


def test_unlisted_links_change_nothing(client, use_google):
    plain = client.post("/api/v1/analyze", json=NORMAL).json()
    url = "https://docs.example.org/minutes"
    res = client.post("/api/v1/analyze", json=dict(NORMAL, links=[{"text": "minutes", "href": url}])).json()
    assert res["risk_level"] == plain["risk_level"] == "safe"
    assert not [i for i in res["indicators"] if i["category"].startswith("safe_browsing")]


def test_trusted_sender_cannot_lower_a_listed_link(client, use_google):
    body = dict(NORMAL, sender="it@evil.example", trusted_sender=True, links=[{"text": "minutes", "href": LISTED}])
    res = client.post("/api/v1/analyze", json=body).json()
    assert res["risk_level"] == "dangerous"
    categories = [i["category"] for i in res["indicators"]]
    assert "trusted_sender" not in categories
    assert {"category": "trusted_sender_not_applied", "phrases": ["login.evil.example"]} in res["indicators"]


def test_google_unreachable_keeps_the_old_result_and_says_so(client, use_google):
    use_google.fail = True
    plain = dict(NORMAL, links=[{"text": "minutes", "href": LISTED}])
    res = client.post("/api/v1/analyze", json=plain).json()
    assert res["risk_level"] == "safe"
    assert res["indicators"][-1] == {"category": "safe_browsing_unavailable", "phrases": []}


def test_without_api_key_nothing_is_sent(client, monkeypatch):
    from app.config import settings
    from app.services import safe_browsing

    monkeypatch.setattr(settings, "safe_browsing_api_key", "")
    monkeypatch.setattr(safe_browsing, "_client", None)
    assert safe_browsing.get_safe_browsing() is None
    res = client.post("/api/v1/analyze", json=dict(NORMAL, links=[{"text": "minutes", "href": LISTED}])).json()
    assert res["risk_level"] == "safe"
    assert not [i for i in res["indicators"] if i["category"].startswith("safe_browsing")]
    assert client.get("/api/v1/health").json()["safe_browsing"] == "disabled"


# ---------- คำขอ HTTP จริงที่ส่งออกไป และการถอด protobuf (จำลอง urlopen ไม่ออกอินเทอร์เน็ต) ----------
# Google ตอบ hashes.search เป็น protobuf เท่านั้น ขอเจสันแล้วได้ 400 "Unsupported Output Format" (ทดสอบจริง 2026-11-29)
from app.services.safe_browsing import decode_search_hashes_response


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte, n = n & 0x7F, n >> 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field(number: int, payload: bytes) -> bytes:
    return _varint(number << 3 | 2) + _varint(len(payload)) + payload


def _proto_response(hashes: list[tuple[bytes, list[tuple[int, list[int]]]]], seconds: int) -> bytes:
    """ประกอบ SearchHashesResponse ตามหมายเลขฟิลด์ใน safebrowsing.proto (attributes แบบ packed)"""
    body = b""
    for digest, details in hashes:
        inner = _field(1, digest)
        for threat, attrs in details:
            detail = _varint(1 << 3) + _varint(threat)
            if attrs:
                detail += _field(2, b"".join(_varint(a) for a in attrs))
            inner += _field(2, detail)
        body += _field(1, inner)
    return body + _field(2, _varint(1 << 3) + _varint(seconds))


class _FakeResponse:
    def __init__(self, body: bytes, content_type: str):
        self._body, self.headers = body, {"Content-Type": content_type}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_decode_matches_the_shape_google_actually_sent():
    """ผลจริงของหน้าทดสอบฟิชชิงของ Google ยาว 45 ไบต์: ค่าแฮชเต็ม 1 ค่า ประเภทภัย 1 ค่า อายุ 300 วินาที"""
    digest = full_hash("testsafebrowsing.appspot.com/s/phishing.html")
    body = _proto_response([(digest, [(2, [])])], 300)
    assert len(body) == 45
    assert parse_response(decode_search_hashes_response(body)) == (300.0, [(digest, "SOCIAL_ENGINEERING")])


def test_decode_drops_details_with_attributes_or_unknown_types():
    a, b, c = full_hash("a.example/"), full_hash("b.example/"), full_hash("c.example/")
    body = _proto_response([(a, [(1, [])]), (b, [(2, [1])]), (c, [(9, [])])], 60)
    assert parse_response(decode_search_hashes_response(body)) == (60.0, [(a, "MALWARE")])
    assert decode_search_hashes_response(b"") == {"fullHashes": []}


def test_http_request_sends_only_prefixes_and_reads_protobuf(monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    listed = full_hash("evil.example/")
    sent = {}

    def fake_urlopen(request, timeout):
        sent["url"], sent["method"] = request.full_url, request.get_method()
        return _FakeResponse(_proto_response([(listed, [(2, [])])], 300), "application/x-protobuf")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    matches = SafeBrowsingClient("test-key").check(["https://login.evil.example/verify"])
    assert [(m.host, m.threat_type) for m in matches] == [("login.evil.example", "SOCIAL_ENGINEERING")]
    query = parse_qs(urlsplit(sent["url"]).query)
    assert sent["method"] == "GET" and query["key"] == ["test-key"] and "alt" not in query
    assert all(len(base64.urlsafe_b64decode(p + "==")) == 4 for p in query["hashPrefixes"])
    assert "evil" not in sent["url"], "ห้ามส่ง URL ของอีเมลไปให้ Google"


@pytest.mark.parametrize("body, content_type", [
    (b"<html>error</html>", "text/html"),
    (b"\x0a\x80", "application/x-protobuf"),   # ตัดกลางฟิลด์
])
def test_unreadable_reply_counts_as_unavailable(monkeypatch, body, content_type):
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: _FakeResponse(body, content_type))
    with pytest.raises(SafeBrowsingUnavailable):
        SafeBrowsingClient("test-key").check(["https://login.evil.example/verify"])
