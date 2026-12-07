/**
 * Class Config (แผนภาพคลาส รูปที่ 3.2) — ฝั่งส่วนขยาย
 * ใช้ร่วมกันทั้ง service worker (importScripts), content scripts และ popup
 *
 * ก่อน publish ขึ้น Chrome Web Store จริง ต้องเปลี่ยน API_ENDPOINT เป็น HTTPS endpoint ของ
 * production backend และเพิ่ม origin นั้นใน manifest.json -> host_permissions ด้วย
 */
class Config {
  static DEFAULTS = Object.freeze({
    // ใช้ 127.0.0.1 แทน localhost: บน Windows การต่อผ่านชื่อ localhost อาจเสียเวลาลอง IPv6 (::1)
    // ก่อนถอยมาใช้ IPv4 ประมาณ 2 วินาทีต่อ request ซึ่งเกินเกณฑ์เรียลไทม์ของโครงงาน (ข้อ 1.4.2)
    API_ENDPOINT: "http://127.0.0.1:8000/api/v1/analyze",
    // ไม่มีเกณฑ์คะแนนในส่วนขยาย ระดับความเสี่ยงมาจากหลังบ้านเสมอ (risk_level) เพราะเกณฑ์ต่างกันตามภาษา
    REQUEST_TIMEOUT_MS: 10000,
    SCAN_ENABLED: true,
    UI_LANGUAGE: null,           // "th" | "en" | null (ตามภาษาของเบราว์เซอร์)
    PRIVACY_CONSENT: null,       // "accepted" | "rejected" | null (ยังไม่ได้เลือก)
    PRIVACY_CONSENT_VERSION: null, // ฉบับของข้อตกลงที่ผู้ใช้ตอบไว้ ไม่ตรงกับ PrivacyConsent.VERSION = ถามใหม่
    TRUSTED_SENDERS: [],         // โดเมนผู้ส่งที่ผู้ใช้เชื่อถือ เก็บในเครื่องเท่านั้น (ดู TrustedSenders)
  });

  /**
   * ฉบับของข้อตกลงความเป็นส่วนตัว (ตรงกับเลขฉบับใน docs/privacy-policy.md)
   * เปลี่ยนเลขเมื่อการใช้ข้อมูลเปลี่ยน ผู้ใช้ที่ตอบไว้กับฉบับเก่าจะถูกถามใหม่
   * 2026-11-29: เพิ่มการตรวจลิงก์กับ Google Safe Browsing (decisions.md ข้อ 27)
   * 2026-11-29.2: ส่งค่าจริง/เท็จว่า Gmail แสดงเครื่องหมายผู้ส่งที่ยืนยันแล้วหรือไม่ (ข้อ 29)
   * 2026-12-07: เอาการตรวจลิงก์กับ Google Safe Browsing ออก ไม่มีข้อมูลส่งให้บุคคลที่สามแล้ว (ข้อ 30)
   */
  static PRIVACY_POLICY_VERSION = "2026-12-07";

  /** คำตอบเรื่องความยินยอมที่ยังใช้ได้: "accepted" | "rejected" | null (ยังไม่เคยตอบ หรือตอบไว้กับฉบับเก่า) */
  static async currentConsent() {
    const { PRIVACY_CONSENT, PRIVACY_CONSENT_VERSION } = await Config.getAll();
    return PRIVACY_CONSENT_VERSION === Config.PRIVACY_POLICY_VERSION ? PRIVACY_CONSENT : null;
  }

  /** getConfig(key): ดึงค่าการตั้งค่าตามคีย์ (ค่าที่ผู้ใช้บันทึกไว้ก่อน ไม่มีจึงใช้ค่าเริ่มต้น) */
  static async getConfig(key) {
    const stored = await chrome.storage.local.get(key);
    return stored[key] ?? Config.DEFAULTS[key];
  }

  static async getAll() {
    const stored = await chrome.storage.local.get(Object.keys(Config.DEFAULTS));
    const merged = {};
    for (const [key, value] of Object.entries(Config.DEFAULTS)) {
      merged[key] = stored[key] ?? value;
    }
    return merged;
  }

  static async setConfig(key, value) {
    await chrome.storage.local.set({ [key]: value });
  }

  static async resolveLanguage() {
    const lang = await Config.getConfig("UI_LANGUAGE");
    if (lang === "th" || lang === "en") return lang;
    return (navigator.language || "").toLowerCase().startsWith("th") ? "th" : "en";
  }
}

/**
 * ผู้ส่งที่ผู้ใช้เชื่อถือ (decisions.md ข้อ 18)
 *
 * เก็บเป็น "โดเมนที่จดทะเบียน" ตามที่หลังบ้านส่งกลับมาใน sender_domain (เช่น examplebank.com)
 * ส่วนขยายหาโดเมนที่จดทะเบียนเองไม่ได้เพราะไม่มี Public Suffix List จึงไม่สร้างค่านี้เอง
 * แต่เทียบได้ถูกต้องด้วยการดูว่าโดเมนของผู้ส่งเท่ากับหรือลงท้ายด้วย ".<โดเมนที่เชื่อถือ>"
 *
 * รายชื่ออยู่ใน chrome.storage.local เท่านั้น หลังบ้านได้รู้แค่ว่าฉบับนี้ "เชื่อถือหรือไม่"
 * และหลังบ้านจะลดระดับให้ก็ต่อเมื่อลิงก์ทุกอันอยู่ในโดเมนของผู้ส่งเท่านั้น
 */
const TrustedSenders = {
  domainOf(address) {
    const match = /@([^\s@>]+)/.exec(address || "");
    return match ? match[1].toLowerCase().replace(/\.$/, "") : null;
  },

  matches(address, trusted) {
    const domain = TrustedSenders.domainOf(address);
    return !!domain && (trusted || []).some((d) => domain === d || domain.endsWith(`.${d}`));
  },

  async list() {
    const value = await Config.getConfig("TRUSTED_SENDERS");
    return Array.isArray(value) ? value : [];
  },

  async isTrusted(address) {
    return TrustedSenders.matches(address, await TrustedSenders.list());
  },

  async add(domain) {
    const clean = String(domain || "").trim().toLowerCase();
    if (!clean) return;
    const current = await TrustedSenders.list();
    if (!current.includes(clean)) await Config.setConfig("TRUSTED_SENDERS", [...current, clean].sort());
  },

  async remove(domain) {
    const current = await TrustedSenders.list();
    await Config.setConfig("TRUSTED_SENDERS", current.filter((d) => d !== domain));
  },
};
