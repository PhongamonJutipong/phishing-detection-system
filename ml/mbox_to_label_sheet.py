"""
แปลงอีเมลที่ส่งออกจาก Gmail (Google Takeout ไฟล์ .mbox) เป็นไฟล์ Excel สำหรับติดป้ายด้วยมือ

ใช้สร้างชุดทดสอบจากอีเมลจริง และข้อมูลเทรนจากอีเมลจริงส่วนที่เหลือ
ใช้แค่ไลบรารีมาตรฐาน รันด้วย Python ที่ติดตั้งอยู่ได้เลย ไม่ต้องมี .venv

รัน:
    python ml/mbox_to_label_sheet.py "C:/path/to/Takeout/Mail" --out "C:/path/to/real-email-data"

ผลลัพธ์ (ต้องอยู่นอกโฟลเดอร์โปรเจค สคริปต์ไม่ยอมเขียนลงในโปรเจค)
    label_test.xlsx   ชุดทดสอบ ห้ามนำไปเทรนเด็ดขาด
    label_train.xlsx  ข้อมูลเทรน ติดป้ายแล้วใช้กับ preprocess.py --extra-file ได้

คอลัมน์ text = หัวข้อ + เนื้อหา ไว้ให้ preprocess.py อ่าน (เลือกคอลัมน์ text ก่อน body) โมเดลจึงเรียนจากหัวข้อด้วย
เหมือนตอนใช้งานจริงที่ระบบวิเคราะห์ทั้งหัวข้อและเนื้อหา ไม่ต้องแก้คอลัมน์นี้

ติดป้ายในคอลัมน์ label (มีตัวเลือกให้กด): phishing / legit / ad
  ad = โฆษณาหรือสแปมที่ไม่ได้หลอกเอาข้อมูล (spam ไม่ใช่ phishing) preprocess.py ไม่รู้จักป้ายนี้จึงตัดทิ้งเอง
  แถวที่ยังไม่ได้ติดป้ายก็ถูกตัดทิ้งเหมือนกัน

ทำไมต้องอยู่นอกโปรเจค
  - preprocess.py อ่านทุกไฟล์ใน ml/data/raw/ ไปเทรนอัตโนมัติ ชุดทดสอบที่วางไว้ตรงนั้นจะรั่วเข้าข้อมูลเทรน
  - เป็นอีเมลส่วนตัว ต้องไม่หลุดขึ้น git

กติกาการแบ่ง (กันไม่ให้โมเดลแค่จำแม่แบบ แบบที่เกิดกับ tu_scam_dataset ใน decisions.md ข้อ 9)
  - แบ่งตามผู้ส่ง ไม่ใช่สุ่มรายฉบับ ผู้ส่งเดียวกันอยู่ฝั่งเดียวเสมอ ใช้แฮชคงที่ ส่งออกใหม่ก็ได้ฝั่งเดิม
    ผู้ส่งคือโดเมน ยกเว้นผู้ให้บริการอีเมลฟรี (gmail.com ฯลฯ) ใช้ที่อยู่เต็ม เพราะเป็นคนละคนกัน
  - ผู้ส่งเดียวกันเก็บไม่เกิน --per-sender ฉบับ (ฉบับล่าสุดก่อน) และไม่เอาหัวข้อซ้ำ
    หัวข้อที่ต่างกันแค่ตัวเลขถือว่าซ้ำ เช่น รหัส OTP ลดงานติดป้าย และไม่ให้ผู้ส่งรายใหญ่รายเดียวท่วมชุดทดสอบ
  - ฝั่งเทรนตั้งเพดานแยกได้ด้วย --train-per-sender เพราะข้อมูลเทรนยิ่งมากยิ่งดี และไม่กระทบชุดทดสอบ
    (ใช้กับอีเมลที่ติดป้ายไว้ใน Gmail แล้วเติมด้วย --gmail-label จะไม่เพิ่มงานติดป้าย)

ตัดทิ้ง: อีเมลที่ตัวเองส่งหรือฉบับร่าง (ป้าย Sent/Draft และอีเมลจากเจ้าของกล่องจดหมาย),
อีเมลภาษาอื่นนอกจากไทยและอังกฤษ, ฉบับซ้ำ, ฉบับที่ไม่มีเนื้อหา

เนื้อหาใช้ข้อความจากส่วน HTML ก่อน (ใกล้กับที่ส่วนขยายอ่านจากหน้าจอ) ไม่มีจึงใช้ส่วนข้อความล้วน
ตัดเนื้อหาที่ยาวเกิน 30,000 ตัวอักษร เพราะ Excel เก็บได้ไม่เกิน 32,767 ตัวอักษรต่อช่อง
ลิงก์เก็บเป็น [{href, text}] รูปแบบเดียวกับที่ส่วนขยายส่งให้ /api/v1/analyze

เพิ่มอีเมลชุดใหม่เข้าไฟล์ที่ติดป้ายไปแล้ว (--update)
    python ml/mbox_to_label_sheet.py "C:/path/to/emailSource" --out "C:/path/to/real-email-data" --update
  แถวเดิมและป้ายที่ติดไว้อยู่ครบทุกแถว อีเมลใหม่ต่อท้ายไฟล์ (ป้ายยังว่าง) ส่วนอีเมลที่มีในไฟล์แล้วไม่ถูกเพิ่มซ้ำ
  ผู้ส่งที่มีอยู่แล้วนับรวมกับแถวเดิมตอนจำกัด --per-sender และอยู่ฝั่งเดิมเสมอ
  สำรองไฟล์เดิมไว้เป็น label_<ชุด>.backup-<วันเวลา>.xlsx ก่อนเขียน และไม่ทำงานถ้าไฟล์เปิดอยู่ใน Excel

เติมป้ายจากป้ายของ Gmail (--gmail-label)
    --gmail-label legit=legit       อีเมลที่ติดป้าย "legit" ไว้ใน Gmail ได้ป้าย legit ทันที
  ใช้กับอีเมลใหม่เท่านั้น ไม่แตะป้ายที่ติดไว้แล้ว ควรสุ่มตรวจหลังเติม

สคริปต์พิมพ์ออกหน้าจอแค่จำนวน ไม่พิมพ์เนื้อหา หัวข้อ หรือที่อยู่อีเมลใด ๆ
"""
import argparse
import email
import email.policy
import hashlib
import json
import mailbox
import os
import re
import shutil
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parents[1]

# เพดานเดียวกับ backend/app/schemas.py และ extension/email_scanner.js
MAX_LINKS = 200
MAX_LINK_HREF = 2048
MAX_LINK_TEXT = 500
MAX_SUBJECT = 1000
MAX_CELL = 30_000

# ค่าเดียวกับ THAI_RATIO_THRESHOLD ใน common/text_cleaning.py
THAI_RATIO_THRESHOLD = 0.15
# ช่วงรหัสอักษรเดียวกับ _OTHER_SCRIPT_RANGES ใน preprocess.py
# เขียนเป็นรหัส ไม่ใช่ตัวอักษรจริง เพื่อให้ไฟล์นี้ไม่มีภาษาอื่นปนอยู่เสียเอง
_OTHER_SCRIPT_RANGES = (
    (0x4E00, 0x9FFF), (0x3040, 0x30FF), (0xAC00, 0xD7AF), (0x0400, 0x04FF),
    (0x0600, 0x06FF), (0x0590, 0x05FF), (0x0900, 0x097F),
)
_OTHER_SCRIPTS = re.compile("[" + "".join(f"{chr(lo)}-{chr(hi)}" for lo, hi in _OTHER_SCRIPT_RANGES) + "]")
_THAI = re.compile("[\u0e00-\u0e7f]")
_LATIN = re.compile(r"[A-Za-z]")
_URL_OR_ADDRESS = re.compile(r"http\S+|www\.\S+|\S+@\S+")
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")

FREEMAIL = frozenset({
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.co.th", "outlook.com", "outlook.co.th",
    "live.com", "msn.com", "yahoo.com", "yahoo.co.th", "icloud.com", "me.com", "aol.com",
    "proton.me", "protonmail.com",
})
# โดเมนที่จดทะเบียนอยู่ใต้ suffix สองชั้น ใช้แค่จัดกลุ่มผู้ส่ง ไม่ต้องแม่นเท่า Public Suffix List
_MULTI_PART_SUFFIXES = frozenset({
    "co.th", "ac.th", "go.th", "or.th", "in.th", "mi.th", "net.th",
    "co.uk", "org.uk", "ac.uk", "com.au", "com.sg", "com.my",
})
# "ส่งแล้ว" คือชื่อป้าย Sent ของบัญชี Gmail ภาษาไทย (พบในไฟล์ Takeout จริง)
EXCLUDED_LABELS_DEFAULT = ("Sent", "Draft", "Drafts", "Chat", "ส่งแล้ว")
SPLIT_SALT = "phishmail-split-v1"
LABEL_CHOICES = ("phishing", "legit", "ad")
COLUMNS = ("id", "label", "lang", "sender_group", "sender", "date", "gmail_labels", "subject", "body", "links", "text")
_WIDTHS = {"id": 14, "label": 11, "lang": 6, "sender_group": 26, "sender": 32, "date": 17,
           "gmail_labels": 24, "subject": 45, "body": 90, "links": 30, "text": 12}


# ---------------------------------------------------------------- อ่านอีเมล

class _HtmlText(HTMLParser):
    """แปลง HTML เป็นข้อความ และเก็บลิงก์ (ปลายทาง, ข้อความที่แสดง)"""

    _SKIP = {"script", "style", "title", "noscript"}
    _BLOCK = {"p", "div", "br", "tr", "li", "ul", "ol", "table", "section", "article", "header", "footer",
              "blockquote", "hr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._skip = 0
        self._anchor: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")
        if tag == "a":
            self._close_anchor()
            self._anchor = ((dict(attrs).get("href") or "").strip(), [])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag == "a":
            self._close_anchor()

    def handle_endtag(self, tag):
        if tag in self._SKIP:
            self._skip = max(self._skip - 1, 0)
        elif tag in self._BLOCK:
            self.parts.append("\n")
        if tag == "a":
            self._close_anchor()

    def handle_data(self, data):
        if self._skip:
            return
        self.parts.append(data)
        if self._anchor is not None:
            self._anchor[1].append(data)

    def _close_anchor(self):
        if self._anchor is not None:
            href, texts = self._anchor
            self.links.append((href, " ".join("".join(texts).split())))
            self._anchor = None

    def close(self):
        super().close()
        self._close_anchor()


def _clean_text(text: str) -> str:
    text = text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = (re.sub(r"[ \t\f\v]+", " ", line).strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _content(part) -> str:
    try:
        return part.get_content()
    except Exception:  # charset ที่ Python ไม่รู้จัก หรือส่วนที่เข้ารหัสผิด
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def _limit_links(raw: list[tuple[str, str]]) -> list[dict]:
    """เฉพาะลิงก์เว็บ ไม่ซ้ำ และไม่เกินเพดานของ API (เหมือน EmailScanner.collectLinks)"""
    links, seen = [], set()
    for href, text in raw:
        if not re.match(r"https?://", href, re.IGNORECASE) or len(href) > MAX_LINK_HREF:
            continue
        text = text[:MAX_LINK_TEXT]
        if (href, text) in seen:
            continue
        seen.add((href, text))
        links.append({"href": href, "text": text})
        if len(links) >= MAX_LINKS:
            break
    while links and len(json.dumps(links, ensure_ascii=False)) > MAX_CELL:
        links.pop()
    return links


def body_and_links(msg) -> tuple[str, list[dict]]:
    body, links = "", []
    html_part = msg.get_body(preferencelist=("html",))
    if html_part is not None:
        parser = _HtmlText()
        try:
            parser.feed(_content(html_part))
            parser.close()
        except Exception:
            pass
        body = _clean_text("".join(parser.parts))
        links = _limit_links(parser.links)
    if not body:
        plain = msg.get_body(preferencelist=("plain",))
        body = _clean_text(_content(plain)) if plain is not None else ""
    return body, links


def language_of(text: str) -> str | None:
    """'th' ถ้ามีอักษรไทยถึงเกณฑ์ ไม่งั้น 'en' (หลักเดียวกับ detect_language) ไม่มีตัวอักษรเลย = None"""
    text = _URL_OR_ADDRESS.sub(" ", text)
    th, en = len(_THAI.findall(text)), len(_LATIN.findall(text))
    if th + en == 0:
        return None
    return "th" if th / (th + en) >= THAI_RATIO_THRESHOLD else "en"


def sender_group(address: str) -> str:
    """ผู้ส่งสำหรับแบ่งชุด: โดเมนที่จดทะเบียน หรือที่อยู่เต็มถ้าเป็นผู้ให้บริการอีเมลฟรี"""
    address = address.strip().lower()
    if "@" not in address:
        return "(unknown)"
    domain = address.rsplit("@", 1)[1].strip(". >")
    if domain in FREEMAIL:
        return address
    labels = domain.split(".")
    keep = 3 if len(labels) >= 3 and ".".join(labels[-2:]) in _MULTI_PART_SUFFIXES else 2
    return ".".join(labels[-keep:])


def split_of(group: str, test_fraction: float) -> str:
    value = int(hashlib.sha256(f"{SPLIT_SALT}|{group}".encode("utf-8")).hexdigest()[:8], 16) / 0x1_0000_0000
    return "test" if value < test_fraction else "train"


def _template(text: str) -> str:
    """ข้อความที่ต่างกันแค่ตัวเลข (รหัส OTP ยอดเงิน วันที่) ถือว่าเป็นแม่แบบเดียวกัน"""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", text.lower())).strip()


def iter_messages(paths: list[Path]):
    def factory(f):
        return email.message_from_binary_file(f, policy=email.policy.default)

    for index, path in enumerate(paths):
        box = mailbox.mbox(str(path), factory=factory, create=False)
        try:
            for key in box.iterkeys():
                try:
                    yield index, box[key]
                except Exception:
                    yield index, None
        finally:
            box.close()


# ---------------------------------------------------------------- เขียน Excel

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

_CONTENT_TYPES = (
    _XML_DECL + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    '</Types>'
)
_ROOT_RELS = (
    _XML_DECL + f'<Relationships xmlns="{_NS_PKG_REL}">'
    f'<Relationship Id="rId1" Type="{_NS_REL}/officeDocument" Target="xl/workbook.xml"/>'
    '</Relationships>'
)
_WORKBOOK_RELS = (
    _XML_DECL + f'<Relationships xmlns="{_NS_PKG_REL}">'
    f'<Relationship Id="rId1" Type="{_NS_REL}/worksheet" Target="worksheets/sheet1.xml"/>'
    f'<Relationship Id="rId2" Type="{_NS_REL}/styles" Target="styles.xml"/>'
    '</Relationships>'
)
_STYLES = (
    _XML_DECL + f'<styleSheet xmlns="{_NS_MAIN}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>'
)


def _col(index: int) -> str:
    return chr(ord("A") + index)  # มีไม่กี่คอลัมน์ ไม่เกิน Z


def _xml_text(value) -> str:
    return escape(_XML_ILLEGAL.sub("", str(value)))


def read_xlsx(path: Path) -> list[dict]:
    """
    อ่านแผ่นแรกของไฟล์ที่สคริปต์นี้เขียน รวมถึงหลังผ่านการติดป้ายและบันทึกใน Excel แล้ว
    (Excel เปลี่ยนข้อความไปเก็บใน sharedStrings.xml) ใช้แค่ไลบรารีมาตรฐาน ไม่ต้องมี openpyxl
    """
    import xml.etree.ElementTree as ET

    ns = {"m": _NS_MAIN}

    def text_of(node) -> str:
        if node is None:
            return ""
        return "".join(t.text or "" for t in node.findall("m:t", ns)) + \
            "".join(t.text or "" for t in node.findall("m:r/m:t", ns))

    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = [text_of(si) for si in ET.fromstring(zf.read("xl/sharedStrings.xml")).findall("m:si", ns)]
        first_sheet = ET.fromstring(zf.read("xl/workbook.xml")).find("m:sheets/m:sheet", ns)
        rel_id = first_sheet.get(f"{{{_NS_REL}}}id")
        target = next(
            rel.get("Target") for rel in ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            if rel.get("Id") == rel_id
        )
        sheet_path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
        sheet = ET.fromstring(zf.read(sheet_path))

    table = []
    for row in sheet.findall("m:sheetData/m:row", ns):
        cells = {}
        for cell in row.findall("m:c", ns):
            column = re.match(r"[A-Z]+", cell.get("r", "")).group(0)
            kind, value = cell.get("t"), cell.find("m:v", ns)
            if kind == "s":
                cells[column] = shared[int(value.text)] if value is not None else ""
            elif kind == "inlineStr":
                cells[column] = text_of(cell.find("m:is", ns))
            else:
                cells[column] = value.text if value is not None and value.text else ""
        table.append(cells)
    if not table:
        return []
    header = table[0]
    rows = [{name: cells.get(column, "") for column, name in header.items()} for cells in table[1:]]
    return [row for row in rows if any(row.values())]


def write_xlsx(path: Path, rows: list[dict]) -> None:
    """ไฟล์ Excel แผ่นเดียว หัวตารางตรึงไว้ มีตัวกรอง และคอลัมน์ label เลือกจากรายการได้"""
    last_col, last_row = _col(len(COLUMNS) - 1), len(rows) + 1
    label_col = _col(COLUMNS.index("label"))
    xml_rows = ['<row r="1">' + "".join(
        f'<c r="{_col(i)}1" t="inlineStr" s="1"><is><t>{_xml_text(name)}</t></is></c>'
        for i, name in enumerate(COLUMNS)
    ) + "</row>"]
    for n, row in enumerate(rows, start=2):
        # คอลัมน์ text สร้างจากหัวข้อกับเนื้อหาเสมอ (แถวจากไฟล์รุ่นก่อนที่ยังไม่มีคอลัมน์นี้ก็ได้ด้วย)
        # หัวข้อไม่เกิน 1,000 + เนื้อหาไม่เกิน 30,000 ตัวอักษร จึงไม่เกินเพดานต่อช่องของ Excel
        row = {**row, "text": f"{row.get('subject') or ''}\n{row.get('body') or ''}".strip()}
        cells = []
        for i, name in enumerate(COLUMNS):
            value = row.get(name)
            if value in (None, ""):
                continue  # ช่องว่างจริง pandas จึงอ่านเป็นค่าว่าง แถวที่ยังไม่ติดป้ายจะถูกตัดทิ้ง
            cells.append(f'<c r="{_col(i)}{n}" t="inlineStr"><is><t xml:space="preserve">{_xml_text(value)}</t></is></c>')
        xml_rows.append(f'<row r="{n}">{"".join(cells)}</row>')
    cols = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{_WIDTHS[name]}" customWidth="1"/>' for i, name in enumerate(COLUMNS)
    )
    sheet = (
        _XML_DECL + f'<worksheet xmlns="{_NS_MAIN}">'
        f'<dimension ref="A1:{last_col}{last_row}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        f'<cols>{cols}</cols>'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        f'<autoFilter ref="A1:{last_col}{last_row}"/>'
        '<dataValidations count="1"><dataValidation type="list" allowBlank="1" showErrorMessage="1" '
        f'sqref="{label_col}2:{label_col}{max(last_row, 2)}"><formula1>"{",".join(LABEL_CHOICES)}"</formula1>'
        '</dataValidation></dataValidations>'
        '</worksheet>'
    )
    workbook = (
        _XML_DECL + f'<workbook xmlns="{_NS_MAIN}" xmlns:r="{_NS_REL}">'
        '<sheets><sheet name="emails" sheetId="1" r:id="rId1"/></sheets>'
        '<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
        f'emails!$A$1:${last_col}${last_row}</definedName></definedNames>'
        '</workbook>'
    )
    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        zf.writestr("xl/styles.xml", _STYLES)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    os.replace(tmp, path)


# ---------------------------------------------------------------- ขั้นตอนหลัก

def _inside_repo(path: Path) -> bool:
    target = os.path.normcase(os.path.realpath(path))
    root = os.path.normcase(os.path.realpath(REPO_ROOT))
    return target == root or target.startswith(root + os.sep)


def _content_key(subject: str, body: str) -> str:
    return hashlib.sha256(_template(f"{subject}\n{body}").encode("utf-8")).hexdigest()


def collect(files: list[Path], excluded_labels: list[str], prefill: dict[str, str], stats: Counter,
            existing: list[dict] = ()) -> list[dict]:
    """
    อ่านทุกไฟล์แล้วคัดอีเมลที่ใช้ได้
    existing คือแถวที่อยู่ในไฟล์ติดป้ายแล้ว (โหมด --update) อีเมลเหล่านั้นไม่ถูกเพิ่มซ้ำ
    และอีเมลใหม่ที่ต่างจากแถวเดิมแค่ตัวเลขก็ถือว่าซ้ำ
    """
    excluded = {label.lower() for label in excluded_labels}
    known_ids = {row["id"] for row in existing}
    seen_content = {_content_key(row["subject"], row["body"]) for row in existing}
    seen_ids = set()
    # แยกตามไฟล์ เพราะแต่ละไฟล์อาจส่งออกมาจากคนละบัญชี
    delivered_to: dict[int, Counter] = defaultdict(Counter)
    records = []
    for index, msg in iter_messages(files):
        stats["read"] += 1
        if msg is None:
            stats["unreadable"] += 1
            continue
        try:
            labels = [l.strip() for l in str(msg.get("X-Gmail-Labels", "")).split(",") if l.strip()]
            for value in msg.get_all("Delivered-To", []):
                delivered_to[index][parseaddr(str(value))[1].lower()] += 1
            if any(l.lower() in excluded for l in labels):
                stats["excluded_label"] += 1
                continue
            message_id = str(msg.get("Message-ID", "")).strip()
            if message_id and message_id in seen_ids:
                stats["duplicate"] += 1
                continue
            seen_ids.add(message_id)

            subject = " ".join(str(msg.get("Subject", "")).split())[:MAX_SUBJECT]
            sender = " ".join(str(msg.get("From", "")).split())
            address = parseaddr(sender)[1]
            try:
                when = parsedate_to_datetime(str(msg.get("Date", "")))
                when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
                timestamp, date = when.timestamp(), when.isoformat(timespec="minutes")
            except (TypeError, ValueError, IndexError, OverflowError):
                timestamp, date = 0.0, ""
            body, links = body_and_links(msg)
            body = body[:MAX_CELL]
        except Exception:
            stats["unreadable"] += 1
            continue

        if not body:
            stats["empty"] += 1
            continue
        full_text = f"{subject}\n{body}"
        if _OTHER_SCRIPTS.search(full_text):
            stats["other_language"] += 1
            continue
        lang = language_of(full_text)
        if lang is None:
            stats["no_letters"] += 1
            continue
        content_key = _content_key(subject, body)
        record_id = hashlib.sha256((message_id or content_key).encode("utf-8")).hexdigest()[:12]
        if record_id in known_ids:
            stats["already_in_sheet"] += 1
            continue
        if content_key in seen_content:
            stats["duplicate"] += 1
            continue
        seen_content.add(content_key)

        records.append({
            "id": record_id,
            "label": next((prefill[l.lower()] for l in labels if l.lower() in prefill), ""),
            "lang": lang,
            "sender_group": sender_group(address),
            "sender": sender,
            "date": date,
            "gmail_labels": ",".join(labels),
            "subject": subject,
            "body": body,
            "links": json.dumps(links, ensure_ascii=False) if links else "",
            "_from": address.lower(),
            "_ts": timestamp,
        })

    # อีเมลที่เจ้าของกล่องจดหมายส่งเอง (กรณีชื่อป้าย Sent ไม่ตรงกับที่ตั้งไว้)
    # เจ้าของของแต่ละไฟล์คือที่อยู่ที่พบบ่อยที่สุดในหัว Delivered-To ตัดอีเมลจากเจ้าของทุกไฟล์
    owners = {counter.most_common(1)[0][0] for counter in delivered_to.values() if counter}
    before = len(records)
    records = [r for r in records if r["_from"] not in owners]
    stats["from_owner"] += before - len(records)
    return records


def select(records: list[dict], per_sender: int, test_fraction: float, stats: Counter,
           existing: list[dict] = (), train_per_sender: int | None = None) -> list[dict]:
    """
    เลือกไม่เกิน per_sender ฉบับต่อผู้ส่ง (ฝั่งเทรนใช้ train_per_sender ถ้าระบุ) หัวข้อไม่ซ้ำกัน
    แถวเดิม (existing) นับรวมในเพดานด้วย และผู้ส่งที่มีแถวเดิมอยู่ฝั่งเดิมเสมอ
    """
    train_cap = train_per_sender or per_sender
    subjects: dict[str, set] = defaultdict(set)
    fixed_split = {}
    for row in existing:
        subjects[row["sender_group"]].add(_template(row["subject"]))
        fixed_split.setdefault(row["sender_group"], row["split"])
    groups = defaultdict(list)
    for record in records:
        groups[record["sender_group"]].append(record)
    selected = []
    for group, items in groups.items():
        items.sort(key=lambda r: r["_ts"], reverse=True)
        seen = subjects[group]
        split = fixed_split.get(group) or split_of(group, test_fraction)
        cap = train_cap if split == "train" else per_sender
        for record in items:
            key = _template(record["subject"])
            if key in seen:
                stats["same_subject"] += 1
                continue
            if len(seen) >= cap:
                stats["over_cap"] += 1
                continue
            seen.add(key)
            record["split"] = split
            selected.append(record)
    return selected


# ชื่อป้ายของ Gmail ขึ้นกับภาษาของบัญชี (ภาษาไทยคือชื่อที่พบในไฟล์ Takeout จริง) ใช้แค่นับสรุป
_LABEL_HINTS = {
    "สแปม": ("spam", "สแปม"),
    "อัปเดต": ("updates", "อัปเดต"),
    "การซื้อ": ("purchases", "การซื้อ"),
    "โปรโมชัน": ("promotions", "โปรโมชัน"),
}


def _describe(rows: list[dict]) -> str:
    langs = Counter(r["lang"] for r in rows)

    def with_label(words):
        return sum(any(w in r["gmail_labels"].lower() for w in words) for r in rows)

    hints = " | ".join(f"{name} {with_label(words):,}" for name, words in _LABEL_HINTS.items())
    labels = Counter((r.get("label") or "").strip().lower() or "ยังไม่ติด" for r in rows)
    label_text = ", ".join(f"{name} {count:,}" for name, count in sorted(labels.items()))
    return (f"{len(rows):,} ฉบับ จากผู้ส่ง {len({r['sender_group'] for r in rows}):,} ราย "
            f"(ไทย {langs['th']:,} / อังกฤษ {langs['en']:,}) | {hints}\n    ป้าย: {label_text}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", type=Path, help="ไฟล์ .mbox หรือโฟลเดอร์ที่มีไฟล์ .mbox (เช่น Takeout/Mail)")
    parser.add_argument("--out", type=Path, required=True, help="โฟลเดอร์ผลลัพธ์ ต้องอยู่นอกโฟลเดอร์โปรเจค")
    parser.add_argument("--test-fraction", type=float, default=0.5, help="สัดส่วนผู้ส่งที่ไปอยู่ชุดทดสอบ (ค่าเริ่มต้น 0.5)")
    parser.add_argument("--per-sender", type=int, default=3, help="จำนวนฉบับสูงสุดต่อผู้ส่ง (ค่าเริ่มต้น 3)")
    parser.add_argument("--train-per-sender", type=int, default=None,
                        help="เพดานต่อผู้ส่งเฉพาะฝั่งเทรน (ค่าเริ่มต้นเท่ากับ --per-sender) ชุดทดสอบยังใช้ --per-sender")
    parser.add_argument("--exclude-labels", nargs="*", default=list(EXCLUDED_LABELS_DEFAULT), metavar="LABEL",
                        help='ป้ายของ Gmail ที่ไม่เอา (ค่าเริ่มต้น Sent Draft Drafts Chat) '
                             'เติม "Category Promotions" หรือ "หมวดหมู่โปรโมชัน" (บัญชีภาษาไทย) เพื่อลดงานติดป้ายโฆษณา')
    parser.add_argument("--gmail-label", nargs="+", default=[], metavar="GMAIL_LABEL=LABEL",
                        help="เติมป้ายให้อีเมลใหม่จากป้ายของ Gmail เช่น legit=legit (LABEL คือ phishing, legit หรือ ad)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--update", action="store_true",
                      help="เก็บแถวและป้ายเดิมไว้ทั้งหมด เพิ่มเฉพาะอีเมลใหม่ต่อท้ายไฟล์")
    mode.add_argument("--force", action="store_true", help="เขียนทับไฟล์ผลลัพธ์เดิม ป้ายที่ติดไว้แล้วจะหายหมด")
    args = parser.parse_args()

    if not 0 < args.test_fraction < 1:
        parser.error("--test-fraction ต้องอยู่ระหว่าง 0 ถึง 1")
    if args.per_sender < 1 or (args.train_per_sender is not None and args.train_per_sender < 1):
        parser.error("--per-sender และ --train-per-sender ต้องมีค่าอย่างน้อย 1")
    if _inside_repo(args.out):
        parser.error(
            "--out ต้องอยู่นอกโฟลเดอร์โปรเจค: ไฟล์มีอีเมลส่วนตัวซึ่งต้องไม่หลุดขึ้น git "
            "และถ้าอยู่ใน ml/data/raw/ ชุดทดสอบจะถูก preprocess.py นำไปเทรน"
        )
    prefill = {}
    for item in args.gmail_label:
        name, _, value = item.rpartition("=")
        value = value.strip().lower()
        if not name.strip() or value not in LABEL_CHOICES:
            parser.error(f"--gmail-label ต้องอยู่ในรูป ป้ายของ Gmail=ป้าย ({'/'.join(LABEL_CHOICES)}): {item}")
        prefill[name.strip().lower()] = value

    outputs = {split: args.out / f"label_{split}.xlsx" for split in ("test", "train")}
    present = [p for p in outputs.values() if p.exists()]
    if present and not (args.update or args.force):
        parser.error(f"มีไฟล์อยู่แล้ว {[p.name for p in present]} ไม่เขียนทับเพราะอาจมีป้ายที่ติดไว้ "
                     "ใส่ --update เพื่อเพิ่มอีเมลใหม่โดยเก็บป้ายเดิม หรือ --force เพื่อเขียนทับทั้งหมด")
    locked = [p.name for p in present if p.with_name("~$" + p.name).exists()]
    if locked:
        parser.error(f"{locked} เปิดอยู่ใน Excel ให้บันทึกแล้วปิด Excel ก่อน "
                     "(ถ้าปิดแล้วยังขึ้นข้อความนี้ ให้ลบไฟล์ที่ขึ้นต้นด้วย ~$ ในโฟลเดอร์เดียวกัน)")

    files = []
    for item in args.inputs:
        if item.is_dir():
            files += sorted(item.rglob("*.mbox"))
        elif item.is_file():
            files.append(item)
        else:
            parser.error(f"ไม่พบ {item}")
    if not files:
        parser.error("ไม่พบไฟล์ .mbox")

    existing: dict[str, list[dict]] = {split: [] for split in outputs}
    if args.update:
        for split, path in outputs.items():
            if path.exists():
                existing[split] = read_xlsx(path)
                for row in existing[split]:
                    row["split"] = split
    all_existing = existing["test"] + existing["train"]

    stats: Counter = Counter()
    records = collect(files, args.exclude_labels, prefill, stats, all_existing)
    selected = select(records, args.per_sender, args.test_fraction, stats, all_existing, args.train_per_sender)

    args.out.mkdir(parents=True, exist_ok=True)
    print(f"อ่านอีเมล {stats['read']:,} ฉบับ จาก {len(files)} ไฟล์")
    if args.update:
        print(f"มีในไฟล์ติดป้ายอยู่แล้ว (ไม่เพิ่มซ้ำ): {stats['already_in_sheet']:,} ฉบับ")
    print(f"ตัดทิ้ง: ป้ายที่ไม่เอา {stats['excluded_label']:,} | ส่งโดยเจ้าของกล่อง {stats['from_owner']:,} | "
          f"อ่านไม่ได้ {stats['unreadable']:,} | ไม่มีเนื้อหา {stats['empty']:,} | ภาษาอื่น {stats['other_language']:,} | "
          f"ไม่มีตัวอักษร {stats['no_letters']:,} | ซ้ำ {stats['duplicate']:,}")
    caps = f"{args.per_sender}" + (f" (ฝั่งเทรน {args.train_per_sender})" if args.train_per_sender else "")
    print(f"ไม่เลือก: หัวข้อซ้ำในผู้ส่งเดียวกัน {stats['same_subject']:,} | เกิน {caps} ฉบับต่อผู้ส่ง {stats['over_cap']:,}")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for split, path in outputs.items():
        if path.exists():
            backup = path.with_name(f"{path.stem}.backup-{stamp}{path.suffix}")
            shutil.copy2(path, backup)
            print(f"สำรองไฟล์เดิมไว้ที่ {backup.name}")
        new_rows = sorted((r for r in selected if r["split"] == split), key=lambda r: (r["sender_group"], -r["_ts"]))
        rows = existing[split] + new_rows
        write_xlsx(path, rows)
        print(f"{path.name}: เพิ่มใหม่ {len(new_rows):,} | รวม {_describe(rows)}")
    if args.update:
        print("\nแถวใหม่อยู่ท้ายไฟล์ ใช้ตัวกรองคอลัมน์ label เลือก (Blanks) เพื่อดูเฉพาะแถวที่ยังไม่ติดป้าย")
    else:
        print("\nขั้นต่อไป: เปิด label_test.xlsx แล้วเลือกป้ายในคอลัมน์ label ทีละแถว (phishing / legit / ad)")
    print("ห้ามนำ label_test.xlsx ไปเทรน และอย่าคัดลอกไฟล์ใดเข้าโฟลเดอร์โปรเจค")


if __name__ == "__main__":
    main()
