"""
เตรียมข้อมูลอีเมล (ภาษาไทย + อังกฤษ) สำหรับเทรนโมเดลจำแนกฟิชชิง — บทที่ 3.3.2

1) การทำความเข้าใจข้อมูล: รวบรวมข้อมูล, ตรวจค่าที่ขาดหาย/ข้อมูลซ้ำ, การกระจายจำนวนคำ, คำที่พบบ่อยในฟิชชิง
2) การจัดเตรียมข้อมูล: กำจัดข้อมูลขยะ -> ตัดคำ -> จัดการคำหยุด -> แบ่งข้อมูล 80/20 (แยกตามภาษา)

Input : ml/data/raw/*.csv   คอลัมน์ text,label[,language]   (label 1 = ฟิชชิง, 0 = อีเมลปกติ)
        ml/data/raw/*.xlsx  ชีตที่มีคอลัมน์ข้อความ + Label (เช่น ml/data/mock_email_dataset.xlsx)
Output: ml/data/processed/{en,th}/train.csv, test.csv

รัน: python preprocess.py [--include-mock]
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from common.text_cleaning import SUPPORTED_LANGUAGES, clean_text, detect_language

DATA_DIR = Path(__file__).parent / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MOCK_DATASET = DATA_DIR / "mock_email_dataset.xlsx"
# ชุดข้อมูลสังเคราะห์ที่เขียนขึ้นเอง (ไม่ได้มาจากอีเมลจริง) ใช้คู่กับชุดจำลองข้างบน
# เพื่อขยายคลังคำ ไม่ใช่เพื่อใช้เป็นค่าความแม่นยำที่รายงานได้
SYNTHETIC_DATASET = DATA_DIR / "synthetic_email_dataset.csv"

TEST_SIZE = 0.20
RANDOM_STATE = 42

_TEXT_COLUMN_CANDIDATES = ("text", "text (email content)", "body", "content")
_LABEL_COLUMN_CANDIDATES = ("label", "is_phishing")


# ชุดข้อมูลสาธารณะใช้คำเรียกป้ายกำกับต่างกัน จึงต้องแปลงให้เป็น 1/0 ก่อน
#
# ข้อควรทราบ: ชุดข้อมูลจำนวนมากติดป้ายว่า spam ซึ่งกว้างกว่า phishing
# (รวมโฆษณาที่ไม่ได้หลอกเอาข้อมูลด้วย) การจับ spam เป็น 1 จึงทำให้โมเดลเรียนรู้
# "อีเมลไม่พึงประสงค์" มากกว่า "อีเมลหลอกเอาข้อมูล" โดยเคร่งครัด
# ต้องเขียนกำกับไว้ในเอกสารเมื่อรายงานผล
_LABEL_MAP = {
    "1": 1, "spam": 1, "phishing": 1, "phish": 1, "fraud": 1, "scam": 1,
    "true": 1, "yes": 1, "malicious": 1,
    "0": 0, "ham": 0, "legitimate": 0, "legit": 0, "normal": 0, "safe": 0,
    "false": 0, "no": 0, "benign": 0,
}


# โครงงานรองรับเฉพาะภาษาไทยและอังกฤษ (ดู SUPPORTED_LANGUAGES ใน common/text_cleaning.py)
# ชุดข้อมูลสาธารณะมักมีอีเมลภาษาอื่นปนมาด้วย ซึ่งถ้าปล่อยไว้จะถูก detect_language
# จัดเข้าโมเดลภาษาอังกฤษ ทำให้คลังคำมีคำที่ระบบไม่ได้ออกแบบมารองรับ
_OTHER_SCRIPT_RANGES = (
    (0x4E00, 0x9FFF),   # จีน
    (0x3040, 0x30FF),   # ญี่ปุ่น
    (0xAC00, 0xD7AF),   # เกาหลี
    (0x0400, 0x04FF),   # ซีริลลิก
    (0x0600, 0x06FF),   # อาหรับ
    (0x0590, 0x05FF),   # ฮีบรู
    (0x0900, 0x097F),   # เทวนาครี
)
# เขียนเป็นรหัสตัวอักษร ไม่ใช่ตัวอักษรจริง เพื่อให้ไฟล์นี้ไม่มีภาษาอื่นปนอยู่เสียเอง
_OTHER_SCRIPTS = re.compile(
    "[" + "".join(f"{chr(lo)}-{chr(hi)}" for lo, hi in _OTHER_SCRIPT_RANGES) + "]"
)


def _drop_other_languages(df: pd.DataFrame) -> pd.DataFrame:
    """ตัดแถวที่มีอักษรของภาษาอื่นนอกเหนือจากไทยและอังกฤษออก"""
    keep = ~df["text"].str.contains(_OTHER_SCRIPTS, regex=True, na=False)
    removed = int((~keep).sum())
    if removed:
        print(f"ตัดอีเมลภาษาอื่น (นอกจากไทย/อังกฤษ) ออก {removed:,} ฉบับ")
    return df[keep]


def _normalize_labels(series: pd.Series) -> pd.Series:
    """แปลงป้ายกำกับให้เป็น 1/0 รองรับทั้งตัวเลขและคำ เช่น spam/ham"""
    def convert(value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return int(value) if int(value) in (0, 1) else None
        return _LABEL_MAP.get(str(value).strip().lower())

    return series.map(convert)


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame | None:
    """หาคอลัมน์ข้อความ/ป้ายกำกับจากชื่อที่พบบ่อย แล้วเปลี่ยนชื่อเป็น text,label"""
    lower = {c.lower().strip(): c for c in df.columns}
    text_col = next((lower[c] for c in _TEXT_COLUMN_CANDIDATES if c in lower), None)
    label_col = next((lower[c] for c in _LABEL_COLUMN_CANDIDATES if c in lower), None)
    if text_col is None or label_col is None:
        return None
    out = df.rename(columns={text_col: "text", label_col: "label"})
    keep = ["text", "label"] + (["language"] if "language" in lower else [])
    if "language" in lower:
        out = out.rename(columns={lower["language"]: "language"})
    return out[keep]


def _read_file(path: Path) -> list[pd.DataFrame]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        frames = [pd.read_csv(path)]
    elif suffix == ".json":
        # รายการของ {text, label} เช่น texts.json ของชุด ealvaradob/phishing-dataset
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError(f"{path.name}: ไฟล์ JSON ต้องเป็นรายการของ {{text, label}}")
        frames = [pd.DataFrame(records)]
    else:
        frames = list(pd.read_excel(path, sheet_name=None).values())
    result = []
    for frame in frames:
        normalized = _normalize_columns(frame)
        if normalized is not None:
            result.append(normalized)
    if result:
        print(f"อ่าน {path.name}: {sum(len(f) for f in result):,} แถว")
    else:
        # เดิมข้ามไปเงียบ ๆ ทำให้ไม่รู้ว่าไฟล์ไม่ได้ถูกใช้ เช่น phishing_email.csv ที่ใช้คอลัมน์ text_combined
        print(f"[ข้าม] {path.name}: ไม่พบคอลัมน์ข้อความ {_TEXT_COLUMN_CANDIDATES} "
              f"หรือป้ายกำกับ {_LABEL_COLUMN_CANDIDATES} (คอลัมน์ที่มี: {list(frames[0].columns) if frames else []})")
    return result


def load_raw_datasets(
    include_mock: bool = False,
    extra_dirs: list[Path] | None = None,
    extra_files: list[Path] | None = None,
) -> pd.DataFrame:
    files = sorted(list(RAW_DIR.glob("*.csv")) + list(RAW_DIR.glob("*.xlsx")))
    # อ่านชุดข้อมูลจากโฟลเดอร์ภายนอกได้โดยไม่ต้องคัดลอกไฟล์ขนาดใหญ่เข้ามาในโปรเจค
    for d in (extra_dirs or []):
        if not d.is_dir():
            raise FileNotFoundError(f"ไม่พบโฟลเดอร์ {d}")
        files += sorted(list(d.glob("*.csv")) + list(d.glob("*.xlsx")))
    # ระบุทีละไฟล์ได้ด้วย ใช้กับไฟล์ .json และกับโฟลเดอร์ที่มีไฟล์ที่ไม่ใช่อีเมลปนอยู่
    # (เช่น urls.json / webs.json ที่อยู่โฟลเดอร์เดียวกับ texts.json) ซึ่ง --extra-dir จะดึงมาทั้งหมด
    for f in (extra_files or []):
        if not f.is_file():
            raise FileNotFoundError(f"ไม่พบไฟล์ {f}")
        if f.suffix.lower() not in (".csv", ".xlsx", ".json"):
            raise ValueError(f"{f.name}: รองรับเฉพาะ .csv .xlsx .json")
        files.append(f)
    if include_mock:
        # SYNTHETIC_DATASET เขียนขึ้นเองเพื่อเพิ่มความหลากหลายของคำศัพท์ให้คลังคำกว้างขึ้น
        # ครอบคลุมหัวข้อที่ชุดจำลองเดิมไม่มี เช่น พัสดุ ภาษี ค่าไฟ เงินกู้ การลงทุน
        for extra in (MOCK_DATASET, SYNTHETIC_DATASET):
            if extra.exists():
                files.append(extra)
    if not files:
        raise FileNotFoundError(
            f"ไม่พบไฟล์ .csv/.xlsx ใน {RAW_DIR} — วาง dataset (คอลัมน์ text,label) ไว้ที่นี่ "
            "หรือรันด้วย --include-mock เพื่อใช้ชุดข้อมูลจำลอง"
        )

    frames = [frame for f in files for frame in _read_file(f)]
    if not frames:
        raise ValueError("ไฟล์ dataset ต้องมีคอลัมน์ข้อความ ('text') และป้ายกำกับ ('label')")

    df = pd.concat(frames, ignore_index=True)
    before = len(df)
    df = df.dropna(subset=["text", "label"])
    missing = before - len(df)
    df["text"] = df["text"].astype(str)
    df["label"] = _normalize_labels(df["label"])
    before_label = len(df)
    df = df.dropna(subset=["label"])
    unreadable_labels = before_label - len(df)
    if unreadable_labels:
        print(f"[คำเตือน] ตัดทิ้ง {unreadable_labels:,} แถวที่อ่านป้ายกำกับไม่ออก")
    df["label"] = df["label"].astype(int)
    before = len(df)
    df = df.drop_duplicates(subset=["text"])
    duplicates = before - len(df)

    df = _drop_other_languages(df)

    if "language" not in df.columns:
        df["language"] = None
    df["language"] = [
        lang if lang in SUPPORTED_LANGUAGES else detect_language(text)
        for text, lang in zip(df["text"], df["language"])
    ]
    print(f"ตรวจสอบความผิดปกติ: ค่าที่ขาดหาย {missing} แถว, ข้อมูลซ้ำ {duplicates} แถว (ลบออกแล้ว)")
    return df


def drop_cleaned_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """
    ตัดฉบับที่ซ้ำกันหลังทำความสะอาดข้อความ ไม่ใช่แค่ข้อความดิบที่ตรงกันทุกตัวอักษร

    อีเมลที่ต่างกันแค่ลิงก์ อีเมลผู้รับ หรือช่องว่าง จะกลายเป็นข้อความเดียวกันหลัง clean_text()
    ถ้าไม่ตัด ฉบับหนึ่งอาจไปอยู่ชุดเทรน อีกฉบับไปอยู่ชุดทดสอบ ข้อสอบจึงเป็นข้อที่โมเดลเคยเห็นแล้ว
    (ชุดอังกฤษ 102,524 ฉบับ มีแบบนี้ 9,226 ฉบับ แต่ทำให้ CV สูงขึ้นเพียง 0.001 — decisions.md ข้อ 17)

    ถ้าฉบับที่ซ้ำกันมีป้ายกำกับขัดกัน ตัดทิ้งทั้งกลุ่ม เพราะไม่รู้ว่าป้ายไหนถูก
    """
    labels_per_text = df.groupby("clean_text")["label"].nunique()
    conflicting = labels_per_text[labels_per_text > 1].index
    before = len(df)
    df = df[~df["clean_text"].isin(conflicting)].drop_duplicates(subset=["clean_text"])
    removed = before - len(df)
    if removed:
        print(f"ตัดฉบับที่ซ้ำกันหลังทำความสะอาด {removed:,} ฉบับ "
              f"(ในนี้ป้ายกำกับขัดกัน {len(conflicting):,} ข้อความ ตัดทิ้งทั้งกลุ่ม)")
    return df


def explore(df: pd.DataFrame) -> None:
    """การวิเคราะห์เชิงสำรวจ: สัดส่วนป้ายกำกับ, การกระจายจำนวนคำ, คำที่พบบ่อยในอีเมลฟิชชิง"""
    for lang, group in df.groupby("language"):
        phishing = int(group["label"].sum())
        normal = int((group["label"] == 0).sum())
        total = len(group)
        print(f"\n[{lang}] ทั้งหมด {total} ฉบับ | ปกติ {normal} ({normal / total:.0%}) | ฟิชชิง {phishing} ({phishing / total:.0%})")
        words = group["clean_text"].str.split().str.len()
        print(group.assign(words=words).groupby("label")["words"].describe()[["mean", "50%", "max"]]
              .rename(index={0: "ปกติ", 1: "ฟิชชิง"}).to_string())
        top = Counter(w for t in group.loc[group["label"] == 1, "clean_text"] for w in t.split()).most_common(15)
        print("คำที่พบบ่อยในฟิชชิง:", ", ".join(f"{w}({c})" for w, c in top))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-mock", action="store_true", help="รวม ml/data/mock_email_dataset.xlsx ด้วย")
    parser.add_argument("--extra-dir", nargs="+", default=[],
                        help="โฟลเดอร์เพิ่มเติมที่มีไฟล์ .csv/.xlsx (คอลัมน์ text,label)")
    parser.add_argument("--extra-file", nargs="+", default=[],
                        help="ไฟล์เพิ่มเติมทีละไฟล์ .csv/.xlsx/.json (คอลัมน์ text หรือ body กับ label)")
    args = parser.parse_args()

    df = load_raw_datasets(
        include_mock=args.include_mock,
        extra_dirs=[Path(d) for d in args.extra_dir],
        extra_files=[Path(f) for f in args.extra_file],
    )
    df["clean_text"] = df["text"].apply(clean_text)
    df = df[df["clean_text"].str.len() > 0]
    df = drop_cleaned_duplicates(df)
    explore(df)

    for lang, group in df.groupby("language"):
        if group["label"].nunique() < 2:
            print(f"\n[ข้าม {lang}] ต้องมีทั้งอีเมลปกติและฟิชชิง")
            continue
        stratify = group["label"] if group["label"].value_counts().min() >= 2 else None
        train_df, test_df = train_test_split(
            group, test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=stratify
        )  # แบ่ง 80/20 ตามบทที่ 3.3.2
        out_dir = PROCESSED_DIR / lang
        out_dir.mkdir(parents=True, exist_ok=True)
        train_df.to_csv(out_dir / "train.csv", index=False)
        test_df.to_csv(out_dir / "test.csv", index=False)
        print(f"\n[{lang}] บันทึกแล้ว: train={len(train_df)} test={len(test_df)} -> {out_dir}")


if __name__ == "__main__":
    main()
