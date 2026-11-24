"""
Smoke test สำหรับ ml/preprocess.py — โหลดโมดูลด้วย importlib โดยตรงจาก path ไฟล์
(ml/ ไม่ได้ตั้งใจให้เป็น installable package เป็นแค่โฟลเดอร์สคริปต์ที่รันตรง ๆ)
"""
import importlib.util
from pathlib import Path

import pytest

_ML_DIR = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("ml_preprocess_module", _ML_DIR / "preprocess.py")
ml_preprocess = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ml_preprocess)


def test_load_raw_datasets_raises_when_no_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", tmp_path)
    with pytest.raises(FileNotFoundError):
        ml_preprocess.load_raw_datasets()


def test_load_raw_datasets_reads_csv_and_detects_language(tmp_path, monkeypatch):
    (tmp_path / "sample.csv").write_text(
        "text,label\nhello world,0\nclick here now verify account,1\nกรุณายืนยันตัวตนทันที,1\n", encoding="utf-8"
    )
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", tmp_path)

    df = ml_preprocess.load_raw_datasets()
    assert len(df) == 3
    assert set(df["label"]) == {0, 1}
    assert list(df["language"]) == ["en", "en", "th"]


def test_load_raw_datasets_rejects_wrong_schema(tmp_path, monkeypatch):
    (tmp_path / "bad.csv").write_text("content,is_bad\nhello,0\n", encoding="utf-8")
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", tmp_path)
    with pytest.raises(ValueError):
        ml_preprocess.load_raw_datasets()


def test_extra_file_reads_json_and_body_column(tmp_path, monkeypatch):
    """ชุดสาธารณะใช้ทั้ง JSON {text,label} และ CSV ที่ข้อความอยู่ในคอลัมน์ body"""
    import json

    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", raw)
    texts = tmp_path / "texts.json"
    texts.write_text(json.dumps([{"text": "verify your account now", "label": 1},
                                 {"text": "lunch at noon tomorrow", "label": 0}]), encoding="utf-8")
    enron = tmp_path / "Enron.csv"
    enron.write_text("subject,body,label\nhi,see attached agenda,0\nwin,claim your prize today,1\n", encoding="utf-8")

    df = ml_preprocess.load_raw_datasets(extra_files=[texts, enron])
    assert len(df) == 4
    assert "claim your prize today" in set(df["text"])


def test_extra_file_does_not_pick_up_neighbouring_files(tmp_path, monkeypatch):
    """ระบุไฟล์เดียว ต้องไม่ดึงไฟล์อื่นในโฟลเดอร์เดียวกัน (เช่น urls.json / webs.json ที่ไม่ใช่อีเมล)"""
    import json

    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", raw)
    (tmp_path / "texts.json").write_text(json.dumps([{"text": "hello team", "label": 0},
                                                     {"text": "reset your password here", "label": 1}]), encoding="utf-8")
    (tmp_path / "urls.json").write_text(json.dumps([{"text": "http://a.example", "label": 1}]), encoding="utf-8")

    df = ml_preprocess.load_raw_datasets(extra_files=[tmp_path / "texts.json"])
    assert "http://a.example" not in set(df["text"])


def test_unusable_file_is_reported_not_silently_skipped(tmp_path, monkeypatch, capsys):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "ok.csv").write_text("text,label\nhello,0\nverify now,1\n", encoding="utf-8")
    (raw / "phishing_email.csv").write_text("text_combined,label\nhello,0\n", encoding="utf-8")
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", raw)

    ml_preprocess.load_raw_datasets()
    out = capsys.readouterr().out
    assert "[ข้าม] phishing_email.csv" in out and "text_combined" in out


@pytest.mark.parametrize("name, content", [("missing.json", None), ("notes.txt", "hello")])
def test_extra_file_must_exist_and_be_supported(tmp_path, monkeypatch, name, content):
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", tmp_path)
    path = tmp_path / name
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises((FileNotFoundError, ValueError)):
        ml_preprocess.load_raw_datasets(extra_files=[path])


def test_duplicates_after_cleaning_are_removed_and_conflicts_dropped():
    import pandas as pd

    df = pd.DataFrame({
        "clean_text": ["verify account url", "verify account url", "lunch at noon", "win prize", "win prize"],
        "label": [1, 1, 0, 1, 0],
    })
    out = ml_preprocess.drop_cleaned_duplicates(df)
    # ฉบับซ้ำป้ายเดียวกันเหลือหนึ่ง ฉบับที่ป้ายขัดกันถูกตัดทั้งกลุ่ม
    assert sorted(out["clean_text"]) == ["lunch at noon", "verify account url"]


def _load_train():
    spec = importlib.util.spec_from_file_location("ml_train_module", _ML_DIR / "train.py")
    ml_train = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ml_train)
    return ml_train


def test_choose_threshold_stays_at_half_when_classes_separate_cleanly(monkeypatch):
    """แยกได้ขาดทุกจุดตัด คะแนนเท่ากันหมด ต้องเลือกค่าที่ใกล้ 0.5 ที่สุด ไม่ขยับโดยไม่จำเป็น"""
    import pandas as pd

    ml_train = _load_train()
    monkeypatch.setattr(ml_train, "MIN_ROWS_FOR_THRESHOLD", 0)
    texts = pd.Series(["verify password account now"] * 10 + ["meeting agenda lunch friday"] * 10)
    labels = pd.Series([1] * 10 + [0] * 10)
    assert ml_train.choose_threshold(texts, labels) == 0.5
    assert 0.5 in ml_train.THRESHOLD_GRID


def test_choose_threshold_moves_when_it_pays_off(monkeypatch):
    """
    อีเมลปกติบางฉบับใช้คำชุดเดียวกับฟิชชิง (ความน่าจะเป็นแบบ out-of-fold ราว 0.83 ส่วนฟิชชิงจริงเกือบ 1.0)
    ที่ 0.5 ฉบับเหล่านั้นเป็นผลบวกลวงทั้งหมด จุดตัดที่เน้น precision ต้องขยับขึ้นไปเหนือมัน
    """
    import pandas as pd

    ml_train = _load_train()
    monkeypatch.setattr(ml_train, "MIN_ROWS_FOR_THRESHOLD", 0)
    phish = ["verify your password now urgent"] * 20
    legit = ["meeting agenda friday"] * 14 + ["verify your password"] * 6
    texts, labels = pd.Series(phish + legit), pd.Series([1] * 20 + [0] * 20)
    assert ml_train.choose_threshold(texts, labels) > 0.8


def test_choose_threshold_uses_default_with_too_little_data():
    import pandas as pd

    ml_train = _load_train()
    texts = pd.Series(["verify password"] * 50 + ["meeting agenda"] * 50)
    labels = pd.Series([1] * 50 + [0] * 50)
    assert len(texts) < ml_train.MIN_ROWS_FOR_THRESHOLD
    assert ml_train.choose_threshold(texts, labels) == ml_train.DEFAULT_THRESHOLD


def test_load_mock_xlsx_dataset_has_both_languages(tmp_path, monkeypatch):
    pytest.importorskip("openpyxl")
    monkeypatch.setattr(ml_preprocess, "RAW_DIR", tmp_path)
    df = ml_preprocess.load_raw_datasets(include_mock=True)
    assert {"en", "th"} <= set(df["language"])
    assert set(df["label"]) == {0, 1}
