# Build context ต้องเป็น repo root (phishing-detection-system/) ไม่ใช่ backend/
# เพราะต้อง COPY โฟลเดอร์ common/ (ใช้ร่วมกับ ml/) และ pyproject.toml เข้า image ด้วย
# ตัวอย่างคำสั่ง build ตรง ๆ (ปกติใช้ผ่าน docker compose แทน):
#   docker build -f backend/Dockerfile -t phishing-backend .

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# วางซอร์สให้ตรงโครงสร้างเดียวกับ repo เพราะ pyproject.toml ชี้ package-dir แบบสัมพัทธ์
# (common -> common/, app -> backend/app/)
COPY pyproject.toml README.md ./
COPY common/ ./common/
COPY backend/app/ ./backend/app/

# ติดตั้งทั้ง dependencies และตัวโปรเจคเป็นแพ็กเกจจริงในคำสั่งเดียว
# ใช้ pyproject.toml เป็นแหล่งข้อมูลเดียว ไม่ต้องมี requirements.txt ที่ระบุเวอร์ชันซ้ำ
# และทำให้ import app.* กับ common.* ได้โดยไม่ต้องตั้ง PYTHONPATH
RUN pip install --no-cache-dir .

# ไฟล์ migration ต้องอยู่ใน image ด้วย เพราะ entrypoint เรียก alembic upgrade head
# ก่อนเปิดรับคำขอ (โครงสร้างฐานข้อมูลเป็นของ Alembic ไม่ได้สร้างด้วย create_all แล้ว)
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic/ ./alembic/

COPY backend/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# ไฟล์โมเดล .pkl (ถ้ามีตอน build) — โปรดักชันจริงควรอัปโหลด/mount แยกแทนการฝังใน image
COPY backend/ml_model/ ./ml_model/

# รันด้วยผู้ใช้ธรรมดา ไม่ใช่ root — ถ้ามีช่องโหว่ในแอป ผู้โจมตีจะไม่ได้สิทธิ์ root ใน container
RUN mkdir -p /app/logs \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')" || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
