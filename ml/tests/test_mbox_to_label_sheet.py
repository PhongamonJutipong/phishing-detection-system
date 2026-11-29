"""
เทสต์ ml/mbox_to_label_sheet.py — แปลง mbox จาก Google Takeout เป็นไฟล์ Excel สำหรับติดป้ายด้วยมือ
สร้าง mbox จำลองด้วยไลบรารีมาตรฐาน ข้อมูลสมมติภาษาไทยและอังกฤษเท่านั้น
"""
import email
import email.policy
import importlib.util
import mailbox
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import pytest

_ML_DIR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ml_mbox_to_label_sheet", _ML_DIR / "mbox_to_label_sheet.py")
conv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conv)

OWNER = "owner@gmail.com"


def _message(n, sender, subject, *, plain=None, html=None, labels="Inbox", day=0, msgid=None,
             charset="utf-8", to=OWNER, delivered=True):
    m = EmailMessage(policy=email.policy.default)
    m["From"], m["To"], m["Subject"] = sender, to, subject
    if delivered:
        m["Delivered-To"] = to
    m["Date"] = format_datetime(datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=day))
    m["Message-ID"] = msgid or f"<{n}@test.example>"
    m["X-Gmail-Labels"] = labels
    if html is not None:
        m.set_content(html, subtype="html", charset=charset)
    else:
        m.set_content(plain, charset=charset, cte="base64" if charset != "utf-8" else None)
    return m


def _mbox(path, messages):
    box = mailbox.mbox(str(path))
    for m in messages:
        box.add(m)
    box.flush()
    box.close()
    return path


def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["mbox_to_label_sheet.py", *map(str, argv)])
    conv.main()


def _all_rows(out):
    return {split: conv.read_xlsx(out / f"label_{split}.xlsx") for split in ("test", "train")}


def test_html_body_skips_script_and_keeps_real_link_destination():
    msg = _message(1, "Bank <alerts@examplebank.com>", "Statement", html=(
        "<style>p{color:red}</style><script>var hidden = 'script text'</script>"
        '<p>Your statement is ready.</p><a href="https://evil.example.net/x?a=1&amp;b=2">www.examplebank.com</a>'
    ))
    body, links = conv.body_and_links(email.message_from_bytes(msg.as_bytes(), policy=email.policy.default))
    assert "script text" not in body and "color:red" not in body
    assert body.startswith("Your statement is ready.")
    # ข้อความที่แสดงกับปลายทางจริงต้องมาคู่กัน หลังบ้านจึงตรวจ link_text_mismatch ได้
    assert links == [{"href": "https://evil.example.net/x?a=1&b=2", "text": "www.examplebank.com"}]


def test_thai_legacy_charset_and_encoded_subject_are_decoded(tmp_path, monkeypatch):
    _mbox(tmp_path / "in.mbox", [
        _message(1, "ธนาคารตัวอย่าง <noreply@examplebank.co.th>", "แจ้งเตือนการโอนเงิน",
                 plain="มีการโอนเงินออกจากบัญชีของท่าน 500 บาท", charset="tis-620"),
    ])
    _run(monkeypatch, tmp_path / "in.mbox", "--out", tmp_path / "out")
    [row] = [r for rows in _all_rows(tmp_path / "out").values() for r in rows]
    assert row["subject"] == "แจ้งเตือนการโอนเงิน"
    assert row["body"] == "มีการโอนเงินออกจากบัญชีของท่าน 500 บาท"
    assert row["lang"] == "th" and row["label"] == ""
    # preprocess.py เลือกคอลัมน์ text ก่อน body โมเดลจึงได้เรียนจากหัวข้อด้วย เหมือนตอนใช้งานจริง
    assert row["text"] == "แจ้งเตือนการโอนเงิน\nมีการโอนเงินออกจากบัญชีของท่าน 500 บาท"


def test_train_side_can_keep_more_mail_per_sender(tmp_path, monkeypatch):
    bank = "Bank <alerts@examplebank.com>"
    subjects = ["Statement", "Sign-in alert", "Card alert", "Limit change", "New payee"]
    _mbox(tmp_path / "in.mbox", [_message(i, bank, s, plain=f"Notice about {s.lower()}.", day=10 - i)
                                 for i, s in enumerate(subjects)])
    # test_fraction ใกล้ 0 ผู้ส่งไปฝั่งเทรน ใกล้ 1 ไปฝั่งทดสอบ (แฮชคงที่ ตรวจไว้ก่อน)
    assert conv.split_of("examplebank.com", 0.0001) == "train"
    assert conv.split_of("examplebank.com", 0.9999) == "test"
    for fraction, side, kept in ((0.0001, "train", 4), (0.9999, "test", 1)):
        out = tmp_path / f"out-{side}"
        _run(monkeypatch, tmp_path / "in.mbox", "--out", out, "--test-fraction", fraction,
             "--per-sender", 1, "--train-per-sender", 4)
        assert len(_all_rows(out)[side]) == kept


@pytest.mark.parametrize("address, group", [
    ("alerts@examplebank.com", "examplebank.com"),
    ("noreply@mail.examplebank.com", "examplebank.com"),      # โดเมนย่อยเป็นผู้ส่งเดียวกัน
    ("noreply@id.exampleshop.co.th", "exampleshop.co.th"),    # suffix สองชั้นของไทย
    ("A.Friend@gmail.com", "a.friend@gmail.com"),             # อีเมลฟรี: คนละคนกัน ใช้ที่อยู่เต็ม
    ("", "(unknown)"),
])
def test_sender_group(address, group):
    assert conv.sender_group(address) == group


def test_split_is_stable_per_sender_and_uses_both_sides():
    groups = [f"sender{i}.example.com" for i in range(60)]
    first = [conv.split_of(g, 0.5) for g in groups]
    assert first == [conv.split_of(g, 0.5) for g in groups]
    assert set(first) == {"test", "train"}


def test_per_sender_cap_counts_otp_variants_as_one_subject(tmp_path, monkeypatch):
    bank = "Bank <alerts@examplebank.com>"
    _mbox(tmp_path / "in.mbox", [
        _message(1, bank, "Your OTP is 111111", plain="Use this code to sign in.", day=5),
        _message(2, bank, "Your OTP is 222222", plain="Use this code to confirm a payment.", day=4),
        _message(3, bank, "Monthly statement", plain="Your statement is ready.", day=3),
        _message(4, bank, "New sign-in", plain="We noticed a new sign-in.", day=2),
        _message(5, bank, "Card alert", plain="A card payment was made.", day=1),
    ])
    _run(monkeypatch, tmp_path / "in.mbox", "--out", tmp_path / "out")
    rows = _all_rows(tmp_path / "out")
    kept = [r for split in rows.values() for r in split]
    assert {r["subject"] for r in kept} == {"Your OTP is 111111", "Monthly statement", "New sign-in"}
    assert sum(bool(split) for split in rows.values()) == 1   # ผู้ส่งเดียวอยู่ฝั่งเดียว


def test_own_mail_is_excluded_by_sent_label_and_by_owner_of_each_file(tmp_path, monkeypatch):
    other = "other.owner@gmail.com"
    _mbox(tmp_path / "a.mbox", [
        _message(1, "Shop <news@exampleshop.com>", "Order confirmed", plain="Your order is confirmed."),
        _message(2, f"Me <{OWNER}>", "Re: order", plain="Thank you.", labels="ส่งแล้ว", delivered=False),
        _message(3, f"Me <{OWNER}>", "Note to self", plain="Buy paper.", delivered=False),
    ])
    _mbox(tmp_path / "b.mbox", [   # ส่งออกจากอีกบัญชี เจ้าของคนละคน
        _message(4, "Courier <track@examplecourier.com>", "Parcel on the way", plain="Arrives tomorrow.", to=other),
        _message(5, f"Other <{other}>", "Reminder", plain="Bring the report.", to=other, delivered=False),
    ])
    _run(monkeypatch, tmp_path / "a.mbox", tmp_path / "b.mbox", "--out", tmp_path / "out")
    kept = {r["subject"] for rows in _all_rows(tmp_path / "out").values() for r in rows}
    assert kept == {"Order confirmed", "Parcel on the way"}


def test_output_inside_the_repo_is_refused(tmp_path, monkeypatch):
    _mbox(tmp_path / "in.mbox", [_message(1, "Shop <news@exampleshop.com>", "Hello", plain="Hello there.")])
    raw = _ML_DIR / "data" / "raw"
    with pytest.raises(SystemExit):
        _run(monkeypatch, tmp_path / "in.mbox", "--out", raw)
    assert not list(raw.glob("label_*.xlsx"))


def test_existing_sheets_are_not_overwritten_without_a_flag(tmp_path, monkeypatch):
    _mbox(tmp_path / "in.mbox", [_message(1, "Shop <news@exampleshop.com>", "Hello", plain="Hello there.")])
    _run(monkeypatch, tmp_path / "in.mbox", "--out", tmp_path / "out")
    with pytest.raises(SystemExit):
        _run(monkeypatch, tmp_path / "in.mbox", "--out", tmp_path / "out")


def test_update_keeps_labels_and_appends_new_mail(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _mbox(tmp_path / "a.mbox", [
        _message("a1", "Shop <news@exampleshop.com>", "Order confirmed", plain="Your order is confirmed."),
        _message("a2", "Bank <alerts@examplebank.com>", "Statement ready", plain="Your statement is ready."),
    ])
    _run(monkeypatch, tmp_path / "a.mbox", "--out", out)
    labelled = {}
    for split, rows in _all_rows(out).items():
        for row in rows:
            row["label"] = "legit" if row["subject"] == "Order confirmed" else "ad"
            labelled[row["id"]] = row["label"]
        conv.write_xlsx(out / f"label_{split}.xlsx", rows)

    _mbox(tmp_path / "b.mbox", [
        _message("a1", "Shop <news@exampleshop.com>", "Order confirmed", plain="Your order is confirmed."),
        _message("b2", "Uni <registrar@exampleuni.ac.th>", "ประกาศผลสอบ", plain="ประกาศผลสอบกลางภาคแล้ว",
                 labels="Inbox,legit"),
        _message("b3", "Courier <track@examplecourier.com>", "Parcel on the way", plain="Arrives tomorrow."),
    ])
    _run(monkeypatch, tmp_path / "a.mbox", tmp_path / "b.mbox", "--out", out, "--update", "--gmail-label", "legit=legit")

    after = _all_rows(out)
    for rows in after.values():
        old = [r for r in rows if r["id"] in labelled]
        assert rows[:len(old)] == old                       # แถวเดิมอยู่ต้นไฟล์ แถวใหม่ต่อท้าย
    every = [r for rows in after.values() for r in rows]
    assert {r["id"]: r["label"] for r in every if r["id"] in labelled} == labelled
    new = {r["sender_group"]: r["label"] for r in every if r["id"] not in labelled}
    assert new == {"exampleuni.ac.th": "legit", "examplecourier.com": ""}
    assert len(list(out.glob("label_*.backup-*.xlsx"))) == 2


def test_update_refuses_while_the_sheet_is_open_in_excel(tmp_path, monkeypatch):
    _mbox(tmp_path / "in.mbox", [_message(1, "Shop <news@exampleshop.com>", "Hello", plain="Hello there.")])
    out = tmp_path / "out"
    _run(monkeypatch, tmp_path / "in.mbox", "--out", out)
    (out / "~$label_test.xlsx").write_text("lock", encoding="utf-8")
    with pytest.raises(SystemExit):
        _run(monkeypatch, tmp_path / "in.mbox", "--out", out, "--update")


def test_sheet_saved_by_a_spreadsheet_app_feeds_preprocess(tmp_path, monkeypatch):
    """ติดป้ายด้วย openpyxl (บันทึกข้อความแบบ shared strings เหมือน Excel) แล้วส่งเข้า preprocess.py"""
    openpyxl = pytest.importorskip("openpyxl")
    pp_spec = importlib.util.spec_from_file_location("ml_preprocess_for_sheet", _ML_DIR / "preprocess.py")
    pp = importlib.util.module_from_spec(pp_spec)
    pp_spec.loader.exec_module(pp)

    _mbox(tmp_path / "in.mbox", [
        _message(1, "Shop <news@exampleshop.com>", "Order confirmed", plain="Your order is confirmed."),
        _message(2, "Support <help@secure-examplebank.net>", "Verify your account", plain="Confirm your password now."),
        _message(3, "Deals <deals@exampledeals.com>", "Big sale", plain="Everything is half price."),
        _message(4, "Friend <a.friend@gmail.com>", "Hello", plain="See you on Friday."),
    ])
    out = tmp_path / "out"
    _run(monkeypatch, tmp_path / "in.mbox", "--out", out)
    wanted = {"Order confirmed": "legit", "Verify your account": "phishing", "Big sale": "ad", "Hello": None}
    sheets = [out / "label_test.xlsx", out / "label_train.xlsx"]
    for path in sheets:
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        header = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2):
            row[header.index("label")].value = wanted[row[header.index("subject")].value]
        wb.save(path)

    every = [r for path in sheets for r in conv.read_xlsx(path)]
    assert {r["subject"]: r["label"] or None for r in every} == wanted

    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(pp, "RAW_DIR", raw)
    df = pp.load_raw_datasets(extra_files=sheets)
    # ad กับแถวที่ไม่ได้ติดป้ายถูกตัดทิ้ง เหลือ legit = 0 และ phishing = 1
    assert sorted(df["label"]) == [0, 1]
