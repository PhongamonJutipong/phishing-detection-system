# ที่มาของชุดข้อมูลและไฟล์ที่ไม่อยู่ใน git

ไฟล์ชุดข้อมูลภายนอกและไฟล์โมเดลไม่อยู่ใน git เมื่อข้อมูลบนเครื่องเก่าถูกลบ (2026-11-28) จึงต้องหามาใหม่ทั้งหมด
และเกือบหาไม่เจอเพราะไม่ได้จดที่มาไว้ เอกสารนี้มีไว้ให้โหลดชุดเดิมกลับมาได้ และตรวจได้ว่าเป็นไฟล์เดียวกันทุกไบต์

## ชุดข้อมูลที่ใช้เทรน

ตรวจค่า SHA-256 บน Windows ได้ด้วย `certutil -hashfile <ไฟล์> SHA256` หรือ PowerShell `Get-FileHash <ไฟล์>`

| ไฟล์ | ที่มา | แถวดิบ | ใช้ไหม | SHA-256 |
|---|---|---:|---|---|
| `CEAS_08.csv` | Kaggle [naserabdullahalam/phishing-email-dataset](https://www.kaggle.com/datasets/naserabdullahalam/phishing-email-dataset) | 39,154 | ใช้ | `22375e7d5f5a8229dbe987914ee9b3705656c590038662a7df6054629b376074` |
| `Enron.csv` | Kaggle (ชุดเดียวกัน) | 29,767 | ใช้ | `99933d3233510cf5dc2ee7768ddc609425cb8002bf5d7691d9a7157ffa5fd318` |
| `Ling.csv` | Kaggle (ชุดเดียวกัน) | 2,859 | ใช้ | `c133792260f18b251e9377b9cb31bef226322af6dc0d79841f61c67489929eca` |
| `SpamAssasin.csv` | Kaggle (ชุดเดียวกัน) | 5,809 | ใช้ | `3bfe8f8abff89f69a98456be50413c2fcb20a476141116dd84ee1507b980c00e` |
| `Nazario.csv` | Kaggle (ชุดเดียวกัน) ฟิชชิงจริงทั้งหมด | 1,565 | ใช้ | `b8fbc4158fbdfaff1ed98584c43d72e283c6352d7ade4d457d34c1d79488d184` |
| `Nigerian_Fraud.csv` | Kaggle (ชุดเดียวกัน) | 3,332 | ใช้ | `f5d6930763cae6feeae6484131c79655a7440abbb97d6f51eab757aea4e6ab4b` |
| `texts.json` | HuggingFace [ealvaradob/phishing-dataset](https://huggingface.co/datasets/ealvaradob/phishing-dataset) เฉพาะไฟล์นี้ | 20,137 | ใช้ | `2479fdb94abb59332cc747f7b823a1651921b9828240c5dad0ffdba66ab02581` |
| `tu_scam_dataset.csv.xlsx` | **ยังไม่ได้จดที่มา ต้องเติม** | 2,999 | ใช้ (ตัดป้าย `suspicious` 754 แถว) | `de9ec5364d97ac053bf1b7d08dc685ea71ce80e4a4445d9591de33751d7a1e2a` |
| `spam_and_ham_classification.csv` | **ยังไม่ได้จดที่มา ต้องเติม** | 9,989 | **ไม่ใช้ ป้ายกลับด้าน** (decisions.md ข้อ 22) | `0bba25b66fb369a057bfe4aa670f24d6b66e63bd2c6f62f7c43628843598de29` |
| `thai_generated_v1_3000.csv` | สร้างด้วย `python ml/generate_thai_synthetic.py --count 3000 --out ...` (Python 3.11 seed คงที่) | 3,000 | ใช้ | `4f3a839c38547d783d106bb67389c648e5c9b2a7c91ecb8f5e38075e4067592c` |
| `mock_email_dataset.xlsx` | อยู่ใน git (`ml/data/`) | 231 | ใช้ | `c82c19a4e159ce6c0b6078c7c9eaabd27cb2dc9668a23ac85170e30256687ad1` |
| `synthetic_email_dataset.csv` | อยู่ใน git (`ml/data/`) | 322 | ใช้ | `c9a6722ffaed347eb7465e0230d3fd1575e8929370b88f72886a93e5a7fbb54e` |

## รายชื่อที่ใช้ในกฎ (ไม่ใช่ข้อมูลเทรน)

| ไฟล์ | ที่มา | ใช้ทำอะไร | SHA-256 |
|---|---|---|---|
| `tranco_PY4VJ-1m.csv/top-1m.csv` | Tranco list `PY4VJ` (https://tranco-list.eu/list/PY4VJ) 1,000,000 อันดับ ผู้ใช้โหลดมาไว้ที่ `dataSoruce/` | 10,000 อันดับแรก ตัดแพลตฟอร์มเปิดและอีเมลฟรี เหลือ 9,955 โดเมน เป็น `backend/app/data/known_org_domains.txt` ของกฎผู้ส่งและลิงก์สอดคล้อง (decisions.md ข้อ 28) | `48b3462149461511f0bbe85d4f7bef12b89051616542224afa4768d9130be5c0` |

อ้างอิงในเล่ม: Le Pochat et al., "Tranco: A Research-Oriented Top Sites Ranking Hardened Against Manipulation", NDSS 2019
พร้อมรหัสรายชื่อ `PY4VJ` (รายชื่อ Tranco เปลี่ยนทุกวัน ต้องระบุรหัสให้ผู้อื่นทำซ้ำได้)

ไฟล์ในชุด Kaggle ที่ไม่ใช้: `phishing_email.csv` (ไฟล์รวมของไฟล์อื่น) ไฟล์ใน HuggingFace ที่ไม่ใช้: `webs.json` `urls.json` `combined_*.json` (หน้าเว็บและ URL ไม่ใช่อีเมล)

โหลดใหม่ทั้งหมดเมื่อ 2026-11-28 และตรวจแล้วว่าได้จำนวนต่อแหล่งหลังตัดซ้ำตรงกับ decisions.md ข้อ 17 ทุกแหล่ง
(อังกฤษรวม 93,294 ฉบับ) **สัญญาอนุญาต (license) ของแต่ละชุดยังไม่ได้จด** ต้องดูจากหน้าดาวน์โหลดก่อนอ้างอิงในเล่ม
หรือเผยแพร่ซ้ำ และต้องอ้างอิงที่มาทุกชุดในบรรณานุกรม

## ไฟล์ที่ไม่อยู่ใน git และต้องสำรองเอง

| ไฟล์ | อยู่ที่ (เครื่องปัจจุบัน) | เผยแพร่ได้ไหม | หายแล้วทำอย่างไร |
|---|---|---|---|
| ชุดข้อมูลข้างบน | `C:/Users/Noxivelle/Desktop/project/dataSoruce/` และ `Desktop/datasets/` | ตามสัญญาอนุญาตของแต่ละชุด | โหลดใหม่ตามตารางข้างบน |
| โมเดลจากชุดสาธารณะ | `Desktop/models/full-no-spamham-2026-11-28/` | ได้ (ไม่มีข้อมูลส่วนตัว) | เทรนใหม่ด้วยคำสั่งใน CLAUDE.md |
| **โมเดลที่เทรนด้วยอีเมลจริงของผู้ใช้** | `Desktop/models/full-no-spamham-real-2026-11-28/` และ `backend/ml_model/` | **ไม่ได้** คลังคำมีคำจากอีเมลส่วนตัว | เทรนใหม่ได้ถ้ายังมี `label_train.xlsx` |
| **อีเมลจริงที่ติดป้ายแล้ว** | `Desktop/real-email-data/` | **ไม่ได้ เด็ดขาด** | **หาใหม่ไม่ได้** ป้ายติดด้วยมือ สำรองไว้ที่ส่วนตัวเท่านั้น |
| ไฟล์ .mbox ต้นฉบับ | `Desktop/project/emailSource/` | **ไม่ได้** | ส่งออกจาก Google Takeout ใหม่ได้ (Gmail ลบสแปมเมื่อครบ 30 วัน) |
