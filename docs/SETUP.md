# คู่มือติดตั้งและเริ่มพัฒนาต่อ — PhishMail

เอกสารนี้สำหรับคนที่เพิ่งได้รับโปรเจคนี้มาและต้องการรันให้ขึ้นแล้วพัฒนาต่อ
ทำตามตั้งแต่ต้นจนจบใช้เวลาประมาณ 20–30 นาที ส่วนใหญ่เป็นเวลารอติดตั้ง

---

## ระบบนี้คืออะไร

ระบบตรวจจับอีเมลฟิชชิงด้วยการประมวลผลภาษาธรรมชาติ รองรับทั้งภาษาไทยและอังกฤษ
ประกอบด้วย 3 ส่วนที่ทำงานร่วมกัน

| ส่วน | โฟลเดอร์ | หน้าที่ |
|---|---|---|
| ML pipeline | `ml/` | เตรียมข้อมูล เทรนโมเดล TF-IDF + Naive Bayes แยกตามภาษา |
| Backend API | `backend/` | FastAPI + PostgreSQL รับข้อความอีเมลแล้วตอบคะแนนความเสี่ยง |
| ส่วนขยาย Chrome | `extension/` | ตรวจอัตโนมัติขณะเปิดอ่านอีเมลใน Gmail |

ผู้ใช้ใช้งานผ่านส่วนขยายเท่านั้น ส่วนขยายเรียก `POST /api/v1/analyze` ของ backend
ระบบไม่มีหน้าเว็บและไม่มีระบบบัญชีผู้ใช้

---

## สิ่งที่ต้องมีก่อน

| โปรแกรม | เวอร์ชัน | หมายเหตุ |
|---|---|---|
| **Python** | **3.11** | ทดสอบกับ 3.11 เท่านั้น เวอร์ชันอื่นอาจติดปัญหา dependency |
| **Docker Desktop** | ล่าสุด | ใช้รัน PostgreSQL และ backend |
| **Git** | ล่าสุด | สำหรับ clone และ commit |
| **Google Chrome** | ล่าสุด | เฉพาะตอนจะทดสอบส่วนขยาย |

ดาวน์โหลด Python 3.11: <https://www.python.org/downloads/release/python-3119/>
ตอนติดตั้ง **ต้องติ๊ก "Add python.exe to PATH"** ไม่งั้นคำสั่งข้างล่างจะหา Python ไม่เจอ

ดาวน์โหลด Docker Desktop: <https://www.docker.com/products/docker-desktop/>

---

## ติดตั้งด้วยคำสั่งเดียว (Windows)

```
git clone https://github.com/PhongamonJutipong/phishing-detection-system.git
cd phishing-detection-system
scripts\setup.bat
```

แค่นี้จบ ไม่ต้องสั่งอะไรต่อ สคริปต์จะทำให้ครบ 9 ขั้น

| ขั้น | ทำอะไร |
|---|---|
| 1 | ตรวจว่ามี Python 3.11 |
| 2 | สร้าง virtual environment ที่ `.venv` |
| 3 | ติดตั้ง dependencies ทั้งหมด |
| 4 | สร้าง `backend\.env` **พร้อมสุ่มกุญแจเข้ารหัสและ token ให้เอง** |
| 5 | เทรนโมเดล (ประมาณ 5 วินาที) |
| 6 | รันเทสต์ทั้ง 100 ข้อเพื่อยืนยันว่าใช้งานได้จริง |
| 7 | **เปิด Docker Desktop ให้** แล้วรอจนพร้อม |
| 8 | สร้าง image และเริ่มระบบ |
| 9 | รอจนระบบตอบกลับได้ แล้วแสดงวิธีติดตั้งส่วนขยาย |

จบแล้วต้องเห็นข้อความ `ติดตั้งเสร็จสมบูรณ์` จากนั้นติดตั้งส่วนขยายตามหัวข้อ[ติดตั้งส่วนขยาย Chrome](#ติดตั้งส่วนขยาย-chrome)

> เปิด Docker Desktop ครั้งแรกหลังติดตั้งอาจใช้นานกว่า 3 นาทีที่สคริปต์รอ ถ้าขึ้นว่า Docker ยังไม่พร้อม
> ให้รอจน Docker Desktop ขึ้นว่า Engine running แล้วรัน `scripts\setup.bat` ซ้ำ ส่วนที่ทำไปแล้วจะถูกข้าม

**รันซ้ำได้ปลอดภัย** ไม่เขียนทับ `.venv`, `backend\.env` หรือโมเดลที่มีอยู่แล้ว
และไม่แตะข้อมูลในฐานข้อมูล ถ้ามีอยู่แล้วจะข้ามขั้นตอนนั้นไป

ถ้าอยากติดตั้งอย่างเดียวโดยไม่เริ่มระบบ ใช้

```
scripts\setup.bat -SkipRun
```

> ทำไมต้องมี `.bat` ครอบ `.ps1`: Windows บล็อกการรันสคริปต์ PowerShell เป็นค่าเริ่มต้น
> ไฟล์ `.bat` จัดการเรื่องนี้ให้ จะได้ไม่ต้องจำคำสั่ง `-ExecutionPolicy Bypass`
> และตั้ง codepage ให้แสดงภาษาไทยถูกต้องด้วย

---

## ติดตั้งเอง (macOS / Linux หรือเมื่อสคริปต์มีปัญหา)

```bash
# 1. virtual environment
python3.11 -m venv .venv
source .venv/bin/activate          # Windows ใช้ .venv\Scripts\activate

# 2. dependencies
pip install -e ".[ml,dev]"      # ติดตั้งโปรเจคแบบ editable พร้อม dependencies ทั้งหมด

# 3. ไฟล์ตั้งค่า
cp backend/.env.example backend/.env
```

เปิด `backend/.env` แล้วเติมสองค่านี้ (สร้างด้วยคำสั่งข้างล่าง)

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(24))"                                # ADMIN_TOKEN
```

```bash
# 4. เทรนโมเดล (สำคัญมาก ดูหัวข้อถัดไป)
cd ml
python preprocess.py --include-mock
python train.py
cd ..

# 5. ยืนยัน
python -m pytest
```

### ทำไมต้องเทรนโมเดลเอง

ไฟล์โมเดล `backend/ml_model/**/*.pkl` **อยู่ใน `.gitignore`** เพราะเป็นผลลัพธ์ที่สร้างใหม่ได้
ไม่ใช่ซอร์สโค้ด การ clone มาเฉย ๆ จะยังไม่มีโมเดล และ backend จะขึ้นไม่ได้

**ไม่ต้องกังวล ใช้เวลารวมประมาณ 5 วินาที** ไม่ได้ใช้ GPU และไม่ต้องดาวน์โหลดอะไรเพิ่ม

ลำดับการทำงาน

```
ml/data/mock_email_dataset.xlsx                    อยู่ใน git (23 KB)
        |
        |  preprocess.py --include-mock            ~4 วินาที
        |  ทำความสะอาด ตัดคำ แยกภาษา แบ่ง 80/20
        v
ml/data/processed/{en,th}/train.csv + test.csv     ไม่อยู่ใน git
        |
        |  train.py                                ~1 วินาที
        |  สร้าง TF-IDF แล้วเทรน Naive Bayes แยกภาษา
        v
backend/ml_model/{en,th}/                          ไม่อยู่ใน git
        ├── tfidf_vectorizer.pkl     ~36 KB   คลังคำและน้ำหนักของแต่ละคำ
        ├── naive_bayes_model.pkl    ~29 KB   ตัวจำแนกที่เรียนรู้แล้ว
        └── model_metadata.json               เทรนเมื่อไร ด้วยข้อมูลกี่แถว ได้ผลเท่าไร
```

backend จะโหลดไฟล์ `.pkl` เหล่านี้ตอนเริ่มทำงาน **ถ้าไม่มี** จะเกิดอาการนี้

- `GET /api/v1/health` ตอบ `"models_loaded": []`
- `POST /api/v1/analyze` ตอบ **503** พร้อมข้อความว่าโมเดลยังไม่พร้อม
- ส่วนขยายจะขึ้นว่าวิเคราะห์ไม่สำเร็จ

เหตุผลที่ไม่เก็บลง git เหมือน `.venv/` คือเป็นไฟล์ไบนารีที่ถูกเขียนใหม่ทั้งไฟล์ทุกครั้งที่เทรน
ถ้าเก็บลง git ประวัติจะบวมเร็วมากโดยไม่ได้ประโยชน์ ในเมื่อสร้างใหม่ได้ใน 5 วินาที

`--include-mock` จะอ่านสองไฟล์รวมกัน

| ไฟล์ | ที่มา | จำนวน |
|---|---|---|
| `ml/data/mock_email_dataset.xlsx` | ชุดจำลองเดิมของโครงงาน | ~230 ฉบับ |
| `ml/data/synthetic_email_dataset.csv` | เขียนขึ้นเองเพื่อขยายคลังคำ ไม่ได้มาจากอีเมลจริง | 120 ฉบับ (ฟิชชิง 60 / ปกติ 60) |

ไฟล์ที่สองครอบคลุมหัวข้อที่ชุดเดิมไม่มี เช่น พัสดุตกค้าง ภาษี ค่าไฟ เงินกู้ การลงทุน
บัตรเครดิต และอีเมลปกติจากบริบทมหาวิทยาลัยกับที่ทำงาน ทำให้คลังคำกว้างขึ้นกว่าเท่าตัว

> **ข้อควรระวังสำคัญ** ทั้งสองไฟล์เป็นข้อมูลที่สร้างขึ้น ไม่ใช่อีเมลจริง
> ใช้ทดสอบว่า pipeline ทำงานได้และลดปัญหาคำที่ไม่เคยเห็นเท่านั้น
> **ห้ามนำค่าความแม่นยำที่ได้ไปรายงาน**

### เทรนด้วยชุดข้อมูลจริง

วางไฟล์ `.csv` หรือ `.xlsx` ที่มีคอลัมน์ข้อความกับป้ายกำกับไว้ใน `ml/data/raw/`
แล้วรัน `preprocess.py` **โดยไม่ใส่** `--include-mock`

ถ้าชุดข้อมูลอยู่นอกโปรเจค (เช่นไฟล์ใหญ่ที่ไม่อยากคัดลอกเข้ามา) ใช้ `--extra-dir` ชี้ไปที่โฟลเดอร์นั้นได้

```bash
cd ml
python preprocess.py --extra-dir "C:/path/to/dataset-folder"
python train.py
```

บน Windows ใช้ `scripts\train.bat` แทนได้ สคริปต์จะใช้ Python ใน `.venv` ให้เอง
แสดงความคืบหน้าแต่ละขั้นบนหน้าจอ และเก็บ log ไว้ที่ `ml\results\train_<วันเวลา>.log`

```bat
scripts\train.bat                                        :: เทรนจากข้อมูลที่ preprocess ไว้แล้ว
scripts\train.bat --extra-dir "C:/path/to/dataset-folder" :: preprocess ใหม่ก่อนแล้วค่อยเทรน
```

ถ้าในโฟลเดอร์มีไฟล์ที่ไม่ใช่อีเมลปนอยู่ หรือเป็นไฟล์ `.json` ให้ระบุทีละไฟล์ด้วย `--extra-file`
(ใช้คู่กับ `--extra-dir` ได้) `--extra-dir` อ่านเฉพาะ `.csv` กับ `.xlsx` และอ่านทุกไฟล์ในโฟลเดอร์

#### ชุดข้อมูลสาธารณะเพิ่มเติม (อังกฤษ) ที่ใช้กับโครงงานนี้

ชุดเต็มที่ใช้เทรนคือชุดเดิมในข้อ 9 ของ [decisions.md](decisions.md) บวกชุดใหม่ในข้อ 17
คำสั่งเทรนบนเครื่องที่มีทั้งสองโฟลเดอร์ (แก้ path ให้ตรงกับเครื่อง)

```bat
scripts\train.bat --extra-dir "C:/path/to/phishing email data public" --extra-file ^
  "C:/path/to/dataset/archive/Enron.csv" "C:/path/to/dataset/archive/Ling.csv" ^
  "C:/path/to/dataset/archive/SpamAssasin.csv" "C:/path/to/dataset/archive/Nazario.csv" ^
  "C:/path/to/dataset/archive/Nigerian_Fraud.csv" "C:/path/to/dataset/phishing-dataset/texts.json"
```

| ไฟล์ | ใช้ไหม | เหตุผล |
|---|---|---|
| `Enron` `Ling` `SpamAssasin` `Nazario` `Nigerian_Fraud` | ใช้ | แหล่งใหม่ แทบไม่ซ้ำกับแหล่งเดิม |
| `phishing-dataset/texts.json` | ใช้ | อีเมลฟิชชิง/ปกติ ปนกับ SMS ราว 4,000 ข้อความ |
| `archive/CEAS_08.csv` | ไม่ต้อง | อยู่ในชุดเดิมแล้ว (ใส่ซ้ำก็ถูกกำจัดเป็นข้อมูลซ้ำ) |
| `archive/phishing_email.csv` | ไม่ใช้ | ไฟล์รวมของไฟล์อื่นในโฟลเดอร์เดียวกัน |
| `urls.json` `webs.json` `combined_*.json` | ไม่ใช้ | เป็นรายการ URL และ HTML ของเว็บไซต์ ไม่ใช่อีเมล |

#### อีเมลภาษาไทยจำลอง (สร้างด้วยสคริปต์)

ข้อมูลไทยจริงยังไม่มี จึงสร้างอีเมลจำลองด้วย `ml/generate_thai_synthetic.py` (seed คงที่ ผลเหมือนเดิมทุกครั้ง)
**ใช้ 3,000 ฉบับ** วัดแล้วมากกว่านี้ไม่ได้ผลดีขึ้น (decisions.md ข้อ 19) ใส่ไฟล์ด้วย `--extra-file`

```bash
python ml/generate_thai_synthetic.py --count 3000 --out "C:/path/to/dataset/thai_generated/thai_generated_v1_3000.csv"
```

> ไม่ใช่อีเมลจริง ห้ามนำค่าความแม่นยำที่วัดจากข้อมูลชุดนี้ไปรายงาน และห้ามใช้เป็นชุดทดสอบ

> บนเครื่องที่ path มีวงเล็บ (เช่น `New folder (2)`) `train.bat` รุ่นก่อน 2026-11-24 จะล้มด้วย
> `... was unexpected at this time` ก่อนเริ่มทำงาน แก้แล้ว

> **ระวัง** preprocess จะเขียนทับ `ml/data/processed` ทั้งหมด ถ้าลืมใส่ `--extra-dir`
> ที่ชี้ไปยังชุดข้อมูลใหญ่ ข้อมูลที่ใช้เทรนจะเหลือแค่ชุดจำลองไม่กี่ร้อยแถว

ชื่อคอลัมน์ยืดหยุ่นได้ ระบบรับ `text` / `body` / `content` เป็นข้อความ
และ `label` / `is_phishing` เป็นป้ายกำกับ ค่าป้ายกำกับรับทั้งตัวเลข `1`/`0`
และคำเช่น `spam`/`ham`, `phishing`/`legitimate` แถวที่อ่านป้ายกำกับไม่ออกจะถูกตัดทิ้งพร้อมแจ้งจำนวน

> **ข้อควรระวังเรื่องการตีความ** ชุดข้อมูลสาธารณะจำนวนมากติดป้ายว่า **spam**
> ซึ่งกว้างกว่า **phishing** เพราะรวมโฆษณาที่ไม่ได้หลอกเอาข้อมูลเข้าไปด้วย
> ถ้าเทรนด้วยชุดแบบนั้น โมเดลจะเรียนรู้ว่า "อีเมลไม่พึงประสงค์" มากกว่า "อีเมลหลอกเอาข้อมูล"
> ต้องเขียนกำกับความแตกต่างนี้ไว้ในเอกสารตอนรายงานผล
> ค่าที่ใช้รายงานต้องมาจากชุดข้อมูลจริงประมาณ 18,500 ฉบับ ตามบทที่ 3.3.2
> ถ้ามีชุดข้อมูลจริงให้วางไฟล์ `(text,label)` ใน `ml/data/raw/` แล้วรัน `preprocess.py` โดยไม่ใส่ `--include-mock`

---

## รันระบบ

เปิด **Docker Desktop** ก่อน รอจนไอคอนวาฬนิ่ง แล้วสั่ง

```bash
docker compose up -d --build
```

ตรวจว่าขึ้นครบ

```bash
docker compose ps
```

ต้องเห็นทั้งสองตัวเป็น `Up ... (healthy)`

### รองรับผู้ใช้พร้อมกันจำนวนมาก

backend รัน uvicorn **4 โปรเซส** เป็นค่าเริ่มต้น ปรับได้ด้วย `WEB_CONCURRENCY`
แต่ละโปรเซสใช้หน่วยความจำราว 550 MB และ connection ฐานข้อมูลได้สูงสุด 15 เส้น

```bash
WEB_CONCURRENCY=2 docker compose up -d      # เครื่องแรมน้อย
```

ถ้าตั้งเกิน 6 โปรเซส ต้องลด `DB_POOL_SIZE` ใน `backend/.env` ไม่งั้น connection รวมจะเกิน 100
ซึ่งเป็นเพดานของ PostgreSQL ผลวัดก่อน/หลังปรับอยู่ใน [decisions.md](decisions.md) ข้อ 13

วัดภาระด้วย `scripts/loadtest.py` **ให้ยิงใส่ฐานข้อมูลทดสอบเท่านั้น** เพราะทุกคำขอถูกบันทึกจริง
และต้องปิด rate limit ของ instance ที่ทดสอบ รายละเอียดอยู่ที่หัวไฟล์ของสคริปต์

```
phishing_backend    Up (healthy)   0.0.0.0:8000->8000/tcp
phishing_postgres   Up (healthy)   0.0.0.0:5433->5432/tcp
```

backend ให้บริการเฉพาะ API (ไม่มีหน้าเว็บ)

| ที่อยู่ | คือ |
|---|---|
| `http://127.0.0.1:8000/api/v1/analyze` | ปลายทางที่ส่วนขยายเรียก (ค่าเริ่มต้นใน `extension/config.js`) |
| <http://127.0.0.1:8000/api/v1/health> | สถานะโมเดลและฐานข้อมูล |
| <http://127.0.0.1:8000/docs> | เอกสาร API แบบกดทดลองได้ |

สถิติการสแกนสำหรับผู้ดูแลดูได้ที่ `GET /api/v1/stats` โดยใส่ header `X-Admin-Token` เป็นค่า `ADMIN_TOKEN`
จาก `backend/.env` (กดทดลองผ่าน `/docs` ได้)

### คำสั่งที่ใช้บ่อย

| คำสั่ง | ผล |
|---|---|
| `docker compose logs -f backend` | ดู log แบบเรียลไทม์ |
| `docker compose restart backend` | รีสตาร์ทเฉพาะ backend |
| `docker compose stop` | หยุดชั่วคราว ข้อมูลอยู่ครบ |
| `docker compose down` | ลบคอนเทนเนอร์ **ข้อมูลยังอยู่** |
| `docker compose down -v` | **ลบข้อมูลทั้งหมดด้วย ใช้เมื่อตั้งใจล้างเท่านั้น** |

---

## ติดตั้งส่วนขยาย Chrome

1. เปิด `chrome://extensions`
2. เปิดสวิตช์ **Developer mode** มุมขวาบน
3. กด **Load unpacked** แล้วเลือกโฟลเดอร์ `extension` (โฟลเดอร์ที่มี `manifest.json` อยู่ข้างใน ไม่ใช่โฟลเดอร์โปรเจคชั้นนอก)
4. เปิด <https://mail.google.com> แล้ว **กด F5 รีโหลด** ถ้าเปิดค้างไว้อยู่ก่อนแล้ว
5. ครั้งแรกจะมีหน้าต่างขอความยินยอม กด **อนุญาต**
6. เปิดอ่านอีเมล จะเห็นป้ายระดับความเสี่ยงมุมขวาล่าง

ส่วนขยายทำงานเฉพาะบน `https://mail.google.com` และ**ต้องมี backend รันอยู่** ไม่งั้นจะขึ้นว่าวิเคราะห์ไม่สำเร็จ

### อีเมลจริงถูกเตือนว่าอันตราย (ผลบวกลวง)

อีเมลแจ้งเตือนจากธนาคาร รหัส OTP หรือรีเซ็ตรหัสผ่าน มักถูกเตือนผิด เพราะใช้คำเดียวกับฟิชชิง
เปิด **ดูรายละเอียด** แล้วกด **เชื่อถือผู้ส่งนี้** ระบบจะจำโดเมนของผู้ส่งไว้ในเครื่อง
อีเมลฉบับต่อไปจากโดเมนนั้นจะถูกลดเป็น "ปลอดภัย" **เฉพาะเมื่อลิงก์ทุกอันไปที่โดเมนเดียวกัน**
ถ้ามีลิงก์ไปที่อื่นจะยังเตือนตามเดิม พร้อมบอกว่าผู้ส่งอาจถูกปลอม ดู/ลบรายชื่อได้ที่หน้าต่างตั้งค่าของส่วนขยาย

---

## พัฒนาต่อ

### รันแบบ dev (แก้โค้ดแล้วเห็นผลทันที)

รัน Postgres ในคอนเทนเนอร์ แต่รัน backend บนเครื่องเพื่อให้ hot reload ทำงาน

```bash
docker compose up -d postgres
cd backend
../.venv/Scripts/python.exe -m alembic upgrade head     # ครั้งแรก หรือเมื่อ models.py เปลี่ยน
../.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

> **ต้องสั่งจากโฟลเดอร์ `backend` เท่านั้น** เพราะ `app/config.py` อ่าน `.env` แบบอิงจากโฟลเดอร์ปัจจุบัน
> ถ้าสั่งจากโฟลเดอร์โปรเจคชั้นนอก ระบบจะหา `.env` ไม่เจอแล้ว **กุญแจเข้ารหัสจะกลายเป็นค่าว่างโดยไม่มีข้อความเตือนชัดเจน**
> แต่ `DATABASE_URL` จะยังใช้ค่า default ที่ชี้ Postgres ได้ ทำให้ดูเหมือนทำงานปกติ หาสาเหตุยากมาก

แต่ตอนรันแบบ dev นี้ `DATABASE_URL` ใน `backend/.env` ต้องชี้ `127.0.0.1:5433` ไม่ใช่ `postgres:5432`
(ชื่อ `postgres` ใช้ได้เฉพาะภายในเครือข่ายของ Docker ส่วน `5433` คือพอร์ตที่คอนเทนเนอร์เปิดไว้ฝั่งเครื่อง)

### รันเทสต์

```bash
.venv\Scripts\python.exe -m pytest          # จากโฟลเดอร์โปรเจคชั้นนอก
```

เทสต์ใช้ SQLite ชั่วคราวและเทรนโมเดลจิ๋วตอนรัน **ไม่ต้องมี Docker หรือ PostgreSQL**
ปัจจุบันมี 100 ข้อ ทุกข้อต้องผ่านก่อน commit

ส่วนขยายมีเทสต์แยกอีก 20 ข้อใน `extension_tests/` (ต้องมี Node.js 20 ขึ้นไป) ใช้ jsdom จำลองหน้า Gmail
แล้วโหลด content script ทุกไฟล์ตามลำดับใน `manifest.json`

```bash
cd extension_tests
npm ci          # ครั้งแรก ติดตั้ง jsdom ตามเวอร์ชันใน package-lock.json
npm test
```

แยกไว้นอก `extension/` เพราะทุกไฟล์ในนั้นจะถูกแพ็กขึ้น Chrome Web Store
เทสต์ชุดนี้ยังไม่แทนการลองบน Gmail จริง (selector ของหน้าจริงเปลี่ยนได้เสมอ)

### แก้โครงสร้างฐานข้อมูล

โครงสร้างตารางเป็นของ **Alembic** ไม่ใช่ `create_all()` ถ้าแก้ `backend/app/db/models.py` ต้องทำ migration ด้วย

```bash
cd backend
../.venv/Scripts/python.exe -m alembic revision --autogenerate -m "อธิบายสั้น ๆ"
../.venv/Scripts/python.exe -m alembic upgrade head
```

ถ้าลืมทำ migration ระบบจะขึ้นได้ตามปกติแล้วไปพังตอนเขียนข้อมูลแทน

คอนเทนเนอร์ backend รัน `alembic upgrade head` ให้เองตอนเริ่มทำงาน จึงไม่ต้องสั่งเองเมื่อใช้ Docker

### วัดผลตามบทที่ 3.4

```bash
python evaluation/benchmark_latency.py --limit 200      # ความแม่นยำ >= 85%, Mean Latency <= 2 วินาที
python evaluation/survey_analysis.py responses.csv --group-column "สถานะ"
```

### วัดผลบวกลวงกับอีเมลแยกยาก

อีเมลปกติที่ใช้คำเสี่ยง เช่น รีเซ็ตรหัสผ่าน OTP หรือแจ้งเตือนจากธนาคาร ถูกตัดสินว่าเป็นฟิชชิงบ่อยกว่าอีเมลทั่วไปมาก
accuracy รวมจึงมองไม่เห็นปัญหานี้ ให้วัดแยกด้วยชุดทดสอบ 40 ฉบับใน `evaluation/hard_cases.json`

```bash
python evaluation/hard_case_eval.py --verbose
```

รายงานผลบวกลวงและ recall แยกภาษา **รันทุกครั้งหลังเทรนใหม่** ชุดนี้ห้ามนำไปเทรน
ใส่ `--trust <โดเมน> ...` เพื่อจำลองว่าผู้ใช้กด "เชื่อถือผู้ส่งนี้" ไว้แล้ว

### ทดสอบข้ามแหล่ง

CV สุ่มแบ่งจากกองเดียวกัน ข้อสอบจึงมาจากแหล่งเดียวกับข้อที่เทรน ตัวเลขที่ใกล้การใช้งานจริงกว่าคือ
กันไว้ทีละแหล่ง เทรนด้วยแหล่งที่เหลือ ผลไปที่ `ml/results/cross_source_<ภาษา>.csv`

```bash
python evaluation/cross_source.py --lang en --include-project \
  --source CEAS_08=C:/data/CEAS_08.csv Enron=C:/data/Enron.csv Nazario=C:/data/Nazario.csv
```
ถ้าจะเพิ่มข้อมูลเทรนกลุ่มนี้ ให้เขียนฉบับใหม่ลง `ml/data/synthetic_email_dataset.csv` ด้วยสำนวนที่ไม่ซ้ำกับชุดทดสอบ

---

## ค่าตั้งต้นด้านความเป็นส่วนตัว

ระบบตั้งค่าไว้แบบ **ไม่เก็บข้อมูลส่วนบุคคลก่อน** ถ้าจะเก็บต้องเปิดเองและต้องแจ้งผู้ใช้

| ค่าใน `backend/.env` | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `STORE_EMAIL_CONTENT` | `false` | ไม่เก็บเนื้อหาอีเมล (เมื่อเปิด จะเข้ารหัสด้วย Fernet ก่อนบันทึก) |
| `STORE_NLP_ARTIFACTS` | `false` | ไม่เก็บคำที่ตัดได้รายอีเมล |
| `DATA_RETENTION_DAYS` | `90` | ลบข้อมูลอัตโนมัติเมื่อครบกำหนด |
| `ANALYZE_RATE_LIMIT_PER_MINUTE` | `60` | จำกัดคำขอต่อผู้เรียกต่อนาที |

> **ถ้าจะเก็บข้อมูลไปทำวิจัยบทที่ 4 ต้องตั้ง `STORE_NLP_ARTIFACTS=true`**
> แต่ต้องรู้ว่าคอลัมน์ `word` เก็บคำของอีเมลเป็นข้อความธรรมดาผูกกับ `email_id`
> ใครอ่านฐานข้อมูลได้ก็ประกอบเนื้อหาอีเมลกลับได้ แม้เนื้อหาหลักจะเข้ารหัสไว้
> **ห้ามเปิดค่านี้บนระบบที่ให้คนอื่นใช้จริง**

รายละเอียดทั้งหมดอยู่ใน [privacy-policy.md](privacy-policy.md)

---

## ปัญหาที่เจอบ่อย

### `docker compose up` แล้วขึ้น error หา `backend/.env` ไม่เจอ

ต้องสร้างไฟล์นี้**ก่อน** สั่ง `up` เสมอ เพราะ `docker-compose.yml` อ่านค่าความลับจากไฟล์นี้ผ่าน `env_file`

```bash
cp backend/.env.example backend/.env
```

แล้วเติม `ENCRYPTION_KEY` กับ `ADMIN_TOKEN` (ดูคำสั่งสร้างในหัวข้อติดตั้งเอง)

### `cannot find the file specified` ตอนสั่ง docker

Docker Desktop ยังไม่ได้เปิด เปิดโปรแกรมแล้วรอจนขึ้นว่า Engine running

### backend ขึ้นแล้วแต่ `/api/v1/health` ตอบว่าโมเดลไม่พร้อม

ยังไม่ได้เทรนโมเดล กลับไปทำขั้นตอนเทรนโมเดล แล้วสั่ง `docker compose restart backend`

### เปิดระบบผ่าน Cloudflare Tunnel หรือ reverse proxy แล้วผู้ใช้โดน 429 กันทั้งหมด

ลืมตั้ง `TRUSTED_PROXIES` ใน `backend/.env`

rate limit หาตัวตนผู้เรียกจาก IP ของคู่สนทนาโดยตรง ซึ่งปลอมไม่ได้เพราะต้องทำ TCP handshake สำเร็จ
แต่เมื่อมีตัวคั่น คู่สนทนาจะเป็น**ตัวคั่น**เสมอ ผู้ใช้ทุกคนจึงไปรวมอยู่ในตัวนับถังเดียวกัน
คนเดียวยิงจนเต็มเพดานก็ทำให้คนอื่นใช้ไม่ได้ทั้งหมด

```bash
# cloudflared รันบนเครื่องเดียวกับ backend
TRUSTED_PROXIES=127.0.0.1
REAL_IP_HEADER=CF-Connecting-IP
```

```bash
# cloudflared อยู่ในคอนเทนเนอร์เดียวกับระบบ
TRUSTED_PROXIES=172.16.0.0/12
```

> **ห้ามใส่ `0.0.0.0/0`** เพราะจะกลายเป็นเชื่อ header จากใครก็ได้
> ผู้โจมตีจะใส่ IP สุ่มทุกคำขอแล้วข้าม rate limit ไปทั้งหมด — แย่กว่าไม่ตั้งเลย
> ระบบจะอ่าน header เฉพาะเมื่อคู่สนทนาอยู่ในรายการนี้เท่านั้น

ถ้าตั้งถูกแล้วจะเห็นว่าผู้ใช้แต่ละคนมีเพดานของตัวเอง ตรวจได้ด้วยเทสต์
`pytest backend/tests/test_api.py -k RealClientIp`

### จะใส่หน้าคั่นกันบอทของ Cloudflare

**อย่าใส่ Managed Challenge หรือ JS challenge ครอบ `/api/`** ส่วนขยาย Chrome จะใช้งานไม่ได้เลย
เพราะมันยิง `fetch` จาก service worker ซึ่งแก้ JS challenge ไม่ได้ จะได้ HTML ของหน้าคั่นกลับมา
แล้ว `background.js` โยน `SERVER_ERROR` ผู้ใช้เห็น "วิเคราะห์ไม่สำเร็จ" ทุกฉบับ

ระบบไม่มีหน้าเว็บแล้ว ทุกคำขอที่ใช้งานจริงจึงอยู่ใต้ `/api/` ทั้งหมด หน้าคั่นจึงไม่มีประโยชน์
ถ้าต้องการกัน `/api/v1/analyze` ซึ่งรันโมเดล ให้ตั้ง Rate Limiting ของ Cloudflare ครอบ path นั้นแทน

### ต่อฐานข้อมูลด้วย DBeaver/pgAdmin แล้วขึ้น `password authentication failed`

อาการนี้มักไม่ได้แปลว่ารหัสผ่านผิด แต่แปลว่า**ต่อไปผิดเซิร์ฟเวอร์**

ถ้าเครื่องมี PostgreSQL ติดตั้งบน Windows อยู่แล้ว มันจะจับพอร์ต 5432 ไว้ก่อน
Docker จะเอาพอร์ตนั้นไม่ได้แต่**ไม่ฟ้อง error** และ `docker compose ps` ยังแสดง mapping ตามปกติ
คำขอทุกอันจึงไปโผล่ที่ PostgreSQL ตัวนั้นซึ่งไม่มี role ชื่อ `phishing_user`
และ PostgreSQL ตอบข้อความเดียวกันทั้งกรณีรหัสผิดและกรณีไม่มี role นั้น (กันการเดาชื่อผู้ใช้)

ด้วยเหตุนี้คอนเทนเนอร์จึงเปิดพอร์ต **5433** ฝั่งเครื่อง ไม่ใช่ 5432 ดูว่าใครถือพอร์ตอยู่ได้ด้วย

```powershell
Get-NetTCPConnection -LocalPort 5432,5433 -State Listen |
  ForEach-Object { "{0} pid={1} {2}" -f $_.LocalAddress, $_.OwningProcess, (Get-Process -Id $_.OwningProcess).ProcessName }
```

แยกให้ขาดว่าเป็นปัญหารหัสผ่านหรือปัญหาพอร์ต ด้วยการทดสอบจากในคอนเทนเนอร์ผ่าน TCP
(ถ้าใช้ `psql -U` เฉย ๆ จะต่อผ่าน unix socket ซึ่ง image ตั้ง `trust` ไว้ จึงไม่ได้ตรวจรหัสผ่านเลย)

```powershell
docker exec phishing_postgres psql "postgresql://phishing_user:phishing_pass@127.0.0.1:5432/phishing_db" -c "select 1"
```

ผ่าน = รหัสผ่านถูก ปัญหาอยู่ที่พอร์ตฝั่งเครื่อง

ค่าที่ใช้กรอกใน DBeaver

| ช่อง | ค่า |
|---|---|
| Host | `127.0.0.1` |
| Port | `5433` |
| Database | `phishing_db` |
| Username | `phishing_user` |
| Password | ค่า `POSTGRES_PASSWORD` (ค่าเริ่มต้น `phishing_pass`) |

ถ้าอยากใช้พอร์ตอื่น ตั้ง `POSTGRES_HOST_PORT` ก่อนสั่ง `docker compose up -d`

### ระบบช้าประมาณ 2 วินาทีทุกคำขอบน Windows

ใช้ `localhost` แทน `127.0.0.1` อยู่ — บน Windows การต่อผ่านชื่อ `localhost` จะลอง IPv6 (`::1`) ก่อน
แล้วค่อยถอยมา IPv4 เสียเวลาคงที่ประมาณ 2 วินาทีต่อคำขอ ทั้งที่เวลาประมวลผลจริงอยู่ระดับ 7 มิลลิวินาที

**ใช้ `127.0.0.1` เสมอ** ทั้งในสคริปต์วัดผล และในค่า `API_ENDPOINT` ของส่วนขยาย
ถ้าวัดผลผ่าน `localhost` จะสรุปผิดว่าไม่ผ่านเกณฑ์ข้อ 1.4.2

### รันสคริปต์ Python แล้วขึ้น `UnicodeEncodeError: 'charmap' codec`

หน้าต่างคำสั่งบน Windows ใช้ cp1252 ซึ่งพิมพ์ภาษาไทยไม่ได้ แก้ด้วยการตั้งตัวแปรก่อนรัน

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

### แก้ไฟล์ในส่วนขยายแล้วไม่เห็นผล

ต้องกดไอคอนรีเฟรชบนการ์ดส่วนขยายใน `chrome://extensions` **แล้วรีโหลดแท็บ Gmail อีกครั้ง**

### เขียนสคริปต์ PowerShell ที่มีภาษาไทยแล้วพาร์สไม่ผ่าน

Windows PowerShell 5.1 อ่านไฟล์ `.ps1` เป็น cp1252 ถ้าไม่มี BOM
ต้องบันทึกไฟล์เป็น **UTF-8 with BOM** ไม่ใช่ UTF-8 เปล่า

---

## สิ่งที่ยังค้างอยู่

รายการงานที่รู้อยู่แล้วว่าต้องทำต่อ เรียงตามความสำคัญ

1. **โมเดลเทรนจากข้อมูลจำลอง** — ต้องหาชุดข้อมูลจริงมาเทรนใหม่ก่อนนำผลไปรายงาน
   ค่าความแม่นยำ `1.0` ใน `ml/results/` ไม่มีความหมาย เพราะข้อมูลน้อยเกินไป
2. **ยังไม่มีข้อมูลภาษาไทยจริง** — มี 2,508 ฉบับแต่เป็นข้อมูลสังเคราะห์ทั้งหมด
   CV ได้ 0.99 เพราะข้อความสร้างจากแม่แบบซ้ำ ๆ ผลทดสอบข้ามแหล่งซึ่งใกล้การใช้งานจริงกว่า
   อยู่ที่ 0.84 – 0.95 (ดู [decisions.md](decisions.md) ข้อ 9)
   **นี่คือช่องว่างที่ใหญ่ที่สุดของโครงงานตอนนี้** การหาชุดข้อมูลไทยเพิ่ม
   ให้ผลมากกว่าการปรับอัลกอริทึมหรือพารามิเตอร์ใด ๆ
3. **rate limit นับแยกต่อโปรเซส** — `/analyze` เพดานจริงเป็นได้ถึง 60 x 4 ครั้งต่อนาทีต่อ IP
   ถ้าต้องการเพดานรวมที่แม่นยำต้องย้ายไปใช้ Redis หรือจำกัดที่ reverse proxy แทน

---

## เอกสารอื่น

| ไฟล์ | เนื้อหา |
|---|---|
| [`README.md`](../README.md) | ภาพรวมระบบ โครงสร้างโฟลเดอร์ และรายการ API |
| [`decisions.md`](decisions.md) | **ทำไมระบบถึงเป็นแบบนี้** พร้อมตัวเลขที่ใช้ตัดสินใจ อ่านก่อนจะรื้ออะไร |
| [`privacy-policy.md`](privacy-policy.md) | นโยบายความเป็นส่วนตัว ไทยและอังกฤษ |
| [`chrome-web-store-listing.md`](chrome-web-store-listing.md) | ข้อความสำหรับส่งส่วนขยายขึ้น Chrome Web Store |
| [`agents/`](agents/) | คู่มือสำหรับ AI agent ที่มาช่วยพัฒนาต่อ |
