"""
สร้าง backend/app/data/known_org_domains.txt จากรายชื่อ Tranco (decisions.md ข้อ 28)

    python scripts/build_known_org_list.py "C:/path/to/tranco_XXXX-1m.csv/top-1m.csv" --list-id PY4VJ

เอา N อันดับแรก (ค่าเริ่มต้น 10,000) ตัดแพลตฟอร์มเปิดและอีเมลฟรีออก (ใช้รายชื่อเดียวกับ sender_rules.py)
ไฟล์ Tranco เป็นข้อมูลที่ดาวน์โหลดมา อ่านเป็นข้อความอย่างเดียว ไม่รันอะไรจากไฟล์นั้น
"""
import argparse
import hashlib
import re
from datetime import date
from pathlib import Path

from app.services.sender_rules import FREEMAIL, KNOWN_ORG_FILE, OPEN_PLATFORMS

_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tranco_csv", type=Path, help="ไฟล์ top-1m.csv ของ Tranco (rank,domain)")
    parser.add_argument("--top", type=int, default=10_000)
    parser.add_argument("--list-id", required=True, help="รหัสรายชื่อ Tranco เช่น PY4VJ (ใช้อ้างอิงในเล่ม)")
    args = parser.parse_args()

    raw = args.tranco_csv.read_bytes()
    domains = []
    for line in raw.decode("utf-8").splitlines():
        rank, _, domain = line.strip().partition(",")
        if not rank.isdigit():
            continue
        if int(rank) > args.top:
            break
        domain = domain.strip().lower()
        if _DOMAIN.match(domain) and domain not in OPEN_PLATFORMS and domain not in FREEMAIL:
            domains.append(domain)

    header = [
        f"# รายชื่อองค์กรที่รู้จักสำหรับกฎ \"ผู้ส่งและลิงก์สอดคล้อง\" (decisions.md ข้อ 28)",
        f"# ที่มา: Tranco list {args.list_id} (https://tranco-list.eu/list/{args.list_id}) {args.top:,} อันดับแรก",
        f"# ไฟล์ต้นทาง SHA-256 {hashlib.sha256(raw).hexdigest()}",
        f"# ตัดแพลตฟอร์มเปิดและอีเมลฟรีออกแล้ว เหลือ {len(domains):,} โดเมน สร้างเมื่อ {date.today().isoformat()}",
        "# สร้างใหม่ด้วย scripts/build_known_org_list.py ห้ามแก้มือ",
    ]
    KNOWN_ORG_FILE.parent.mkdir(parents=True, exist_ok=True)
    KNOWN_ORG_FILE.write_text("\n".join(header + sorted(set(domains))) + "\n", encoding="utf-8")
    print(f"เขียน {len(set(domains)):,} โดเมนลง {KNOWN_ORG_FILE}")


if __name__ == "__main__":
    main()
