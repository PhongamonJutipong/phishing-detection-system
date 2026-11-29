"""
ตรวจลิงก์ในอีเมล — สัญญาณเสริมจากโมเดล ไม่ได้แทนที่โมเดล

โมเดลอ่านเฉพาะคำ จึงแยกไม่ออกระหว่างอีเมลรีเซ็ตรหัสผ่านจริงกับฉบับปลอมที่ลอกข้อความมาทั้งหมด
สิ่งที่ต่างกันจริงคือลิงก์พาไปที่ไหน ไฟล์นี้ตรวจตรงนั้น

กติกาสำคัญ: **ผลจากไฟล์นี้เพิ่มระดับเตือนได้อย่างเดียว ไม่เคยลด**
ลิงก์ที่ตรงกับโดเมนผู้ส่งไม่ได้แปลว่าปลอดภัย เพราะผู้โจมตีที่จดโดเมนหน้าตาคล้ายของจริง
(เช่น examplebank-secure.com) ส่งอีเมลและวางลิงก์จากโดเมนเดียวกันได้เสมอ
ข้อยกเว้นเดียวคือผู้ส่งที่ผู้ใช้ระบุเองว่าเชื่อถือ ซึ่งตัดสินที่ PhishingAnalyzer ไม่ใช่ที่นี่
(ไฟล์นี้แค่บอกว่าลิงก์ทุกอันอยู่ในโดเมนของผู้ส่งหรือไม่ ดู links_stay_on_sender_domain)

สัญญาณแรง (ยกระดับ "ปลอดภัย" เป็น "มีโอกาสเสี่ยง")
  link_text_mismatch   ข้อความลิงก์แสดงโดเมนหนึ่ง แต่ปลายทางจริงเป็นอีกโดเมน
  ip_address_link      ลิงก์ชี้ไปที่เลข IP แทนชื่อโดเมน
สัญญาณประกอบ (แสดงในรายละเอียดอย่างเดียว เพราะอีเมลปกติก็พบได้บ่อย)
  shortened_link       ลิงก์ย่อ ซ่อนปลายทางจริง
  punycode_link        โดเมนเข้ารหัส punycode — โดเมนภาษาไทยที่ถูกต้องก็เป็นแบบนี้
  link_sender_mismatch ไม่มีลิงก์ใดอยู่ในโดเมนของผู้ส่ง — อีเมลปกติมักส่งลิงก์ผ่านโดเมนติดตามการคลิก

ลิงก์ใช้ตรวจแล้วทิ้ง **ไม่ถูกบันทึกลงฐานข้อมูลและไม่ถูกเขียนลง log**
การตรวจกับ Google Safe Browsing อยู่ที่ safe_browsing.py ไฟล์นี้แค่ส่งรายการปลายทางที่แกะแล้วให้ (LinkReport.urls)
"""
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import tldextract

# แคตตาล็อกโดเมนตามมาตรฐาน Public Suffix List เพื่อหา "โดเมนที่จดทะเบียน" ให้ถูก
# เช่น id.exampleshop.co.th -> exampleshop.co.th (ไม่ใช่ co.th)
#
# suffix_list_urls=() กับ cache_dir=None: ใช้เฉพาะรายการที่ติดมากับแพ็กเกจ
# ไม่ดาวน์โหลดจากอินเทอร์เน็ตและไม่เขียนแคชลงดิสก์ (ค่าเริ่มต้นของ tldextract ทำทั้งสองอย่าง)
def _make_extractor() -> tldextract.TLDExtract:
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None, fallback_to_snapshot=True)


_EXTRACT = _make_extractor()

STRONG_CATEGORIES = frozenset({"link_text_mismatch", "ip_address_link"})
LINK_CATEGORIES = STRONG_CATEGORIES | {"shortened_link", "punycode_link", "link_sender_mismatch"}

# บริการย่อลิงก์ที่พบบ่อย ปลายทางจริงจะไม่ปรากฏจนกว่าจะกด
SHORTENERS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "cutt.ly",
    "rb.gy", "shorturl.at", "tiny.cc", "rebrand.ly", "s.id", "t.ly", "v.gd", "lnkd.in",
})

_MAX_PHRASES = 5
_URL_IN_TEXT = re.compile(r"(?:https?://|www\.)[^\s<>\"'()]+", re.IGNORECASE)
_DOMAIN_TOKEN = re.compile(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![a-z0-9-])", re.IGNORECASE)
_EMAIL_ADDRESS = re.compile(r"[\w.+-]+@((?:[\w-]+\.)+[\w-]+)")


@dataclass
class LinkReport:
    indicators: list[dict] = field(default_factory=list)
    sender_domain: str | None = None
    link_domains: list[str] = field(default_factory=list)
    # ปลายทางจริงของลิงก์ (แกะตัวห่อของ Gmail/Outlook แล้ว) ไม่ซ้ำกัน เรียงตามที่พบ ใช้ตรวจกับ Safe Browsing
    urls: list[str] = field(default_factory=list)

    @property
    def escalate(self) -> bool:
        return any(i["category"] in STRONG_CATEGORIES for i in self.indicators)

    @property
    def links_stay_on_sender_domain(self) -> bool:
        """ลิงก์ทุกอันอยู่ในโดเมนของผู้ส่ง และไม่มีสัญญาณผิดปกติใดเลย (อีเมลที่ไม่มีลิงก์ถือว่าผ่าน)"""
        return (
            self.sender_domain is not None
            and not self.indicators
            and all(d == self.sender_domain for d in self.link_domains)
        )


def registrable_domain(host: str) -> str:
    """โดเมนที่จดทะเบียน ถ้าหาไม่ได้ (IP หรือ suffix ที่ไม่รู้จัก) คืน host เดิม"""
    host = host.lower().rstrip(".")
    ext = _EXTRACT(host)
    if ext.domain and ext.suffix:
        return f"{ext.domain}.{ext.suffix}"
    return host


def _host_of(url: str) -> str:
    if url.lower().startswith("www."):
        url = "http://" + url
    try:
        return (urlsplit(url).hostname or "").rstrip(".").lower()
    except ValueError:
        return ""


def _unwrap(url: str) -> str:
    """
    ผู้ให้บริการอีเมลบางเจ้าห่อลิงก์ด้วยตัวกลางของตัวเอง ต้องแกะออกก่อนจึงจะเห็นปลายทางจริง
    ถ้าไม่แกะ ลิงก์ทุกอันจะดูเหมือนไปที่โดเมนของผู้ให้บริการ แล้วการตรวจทั้งหมดใช้ไม่ได้
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    host = (parts.hostname or "").lower()
    query = parse_qs(parts.query)
    target = None
    if host.endswith("safelinks.protection.outlook.com"):            # Outlook Safe Links
        target = query.get("url")
    elif host in ("www.google.com", "google.com") and parts.path == "/url":  # Gmail redirect
        target = query.get("q") or query.get("url")
    return target[0] if target else url


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _shown_domain(text: str) -> str | None:
    """โดเมนที่ข้อความของลิงก์แสดงให้ผู้ใช้เห็น ถ้าข้อความไม่ได้เป็นโดเมน (เช่น 'กดที่นี่') คืน None"""
    match = _DOMAIN_TOKEN.search(text.strip())
    if not match:
        return None
    candidate = match.group(1).lower()
    ext = _EXTRACT(candidate)
    # ต้องเป็น suffix ที่มีอยู่จริง กันคำอย่าง file.pdf หรือ Node.js ถูกนับเป็นโดเมน
    if not (ext.domain and ext.suffix):
        return None
    return f"{ext.domain}.{ext.suffix}"


def _sender_domain(sender: str | None) -> str | None:
    if not sender:
        return None
    match = _EMAIL_ADDRESS.search(sender)
    return registrable_domain(match.group(1)) if match else None


def _add(found: dict[str, list[str]], category: str, phrase: str) -> None:
    phrases = found.setdefault(category, [])
    if phrase not in phrases and len(phrases) < _MAX_PHRASES:
        phrases.append(phrase)


def analyze_links(sender: str | None, body: str, links: list[tuple[str, str]]) -> LinkReport:
    """
    links: รายการ (ข้อความที่แสดง, URL จริง) จากส่วนขยาย
    body:  ใช้หา URL ที่พิมพ์เป็นข้อความธรรมดา (กรณีส่วนขยายรุ่นเก่าที่ไม่ส่ง links มา)
    """
    targets: list[tuple[str, str]] = []  # (ข้อความ, URL ปลายทางที่แกะแล้ว)
    for text, href in links:
        if href.lower().startswith(("http://", "https://")):
            targets.append((text or "", _unwrap(href)))
    for url in _URL_IN_TEXT.findall(body):
        targets.append(("", _unwrap(url.rstrip(".,;:!?"))))

    found: dict[str, list[str]] = {}
    link_domains: list[str] = []
    for text, url in targets:
        host = _host_of(url)
        if not host:
            continue
        if _is_ip(host):
            _add(found, "ip_address_link", host)
            actual = host
        else:
            actual = registrable_domain(host)
            if host in SHORTENERS or actual in SHORTENERS:
                _add(found, "shortened_link", host)
            if any(label.startswith("xn--") for label in host.split(".")):
                _add(found, "punycode_link", host)
        link_domains.append(actual)

        shown = _shown_domain(text) if text else None
        if shown and shown != actual:
            _add(found, "link_text_mismatch", f"{shown} → {actual}")

    sender_domain = _sender_domain(sender)
    if sender_domain and link_domains and sender_domain not in link_domains:
        for domain in link_domains:
            _add(found, "link_sender_mismatch", domain)

    order = ["link_text_mismatch", "ip_address_link", "shortened_link", "punycode_link", "link_sender_mismatch"]
    return LinkReport(
        [{"category": c, "phrases": found[c]} for c in order if c in found],
        sender_domain=sender_domain,
        link_domains=link_domains,
        urls=list(dict.fromkeys(url for _, url in targets)),
    )
