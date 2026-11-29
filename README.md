# ระบบตรวจจับอีเมลฟิชชิงโดยใช้การประมวลผลภาษาธรรมชาติ (Chrome Extension)

> ### เพิ่งได้รับโปรเจคนี้มา เริ่มที่นี่
>
> อ่าน **[docs/SETUP.md](docs/SETUP.md)** — คู่มือติดตั้งตั้งแต่ต้นจนรันได้ พร้อมปัญหาที่เจอบ่อยและสิ่งที่ยังค้างอยู่
>
> และ **[docs/decisions.md](docs/decisions.md)** — บันทึกว่าทำไมระบบถึงเป็นแบบนี้ พร้อมตัวเลขที่ใช้ตัดสินใจ
> อ่านก่อนจะเปลี่ยนอัลกอริทึม พารามิเตอร์ หรือค่าตั้งต้นด้านความเป็นส่วนตัว
>
> ติดตั้งและเริ่มระบบด้วยคำสั่งเดียวบน Windows:
> ```
> scripts\setup.bat
> ```
>
> สคริปต์จะทำให้ครบตั้งแต่สร้าง virtual environment ติดตั้ง dependencies
> สร้างไฟล์ตั้งค่าพร้อมสุ่มกุญแจเข้ารหัส เทรนโมเดล รันเทสต์ เปิด Docker Desktop
> สร้าง image เริ่มระบบ แล้วรอจน API พร้อมให้ส่วนขยายเรียกใช้
>
> **สำคัญ:** ไฟล์โมเดล `.pkl` ไม่ได้อยู่ใน git ต้องเทรนเองก่อนถึงจะรันระบบได้
> (สคริปต์ข้างบนทำให้แล้ว)

```
phishing-detection-system/
├── common/                      # โค้ดที่ ml/ และ backend/ ใช้ร่วมกัน (single source of truth)
│   ├── text_cleaning.py         # กำจัดข้อมูลขยะ, ตัดคำ (pythainlp + คลังคำ), ลบคำหยุด, ตรวจภาษา
│   └── resources/               # stopwords_th.txt, custom_dict_th.txt
│
├── ml/                          # บทที่ 3.3.2–3.3.3
│   ├── data/mock_email_dataset.xlsx   # ชุดข้อมูลจำลอง (อังกฤษ + ไทย) สำหรับทดสอบ pipeline
│   ├── preprocess.py            # EDA + ทำความสะอาด + แบ่ง 80/20 แยกภาษา -> data/processed/{en,th}/
│   ├── evaluate.py              # เปรียบเทียบ 5 อัลกอริทึม x 6 ตัวชี้วัด -> results/
│   ├── generate_thai_synthetic.py  # สร้างอีเมลไทยจำลอง (ใช้ 3,000 ฉบับ ไม่ใช่อีเมลจริง ดู decisions.md ข้อ 19)
│   ├── mbox_to_label_sheet.py   # อีเมลจริงจาก Google Takeout (.mbox) -> ไฟล์ Excel สำหรับติดป้าย (decisions.md ข้อ 20)
│   └── train.py                 # TF-IDF + Naive Bayes ต่อภาษา -> backend/ml_model/{en,th}/
│
├── backend/                     # FastAPI + PostgreSQL (คลาสตามแผนภาพคลาส รูปที่ 3.2)
│   └── app/
│       ├── config.py            # Class Config (MIN_RISK_THRESHOLD, getConfig)
│       ├── core/logger.py       # Class Logger (logError, logInfo)
│       ├── nlp/nlp_process.py   # Class NLPProcess (tokenize, removeStopWords, vectorize)
│       ├── ml/phishing_model.py # Class PhishingModel (loadModel, predict)
│       ├── ml/model_registry.py # โมเดลแยกภาษาไทย/อังกฤษ + reload โมเดลใหม่
│       ├── db/models.py         # 6 ตารางตาม ER diagram (ตารางที่ 3.9–3.14)
│       ├── db/database_manager.py  # Class DatabaseManager (checkData, encrypt, saveSecureLog, getFeedbackData)
│       ├── services/phishing_analyzer.py  # Class PhishingAnalyzer (processRequest, generateResponse)
│       └── api/routes.py        # REST API
│
├── extension/                   # Chrome Extension (Manifest V3)
│   ├── config.js                # Class Config
│   ├── email.js                 # Class Email (getDetails)
│   ├── email_scanner.js         # Class EmailScanner (scanDOM, fetchEmailBody, sendToBackend)
│   ├── user_interface.js        # Class UserInterface (showResult, renderRiskSummary, showDetailedAnalysis)
│   ├── privacy_consent.js       # หน้าจอนโยบายความเป็นส่วนตัว (รูปที่ 3.15–3.16)
│   ├── i18n.js                  # ข้อความไทย/อังกฤษ
│   ├── background.js            # service worker เรียก API + จัดการข้อผิดพลาด
│   └── popup.*                  # ตั้งค่า API, ภาษา, เปิด/ปิด, สถานะการเชื่อมต่อ
│
├── evaluation/                  # บทที่ 3.4
│   ├── benchmark_latency.py     # ค่าความแม่นยำ (3.1), Individual/Mean Latency (3.2–3.3)
│   ├── survey_analysis.py       # ค่าเฉลี่ย, S.D., ร้อยละ, อันตรภาคชั้น + แปลผลตามตารางที่ 3.15
│   ├── hard_case_eval.py        # ผลบวกลวงกับอีเมลแยกยาก (hard_cases.json: OTP, รีเซ็ตรหัสผ่าน, ธนาคาร)
│   ├── cross_source.py          # ทดสอบข้ามแหล่ง (กันไว้ทีละแหล่ง) -> ml/results/cross_source_<ภาษา>.csv
│   └── real_email_eval.py       # วัดผลกับชุดทดสอบจากอีเมลจริง (label_test.xlsx) พร้อมช่วงความเชื่อมั่น 95%
│
├── extension_tests/             # เทสต์ส่วนขยายด้วย jsdom (node --test) แยกจาก extension/ ที่ส่งขึ้น Web Store
│
├── scripts/setup.bat            # ติดตั้งและเริ่มระบบด้วยคำสั่งเดียว (เรียก setup.ps1)
├── scripts/gmail_auth_probe.js  # ตรวจว่าหน้า Gmail แสดงผลยืนยันผู้ส่งไว้ตรงไหน (decisions.md ข้อ 24)
├── docs/                        # SETUP.md (ติดตั้ง), decisions.md (เหตุผลเบื้องหลัง), datasets.md (ที่มาชุดข้อมูล), privacy-policy.md
│
├── CLAUDE.md                    # บริบทสำหรับ AI agent (โหลดอัตโนมัติ) ข้อจำกัดและกับดักที่เคยเจอ
│
├── pyproject.toml               # แหล่งข้อมูลเดียวของ dependencies + ตั้งค่า pytest + ประกาศแพ็กเกจ
├── .github/workflows/ci.yml     # CI/CD: test, build Docker image, สั่งเทรนโมเดลใหม่
└── docker-compose.yml           # postgres + backend
```

### การจัดการ dependencies

`pyproject.toml` ที่ระดับ repo root เป็น**แหล่งข้อมูลเดียว** ของทั้งรายการ dependencies
การตั้งค่า pytest และการประกาศว่าอะไรเป็นแพ็กเกจ

```bash
pip install -e ".[ml,dev]"    # ติดตั้งครบสำหรับพัฒนา
pip install .                 # เฉพาะที่ระบบต้องใช้ตอนให้บริการ (Docker ใช้แบบนี้)
```

| กลุ่ม | มีอะไร | ใช้เมื่อ |
|---|---|---|
| หลัก | fastapi, sqlalchemy, alembic, scikit-learn, pythainlp | รันเซิร์ฟเวอร์ |
| `[ml]` | pandas, openpyxl | เตรียมข้อมูลและเทรนโมเดล |
| `[dev]` | pytest, httpx | รันเทสต์ |

การติดตั้งแบบ editable ทำให้ `import app.*` และ `import common.*` ใช้ได้เหมือนกัน
ไม่ว่าจะรันจากโฟลเดอร์ไหน จึงไม่ต้องเติม `sys.path` ด้วยมือในแต่ละไฟล์อีกต่อไป

ไฟล์ `requirements*.txt` ทั้งสามยังอยู่เพื่อความเข้ากันได้ แต่ข้างในเป็นเพียงตัวชี้มาที่ `pyproject.toml`
ไม่ได้ระบุเวอร์ชันซ้ำ จึงไม่มีทางที่สองที่จะไม่ตรงกัน

## ช่องทางการใช้งาน

ผู้ใช้ใช้งานผ่าน**ส่วนขยาย Chrome เท่านั้น** ตรวจอัตโนมัติขณะเปิดอ่านอีเมลใน Gmail ติดตั้งครั้งเดียวแล้วเปิดอีเมลได้เลย
backend ให้บริการเฉพาะ API ที่ส่วนขยายเรียก ไม่มีหน้าเว็บและไม่มีระบบบัญชีผู้ใช้

## การทำงานของระบบ (UC-01)

1. ผู้ใช้เปิดอีเมลใน Gmail (ครั้งแรกจะมีหน้าต่างนโยบายความเป็นส่วนตัวให้กด **อนุญาต/ปฏิเสธ**)
2. `EmailScanner` ดึงหัวข้อ/ผู้ส่ง/เนื้อหา -> `Email.getDetails()` เป็นเจสัน -> ส่งไป `POST /api/v1/analyze`
3. `PhishingAnalyzer` ตัดคำ/ลบคำหยุด (`NLPProcess`) -> คำนวณความน่าจะเป็นด้วยโมเดลภาษาไทยเมื่อมีอักษรไทยถึง 15%
   ไม่งั้นใช้โมเดลภาษาอังกฤษ (ตรงกับวิธีแบ่งข้อมูลตอนเทรน decisions.md ข้อ 25 ตั้ง `LANGUAGE_ROUTING=max`
   เพื่อกลับไปใช้แบบเดิมตาม UC-04 ข้อ 9–11 ที่ส่งให้ทุกภาษาแล้วเลือกค่าความเสี่ยงสูงสุด)
   -> ตรวจลิงก์ (`link_analyzer.py`): ข้อความลิงก์ตรงกับปลายทางจริงไหม ลิงก์เป็นเลข IP ไหม
   ถ้าพบ จะยกระดับ "ปลอดภัย" เป็น "มีโอกาสเสี่ยง" **เพิ่มระดับได้อย่างเดียว ไม่แตะค่าความน่าจะเป็นของโมเดล**
   -> ถ้าตั้ง `SAFE_BROWSING_API_KEY` ไว้ ตรวจลิงก์กับ Google Safe Browsing (`safe_browsing.py` ส่งเฉพาะค่าแฮช 4 ไบต์)
   ลิงก์ที่ Google ยืนยันว่าเป็นฟิชชิงหรือมัลแวร์ทำให้ขึ้น "อันตราย" ทันที (decisions.md ข้อ 27)
   -> ผู้ส่งเป็นองค์กรที่รู้จัก (รายชื่อจาก Tranco) และลิงก์ทุกอันไปเว็บของผู้ส่ง จะลด log-odds ของโมเดล 4.0
   ก่อนตัดสินระดับ (`sender_rules.py` decisions.md ข้อ 28) อีเมลปกติจริงขึ้นแดงผิดลดจาก 20 เหลือ 17 จาก 72 ฉบับ
   -> ส่วนขยายเห็นเครื่องหมายถูกสีฟ้า "ผู้ส่งที่ยืนยันแล้ว" ของ Gmail ในหัวอีเมล จะลด log-odds อีก 2.0 (ข้อ 29)
   -> ผู้ส่งที่ผู้ใช้กด "เชื่อถือผู้ส่งนี้" ไว้ และลิงก์ทุกอันอยู่ในโดเมนของผู้ส่ง จะถูกลดเป็น "ปลอดภัย"
   (ทางเดียวที่ระบบยอมลดระดับ ดู decisions.md ข้อ 18)
4. `DatabaseManager` ตรวจว่าเคยพบอีเมลนี้หรือไม่ ถ้าไม่เคย: บันทึกเนื้อหา (เข้ารหัส), คำที่ตัดแล้ว, ค่า TF-IDF,
   feature vector; ทุกครั้ง: บันทึก detection_result
5. ส่วนขยายแสดงป้ายมุมขวาล่าง 3 สี ข้อความหลักคือระดับ (**อันตราย / มีโอกาสเสี่ยง / ไม่พบอันตราย**)
   ตามด้วยคะแนน AI ตัวเล็ก (จำนวนเต็มไม่เกิน 99% decisions.md ข้อ 26)
   (แดง ≥ เกณฑ์ของภาษานั้นที่ `train.py` เลือกไว้ ค่าเริ่มต้น 50%, เหลือง ≥ 30%, เขียว) ไฮไลต์คำเสี่ยงไม่เกิน 5 คำ
   และกด **ดูรายละเอียด** เพื่อเปิดรายงานการวิเคราะห์ (ประเภทของอีเมล, คำเสี่ยง, คำแนะนำ)

### API

| Method | Path | คำอธิบาย |
|---|---|---|
| POST | `/api/v1/analyze` | body: `{subject, sender, body_content, email_id?, time_stamp?, links?: [{href, text}]}` -> `risk_score, risk_percentage, risk_level, classification, language, highlights, indicators, ...` (503 ถ้าโมเดลยังไม่พร้อม) |
| GET | `/api/v1/health` | สถานะโมเดลแต่ละภาษา + ฐานข้อมูล |
| GET | `/api/v1/model-info` | metadata ของโมเดลที่ใช้งานอยู่ |
| POST | `/api/v1/model/reload` | โหลดโมเดลรุ่นใหม่โดยไม่ต้องรีสตาร์ต (header `X-Admin-Token`) |
| GET | `/api/v1/stats` | สถิติการสแกน (header `X-Admin-Token`) |
| POST | `/api/v1/data/purge` | ลบข้อมูลที่เลยกำหนดเก็บ (header `X-Admin-Token`) |

## ขั้นตอนการใช้งาน

0. **สร้าง virtual environment** (Python 3.11) — ทำครั้งเดียว
   ```bash
   py -3.11 -m venv .venv                 # Windows: .venv\Scripts\python.exe คือ python ที่ใช้รันทุกคำสั่งด้านล่าง
   .venv\Scripts\python.exe -m pip install -e ".[ml,dev]"
   ```

1. **เตรียมข้อมูลและเทรนโมเดล**
   ```bash
   cd ml
   python preprocess.py --include-mock   # หรือวางชุดข้อมูลจริง (text,label) ใน ml/data/raw/ แล้วไม่ต้องใส่ --include-mock
   python evaluate.py                    # ตารางเปรียบเทียบ 5 อัลกอริทึม -> ml/results/
   python train.py                       # -> backend/ml_model/en/, backend/ml_model/th/
   ```
   > ชุดข้อมูลจำลองใช้ทดสอบ pipeline เท่านั้น ค่าความแม่นยำที่ใช้รายงานต้องมาจากชุดข้อมูลจริง (~18,500 ฉบับ ตามบทที่ 3.3.2)

2. **รัน backend**

   **แบบคอนเทนเนอร์ทั้งระบบ (แนะนำ — ใกล้เคียงการใช้งานจริงที่สุด)**
   ```bash
   cp backend/.env.example backend/.env   # ต้องทำก่อน ตั้ง ENCRYPTION_KEY และ ADMIN_TOKEN
   docker compose up -d --build
   ```
   - ต้องมี `backend/.env` **ก่อน** สั่ง `up` เพราะ service backend อ่านค่าความลับจากไฟล์นั้นผ่าน `env_file`
   - คอนเทนเนอร์ backend รัน `alembic upgrade head` ให้เองก่อนเปิดรับคำขอ ไม่ต้องสั่งเพิ่ม
   - `DATABASE_URL`, `MODEL_DIR`, `LOG_FILE` ถูกทับด้วยค่าใน `docker-compose.yml` เพราะ path
     และชื่อโฮสต์ใน container ต่างจากบนเครื่อง ค่าที่เหลือทั้งหมดมาจาก `backend/.env`
   - ข้อมูลอยู่ใน named volume `phishing_pg_data` จึงไม่หายเมื่อ `docker compose down`
     **หายก็ต่อเมื่อสั่ง `docker compose down -v` เท่านั้น**

   คำสั่งที่ใช้บ่อย

   | คำสั่ง | ผล |
   |---|---|
   | `docker compose ps` | ดูสถานะทั้งสอง container |
   | `docker compose logs -f backend` | ดู log แบบเรียลไทม์ |
   | `docker compose stop` | หยุดชั่วคราว ข้อมูลอยู่ครบ |
   | `docker compose down` | ลบ container แต่ข้อมูลยังอยู่ |
   | `docker compose down -v` | **ลบข้อมูลทั้งหมดด้วย** |

   **แบบ dev (รัน uvicorn บนเครื่อง ใช้ Postgres จากคอนเทนเนอร์)**
   - `docker compose up -d postgres` แล้ว
     ```bash
     cd backend && cp .env.example .env   # ตั้ง ENCRYPTION_KEY และ ADMIN_TOKEN
     # DATABASE_URL ต้องชี้ไป PostgreSQL (ค่าตัวอย่างอยู่ใน .env.example)
     python -m alembic upgrade head       # สร้าง/อัปเดตตารางให้ตรงกับ models.py
     uvicorn app.main:app --reload
     ```
   - **ต้องรัน `alembic upgrade head` ทุกครั้งที่ `models.py` เปลี่ยน** — ตอนเริ่มระบบมี
     `create_all()` ที่สร้างเฉพาะตารางที่ยังไม่มี แต่ไม่เคย ALTER ตารางเดิม
     ถ้าเพิ่มคอลัมน์แล้วไม่ทำ migration ระบบจะพังตอนเขียนข้อมูล
   - ค่าเริ่มต้นตั้งไว้แบบเน้นความเป็นส่วนตัว: **ไม่เก็บเนื้อหาอีเมล ไม่เก็บคำที่ตัดได้
     และลบข้อมูลอัตโนมัติเมื่อครบ 90 วัน** ถ้าต้องเก็บข้อมูลเพื่อทำวิจัยให้ตั้ง
     `STORE_EMAIL_CONTENT=true` และ `STORE_NLP_ARTIFACTS=true` (ดูคำเตือนใน `.env.example`)
   - Swagger UI (เอกสาร API กดทดลองได้): http://127.0.0.1:8000/docs
   - **บน Windows ให้ใช้ `127.0.0.1` แทน `localhost`** — การต่อผ่านชื่อ localhost จะลอง IPv6 (`::1`) ก่อน
     แล้วค่อยถอยมาใช้ IPv4 ซึ่งวัดได้ว่าเสียเวลาคงที่ประมาณ 2 วินาทีต่อ request (เวลาประมวลผลจริงของระบบ
     อยู่ที่ระดับ 10 มิลลิวินาที) ถ้าวัดผลผ่าน localhost จะสรุปผิดว่าไม่ผ่านเกณฑ์ข้อ 1.4.2

3. **ติดตั้งส่วนขยาย**: `chrome://extensions` -> Developer mode -> Load unpacked -> เลือกโฟลเดอร์ `extension/`
   -> เปิด Gmail แล้วเปิดอีเมล

4. **วัดผลตามบทที่ 3.4**
   ```bash
   python evaluation/benchmark_latency.py --limit 200     # ความแม่นยำ >= 85%, Mean Latency <= 2 วินาที
   python evaluation/survey_analysis.py responses.csv --group-column "สถานะ"
   ```
   ไฟล์ CSV แบบประเมินให้ตั้งชื่อคอลัมน์คำถามเป็น `"<ด้าน>: <ข้อคำถาม>"` เช่น `"ด้านความง่ายต่อการใช้งาน: ใช้งานง่าย"`

5. **Test**: จาก repo root
   `.venv\Scripts\python.exe -m pytest`  (ผลล่าสุด: ผ่าน 211 ข้อ) และเทสต์ส่วนขยาย `cd extension_tests && npm ci && npm test` (28 ข้อ)
   (ใช้ SQLite ชั่วคราว + โมเดลขนาดเล็กที่เทรนตอนรัน test ไม่ต้องมี PostgreSQL หรือไฟล์โมเดลจริง)

## หมายเหตุ

- ตาราง `email` มีคอลัมน์ `body_encrypted` เพิ่มจากพจนานุกรมข้อมูล เพื่อเก็บเนื้อหาแบบเข้ารหัสตามเมธอด
  `encrypt()` ของ DatabaseManager (`body_hash` ใช้ตรวจอีเมลซ้ำ) ปิดการเก็บเนื้อหาได้ด้วย `STORE_EMAIL_CONTENT=false`
- ถ้าไม่ตั้ง `ENCRYPTION_KEY` ระบบจะใช้กุญแจชั่วคราว (ข้อมูลที่เข้ารหัสจะถอดไม่ได้หลังรีสตาร์ต)
- ก่อน publish ส่วนขยายจริง ต้องแก้ `API_ENDPOINT` ใน `extension/config.js` เป็น HTTPS และเพิ่ม origin ใน
  `manifest.json` -> `host_permissions`
- Production ควรใช้ Alembic migration แทน `Base.metadata.create_all()` (ตารางเดิม `email_logs` ของเวอร์ชันก่อนไม่ถูกใช้แล้ว)
- selector ของ Gmail (`extension/email_scanner.js`) อาจต้องปรับเมื่อ Gmail เปลี่ยน UI
