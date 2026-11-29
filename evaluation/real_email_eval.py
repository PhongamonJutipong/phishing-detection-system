"""
วัดผลกับชุดทดสอบจากอีเมลจริง (label_test.xlsx ที่สร้างด้วย ml/mbox_to_label_sheet.py แล้วติดป้ายด้วยมือ)

วัดสิ่งที่ข้อมูลสังเคราะห์บอกไม่ได้ คือโมเดลทำงานกับอีเมลที่ผู้ใช้ได้รับจริงอย่างไร
โดยเฉพาะอีเมลแจ้งเตือนจริง (ธนาคาร OTP ใบเสร็จ พัสดุ) ซึ่งเป็นกลุ่มที่เตือนผิดบ่อยที่สุด (decisions.md ข้อ 16)

รัน (จาก repo root ใช้ environment เดียวกับ backend):
    python evaluation/real_email_eval.py "C:/path/to/real-email-data/label_test.xlsx"
    python evaluation/real_email_eval.py ... --details            แสดง id ของอีเมลที่ตัดสินผิด
    python evaluation/real_email_eval.py ... --out result.csv     ผลรายฉบับ (ไม่มีเนื้อหาอีเมล)

ใช้โมเดลใน MODEL_DIR ผ่าน PhishingAnalyzer ตัวเดียวกับ API และส่งที่อยู่ผู้ส่งกับลิงก์ไปด้วยแบบเดียวกับส่วนขยาย
ไม่ต่อฐานข้อมูล จึงไม่มีอะไรถูกบันทึก พิมพ์เฉพาะตัวเลขกับ id ไม่พิมพ์เนื้อหา หัวข้อ หรือผู้ส่ง

ป้าย: phishing = 1, legit = 0 ส่วน ad และแถวที่ไม่ได้ติดป้ายไม่นับ (spam ไม่ใช่ phishing)
ตัวเลขที่รายงาน (ความหมายเดียวกับ hard_case_eval.py)
  FPR โมเดล       อีเมลปกติที่โมเดลตัดสินว่าเป็นฟิชชิง (is_phishing ผลของ Naive Bayes ล้วน)
  ขึ้นแดง / ถูกเตือน   ระดับที่ผู้ใช้เห็นจริงหลังตรวจลิงก์ (ถูกเตือน = เหลืองหรือแดง)
  recall          ฟิชชิงที่โมเดลจับได้ (แสดงเมื่อชุดทดสอบมีฟิชชิง)
ในวงเล็บคือช่วงความเชื่อมั่น 95% แบบ Wilson ชุดทดสอบเล็ก ตัวเลขเดี่ยว ๆ จึงดูแม่นเกินจริง

ห้ามนำชุดทดสอบนี้ไปเทรน
"""
import argparse
import csv
import importlib.util
import json
import math
from collections import Counter
from email.utils import parseaddr
from pathlib import Path

from app.ml.model_registry import get_model_registry
from app.schemas import MAX_LINKS, EmailAnalyzeRequest
from app.services.phishing_analyzer import PhishingAnalyzer

ROOT = Path(__file__).resolve().parents[1]
LABEL_VALUES = {"phishing": 1, "legit": 0}
# ข้อมูลเทรนน้อยกว่านี้น่าจะเป็นโมเดลจากชุดจำลอง (ค่าเดียวกับ MIN_ROWS_FOR_THRESHOLD ใน ml/train.py)
MIN_TRAIN_ROWS_TO_REPORT = 1000
# หมวดของ Gmail เรียงตามลำดับที่ใช้จัดกลุ่ม (อีเมลหนึ่งฉบับอยู่ได้หลายหมวด เช่น อัปเดต + การซื้อ)
CATEGORIES = (
    ("สแปม", ("spam", "สแปม")),
    ("โปรโมชัน", ("promotions", "โปรโมชัน")),
    ("การซื้อ", ("purchases", "การซื้อ")),
    ("อัปเดต", ("updates", "อัปเดต")),
)


def _load_sheet_reader():
    """ml/ เป็นโฟลเดอร์สคริปต์ ไม่ใช่แพ็กเกจ โหลดจาก path ตรง ๆ แบบเดียวกับ cross_source.py"""
    spec = importlib.util.spec_from_file_location("ml_mbox_to_label_sheet", ROOT / "ml" / "mbox_to_label_sheet.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_xlsx


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def rate(k: int, n: int) -> str:
    if n == 0:
        return "-"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k / n:.2f} ({lo:.2f}-{hi:.2f})"


def category_of(gmail_labels: str) -> str:
    text = (gmail_labels or "").lower()
    return next((name for name, words in CATEGORIES if any(w in text for w in words)), "อื่น ๆ")


def build_request(row: dict) -> EmailAnalyzeRequest:
    """ส่งข้อมูลรูปแบบเดียวกับส่วนขยาย: ที่อยู่อีเมลผู้ส่ง (ไม่ใช่ชื่อที่แสดง) และลิงก์ [{href, text}]"""
    links = json.loads(row["links"]) if row.get("links") else []
    return EmailAnalyzeRequest(
        subject=row.get("subject") or "",
        sender=parseaddr(row.get("sender") or "")[1][:255] or None,
        body_content=row["body"],
        links=links[:MAX_LINKS],
    )


def evaluate(rows: list[dict], analyzer: PhishingAnalyzer) -> tuple[list[dict], Counter]:
    results, skipped = [], Counter()
    for row in rows:
        label = (row.get("label") or "").strip().lower()
        if label not in LABEL_VALUES:
            skipped[label or "(ไม่ได้ติดป้าย)"] += 1
            continue
        res = analyzer.process_request(build_request(row))
        results.append({
            "id": row["id"],
            "lang": row.get("lang") or res.language,
            "category": category_of(row.get("gmail_labels", "")),
            "truth": LABEL_VALUES[label],
            "risk_percentage": res.risk_percentage,
            "is_phishing": res.is_phishing,
            "risk_level": res.risk_level,
            "indicators": ",".join(i.category for i in res.indicators),
        })
    return results, skipped


def summarize(group: list[dict]) -> tuple[str, str, str]:
    n = len(group)
    model = sum(r["is_phishing"] for r in group)
    red = sum(r["risk_level"] == "dangerous" for r in group)
    warned = sum(r["risk_level"] != "safe" for r in group)
    return rate(model, n), f"{red}/{n}", f"{warned}/{n}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sheet", type=Path, help="label_test.xlsx ที่ติดป้ายแล้ว")
    parser.add_argument("--details", action="store_true", help="แสดง id ของอีเมลที่ตัดสินผิดหรือถูกเตือน")
    parser.add_argument("--out", type=Path, help="บันทึกผลรายฉบับเป็น CSV (มีแค่ id ป้าย และผลการตรวจ)")
    args = parser.parse_args()

    registry = get_model_registry()
    models = registry.available()
    if not models:
        raise SystemExit("ไม่มีโมเดลที่โหลดได้ — ตรวจ MODEL_DIR หรือรัน ml/train.py ก่อน")
    print("โมเดลที่ใช้วัด:")
    small = False
    for lang, model in sorted(models.items()):
        meta = model.metadata
        rows = meta.get("train_rows")
        small |= isinstance(rows, int) and rows < MIN_TRAIN_ROWS_TO_REPORT
        print(f"  {lang}: เทรนเมื่อ {meta.get('trained_at_utc', '?')} จาก {rows if rows is not None else '?'} แถว "
              f"| เกณฑ์อันตราย {meta.get('decision_threshold', '-')}")
    if small:
        print("  [คำเตือน] มีโมเดลที่เทรนจากข้อมูลน้อยกว่า 1,000 แถว (น่าจะเป็นชุดจำลอง) ห้ามนำตัวเลขด้านล่างไปรายงาน")

    rows = _load_sheet_reader()(args.sheet)
    results, skipped = evaluate(rows, PhishingAnalyzer(registry, db_manager=None))
    print(f"\nอ่าน {len(rows)} แถว ใช้วัด {len(results)} แถว | ไม่นับ: "
          + (", ".join(f"{k} {v}" for k, v in skipped.items()) or "-"))

    print("\n                    อีเมลปกติ                                    | ฟิชชิง")
    print(f"{'ภาษา':<5} {'FPR โมเดล (95% CI)':<28} {'ขึ้นแดง':<8} {'ถูกเตือน':<9}| {'recall (95% CI)':<28} {'ถูกเตือน':<8}")
    for lang in sorted({r["lang"] for r in results}) + ["รวม"]:
        subset = [r for r in results if lang == "รวม" or r["lang"] == lang]
        legit = [r for r in subset if r["truth"] == 0]
        phish = [r for r in subset if r["truth"] == 1]
        l_model, l_red, l_warn = summarize(legit)
        caught = sum(r["is_phishing"] for r in phish)
        p_warn = f"{sum(r['risk_level'] != 'safe' for r in phish)}/{len(phish)}" if phish else "-"
        print(f"{lang:<5} {l_model:<28} {l_red:<8} {l_warn:<9}| {rate(caught, len(phish)):<28} {p_warn:<8}")

    legit = [r for r in results if r["truth"] == 0]
    if legit:
        print("\nอีเมลปกติแยกตามหมวดของ Gmail")
        for name in [c for c, _ in CATEGORIES] + ["อื่น ๆ"]:
            group = [r for r in legit if r["category"] == name]
            if group:
                model, red, warned = summarize(group)
                print(f"  {name:<9} FPR โมเดล {model:<28} ขึ้นแดง {red:<8} ถูกเตือน {warned}")
        reasons = Counter(i for r in legit if r["risk_level"] != "safe" for i in r["indicators"].split(",") if i)
        if reasons:
            print("  สัญญาณที่พบในอีเมลปกติที่ถูกเตือน:", ", ".join(f"{k} {v}" for k, v in reasons.most_common(8)))
    if not any(r["truth"] == 1 for r in results):
        print("\nชุดทดสอบยังไม่มีฟิชชิง จึงยังวัด recall กับอีเมลจริงไม่ได้")

    if args.details:
        wrong = [r for r in results if (r["truth"] == 0 and r["risk_level"] != "safe")
                 or (r["truth"] == 1 and not r["is_phishing"])]
        print(f"\nรายฉบับที่ตัดสินผิดหรือถูกเตือน ({len(wrong)} ฉบับ) ใช้ id ค้นในไฟล์ Excel")
        for r in sorted(wrong, key=lambda r: -r["risk_percentage"]):
            truth = "phishing" if r["truth"] else "legit"
            print(f"  {r['id']}  [{r['lang']}] {truth:<8} {r['category']:<9} {r['risk_level']:<10} "
                  f"{r['risk_percentage']:6.2f}%  {r['indicators'] or '-'}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0]) if results else ["id"])
            writer.writeheader()
            writer.writerows(results)
        print(f"\nบันทึกผลรายฉบับที่ {args.out}")


if __name__ == "__main__":
    main()
