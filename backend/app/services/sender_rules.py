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


def sender_links_consistent(
    sender_domain: str | None,
    urls: Iterable[str],
    has_reward_offer: bool,
    known: frozenset[str] | None = None,
) -> bool:
    known = known_org_domains() if known is None else known
    if not sender_domain or sender_domain in FREEMAIL or sender_domain in OPEN_PLATFORMS or sender_domain not in known:
        return False
    hosts = [h for h in (_host_of(u) for u in urls) if h]
    if not hosts:
        return False
    domains = [h if _is_ip(h) else registrable_domain(h) for h in hosts]
    if sender_domain not in domains:
        return False
    for host, domain in zip(hosts, domains):
        if _is_ip(host) or host in SHORTENERS or domain in SHORTENERS or host in GOOGLE_DOCS_HOSTS:
            return False
        if not (domain == sender_domain or domain in INTERMEDIARY_DOMAINS or host in INTERMEDIARY_HOSTS):
            return False
    return not has_reward_offer


def shift_log_odds(probability: float, weight: float) -> float:
    """บวกน้ำหนักกับ log-odds ของความน่าจะเป็น (คะแนน 0 คือโมเดลไม่ได้อ่านเนื้อหา จึงคงไว้)"""
    if probability <= 0.0:
        return 0.0
    p = min(probability, 1 - 1e-12)
    log_odds = math.log(p / (1 - p)) + weight
    return 1 / (1 + math.exp(-log_odds))
