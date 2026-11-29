"""
Class Config (แผนภาพคลาส รูปที่ 3.2) — ฝั่ง backend

เก็บค่าการตั้งค่าของระบบ อ่านจาก environment / .env และมีเมธอด get_config(key)
สำหรับดึงค่าตามคีย์เพื่อนำไปใช้ในคลาสอื่น
"""
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # protected_namespaces=() ปิด warning ของ pydantic เรื่อง field ขึ้นต้นด้วย "model_" (model_dir เป็นค่าของเราเอง)
    model_config = SettingsConfigDict(env_file=".env", protected_namespaces=())

    # 5433 คือพอร์ตที่คอนเทนเนอร์ PostgreSQL เปิดไว้ฝั่งเครื่อง (ดู docker-compose.yml)
    # ใช้ 127.0.0.1 ไม่ใช่ localhost เพราะบน Windows localhost จะลอง IPv6 ก่อนแล้วถอยมา IPv4
    database_url: str = "postgresql://phishing_user:phishing_pass@127.0.0.1:5433/phishing_db"
    # จำนวน connection ต่อ 1 โปรเซส (ค่าเริ่มต้นของ SQLAlchemy คือ 5 + 10)
    # รวมทุกโปรเซสต้องไม่เกิน max_connections ของ PostgreSQL (ค่าเริ่มต้น 100)
    # เช่น WEB_CONCURRENCY=4 x (10 + 5) = 60
    db_pool_size: int = 10
    db_max_overflow: int = 5

    # โฟลเดอร์โมเดล: แยกตามภาษา ml_model/en/ และ ml_model/th/ (UC-04 ข้อ 9-11)
    model_dir: str = str(Path(__file__).parent.parent / "ml_model")

    # MIN_RISK_THRESHOLD: ความน่าจะเป็น >= ค่านี้ ถือว่าเป็นฟิชชิง (ระดับสีแดง "อันตราย")
    # ใช้เมื่อปิด per_language_threshold หรือเมื่อโมเดลไม่มี decision_threshold ใน model_metadata.json
    min_risk_threshold: float = 0.5
    # ใช้เกณฑ์ "อันตราย" ที่ train.py เลือกให้แต่ละภาษา (decisions.md ข้อ 18) แทน min_risk_threshold
    # ตั้ง false เพื่อกลับไปใช้ 0.5 เท่ากันทุกภาษาตามบทที่ 3
    per_language_threshold: bool = True
    # ความน่าจะเป็น >= ค่านี้ (แต่ต่ำกว่า min_risk_threshold) = ระดับสีเหลือง "มีโอกาสเสี่ยง"
    suspicious_threshold: float = 0.3
    # ภาษาใดมีสัดส่วนตัวอักษรอย่างน้อยเท่านี้ จึงจะส่งให้โมเดลภาษานั้นวิเคราะห์
    min_language_ratio: float = 0.15
    # วิธีเลือกโมเดลภาษา (decisions.md ข้อ 25)
    #   thai_first = มีอักษรไทยถึง min_language_ratio ใช้โมเดลไทย ไม่งั้นใช้โมเดลอังกฤษ (ตรงกับวิธีแบ่งข้อมูลตอนเทรน)
    #   max        = ส่งให้ทุกภาษาที่ถึงเกณฑ์แล้วเลือกคะแนนสูงสุด ตาม UC-04 ข้อ 9–11 เดิม
    language_routing: Literal["thai_first", "max"] = "thai_first"
    # คำเสี่ยงจากโมเดลที่ส่งกลับไปไฮไลต์ (decisions.md ข้อ 23): ไม่เกิน max_highlight_terms คำ
    # และต้องมีน้ำหนักอย่างน้อย highlight_min_ratio เท่าของคำที่หนักที่สุด เดิมไฮไลต์ 15 คำเกือบทุกฉบับ
    # คำท้ายรายการน้ำหนักแทบเป็นศูนย์ (if / no / not) หน้าอีเมลจึงดูเพี้ยนและไม่ช่วยอธิบาย
    # กฎ "ผู้ส่งและลิงก์สอดคล้อง" (decisions.md ข้อ 28): ผู้ส่งเป็นองค์กรที่รู้จักและลิงก์ทุกอันไปเว็บของผู้ส่ง
    # -> ลด log-odds ของโมเดล 4.0 ก่อนตัดสินระดับ ไม่แตะ risk_score/is_phishing
    sender_consistency_rule: bool = True
    # กฎผู้ส่งที่ Gmail ยืนยันแล้ว (decisions.md ข้อ 29): ส่วนขยายเห็นเครื่องหมายถูกสีฟ้าข้างชื่อผู้ส่ง -> ลด log-odds 2.0
    sender_verified_rule: bool = True
    # ===== ตรวจลิงก์กับ Google Safe Browsing v5 (decisions.md ข้อ 27) =====
    # ว่าง = ปิด ส่ง Google เฉพาะ 4 ไบต์แรกของค่าแฮชของลิงก์ ไม่ส่ง URL ใช้ได้เฉพาะงานที่ไม่ใช่เชิงพาณิชย์
    safe_browsing_api_key: str = ""
    # เวลารวมต่ออีเมลหนึ่งฉบับ เกินแล้วถือว่าตรวจไม่สำเร็จ (ไม่ทำให้ผลรอนานเกินเกณฑ์ 2 วินาทีของข้อ 1.4.2)
    safe_browsing_timeout_seconds: float = 1.5
    safe_browsing_threat_types: str = "SOCIAL_ENGINEERING,MALWARE"
    safe_browsing_max_urls: int = 30
    max_highlight_terms: int = 5
    highlight_min_ratio: float = 0.5

    # encryptionKey ของ DatabaseManager (Fernet key แบบ urlsafe base64 32 ไบต์)
    # สร้างด้วย: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    encryption_key: str = ""

    # ===== ความเป็นส่วนตัวของข้อมูล =====
    # ค่าเริ่มต้นทั้งหมดในกลุ่มนี้ตั้งไว้แบบ "ปลอดภัยที่สุดก่อน" (privacy by default)
    # การเปิดใช้งานแต่ละตัวคือการเลือกเก็บข้อมูลส่วนบุคคลเพิ่ม ต้องมีเหตุผลรองรับเสมอ

    # เก็บเนื้อหาอีเมล (เข้ารหัส Fernet) ลงฐานข้อมูลหรือไม่
    store_email_content: bool = False

    # เก็บคำที่ตัดได้ ค่า TF-IDF และเวกเตอร์คุณลักษณะ "รายอีเมล" หรือไม่
    #
    # คำเตือน: ข้อมูลชุดนี้เก็บคำของอีเมลเป็นข้อความธรรมดาผูกกับ email_id
    # ผู้ที่อ่านฐานข้อมูลได้สามารถประกอบเนื้อหาอีเมลกลับได้ แม้ body_encrypted จะเข้ารหัสไว้
    # เปิดเฉพาะตอนเก็บข้อมูลเพื่อทำวิจัยและต้องแจ้งผู้ใช้ให้ทราบ ห้ามเปิดบนระบบจริง
    store_nlp_artifacts: bool = False

    # ลบข้อมูลที่เก่ากว่ากี่วัน (0 = ไม่ลบอัตโนมัติ)
    data_retention_days: int = 90
    # ลบข้อมูลที่หมดอายุซ้ำทุกกี่ชั่วโมงระหว่างที่ระบบรันอยู่ (0 = ลบแค่ตอนเริ่มระบบ)
    # ทุกโปรเซสของ uvicorn ลบเองตามรอบ การลบซ้ำกันไม่เป็นปัญหาเพราะลบเฉพาะแถวที่หมดอายุแล้ว
    purge_interval_hours: float = 24

    # กุญแจสำหรับทำ HMAC ของ body_hash เพื่อไม่ให้ผู้อื่นนำอีเมลที่มีอยู่มาแฮชเทียบ
    # ว่าเคยผ่านระบบหรือไม่ได้ ว่างไว้จะใช้ encryption_key แทน
    hash_pepper: str = ""

    # จำกัดจำนวนคำขอต่อ IP ต่อนาทีสำหรับ POST /analyze (0 = ไม่จำกัด)
    analyze_rate_limit_per_minute: int = 60
    # ขนาดสูงสุดของตาราง rate limit ในหน่วยความจำ กัน memory โตไม่จำกัด
    rate_limit_max_clients: int = 10000

    # ===== เมื่อมี reverse proxy หรือ Cloudflare Tunnel คั่นอยู่ =====
    # ปกติ rate limit หาตัวตนผู้เรียกจาก IP ของคู่สนทนาโดยตรง ถ้ามีตัวคั่น
    # คู่สนทนาจะกลายเป็นตัวคั่นเสมอ ผู้ใช้ทุกคนจึงไปรวมอยู่ในตัวนับถังเดียวกัน
    #
    # ตั้ง trusted_proxies เป็น IP หรือ CIDR ของตัวคั่น (คั่นด้วย comma) แล้วระบบจะอ่าน
    # IP จริงของผู้ใช้จาก header ที่ตั้งใน real_ip_header
    #
    # ว่างไว้ = ไม่เชื่อ header ใดเลย ซึ่งเป็นค่าที่ปลอดภัยและเป็นพฤติกรรมเดิม
    # **ห้ามตั้งกว้างเกินจริง** ถ้าเชื่อ header จากใครก็ได้ ผู้โจมตีจะปลอม header
    # เป็น IP สุ่มทุกคำขอแล้วข้าม rate limit ได้ทั้งหมด
    trusted_proxies: str = ""
    # cloudflared/Cloudflare ส่ง CF-Connecting-IP, nginx/traefik มักส่ง X-Forwarded-For
    real_ip_header: str = "CF-Connecting-IP"

    # Logger
    log_file: str = str(Path(__file__).parent.parent / "logs" / "backend.log")
    log_level: str = "INFO"

    # token สำหรับ endpoint ผู้ดูแลระบบ (reload โมเดล / ดูสถิติ) — ว่าง = ปิด endpoint เหล่านั้น
    admin_token: str = ""

    # คั่นด้วย comma ได้หลายค่า เช่น "chrome-extension://*,https://myapp.com"
    # ค่าที่มี "*" จะถูกแปลงเป็น regex ใน main.py
    cors_origins: str = "chrome-extension://*,https://mail.google.com"


settings = Settings()


def get_config(key: str, default=None):
    """getConfig(key) ตามแผนภาพคลาส — รับได้ทั้งตัวพิมพ์เล็ก/ใหญ่ เช่น 'MIN_RISK_THRESHOLD'"""
    return getattr(settings, key.lower(), default)
