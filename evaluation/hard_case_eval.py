"""
วัดผลกับกรณีแยกยาก: อีเมลปกติที่ใช้คำเสี่ยง (hard negatives) และฟิชชิงที่เลียนแบบอีเมลจริง

วัดสิ่งที่ accuracy รวมมองไม่เห็น คืออีเมลจากธนาคาร รีเซ็ตรหัสผ่าน หรือ OTP ที่เป็นของจริง
ถูกตัดสินว่าเป็นฟิชชิงบ่อยแค่ไหน (false positive rate) แยกตามภาษา

รัน (จาก repo root):
    python evaluation/hard_case_eval.py
    python evaluation/hard_case_eval.py --verbose      # แสดงผลรายฉบับ
    python evaluation/hard_case_eval.py --trust examplebank.com exampleshop.co.th   # จำลองผู้ส่งที่เชื่อถือ

ใช้โมเดลใน backend/ml_model ผ่าน PhishingAnalyzer ตัวเดียวกับ API โดยไม่ต่อฐานข้อมูล
จึงไม่ต้องรัน backend และไม่มีอะไรถูกบันทึก

ตัวเลขที่รายงาน
  ผลบวกลวง (FPR)    อีเมลปกติที่โมเดลตัดสินว่าเป็นฟิชชิง (is_phishing ซึ่งไม่ขึ้นกับการตรวจลิงก์/ผู้ส่งที่เชื่อถือ)
  ถูกเตือน           อีเมลปกติที่ขึ้นระดับ "มีโอกาสเสี่ยง" ขึ้นไป
  จับได้ (recall)    ฟิชชิงที่ถูกตัดสินว่าเป็นฟิชชิง
  จับได้รวมเตือน     ฟิชชิงที่ขึ้นระดับ "มีโอกาสเสี่ยง" ขึ้นไป

ข้อควรระวัง: ชุดทดสอบนี้เขียนขึ้นเอง 40 ฉบับ ใช้เทียบก่อน/หลังแก้ได้ แต่ไม่ใช่ตัวแทนอีเมลจริง
"""
import argparse
import json
from pathlib import Path

from app.ml.model_registry import get_model_registry
from app.schemas import EmailAnalyzeRequest
from app.services.phishing_analyzer import PhishingAnalyzer

DEFAULT_CASES = Path(__file__).with_name("hard_cases.json")


def sender_is_trusted(sender: str, trusted: list[str]) -> bool:
    """เทียบแบบเดียวกับ TrustedSenders.matches ใน extension/config.js"""
    domain = sender.rsplit("@", 1)[-1].strip(" >").lower() if "@" in sender else ""
    return bool(domain) and any(domain == d or domain.endswith("." + d) for d in trusted)


def build_request(case: dict, trusted: list[str]) -> EmailAnalyzeRequest:
    payload = {"subject": case["subject"], "sender": case["sender"], "body_content": case["body"]}
    # ส่งลิงก์ไปด้วยเมื่อ schema รองรับ ใช้สคริปต์เดียวกันวัดได้ทั้งก่อนและหลังเพิ่มการตรวจลิงก์
    if "links" in EmailAnalyzeRequest.model_fields:
        payload["links"] = [{"text": text, "href": href} for text, href in case.get("links", [])]
    if "trusted_sender" in EmailAnalyzeRequest.model_fields:
        payload["trusted_sender"] = sender_is_trusted(case["sender"], trusted)
    return EmailAnalyzeRequest(**payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--verbose", action="store_true", help="แสดงผลรายฉบับ")
    parser.add_argument("--trust", nargs="+", default=[], metavar="DOMAIN",
                        help="จำลองว่าผู้ใช้กดเชื่อถือโดเมนเหล่านี้ไว้แล้ว (ดูผลของผู้ส่งที่เชื่อถือ)")
    args = parser.parse_args()

    cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    analyzer = PhishingAnalyzer(get_model_registry(), db_manager=None)

    rows = []
    for case in cases:
        res = analyzer.process_request(build_request(case, args.trust))
        rows.append((case, res))
        if args.verbose:
            truth = "phish" if case["label"] else "legit"
            ok = (res.is_phishing == bool(case["label"]))
            print(f"{'OK' if ok else 'XX'} {case['id']:<12} [{truth}] {res.risk_level:<10} {res.risk_percentage:5.1f}%  {case['kind']}")
    if args.verbose:
        print()

    print("                  อีเมลปกติ                           | ฟิชชิง")
    print(f"{'ภาษา':<5} {'FPR โมเดล':<16} {'ขึ้นแดง':<8} {'ถูกเตือน':<9}| {'recall โมเดล':<16} {'ขึ้นแดง':<8} {'ถูกเตือน':<8}")
    for lang in sorted({c["lang"] for c in cases}):
        legit = [r for c, r in rows if c["lang"] == lang and c["label"] == 0]
        phish = [r for c, r in rows if c["lang"] == lang and c["label"] == 1]
        cells = []
        for group, model_hits in ((legit, sum(r.is_phishing for r in legit)), (phish, sum(r.is_phishing for r in phish))):
            n = len(group)
            red = sum(r.risk_level == "dangerous" for r in group)
            warned = sum(r.risk_level != "safe" for r in group)
            cells.append((f"{model_hits}/{n} = {model_hits / n:.2f}", f"{red}/{n}", f"{warned}/{n}"))
        (l_model, l_red, l_warn), (p_model, p_red, p_warn) = cells
        print(f"{lang:<5} {l_model:<16} {l_red:<8} {l_warn:<9}| {p_model:<16} {p_red:<8} {p_warn:<8}")
    print("\nFPR/recall โมเดล = ผลของ Naive Bayes ล้วน | ขึ้นแดง/ถูกเตือน = ระดับที่ผู้ใช้เห็นจริง "
          "(หลังตรวจลิงก์และผู้ส่งที่เชื่อถือ) ถูกเตือน = เหลืองหรือแดง")


if __name__ == "__main__":
    main()
