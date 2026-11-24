"""
Class PhishingAnalyzer (แผนภาพคลาส รูปที่ 3.2, แผนภาพลำดับงาน Analyze Email รูปที่ 3.6)

ตัวกลางรับข้อมูลเจสันจากส่วนขยาย และควบคุมการทำงานของคลาสอื่นตาม UC-04:
  DatabaseManager.checkData -> NLPProcess (tokenize/removeStopWords/vectorize)
  -> PhishingModel.predict (แยกภาษาไทย/อังกฤษ แล้วเลือกค่าความเสี่ยงสูงสุด)
  -> DatabaseManager.saveSecureLog -> generateResponse (เจสัน)
"""
import re
import time

from app.config import settings
from app.core.logger import logger
from app.db.database_manager import DatabaseManager
from app.ml.model_registry import ModelRegistry
from app.nlp.nlp_process import NLPProcess
from app.schemas import EmailAnalyzeRequest, EmailAnalyzeResponse, HighlightTerm, Indicator
from app.services.link_analyzer import LINK_CATEGORIES, analyze_links

# รูปแบบข้อความตามทฤษฎีการโน้มน้าวใจ (บทที่ 2.1.1) ใช้อธิบายเหตุผลของความเสี่ยงให้ผู้ใช้เข้าใจ
PERSUASION_PATTERNS: dict[str, list[str]] = {
    "urgency": [
        r"ด่วนที่สุด", r"ด่วน", r"ทันที", r"ภายใน\s*\d+\s*(?:ชั่วโมง|ชม\.?|นาที|วัน)", r"ปิดถาวร", r"ระงับ",
        r"\bimmediately\b", r"\burgent(?:ly)?\b", r"\bwithin\s+\d+\s+(?:hours?|minutes?|days?)\b",
        r"\bexpir(?:e|es|ed|ing)\b", r"\bsuspend(?:ed)?\b", r"\bpermanently\b", r"\bact now\b",
    ],
    "credential_request": [
        r"รหัสผ่าน", r"ยืนยันตัวตน", r"เลขบัตร", r"บัตรเครดิต", r"\bOTP\b", r"\bCVV\b", r"ข้อมูลส่วน(?:ตัว|บุคคล)",
        r"\bpassword\b", r"\bverify (?:your )?(?:account|identity)\b", r"\bcredit card\b", r"\bPIN\b",
        r"\bsocial security\b", r"\blog ?in\b",
    ],
    "authority": [
        r"ฝ่ายไอที", r"ฝ่ายรักษาความปลอดภัย", r"ผู้บริหาร", r"ธนาคาร", r"หน่วยงานรัฐ", r"กรมสรรพากร",
        r"\bIT department\b", r"\bsecurity team\b", r"\bbank\b", r"\bgovernment\b", r"\bCEO\b", r"\badministrator\b",
    ],
    "reward": [
        r"รางวัล", r"คืนภาษี", r"โปรโมชัน", r"ฟรี", r"เงินคืน",
        r"\bwinner\b", r"\bprize\b", r"\brefund\b", r"\bfree\b", r"\bgift card\b", r"\bcongratulations\b",
    ],
    "suspicious_link": [
        r"คลิกที่นี่", r"คลิกลิงก์", r"\bclick here\b", r"\bclick (?:the )?link\b", r"\bdownload now\b",
        r"https?://[^\s\"'<>]+",
    ],
}

# token พิเศษจาก remove_noise() ที่ไม่ได้ปรากฏเป็นคำจริงในอีเมล จึงไม่นำไปไฮไลต์
_NON_HIGHLIGHT_TOKENS = {"url", "email"}


def risk_level_for(probability: float, threshold: float | None = None) -> str:
    """แปลงความน่าจะเป็นเป็นระดับความเสี่ยง 3 ระดับ (UC-06): แดง/เหลือง/เขียว"""
    if probability >= (settings.min_risk_threshold if threshold is None else threshold):
        return "dangerous"
    if probability >= settings.suspicious_threshold:
        return "suspicious"
    return "safe"


def decision_threshold_for(model) -> float:
    """
    เกณฑ์ "อันตราย" ของโมเดลภาษานั้น: ค่าที่ train.py เลือกไว้ใน model_metadata.json (decisions.md ข้อ 18)
    ถ้าปิด per_language_threshold หรือโมเดลรุ่นเก่าไม่มีค่านี้ ใช้ min_risk_threshold เดิม
    ต้องสูงกว่าเกณฑ์สีเหลืองเสมอ ไม่งั้นระดับ "มีโอกาสเสี่ยง" จะหายไป
    """
    value = model.metadata.get("decision_threshold") if settings.per_language_threshold else None
    if not isinstance(value, (int, float)):
        return settings.min_risk_threshold
    return min(max(float(value), settings.suspicious_threshold + 0.01), 0.99)


class ModelUnavailableError(RuntimeError):
    """UC-04 ทางเลือก 9.1: โหลดโมเดลนาอีฟเบย์ไม่สำเร็จ"""


class PhishingAnalyzer:
    def __init__(self, registry: ModelRegistry, db_manager: DatabaseManager | None, nlp: NLPProcess | None = None):
        self.registry = registry
        self.db_manager = db_manager
        self.nlp = nlp or NLPProcess()

    def process_request(self, email: EmailAnalyzeRequest) -> EmailAnalyzeResponse:
        start = time.perf_counter()
        models = self.registry.available()
        if not models:
            raise ModelUnavailableError("ยังไม่มีโมเดลที่พร้อมใช้งาน")

        subject = email.subject or ""
        raw_text = f"{subject}\n{email.body_content}"

        # NLP: tokenize -> removeStopWords
        tokens = self.nlp.remove_stop_words(self.nlp.tokenize(raw_text))

        # เลือกโมเดลตามภาษาที่ปรากฏ แล้วคำนวณความเสี่ยงของแต่ละภาษา (UC-04 ข้อ 9)
        ratios = self.nlp.script_ratios(raw_text)
        candidates = [lang for lang in models if ratios.get(lang, 0.0) >= settings.min_language_ratio]
        if not candidates:
            dominant = "th" if ratios["th"] > ratios["en"] else "en"
            candidates = [dominant] if dominant in models else list(models)

        per_language = {}
        for lang in candidates:
            model = models[lang]
            vector = self.nlp.vectorize(tokens, model.vectorizer)
            per_language[lang] = (model, vector, model.predict(vector))
        # โมเดลที่ไม่รู้จักคำใดในอีเมลเลย (เวกเตอร์ว่าง) จะให้แค่ค่า prior ของคลาส — ไม่นำมาเทียบ
        known = {lang: v for lang, v in per_language.items() if v[1].nnz > 0}
        has_known_terms = bool(known)
        if known:
            per_language = known

        # เทียบค่าความเสี่ยงของแต่ละภาษาเพื่อหาค่าสูงสุด (UC-04 ข้อ 10-11)
        language = max(per_language, key=lambda lang: per_language[lang][2]["probability"])
        best_model, best_vector, best_prediction = per_language[language]
        probability = best_prediction["probability"]

        if not has_known_terms:
            # ไม่มีคำใดในอีเมลอยู่ในคลังคำของโมเดลเลย predict_proba จึงคืนเพียงค่า prior ของคลาส
            # ซึ่งไม่ได้มาจากการอ่านเนื้อหา และบังเอิญสูงกว่าเกณฑ์ "อันตราย" ผลคือข้อความที่ระบบ
            # อ่านไม่ออก (ภาษาอื่น ตัวเลขล้วน คำที่ไม่เคยเห็น) ถูกตัดสินว่าอันตรายทั้งหมด
            # ระบบมีหน้าที่ชี้ว่า "พบสัญญาณฟิชชิง" เมื่อไม่พบสัญญาณใดเลยจึงต้องไม่รายงานคะแนน
            probability = 0.0

        threshold = decision_threshold_for(best_model)
        level = risk_level_for(probability, threshold)
        is_phishing = probability >= threshold
        classification = "phishing" if is_phishing else "legitimate"

        suspicious_keywords = self._keywords_for_highlight(best_prediction["suspicious_terms"])
        indicators = self._find_indicators(raw_text)
        if not has_known_terms:
            # บอกผู้ใช้ตรง ๆ ว่าผลนี้ไม่ได้มาจากการวิเคราะห์เนื้อหา จะได้ไม่เข้าใจว่าระบบยืนยันว่าปลอดภัย
            indicators.insert(0, {"category": "no_known_terms", "phrases": []})

        # ตรวจลิงก์: เพิ่มระดับเตือนได้อย่างเดียว ไม่แตะ probability และ is_phishing ซึ่งเป็นผลของโมเดล
        # (ค่าที่บันทึกลงฐานข้อมูลและใช้วัดผลตามบทที่ 3 จึงยังเป็นผลของ Naive Bayes ล้วน)
        link_report = analyze_links(email.sender, raw_text, [(l.text, l.href) for l in email.links])
        indicators.extend(link_report.indicators)
        if link_report.escalate and level == "safe":
            level = "suspicious"

        # ผู้ส่งที่ผู้ใช้ระบุเองว่าเชื่อถือ: ลดเป็น "ปลอดภัย" ได้ก็ต่อเมื่อลิงก์ทุกอันอยู่ในโดเมนของผู้ส่ง
        # และไม่มีสัญญาณลิงก์ผิดปกติเลย (decisions.md ข้อ 18) ทางเดียวที่ระบบยอมลดระดับ
        #  - โดเมนหน้าตาคล้ายของจริงไม่อยู่ในรายชื่อที่ผู้ใช้เลือกเอง จึงไม่ได้ประโยชน์จากข้อนี้
        #  - ถ้ามีคนปลอมช่อง From เป็นโดเมนที่เชื่อถือ แต่ลิงก์ทุกอันไปเว็บจริง กดไปก็ไม่เป็นอันตราย
        #  - ไม่กันการหลอกให้โทรหรือโอนเงินโดยไม่มีลิงก์ ข้อความในรายละเอียดจึงเตือนเรื่องนี้ไว้
        if email.trusted_sender and link_report.sender_domain:
            if link_report.links_stay_on_sender_domain:
                level = "safe"
                indicators.insert(0, {"category": "trusted_sender", "phrases": [link_report.sender_domain]})
            else:
                foreign = sorted({d for d in link_report.link_domains if d != link_report.sender_domain})
                indicators.insert(0, {"category": "trusted_sender_not_applied", "phrases": foreign[:5]})
        highlights = self._build_highlights(suspicious_keywords, indicators)

        result_id = self._save_log(email, tokens, language, probability, classification, best_model, best_vector)

        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.log_info(
            f"analyze: lang={language} p={probability:.4f} level={level} time={elapsed_ms:.1f}ms"
        )
        return self.generate_response({
            "result_id": result_id,
            "probability": probability,
            "risk_level": level,
            "is_phishing": is_phishing,
            "decision_threshold": threshold,
            "sender_domain": link_report.sender_domain,
            "classification": classification,
            "language": language,
            "language_scores": {lang: round(v[2]["probability"], 4) for lang, v in per_language.items()},
            "highlights": highlights,
            "suspicious_keywords": [k for k, _ in suspicious_keywords],
            "indicators": indicators,
            "processing_time_ms": elapsed_ms,
        })

    @staticmethod
    def generate_response(res: dict) -> EmailAnalyzeResponse:
        """รวบรวมผลลัพธ์จากการวิเคราะห์ และจัดทำข้อมูลให้อยู่ในรูปแบบเจสัน (UC-04 ข้อ 12)"""
        return EmailAnalyzeResponse(
            result_id=res.get("result_id"),
            risk_score=round(res["probability"], 4),
            risk_percentage=round(res["probability"] * 100, 2),
            risk_level=res["risk_level"],
            is_phishing=res["is_phishing"],
            decision_threshold=round(res.get("decision_threshold", settings.min_risk_threshold), 4),
            sender_domain=res.get("sender_domain"),
            classification=res["classification"],
            language=res["language"],
            language_scores=res["language_scores"],
            highlights=[HighlightTerm(**h) for h in res["highlights"]],
            suspicious_keywords=res["suspicious_keywords"],
            indicators=[Indicator(**i) for i in res["indicators"]],
            processing_time_ms=round(res["processing_time_ms"], 2),
        )

    # ---------- helpers ----------
    @staticmethod
    def _keywords_for_highlight(terms: list[tuple[str, float]]) -> list[tuple[str, float]]:
        """แยก n-gram เป็นคำเดี่ยวเพื่อไฮไลต์ได้ในหน้าอีเมล และตัด token พิเศษออก"""
        seen: dict[str, float] = {}
        for term, weight in terms:
            for word in term.split():
                if word in _NON_HIGHLIGHT_TOKENS or len(word) < 2:
                    continue
                seen[word] = max(seen.get(word, 0.0), weight)
        ranked = sorted(seen.items(), key=lambda kv: -kv[1])
        return ranked[: settings.max_highlight_terms]

    @staticmethod
    def _find_indicators(raw_text: str) -> list[dict]:
        indicators = []
        for category, patterns in PERSUASION_PATTERNS.items():
            phrases: list[str] = []
            for pattern in patterns:
                for match in re.finditer(pattern, raw_text, flags=re.IGNORECASE):
                    phrase = match.group(0).strip()
                    if phrase and phrase.lower() not in (p.lower() for p in phrases):
                        phrases.append(phrase)
            if phrases:
                indicators.append({"category": category, "phrases": phrases[:10]})
        return indicators

    @staticmethod
    def _build_highlights(keywords, indicators) -> list[dict]:
        highlights = [{"phrase": word, "reason": "model_keyword", "weight": round(w, 4)} for word, w in keywords]
        for indicator in indicators:
            # สัญญาณจากลิงก์เป็นชื่อโดเมนปลายทาง ซึ่งมักไม่ปรากฏเป็นข้อความในอีเมล จึงไม่นำไปไฮไลต์
            if indicator["category"] in LINK_CATEGORIES:
                continue
            for phrase in indicator["phrases"]:
                highlights.append({"phrase": phrase, "reason": indicator["category"], "weight": 0.0})
        return highlights

    def _save_log(self, email, tokens, language, probability, classification, model, vector):
        """บันทึกประวัติการสแกน — ถ้าฐานข้อมูลมีปัญหา ยังคืนผลวิเคราะห์ให้ผู้ใช้ได้ (บันทึก error ไว้)"""
        if self.db_manager is None:
            return None
        try:
            counts, tfidf_rows, features = {}, [], []
            # ข้อมูลรายคำใช้เฉพาะเมื่อเปิด STORE_NLP_ARTIFACTS (ค่าเริ่มต้นปิด) ไม่ต้องคำนวณทิ้งทุกคำขอ
            if settings.store_nlp_artifacts:
                counts = self.nlp.word_frequency(tokens)
                total = max(len(tokens), 1)
                vocab = model.vectorizer.vocabulary_
                idf = getattr(model.vectorizer, "idf_", None)
                row = vector.tocsr()
                for word, freq in counts.items():
                    idx = vocab.get(word)
                    if idx is None:
                        continue
                    tfidf_rows.append((
                        word, freq / total, float(idf[idx]) if idf is not None else None, float(row[0, idx])
                    ))
                features = [(str(model.feature_names[i]), float(v)) for i, v in zip(row.indices, row.data)]

            result_id = self.db_manager.save_secure_log({
                "subject": email.subject or "",
                "body": email.body_content,
                "body_hash": DatabaseManager.make_body_hash(email.subject or "", email.body_content),
                "language": language,
                "probability": probability,
                "classification": classification,
                "model": model,
                "token_counts": counts,
                "tfidf_rows": tfidf_rows,
                "features": features,
            })
            return str(result_id)
        except Exception as exc:
            logger.log_error(f"บันทึกผลการสแกนลงฐานข้อมูลไม่สำเร็จ: {exc}")
            return None
