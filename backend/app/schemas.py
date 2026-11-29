from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

MAX_BODY_LENGTH = 100_000
# ส่วนขยายตัดให้ไม่เกินค่าเหล่านี้ก่อนส่ง (extension/email_scanner.js) ต้องแก้ให้ตรงกันทั้งสองฝั่ง
MAX_LINKS = 200
MAX_LINK_HREF = 2048
MAX_LINK_TEXT = 500


class EmailLink(BaseModel):
    """ลิงก์หนึ่งอันในเนื้อหาอีเมล: ข้อความที่ผู้ใช้เห็น กับ URL ที่ลิงก์พาไปจริง"""
    href: str = Field(..., max_length=MAX_LINK_HREF)
    text: str = Field(default="", max_length=MAX_LINK_TEXT)


class EmailAnalyzeRequest(BaseModel):
    """ข้อมูลอีเมลในรูปแบบเจสัน จาก Email.getDetails() ของส่วนขยาย (Class Email)"""
    email_id: Optional[str] = Field(default=None, max_length=255, description="รหัสของอีเมลฉบับที่เปิดอยู่ (จาก Gmail)")
    subject: Optional[str] = Field(default="", max_length=1000, description="หัวข้ออีเมล")
    sender: Optional[str] = Field(default=None, max_length=255, description="ชื่อ/ที่อยู่ผู้ส่ง")
    body_content: str = Field(..., max_length=MAX_BODY_LENGTH, description="เนื้อหาอีเมลแบบข้อความล้วน")
    time_stamp: Optional[datetime] = Field(default=None, description="เวลาที่ทำการสแกนอีเมล")
    links: list[EmailLink] = Field(
        default_factory=list, max_length=MAX_LINKS,
        description="ลิงก์ในเนื้อหาอีเมล ใช้ตรวจว่าข้อความลิงก์ตรงกับปลายทางจริงหรือไม่ ไม่ถูกบันทึก",
    )
    trusted_sender: bool = Field(
        default=False,
        description="ผู้ใช้ระบุว่าเชื่อถือโดเมนของผู้ส่งนี้ (ส่วนขยายเทียบกับรายชื่อในเครื่อง ส่งมาแค่ค่าจริง/เท็จ)",
    )
    sender_verified: bool = Field(
        default=False,
        description="Gmail แสดงเครื่องหมายผู้ส่งที่ยืนยันแล้ว (BIMI) ข้างชื่อผู้ส่งหรือไม่ (decisions.md ข้อ 29)",
    )

    @field_validator("body_content")
    @classmethod
    def body_must_not_be_blank(cls, value: str) -> str:
        # UC-04 ข้อ 3: เอพีไอตรวจสอบความถูกต้องของข้อมูล
        if not value or not value.strip():
            raise ValueError("body_content ต้องไม่เป็นค่าว่าง")
        return value


RiskLevel = Literal["safe", "suspicious", "dangerous"]


class HighlightTerm(BaseModel):
    phrase: str
    # model_keyword | urgency | credential_request | authority | reward | suspicious_link
    reason: str
    weight: float = 0.0


class Indicator(BaseModel):
    category: str
    phrases: list[str]


class EmailAnalyzeResponse(BaseModel):
    result_id: Optional[str] = None
    risk_score: float                       # 0.0 - 1.0 ความน่าจะเป็นที่เป็นฟิชชิง
    risk_percentage: float                  # 0 - 100 สำหรับแสดงผล
    risk_level: RiskLevel                   # แดง/เหลือง/เขียว (UC-06) — อาจต่างจากผลโมเดลเพราะการตรวจลิงก์/ผู้ส่งที่เชื่อถือ
    is_phishing: bool                       # ผลของโมเดลล้วน (risk_score >= decision_threshold)
    decision_threshold: float               # เกณฑ์ "อันตราย" ที่ใช้กับภาษานี้
    sender_domain: Optional[str] = None     # โดเมนที่จดทะเบียนของผู้ส่ง ส่วนขยายใช้บันทึกเป็นผู้ส่งที่เชื่อถือ
    classification: Literal["phishing", "legitimate"]
    language: Literal["th", "en"]
    language_scores: dict[str, float]       # ความน่าจะเป็นของแต่ละภาษา (UC-04 ข้อ 9-10)
    highlights: list[HighlightTerm]
    suspicious_keywords: list[str]
    indicators: list[Indicator]
    processing_time_ms: float


class ErrorResponse(BaseModel):
    detail: str
    code: str
