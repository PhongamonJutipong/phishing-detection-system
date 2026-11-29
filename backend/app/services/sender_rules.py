"""
กฎลดคะแนน "ผู้ส่งและลิงก์สอดคล้อง" (decisions.md ข้อ 28)

อีเมลปกติที่ถูกเตือนผิดส่วนใหญ่มาจากองค์กรจริง (แจ้งเตือนความปลอดภัย รหัสยืนยัน) ซึ่งโมเดลที่อ่านแค่คำแยกไม่ออก
จากฟิชชิงที่ลอกข้อความมา สิ่งที่ต่างคือ "ใครส่ง และลิงก์พาไปไหน" กฎนี้ลด log-odds ของโมเดลลง 4.0 เมื่อ
  1. ผู้ส่งเป็นโดเมนในรายชื่อองค์กรที่รู้จัก (Tranco 10,000 อันดับแรก ไม่รวมแพลตฟอร์มเปิดและอีเมลฟรี)
  2. มีลิงก์ไปเว็บของผู้ส่งอย่างน้อยหนึ่งอัน และลิงก์อื่นทุกอันเป็นของผู้ส่งหรือลิงก์กลาง (โซเชียล ร้านแอป)
  3. ไม่มีลิงก์ย่อ ลิงก์เลข IP หรือลิงก์ Google Docs และไม่มีคำเสนอผลประโยชน์

วัดก่อนเปิดใช้ (โมเดลหลัก): อีเมลปกติจริงขึ้นแดงผิด 20 -> 17 จาก 72 ฉบับ, ฟิชชิง Nazario ที่จับได้ 703 -> 702
ผู้ส่งที่ปลอมช่อง From เป็นองค์กรจริงจะได้ประโยชน์ก็ต่อเมื่อลิงก์ทุกอันไปเว็บจริงขององค์กร ซึ่งกดไปก็ไม่อันตราย
แต่ไม่กันการหลอกให้โทรหรือโอนเงิน ข้อความในหน้ารายละเอียดจึงเตือนเรื่องนี้ไว้

กฎนี้ไม่แตะ risk_score / is_phishing (ผลของโมเดลล้วน) และ Google Safe Browsing อยู่เหนือกฎนี้เสมอ
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from app.services.link_analyzer import SHORTENERS, _host_of, _is_ip, registrable_domain

CATEGORY = "sender_links_consistent"
WEIGHT = -4.0

KNOWN_ORG_FILE = Path(__file__).resolve().parents[1] / "data" / "known_org_domains.txt"

# อีเมลฟรี: ใครก็สมัครได้ ชื่อโดเมนไม่ได้บอกว่าผู้ส่งเป็นใคร
FREEMAIL = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.th", "hotmail.com", "hotmail.co.th", "outlook.com",
    "live.com", "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com",
    "mail.com", "zoho.com", "yandex.com",
})
# แพลตฟอร์มเปิด: ใครก็สร้างหน้าเว็บหรือส่งอีเมลผ่านโดเมนเหล่านี้ได้ ผู้โจมตีใช้บ่อย จึงไม่นับเป็นองค์กรที่รู้จัก
OPEN_PLATFORMS = frozenset({
    "google.com", "googleusercontent.com", "sharepoint.com", "onedrive.com", "live.net", "dropbox.com",
    "github.io", "wixsite.com", "weebly.com", "blogspot.com", "firebaseapp.com", "web.app", "netlify.app",
    "vercel.app", "herokuapp.com", "notion.site", "canva.site", "typeform.com", "office.com", "amazonaws.com",
    "azurewebsites.net", "pages.dev", "workers.dev", "glitch.me", "forms.gle", "cloudflare.com", "github.com",
    "medium.com", "wordpress.com", "tumblr.com", "jotform.com",
})
# ลิงก์กลางที่องค์กรจริงใส่ท้ายอีเมลเป็นปกติ
INTERMEDIARY_DOMAINS = frozenset({
    "facebook.com", "fb.com", "instagram.com", "twitter.com", "x.com", "linkedin.com", "youtube.com",
    "tiktok.com", "line.me", "apple.com", "pinterest.com", "discord.com", "discord.gg",
})
INTERMEDIARY_HOSTS = frozenset({"play.google.com"})
GOOGLE_DOCS_HOSTS = frozenset({"docs.google.com", "drive.google.com", "sites.google.com", "forms.gle"})


@lru_cache(maxsize=1)
def known_org_domains() -> frozenset[str]:
    """รายชื่อที่ scripts/build_known_org_list.py สร้างจาก Tranco (ไม่มีไฟล์ = กฎไม่ทำงาน)"""
    if not KNOWN_ORG_FILE.exists():
        return frozenset()
    lines = KNOWN_ORG_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))


def _risky_link(host: str, domain: str) -> bool:
    """ลิงก์ย่อ ลิงก์เลข IP และ Google Docs (ใครก็สร้างได้) ทำให้กฎลดคะแนนทุกข้อไม่ทำงาน"""
    return _is_ip(host) or host in SHORTENERS or domain in SHORTENERS or host in GOOGLE_DOCS_HOSTS


def _hosts_and_domains(urls: Iterable[str]) -> list[tuple[str, str]]:
    hosts = [h for h in (_host_of(u) for u in urls) if h]
    return [(h, h if _is_ip(h) else registrable_domain(h)) for h in hosts]


def sender_links_consistent(
    sender_domain: str | None,
    urls: Iterable[str],
    has_reward_offer: bool,
    known: frozenset[str] | None = None,
) -> bool:
    known = known_org_domains() if known is None else known
    if not sender_domain or sender_domain in FREEMAIL or sender_domain in OPEN_PLATFORMS or sender_domain not in known:
        return False
    links = _hosts_and_domains(urls)
    if not links or sender_domain not in {domain for _, domain in links}:
        return False
    for host, domain in links:
        if _risky_link(host, domain):
            return False
        if not (domain == sender_domain or domain in INTERMEDIARY_DOMAINS or host in INTERMEDIARY_HOSTS):
            return False
    return not has_reward_offer


# ---------- กฎผู้ส่งที่ยืนยันแล้ว (decisions.md ข้อ 29) ----------
# Gmail แสดงเครื่องหมายถูกสีฟ้าเมื่อผู้ส่งผ่าน BIMI ซึ่งต้องมีใบรับรองโลโก้ (VMC/CMC) และ DMARC แบบบังคับ
# โดเมนหน้าตาคล้ายของจริงได้เครื่องหมายนี้ยาก ต่างจาก DMARC อย่างเดียวที่ผ่านได้ด้วยโดเมนของผู้โจมตีเอง (ข้อ 24)
VERIFIED_CATEGORY = "sender_verified"
VERIFIED_WEIGHT = -2.0
# อักขระล่องหน และตัวอักษรกรีก/ซีริลลิกที่หน้าตาเหมือนละติน (อ้างด้วยรหัสอักขระ ไม่ใส่ตัวอักษรภาษาอื่นในโค้ด)
_INVISIBLE = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD, 0x034F, 0x180E})
_LOOKALIKE_RANGES = ((0x0370, 0x03FF), (0x0400, 0x04FF))
_LATIN = re.compile(r"[A-Za-z]")
EVASION_LIMIT = 3


def evasion_traces(text: str) -> int:
    """จำนวนร่องรอยการหลบการตรวจ: อักขระล่องหน + คำที่มีอักษรละตินปนอักษรหน้าตาคล้ายกัน"""
    invisible = sum(1 for ch in text if ord(ch) in _INVISIBLE)
    mixed = sum(
        1 for word in text.split()
        if _LATIN.search(word) and any(lo <= ord(ch) <= hi for ch in word for lo, hi in _LOOKALIKE_RANGES)
    )
    return invisible + mixed


def verified_sender_applies(
    sender_verified: bool, sender_domain: str | None, urls: Iterable[str], text: str, sender: str | None,
) -> bool:
    """เครื่องหมายยืนยันจาก Gmail + ผู้ส่งไม่ใช่แพลตฟอร์มเปิด/อีเมลฟรี + ไม่มีลิงก์เสี่ยง + ไม่มีร่องรอยหลบการตรวจ"""
    if not sender_verified or not sender_domain or sender_domain in FREEMAIL or sender_domain in OPEN_PLATFORMS:
        return False
    if any(_risky_link(host, domain) for host, domain in _hosts_and_domains(urls)):
        return False
    return evasion_traces(text) + evasion_traces(sender or "") < EVASION_LIMIT


def shift_log_odds(probability: float, weight: float) -> float:
    """บวกน้ำหนักกับ log-odds ของความน่าจะเป็น (คะแนน 0 คือโมเดลไม่ได้อ่านเนื้อหา จึงคงไว้)"""
    if probability <= 0.0:
        return 0.0
    p = min(probability, 1 - 1e-12)
    log_odds = math.log(p / (1 - p)) + weight
    return 1 / (1 + math.exp(-log_odds))
