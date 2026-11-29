"""
Class PhishingAnalyzer (แผนภาพคลาส รูปที่ 3.2, แผนภาพลำดับงาน Analyze Email รูปที่ 3.6)

ตัวกลางรับข้อมูลเจสันจากส่วนขยาย และควบคุมการทำงานของคลาสอื่นตาม UC-04:
  DatabaseManager.checkData -> NLPProcess (tokenize/removeStopWords/vectorize)
  -> PhishingModel.predict (เลือกโมเดลภาษาตาม LANGUAGE_ROUTING ค่าเริ่มต้นใช้โมเดลไทยเมื่อมีอักษรไทยถึงเกณฑ์)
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
from app.services.sender_rules import CATEGORY as SENDER_RULE_CATEGORY
from app.services.sender_rules import VERIFIED_CATEGORY, VERIFIED_WEIGHT
from app.services.sender_rules import WEIGHT as SENDER_RULE_WEIGHT
from app.services.sender_rules import sender_links_consistent, shift_log_odds, verified_sender_applies
from app.services.safe_browsing import (
    MATCH_CATEGORY,
    SAFE_BROWSING_CATEGORIES,
    UNAVAILABLE_CATEGORY,
    SafeBrowsingClient,
    SafeBrowsingMatch,
    SafeBrowsingUnavailable,
)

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
    def __init__(
        self,
        registry: ModelRegistry,
        db_manager: DatabaseManager | None,
        nlp: NLPProcess | None = None,
        url_checker: SafeBrowsingClient | None = None,
    ):
        self.registry = registry
        self.db_manager = db_manager
        self.nlp = nlp or NLPProcess()
        # None = ไม่ได้ตั้ง SAFE_BROWSING_API_KEY ระบบทำงานเหมือนก่อนมีการตรวจนี้ทุกประการ
        self.url_checker = url_checker

    def process_request(self, email: EmailAnalyzeRequest) -> EmailAnalyzeResponse:
        start = time.perf_counter()
        models = self.registry.available()
        if not models:
            raise ModelUnavailableError("ยังไม่มีโมเดลที่พร้อมใช้งาน")

        subject = email.subject or ""
        raw_text = f"{subject}\n{email.body_content}"

        # NLP: tokenize -> removeStopWords
        tokens = self.nlp.remove_stop_words(self.nlp.tokenize(raw_text))

        # เลือกโมเดลตามภาษาที่ปรากฏ แล้วคำนวณความเสี่ยง (UC-04 ข้อ 9)
        candidates = self._language_candidates(self.nlp.script_ratios(raw_text), models)

        per_language = {}
        for lang in candidates:
            model = models[lang]
            vector = self.nlp.vectorize(tokens, model.vectorizer)
            per_language[lang] = (model, vector, model.predict(vector))
            if settings.language_routing == "thai_first" and vector.nnz > 0:
                break  # ใช้โมเดลแรกที่อ่านเนื้อหาได้ โมเดลถัดไปมีไว้สำรองเมื่ออ่านไม่ออกเลยเท่านั้น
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
        is_phishing = probability >= threshold
        classification = "phishing" if is_phishing else "legitimate"

        # คะแนนจากโมเดลต่ำกว่าเกณฑ์สีเหลือง = โมเดลไม่ได้มองว่าเนื้อหาเสี่ยง จึงไม่ไฮไลต์คำจากโมเดล
        # ถ้าอีเมลถูกเตือนเพราะลิงก์อย่างเดียว การไฮไลต์คำจะทำให้เข้าใจผิดว่าเนื้อหาเป็นปัญหา
        suspicious_keywords = (
            self._keywords_for_highlight(best_prediction["suspicious_terms"])
            if probability >= settings.suspicious_threshold else []
        )
        indicators = self._find_indicators(raw_text)
        if not has_known_terms:
            # บอกผู้ใช้ตรง ๆ ว่าผลนี้ไม่ได้มาจากการวิเคราะห์เนื้อหา จะได้ไม่เข้าใจว่าระบบยืนยันว่าปลอดภัย
            indicators.insert(0, {"category": "no_known_terms", "phrases": []})

        # ตรวจลิงก์: เพิ่มระดับเตือนได้อย่างเดียว ไม่แตะ probability และ is_phishing ซึ่งเป็นผลของโมเดล
        # (ค่าที่บันทึกลงฐานข้อมูลและใช้วัดผลตามบทที่ 3 จึงยังเป็นผลของ Naive Bayes ล้วน)
        link_report = analyze_links(email.sender, raw_text, [(l.text, l.href) for l in email.links])

        # กฎลดคะแนนจากผู้ส่ง บวกน้ำหนักเข้ากับ log-odds ก่อนตัดสินระดับ (ทำงานพร้อมกันได้ รวมกันเป็น -6.0)
        #  - ผู้ส่งและลิงก์สอดคล้อง -4.0 (decisions.md ข้อ 28)
        #  - ผู้ส่งที่ Gmail ยืนยันแล้ว (เครื่องหมายถูกสีฟ้า) -2.0 (ข้อ 29)
        # ใช้เฉพาะกับระดับที่ผู้ใช้เห็น probability/is_phishing ยังเป็นของโมเดล ตรวจลิงก์และ Safe Browsing ยังทำงานต่อด้านล่าง
        consistent_sender = (
            link_report.sender_domain
            if settings.sender_consistency_rule and sender_links_consistent(
                link_report.sender_domain, link_report.urls, any(i["category"] == "reward" for i in indicators)
            ) else None
        )
        verified_sender = (
            link_report.sender_domain
            if settings.sender_verified_rule and verified_sender_applies(
                email.sender_verified, link_report.sender_domain, link_report.urls, raw_text, email.sender
            ) else None
        )
        rule_weight = (SENDER_RULE_WEIGHT if consistent_sender else 0.0) + (VERIFIED_WEIGHT if verified_sender else 0.0)
        level_probability = shift_log_odds(probability, rule_weight) if rule_weight else probability
        level = risk_level_for(level_probability, threshold)

        # ลิงก์ที่ Google Safe Browsing รายงานว่าเป็นฟิชชิงหรือมัลแวร์: ขึ้น "อันตราย" ทันที (decisions.md ข้อ 27)
        # เป็นทางเดียวของการตรวจลิงก์ที่ยกถึง "อันตราย" เพราะเป็นรายการที่มีคนยืนยันแล้ว ไม่ใช่การเดาจากรูปแบบ
        # ใส่ไว้ในสัญญาณของลิงก์ ผู้ส่งที่เชื่อถือจึงลดระดับฉบับนี้ไม่ได้ (links_stay_on_sender_domain เป็นเท็จ)
        reputation = self._check_reputation(link_report.urls)
        if reputation:
            link_report.indicators.insert(0, {"category": MATCH_CATEGORY, "phrases": sorted({m.host for m in reputation})[:5]})
        indicators.extend(link_report.indicators)
        if reputation:
            level = "dangerous"
        elif link_report.escalate and level == "safe":
            level = "suspicious"
        if not reputation:
            # ไม่ใส่ในสัญญาณของลิงก์ เพื่อไม่ให้ไปปิดทางของผู้ส่งที่เชื่อถือ (links_stay_on_sender_domain)
            if consistent_sender:
                indicators.append({"category": SENDER_RULE_CATEGORY, "phrases": [consistent_sender]})
            if verified_sender:
                indicators.append({"category": VERIFIED_CATEGORY, "phrases": [verified_sender]})

        # ผู้ส่งที่ผู้ใช้ระบุเองว่าเชื่อถือ: ลดเป็น "ปลอดภัย" ได้ก็ต่อเมื่อลิงก์ทุกอันอยู่ในโดเมนของผู้ส่ง
        # และไม่มีสัญญาณลิงก์ผิดปกติเลย (decisions.md ข้อ 18) ระบบลดระดับได้สองทาง คือข้อนี้
        # กับกฎลดคะแนนจากผู้ส่งด้านบน (ข้อ 28-29) ซึ่งไม่ต้องให้ผู้ใช้ตั้งเอง แต่ต้องผ่านเงื่อนไขของกฎ
        #  - โดเมนหน้าตาคล้ายของจริงไม่อยู่ในรายชื่อที่ผู้ใช้เลือกเอง จึงไม่ได้ประโยชน์จากข้อนี้
        #  - ถ้ามีคนปลอมช่อง From เป็นโดเมนที่เชื่อถือ แต่ลิงก์ทุกอันไปเว็บจริง กดไปก็ไม่เป็นอันตราย
        #  - ไม่กันการหลอกให้โทรหรือโอนเงินโดยไม่มีลิงก์ ข้อความในรายละเอียดจึงเตือนเรื่องนี้ไว้
        if email.trusted_sender and link_report.sender_domain:
            if link_report.links_stay_on_sender_domain:
                level = "safe"
                indicators.insert(0, {"category": "trusted_sender", "phrases": [link_report.sender_domain]})
            else:
                foreign = sorted({d for d in link_report.link_domains if d != link_report.sender_domain})
                if reputation:  # ลิงก์อันตรายอาจอยู่ในโดเมนของผู้ส่งเอง (เว็บของผู้ส่งถูกเจาะ)
                    foreign = sorted({m.host for m in reputation})
                indicators.insert(0, {"category": "trusted_sender_not_applied", "phrases": foreign[:5]})
        if reputation is None and self.url_checker is not None and link_report.urls:
            # บอกผู้ใช้ว่าผลนี้ไม่รวมการตรวจกับ Google ไม่ใช่ปล่อยให้เข้าใจว่าตรวจแล้วไม่พบ
            indicators.append({"category": UNAVAILABLE_CATEGORY, "phrases": []})
        highlights = self._build_highlights(suspicious_keywords, indicators)

        result_id = self._save_log(email, tokens, language, probability, classification, best_model, best_vector)

        elapsed_ms = (time.perf_counter() - start) * 1000
        # ไม่เขียนลิงก์ลง log บันทึกแค่ผลของการตรวจกับ Safe Browsing
        safe_browsing = "off" if self.url_checker is None else "fail" if reputation is None else len(reputation)
        logger.log_info(
            f"analyze: lang={language} p={probability:.4f} level={level} sb={safe_browsing} time={elapsed_ms:.1f}ms"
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
    def _language_candidates(ratios: dict[str, float], models: dict) -> list[str]:
        """
        โมเดลภาษาที่จะใช้ตัดสินอีเมล เรียงตามลำดับที่ลอง

        thai_first (ค่าเริ่มต้น decisions.md ข้อ 25): มีอักษรไทยถึง min_language_ratio ใช้โมเดลไทย ไม่งั้นใช้โมเดลอังกฤษ
          ตรงกับวิธีแบ่งข้อมูลตอนเทรน (detect_language) โมเดลอังกฤษไม่เคยเห็นข้อความไทยเลย การให้มันตัดสินอีเมลไทย
          ที่มีอักษรละตินปนทำให้อีเมลไทยปกติถูกตัดสินผิด 14 จาก 33 ฉบับ (thai_first เหลือ 4) โดย recall ไม่ลด
          โมเดลอีกภาษาเป็นตัวสำรองเมื่อโมเดลแรกไม่รู้จักคำใดเลย
        max (UC-04 ข้อ 9–11 เดิม): ทุกภาษาที่มีอักษรถึงเกณฑ์ แล้วเลือกคะแนนสูงสุด
        """
        if settings.language_routing == "max":
            candidates = [lang for lang in models if ratios.get(lang, 0.0) >= settings.min_language_ratio]
            if not candidates:
                dominant = "th" if ratios["th"] > ratios["en"] else "en"
                candidates = [dominant] if dominant in models else list(models)
            return candidates
        preferred = "th" if ratios.get("th", 0.0) >= settings.min_language_ratio else "en"
        fallback = [lang for lang in models if lang != preferred]
        return ([preferred] if preferred in models else []) + fallback

    def _check_reputation(self, urls: list[str]) -> list[SafeBrowsingMatch] | None:
        """ลิงก์ที่ Google รายงาน ([] = ตรวจแล้วไม่พบหรือไม่มีลิงก์, None = ปิดอยู่หรือตรวจไม่สำเร็จ)"""
        if self.url_checker is None:
            return None
        if not urls:
            return []
        try:
            return self.url_checker.check(urls)
        except SafeBrowsingUnavailable as exc:
            logger.log_error(f"ตรวจลิงก์กับ Google Safe Browsing ไม่สำเร็จ: {exc}")
            return None

    @staticmethod
    def _keywords_for_highlight(terms: list[tuple[str, float]]) -> list[tuple[str, float]]:
        """
        แยก n-gram เป็นคำเดี่ยวเพื่อไฮไลต์ได้ในหน้าอีเมล ตัด token พิเศษและตัวเลขล้วน (เช่น เลขท้ายบัตร)
        เก็บเฉพาะคำที่น้ำหนักอย่างน้อย highlight_min_ratio เท่าของคำที่หนักที่สุด ไม่เกิน max_highlight_terms คำ
        """
        seen: dict[str, float] = {}
        for term, weight in terms:
            for word in term.split():
                if word in _NON_HIGHLIGHT_TOKENS or len(word) < 2 or word.isdigit():
                    continue
                seen[word] = max(seen.get(word, 0.0), weight)
        ranked = sorted(seen.items(), key=lambda kv: -kv[1])
        if not ranked:
            return []
        floor = ranked[0][1] * settings.highlight_min_ratio
        return [(word, weight) for word, weight in ranked if weight >= floor][: settings.max_highlight_terms]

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
            if indicator["category"] in LINK_CATEGORIES or indicator["category"] in SAFE_BROWSING_CATEGORIES \
                    or indicator["category"] in (SENDER_RULE_CATEGORY, VERIFIED_CATEGORY):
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
