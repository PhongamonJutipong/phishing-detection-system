/**
 * Class EmailScanner (แผนภาพคลาส รูปที่ 3.2, UC-03 Scan Email Content)
 *
 * ตรรกะการเฝ้าดู DOM เหมือนกันทุกผู้ให้บริการ ส่วนที่ต่างกัน (selector, การอ่านรหัสข้อความ)
 * อยู่ในตารางผู้ให้บริการที่ providers.js — เพิ่มเจ้าใหม่ให้แก้ที่ไฟล์นั้น ไม่ใช่ไฟล์นี้
 *
 * หมายเหตุ: หน้าอีเมลเป็น SPA ที่เปลี่ยน DOM บ่อยและ class name เปลี่ยนไปตามเวอร์ชัน
 * ควรตรวจสอบ selector ในตารางเป็นระยะเมื่อผู้ให้บริการอัปเดต UI
 */

// เพดานเดียวกับ MAX_LINKS / MAX_LINK_HREF / MAX_LINK_TEXT ใน backend/app/schemas.py
// ถ้าส่งเกิน หลังบ้านจะตอบ 422 แล้วการวิเคราะห์ทั้งฉบับล้มเหลว จึงต้องตัดก่อนส่งเสมอ
const MAX_LINKS = 200;
const MAX_LINK_HREF = 2048;
const MAX_LINK_TEXT = 500;

class EmailScanner {
  constructor(ui, provider) {
    this.ui = ui;
    // ไม่รู้จักโฮสต์นี้ = null แล้ว scanDOM() จะไม่เริ่มเฝ้าดูเลย
    this.provider = provider !== undefined ? provider : Providers.forHost();
    this.observer = null;
    this.lastKey = null;
    this.debounceTimer = null;
    this.currentBodyEl = null;
    this.requestSeq = 0;
  }

  /** scanDOM(): ตรวจจับการเปลี่ยนแปลงของโครงสร้างในหน้าอีเมล เพื่อหาตำแหน่งของเนื้อหาอีเมล */
  scanDOM() {
    if (this.observer) return;
    if (!this.provider) {
      Logger.logInfo("ไม่รองรับผู้ให้บริการอีเมลของหน้านี้");
      return;
    }
    this.observer = new MutationObserver((mutations) => {
      // ไม่สนใจการเปลี่ยนแปลงที่ส่วนขยายสร้างเอง (ป้าย/ไฮไลต์/หน้าต่าง)
      const external = mutations.some((m) => !(m.target.closest && m.target.closest(".pd-badge, .pd-overlay, mark.pd-highlight")));
      if (!external) return;
      clearTimeout(this.debounceTimer);
      this.debounceTimer = setTimeout(() => this.check(), 500);
    });
    this.observer.observe(document.body, { childList: true, subtree: true });
    this.check();
  }

  stop() {
    if (this.observer) this.observer.disconnect();
    this.observer = null;
    clearTimeout(this.debounceTimer);
  }

  async check() {
    const email = this.fetchEmailBody();
    if (!email) {
      if (this.lastKey !== null) {
        this.lastKey = null;
        this.ui.clear();
      }
      return;
    }
    const key = email.contentKey();
    if (key === this.lastKey) return; // อีเมลเดิม ไม่ต้องวิเคราะห์ซ้ำ
    this.lastKey = key;
    await this.sendToBackend(email);
  }

  /** fetchEmailBody(): นำข้อความดิบออกจาก DOM และสร้าง Object Email */
  fetchEmailBody() {
    const provider = this.provider;
    if (!provider) return null;
    const selectors = provider.selectors;

    const bodies = queryAll(document, selectors.body).filter(
      (node) => node.offsetParent !== null && node.innerText.trim()
    );
    if (!bodies.length) return null;

    // เปิด thread ที่มีหลายข้อความ: วิเคราะห์ข้อความล่าสุดที่กางอยู่
    const bodyEl = bodies[bodies.length - 1];
    const messageEl = closestAny(bodyEl, selectors.message) || document;
    const subjectEl = queryFirst(document, selectors.subject);
    const senderEl = queryFirst(messageEl, selectors.sender) || queryFirst(document, selectors.sender);

    this.currentBodyEl = bodyEl;
    return new Email({
      emailId: provider.emailId(bodyEl),
      subject: subjectEl ? subjectEl.innerText.trim() : "",
      sender: senderEl ? provider.senderAddress(senderEl) : null,
      senderVerified: senderEl && provider.senderVerified ? provider.senderVerified(senderEl) : false,
      bodyContent: bodyEl.innerText.trim(),
      timeStamp: new Date(),
      links: this.collectLinks(bodyEl),
    });
  }

  /**
   * ลิงก์เว็บในเนื้อหาอีเมล: ข้อความที่ผู้ใช้เห็น คู่กับ URL ที่ลิงก์พาไปจริง
   * innerText ของเนื้อหามีแค่ข้อความ ปลายทางจริงของลิงก์ (href) หายไป หลังบ้านจึงตรวจไม่ได้
   * ว่าลิงก์ที่เขียนว่า examplebank.com พาไปที่อื่นหรือไม่ ถ้าไม่ส่งส่วนนี้ไปด้วย
   */
  collectLinks(bodyEl) {
    const links = [];
    const seen = new Set();
    for (const anchor of bodyEl.querySelectorAll("a[href]")) {
      const href = anchor.href; // เบราว์เซอร์แปลงเป็น URL เต็มให้แล้ว
      if (!/^https?:/i.test(href) || href.length > MAX_LINK_HREF) continue;
      const text = (anchor.innerText || anchor.textContent || "").trim().slice(0, MAX_LINK_TEXT);
      const key = `${href}\n${text}`;
      if (seen.has(key)) continue;
      seen.add(key);
      links.push({ href, text });
      if (links.length >= MAX_LINKS) break;
    }
    return links;
  }

  /** sendToBackend(email): ส่งข้อมูลเจสันไปยังหลังบ้าน (ผ่าน service worker) */
  async sendToBackend(email) {
    const seq = ++this.requestSeq;
    const bodyEl = this.currentBodyEl;
    this.ui.onRetry = () => {
      this.lastKey = null;
      this.check();
    };
    this.ui.showLoading();

    let response;
    try {
      email.trustedSender = await TrustedSenders.isTrusted(email.sender);
      response = await chrome.runtime.sendMessage({ type: "ANALYZE_EMAIL", payload: email.getDetails() });
    } catch (err) {
      Logger.logError("ส่งข้อมูลไปยัง service worker ไม่สำเร็จ", err);
      response = { ok: false, code: "NETWORK_ERROR" };
    }
    if (seq !== this.requestSeq) return; // ผู้ใช้เปิดอีเมลฉบับอื่นไปแล้ว

    if (response && response.ok) {
      await this.ui.showResult(response.data, bodyEl);
    } else {
      Logger.logError("วิเคราะห์อีเมลไม่สำเร็จ", response);
      // คง lastKey ไว้ เพื่อไม่ให้ยิง request ซ้ำทุกครั้งที่หน้าเว็บเปลี่ยน DOM — ลองใหม่เมื่อผู้ใช้กด "ลองใหม่"
      this.ui.showError(response ? response.code : "SERVER_ERROR");
    }
  }
}
