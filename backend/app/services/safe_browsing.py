"""
ตรวจลิงก์ในอีเมลกับ Google Safe Browsing API v5 (hashes.search) — decisions.md ข้อ 27

ไม่ส่ง URL ไปหา Google ส่งเฉพาะ 4 ไบต์แรกของค่า SHA-256 ของ "นิพจน์" ที่สร้างจากลิงก์
Google ตอบค่าแฮชเต็มของรายการอันตรายทุกตัวที่ขึ้นต้นด้วย 4 ไบต์นั้น แล้วระบบเทียบค่าแฮชเต็มเองในเครื่อง
Google จึงไม่รู้ว่าอีเมลมีลิงก์อะไร (v4 Lookup API ที่ส่ง URL ตรง ๆ ถูกประกาศเลิกใช้แล้ว
ส่วน v5 urls.search ที่ส่ง URL ตรง ๆ ยังเป็นรุ่น alpha)

กติกาจากเอกสารของ Google ที่โค้ดนี้ทำตาม
  - แปลง URL เป็นรูปมาตรฐานและสร้างนิพจน์ host/path ตาม developers.google.com/safe-browsing/v4/urls-hashing
  - เก็บผลไว้ตาม cacheDuration ทั้งกรณีที่พบและไม่พบ (hashes.search บังคับ)
  - ข้อตกลงการใช้งานห้ามเตือนว่าอันตรายถ้าข้อมูลจาก Google เก่ากว่า 30 นาที จึงเก็บผลไม่เกิน 30 นาที
  - ไม่นับ FullHashDetail ที่มี attribute ใดเลย: CANARY ห้ามใช้เตือน FRAME_ONLY ใช้ได้เฉพาะเฟรม
    (ลิงก์ในอีเมลเปิดเป็นหน้าเต็ม) และค่าที่ไม่รู้จักต้องทิ้งทั้ง detail
  - ใช้ได้เฉพาะงานที่ไม่ใช่เชิงพาณิชย์ ผู้ใช้ต้องเห็นข้อความ "Advisory provided by Google" ตอนเตือน (ฝั่งส่วนขยาย)

ไม่บันทึก URL หรือค่าแฮชลง log และไม่เก็บลงฐานข้อมูล ค่าแฮชอยู่ในหน่วยความจำของโปรเซสเท่านั้น
"""
from __future__ import annotations

import base64
import hashlib
import json
import posixpath
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Iterable

from app.config import settings

ENDPOINT = "https://safebrowsing.googleapis.com/v5/hashes:search"
# Google รับได้ไม่เกิน 1,000 ค่าต่อคำขอ แต่ส่งผ่าน query string แบบ GET จึงแบ่งย่อยให้ URL ไม่ยาวเกินไป
PREFIXES_PER_REQUEST = 200
MAX_CACHE_SECONDS = 30 * 60
KNOWN_THREAT_TYPES = frozenset({"MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"})

# หมวดสัญญาณที่ PhishingAnalyzer ใส่จากโมดูลนี้ (ข้อความอธิบายอยู่ใน extension/i18n.js)
MATCH_CATEGORY = "safe_browsing_match"
UNAVAILABLE_CATEGORY = "safe_browsing_unavailable"
SAFE_BROWSING_CATEGORIES = frozenset({MATCH_CATEGORY, UNAVAILABLE_CATEGORY})

_SCHEME = re.compile(rb"^[a-zA-Z][a-zA-Z0-9+.-]*://")
# ข้อ 7 ของการแปลงรูป: escape อักขระที่ <= 32, >= 127, "#" และ "%" ที่เหลือคงไว้
_SAFE_BYTES = bytes(b for b in range(33, 127) if b not in (ord("#"), ord("%")))
_HEX = re.compile(r"0[xX][0-9a-fA-F]*")
_OCT = re.compile(r"0[0-7]*")
_DEC = re.compile(r"[1-9][0-9]*")


class SafeBrowsingUnavailable(RuntimeError):
    """ติดต่อ Google ไม่ได้ หมดเวลา หรือได้คำตอบที่อ่านไม่ออก"""


@dataclass(frozen=True)
class SafeBrowsingMatch:
    url: str
    host: str
    threat_type: str


# ---------- แปลง URL เป็นรูปมาตรฐาน ----------
def _escape(data: bytes) -> str:
    return urllib.parse.quote_from_bytes(data, safe=_SAFE_BYTES)


def _unescape(data: bytes) -> bytes:
    """ถอด percent-escape ซ้ำจนไม่เหลือ (ทุกรอบที่เปลี่ยนจะสั้นลง จึงจบเสมอ)"""
    while True:
        out = urllib.parse.unquote_to_bytes(data)
        if out == data:
            return out
        data = out


def _parse_ipv4(host: str) -> str | None:
    """
    แปลงทุกรูปแบบของ IPv4 ที่ถูกต้องเป็นเลขฐานสิบ 4 ชุด ตามกติกาของ inet_aton:
    ฐานสิบหก (0x..) ฐานแปด (ขึ้นต้นด้วย 0) และแบบน้อยกว่า 4 ชุดที่ชุดสุดท้ายกินไบต์ที่เหลือ
    เช่น 3279880203 -> 195.127.0.11 ไม่ใช่ IP คืน None
    """
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return None
    values = []
    for part in parts:
        if _HEX.fullmatch(part):
            values.append(int(part[2:] or "0", 16))
        elif _OCT.fullmatch(part):
            values.append(int(part, 8))
        elif _DEC.fullmatch(part):
            values.append(int(part))
        else:
            return None
    *leading, last = values
    if any(v > 255 for v in leading) or last >= 256 ** (4 - len(leading)):
        return None
    number = last
    for i, v in enumerate(leading):
        number += v << (8 * (3 - i))
    return ".".join(str((number >> shift) & 0xFF) for shift in (24, 16, 8, 0))


def _canonical_host(hostname: str) -> bytes | None:
    host = _unescape(hostname.encode("ascii")).strip(b".")
    host = re.sub(rb"\.{2,}", b".", host)
    try:
        text = host.decode("ascii")
    except UnicodeDecodeError:
        # ชื่อโดเมนภาษาอื่น (IDN) ต้องแปลงเป็น punycode ถ้าแปลงไม่ได้ก็ใช้ไบต์เดิม
        try:
            text = host.decode("utf-8").encode("idna").decode("ascii")
        except (UnicodeError, ValueError):
            text = None
    if text is not None:
        ip = _parse_ipv4(text)
        host = (ip or text).encode("ascii")
    host = host.lower()
    return host or None


def _canonical_path(path: str) -> bytes:
    raw = re.sub(rb"/{2,}", b"/", _unescape(path.encode("ascii")) or b"/")
    is_directory = raw.endswith((b"/", b"/.", b"/.."))
    normalized = posixpath.normpath(raw)
    if not normalized.startswith(b"/"):
        normalized = b"/" + normalized
    if is_directory and not normalized.endswith(b"/"):
        normalized += b"/"
    return normalized


def canonicalize(url: str | bytes) -> str | None:
    """
    แปลง URL เป็นรูปมาตรฐานของ Safe Browsing (ตัด scheme ออกทีหลังตอนสร้างนิพจน์)
    ไม่มี scheme ถือเป็น http ตัดพอร์ต ชื่อผู้ใช้/รหัสผ่าน และ fragment ทิ้ง คืน None ถ้าไม่มีชื่อโฮสต์
    """
    data = url.encode("utf-8") if isinstance(url, str) else bytes(url)
    data = data.strip().replace(b"\t", b"").replace(b"\r", b"").replace(b"\n", b"")
    data = data.split(b"#", 1)[0]
    if not _SCHEME.match(data):
        data = b"http://" + data
    escaped = _escape(_unescape(data))
    try:
        parts = urllib.parse.urlsplit(escaped)
        hostname = parts.hostname
    except ValueError:
        return None
    if not hostname or ":" in hostname:  # ไม่มีโฮสต์ หรือเป็น IPv6 ซึ่งกติกาของ Google ไม่ได้ครอบคลุม
        return None
    host = _canonical_host(hostname)
    if host is None:
        return None
    canonical = f"{parts.scheme.lower()}://{_escape(host)}{_escape(_canonical_path(parts.path))}"
    if "?" in escaped:
        canonical += f"?{parts.query}"
    return canonical


def url_expressions(canonical: str) -> list[str]:
    """
    นิพจน์ host-suffix/path-prefix ไม่เกิน 30 แบบ (โฮสต์ 5 x พาธ 6)
    โฮสต์: ชื่อเต็ม + ตัดส่วนหน้าออกทีละส่วนจาก 5 ส่วนท้าย (ไม่ใช้ TLD เดี่ยว ไม่ทำกับ IP)
    พาธ: พาธเต็มพร้อม query, พาธเต็มไม่มี query, แล้วไล่จาก "/" เพิ่มทีละโฟลเดอร์ รวมไม่เกิน 4 แบบ
    """
    parts = urllib.parse.urlsplit(canonical)
    host, path = parts.netloc, parts.path or "/"
    hosts = [host]
    if _parse_ipv4(host) is None:
        labels = host.split(".")
        for i in range(max(len(labels) - 5, 1), len(labels) - 1):
            hosts.append(".".join(labels[i:]))
    paths = []
    if "?" in canonical:
        paths.append(f"{path}?{parts.query}")
    paths.append(path)
    prefix = "/"
    paths.append(prefix)
    for folder in path.split("/")[1:-1][:3]:
        prefix += f"{folder}/"
        paths.append(prefix)
    return [h + p for h in dict.fromkeys(hosts) for p in dict.fromkeys(paths)]


def full_hash(expression: str) -> bytes:
    return hashlib.sha256(expression.encode("ascii")).digest()


# ---------- เรียก API และเก็บผล ----------
def _parse_duration(value) -> float:
    """protobuf Duration เช่น "300s" หรือ "3.5s" อ่านไม่ออก = 0 (ไม่เก็บ)"""
    if isinstance(value, str) and value.endswith("s"):
        try:
            return max(float(value[:-1]), 0.0)
        except ValueError:
            return 0.0
    return 0.0


def _b64decode(value: str) -> bytes:
    """รับได้ทั้ง base64 แบบมาตรฐานและแบบ URL-safe มีหรือไม่มี padding ก็ได้"""
    try:
        text = value.replace("-", "+").replace("_", "/")
        return base64.b64decode(text + "=" * (-len(text) % 4), validate=True)
    except (ValueError, TypeError):
        return b""


# ---------- ถอด protobuf ของ SearchHashesResponse (ไม่เพิ่ม dependency) ----------
# หมายเลขฟิลด์และค่า enum จาก googleapis/google/security/safebrowsing/v5/safebrowsing.proto
#   SearchHashesResponse { repeated FullHash full_hashes = 1; Duration cache_duration = 2; }
#   FullHash { bytes full_hash = 1; repeated FullHashDetail full_hash_details = 2; }
#   FullHashDetail { ThreatType threat_type = 1; repeated ThreatAttribute attributes = 2; }
#   Duration { int64 seconds = 1; int32 nanos = 2; }
_THREAT_TYPE_NAMES = {1: "MALWARE", 2: "SOCIAL_ENGINEERING", 3: "UNWANTED_SOFTWARE", 4: "POTENTIALLY_HARMFUL_APPLICATION"}
_ATTRIBUTE_NAMES = {1: "CANARY", 2: "FRAME_ONLY"}


def _varint(buf: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if pos >= len(buf) or shift > 63:
            raise ValueError("truncated varint")
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def _fields(buf: bytes):
    """(หมายเลขฟิลด์, wire type, ค่า) ทีละฟิลด์ ค่าเป็น int สำหรับ varint และ bytes สำหรับ length-delimited"""
    pos = 0
    while pos < len(buf):
        key, pos = _varint(buf, pos)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(buf, pos)
        elif wire == 2:
            size, pos = _varint(buf, pos)
            if pos + size > len(buf):
                raise ValueError("truncated field")
            value, pos = buf[pos:pos + size], pos + size
        elif wire in (1, 5):
            width = 8 if wire == 1 else 4
            if pos + width > len(buf):
                raise ValueError("truncated field")
            value, pos = None, pos + width
        else:
            raise ValueError(f"unsupported wire type {wire}")
        yield number, wire, value


def _enum_values(wire: int, value) -> list[int]:
    """ฟิลด์ enum แบบ repeated ใน proto3 ถูกอัดรวม (packed) เป็นก้อนเดียว แต่ต้องรับแบบแยกทีละค่าได้ด้วย"""
    if wire == 0:
        return [value]
    out, pos = [], 0
    while pos < len(value):
        item, pos = _varint(value, pos)
        out.append(item)
    return out


def decode_search_hashes_response(body: bytes) -> dict:
    """แปลง protobuf เป็นรูปเจสันตามเอกสาร ค่า enum ที่ไม่รู้จักได้ชื่อ UNKNOWN_x ซึ่ง parse_response จะทิ้งเอง"""
    full_hashes, seconds, nanos = [], 0, 0
    for number, wire, value in _fields(body):
        if number == 1 and wire == 2:
            digest, details = b"", []
            for f_number, f_wire, f_value in _fields(value):
                if f_number == 1 and f_wire == 2:
                    digest = f_value
                elif f_number == 2 and f_wire == 2:
                    threat, attributes = 0, []
                    for d_number, d_wire, d_value in _fields(f_value):
                        if d_number == 1 and d_wire == 0:
                            threat = d_value
                        elif d_number == 2:
                            attributes += _enum_values(d_wire, d_value)
                    details.append({
                        "threatType": _THREAT_TYPE_NAMES.get(threat, f"UNKNOWN_{threat}"),
                        "attributes": [_ATTRIBUTE_NAMES.get(a, f"UNKNOWN_{a}") for a in attributes],
                    })
            full_hashes.append({"fullHash": base64.b64encode(digest).decode("ascii"), "fullHashDetails": details})
        elif number == 2 and wire == 2:
            for d_number, d_wire, d_value in _fields(value):
                if d_number == 1 and d_wire == 0:
                    seconds = d_value
                elif d_number == 2 and d_wire == 0:
                    nanos = d_value
    payload: dict = {"fullHashes": full_hashes}
    if seconds or nanos:
        payload["cacheDuration"] = f"{seconds + nanos / 1e9}s"
    return payload


def parse_response(payload: dict) -> tuple[float, list[tuple[bytes, str]]]:
    """คืน (อายุของผลเป็นวินาที, [(ค่าแฮชเต็ม 32 ไบต์, ประเภทภัย)])"""
    entries: list[tuple[bytes, str]] = []
    for item in payload.get("fullHashes") or []:
        digest = _b64decode(item.get("fullHash", ""))
        if len(digest) != 32:
            continue
        for detail in item.get("fullHashDetails") or []:
            threat_type = detail.get("threatType")
            if threat_type not in KNOWN_THREAT_TYPES or detail.get("attributes"):
                continue
            entries.append((digest, threat_type))
    return _parse_duration(payload.get("cacheDuration")), entries


class SafeBrowsingClient:
    def __init__(
        self,
        api_key: str,
        *,
        threat_types: Iterable[str] = ("SOCIAL_ENGINEERING", "MALWARE"),
        timeout: float = 1.5,
        max_urls: int = 30,
        fetch: Callable[[list[bytes], float], dict] | None = None,
        clock: Callable[[], float] = time.monotonic,
        max_cache_entries: int = 50_000,
    ):
        self.api_key = api_key
        self.threat_types = frozenset(t.strip() for t in threat_types if t.strip())
        self.timeout = timeout
        self.max_urls = max_urls
        self._fetch = fetch or self._http_get
        self._clock = clock
        self._max_cache_entries = max_cache_entries
        # 4 ไบต์แรก -> (เวลาหมดอายุ, ((ค่าแฮชเต็ม, ประเภทภัย), ...))
        self._cache: dict[bytes, tuple[float, tuple[tuple[bytes, str], ...]]] = {}
        self._lock = threading.Lock()

    def check(self, urls: Iterable[str]) -> list[SafeBrowsingMatch]:
        """
        ลิงก์ที่อยู่ในรายการอันตรายของ Google ([] = ตรวจแล้วไม่พบ)
        โยน SafeBrowsingUnavailable ถ้าตรวจไม่สำเร็จ ผู้เรียกต้องไม่ถือว่าปลอดภัย
        """
        targets = []
        for url in dict.fromkeys(urls):
            if len(targets) >= self.max_urls:
                break
            canonical = canonicalize(url)
            if canonical:
                host = urllib.parse.urlsplit(canonical).netloc
                targets.append((url, host, {full_hash(e) for e in url_expressions(canonical)}))
        if not targets:
            return []

        prefixes = {digest[:4] for _, _, hashes in targets for digest in hashes}
        known = self._lookup(prefixes)

        matches = []
        for url, host, hashes in targets:
            found = sorted({t for digest in hashes for t in known.get(digest, ()) if t in self.threat_types})
            if found:
                matches.append(SafeBrowsingMatch(url=url, host=host, threat_type=found[0]))
        return matches

    def _lookup(self, prefixes: set[bytes]) -> dict[bytes, set[str]]:
        now = self._clock()
        known: dict[bytes, set[str]] = {}
        missing = []
        with self._lock:
            for prefix in prefixes:
                cached = self._cache.get(prefix)
                if cached and cached[0] > now:
                    for digest, threat in cached[1]:
                        known.setdefault(digest, set()).add(threat)
                else:
                    missing.append(prefix)

        deadline = now + self.timeout
        missing.sort()
        for start in range(0, len(missing), PREFIXES_PER_REQUEST):
            chunk = missing[start:start + PREFIXES_PER_REQUEST]
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise SafeBrowsingUnavailable("timeout")
            duration, entries = parse_response(self._fetch(chunk, remaining))
            for digest, threat in entries:
                known.setdefault(digest, set()).add(threat)
            self._store(chunk, entries, duration)
        return known

    def _store(self, chunk: list[bytes], entries: list[tuple[bytes, str]], duration: float) -> None:
        # อายุของผลใช้กับทุกค่าที่ถามในคำขอนั้น ทั้งที่พบและไม่พบ แต่ไม่เกิน 30 นาทีตามข้อตกลงการใช้งาน
        ttl = min(duration, MAX_CACHE_SECONDS)
        if ttl <= 0:
            return
        expires = self._clock() + ttl
        with self._lock:
            if len(self._cache) + len(chunk) > self._max_cache_entries:
                now = self._clock()
                self._cache = {p: v for p, v in self._cache.items() if v[0] > now}
                if len(self._cache) + len(chunk) > self._max_cache_entries:
                    self._cache.clear()
            for prefix in chunk:
                self._cache[prefix] = (expires, tuple(e for e in entries if e[0].startswith(prefix)))

    def _http_get(self, prefixes: list[bytes], timeout: float) -> dict:
        # hashes.search ตอบเป็น protobuf เท่านั้น: ขอ alt=json แล้ว Google ตอบ 400 "Unsupported Output Format"
        # (ทดสอบกับ Google จริง 2026-11-29) จึงถอด protobuf เองแล้วแปลงเป็นรูปเดียวกับเจสันในเอกสาร
        query = [("key", self.api_key)] + [
            ("hashPrefixes", base64.urlsafe_b64encode(p).rstrip(b"=").decode("ascii")) for p in prefixes
        ]
        request = urllib.request.Request(
            f"{ENDPOINT}?{urllib.parse.urlencode(query)}", headers={"Accept": "application/x-protobuf"}, method="GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_type = response.headers.get("Content-Type", "").lower()
                body = response.read()
            if "protobuf" in content_type:
                return decode_search_hashes_response(body)
            if "json" in content_type:
                return json.loads(body.decode("utf-8") or "{}")
            raise SafeBrowsingUnavailable(f"unexpected content type {content_type.split(';')[0] or 'none'}")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            # ข้อความของ HTTPError มี URL ที่มี API key อยู่ด้วย จึงส่งต่อแค่ชนิดและรหัสสถานะ
            code = getattr(exc, "code", None)
            raise SafeBrowsingUnavailable(f"{type(exc).__name__}{f' {code}' if code else ''}") from None


_client: SafeBrowsingClient | None = None
_client_lock = threading.Lock()


def get_safe_browsing() -> SafeBrowsingClient | None:
    """ตัวตรวจของโปรเซสนี้ (แคชใช้ร่วมกันทุกคำขอ) ไม่ได้ตั้ง SAFE_BROWSING_API_KEY = ปิด คืน None"""
    global _client
    if not settings.safe_browsing_api_key:
        return None
    with _client_lock:
        if _client is None:
            _client = SafeBrowsingClient(
                settings.safe_browsing_api_key,
                threat_types=settings.safe_browsing_threat_types.split(","),
                timeout=settings.safe_browsing_timeout_seconds,
                max_urls=settings.safe_browsing_max_urls,
            )
        return _client
