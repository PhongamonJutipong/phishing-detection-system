"""
ทดสอบข้ามแหล่ง (leave-one-source-out): กันข้อมูลไว้ทีละแหล่ง เทรนด้วยแหล่งที่เหลือ แล้วทดสอบกับแหล่งที่กันไว้

ใกล้เคียงการใช้งานจริงกว่า cross-validation เพราะโมเดลไม่เคยเห็นสำนวนของแหล่งที่ใช้ทดสอบเลย
CV สุ่มแบ่งจากกองเดียวกัน ข้อสอบจึงมาจากแหล่งเดียวกับข้อที่เทรน (decisions.md ข้อ 9 และ 17)

รัน (จาก repo root):
    python evaluation/cross_source.py --lang en --include-project \\
        --source CEAS_08=C:/data/CEAS_08.csv Enron=C:/data/Enron.csv Nazario=C:/data/Nazario.csv ...

    --source ชื่อ=ไฟล์    แต่ละแหล่ง (.csv .xlsx .json) ชื่อใช้ในตารางผล
    --include-project     รวมชุดจำลองและชุดสังเคราะห์ของโครงงานเป็นแหล่งชื่อ project
    --out                 ไฟล์ผล (ค่าเริ่มต้น ml/results/cross_source_<lang>.csv)

ใช้ preprocess.py และค่าพารามิเตอร์จาก train.py ชุดเดียวกับการเทรนจริง
และตัดฉบับที่ซ้ำกันหลังทำความสะอาดข้ามทุกแหล่งก่อน เพื่อไม่ให้ฉบับเดียวกันอยู่ทั้งฝั่งเทรนและฝั่งทดสอบ
ตัดสินที่ความน่าจะเป็น 0.5 (ค่าเริ่มต้นของ MultinomialNB.predict)
"""
import argparse
import importlib.util
import time
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, precision_score, recall_score
from sklearn.naive_bayes import MultinomialNB

from common.text_cleaning import clean_text, detect_language

ROOT = Path(__file__).resolve().parents[1]


def _load_ml_script(name: str):
    """ml/ เป็นโฟลเดอร์สคริปต์ ไม่ใช่แพ็กเกจ โหลดจาก path ตรง ๆ แบบเดียวกับ ml/tests (ไม่แตะ sys.path)"""
    spec = importlib.util.spec_from_file_location(f"ml_{name}", ROOT / "ml" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


preprocess = _load_ml_script("preprocess")
train = _load_ml_script("train")


def load(sources: dict[str, Path], include_project: bool, lang: str) -> pd.DataFrame:
    frames = []
    for name, path in sources.items():
        for frame in preprocess._read_file(path):
            frames.append(frame.assign(source=name))
    if include_project:
        for path in (preprocess.MOCK_DATASET, preprocess.SYNTHETIC_DATASET):
            for frame in preprocess._read_file(path):
                frames.append(frame.assign(source="project"))
    df = pd.concat(frames, ignore_index=True).dropna(subset=["text", "label"])
    df["text"] = df["text"].astype(str)
    df["label"] = preprocess._normalize_labels(df["label"])
    df = df.dropna(subset=["label"])
    df["label"] = df["label"].astype(int)
    df = preprocess._drop_other_languages(df)
    df = df[df["text"].map(detect_language) == lang].copy()
    df["clean_text"] = df["text"].map(clean_text)
    df = df[df["clean_text"].str.len() > 0]
    return preprocess.drop_cleaned_duplicates(df)


def evaluate(train_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    vectorizer = train.build_vectorizer(len(train_df))
    model = MultinomialNB(alpha=train.NB_ALPHA).fit(vectorizer.fit_transform(train_df["clean_text"]), train_df["label"])
    pred = model.predict(vectorizer.transform(test_df["clean_text"]))
    y = test_df["label"].to_numpy()
    row = {"rows": len(test_df), "phishing": int(y.sum()), "accuracy": accuracy_score(y, pred),
           "recall": recall_score(y, pred, zero_division=0)}
    if len(set(y)) == 2:
        row["precision"] = precision_score(y, pred, zero_division=0)
        row["false_positive_rate"] = float((pred[y == 0] == 1).mean())
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lang", choices=["en", "th"], required=True)
    parser.add_argument("--source", nargs="+", default=[], metavar="NAME=PATH")
    parser.add_argument("--include-project", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    sources = {}
    for item in args.source:
        name, _, path = item.partition("=")
        if not path or not Path(path).is_file():
            parser.error(f"--source ต้องเป็น ชื่อ=ไฟล์ที่มีอยู่จริง: {item}")
        sources[name] = Path(path)
    if len(sources) + args.include_project < 2:
        parser.error("ต้องมีอย่างน้อย 2 แหล่ง")

    df = load(sources, args.include_project, args.lang)
    print(df.groupby("source")["label"].agg(rows="size", phishing="sum").to_string(), flush=True)

    rows = []
    for held in sorted(df["source"].unique()):
        started = time.perf_counter()
        row = {"held_out": held, **evaluate(df[df["source"] != held], df[df["source"] == held])}
        rows.append(row)
        print(f"  {held}: done in {time.perf_counter() - started:.0f}s", flush=True)

    result = pd.DataFrame(rows)
    out = args.out or ROOT / "ml" / "results" / f"cross_source_{args.lang}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out, index=False)
    print(result.round(4).to_string(index=False))
    print(f"\nบันทึกผลที่ {out}")


if __name__ == "__main__":
    main()
