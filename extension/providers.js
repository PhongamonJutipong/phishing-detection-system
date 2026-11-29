/**
 * ตารางผู้ให้บริการอีเมลที่ส่วนขยายรองรับ
 *
 * แยกออกมาจาก EmailScanner เพราะตรรกะการเฝ้าดู DOM เหมือนกันทุกเจ้า
 * ต่างกันแค่ selector กับวิธีอ่านรหัสข้อความ การเพิ่มเจ้าใหม่จึงแก้ที่ไฟล์นี้ไฟล์เดียว
 * (ยกเว้น host_permissions กับ content_scripts.matches ใน manifest.json ที่ต้องเติมด้วย)
 *
 * selector ของทุกเจ้าเป็นคลาสที่ผ่าน minify มา เปลี่ยนได้ทุกเมื่อที่เขาอัปเดตหน้าเว็บ
 * แต่ละช่องจึงรับเป็น "รายการ" ได้ ระบบจะไล่ใช้ตัวแรกที่เจอ เวลาเขาเปลี่ยน UI
 * จะได้ยังมีตัวสำรองให้ลอง ไม่ดับทันทีทั้งเจ้า
 */

/** element แรกที่ตรงกับ selector ตัวใดตัวหนึ่ง (รับทั้งสตริงเดี่ยวและอาร์เรย์) */
function queryFirst(root, selector) {
  for (const sel of Array.isArray(selector) ? selector : [selector]) {
    const found = root.querySelector(sel);
    if (found) return found;
  }
  return null;
}

/** element ทั้งหมดของ selector ตัวแรกที่ให้ผลลัพธ์ */
function queryAll(root, selector) {
  for (const sel of Array.isArray(selector) ? selector : [selector]) {
    const found = [...root.querySelectorAll(sel)];
    if (found.length) return found;
  }
  return [];
}

/** ancestor ที่ใกล้ที่สุดซึ่งตรงกับ selector ตัวใดตัวหนึ่ง */
function closestAny(el, selector) {
  for (const sel of Array.isArray(selector) ? selector : [selector]) {
    const found = el.closest(sel);
    if (found) return found;
  }
  return null;
}

// ข้อความของเครื่องหมายผู้ส่งที่ยืนยันแล้วของ Gmail (ตัวพิมพ์เล็ก) ภาษาไทยยืนยันกับหน้าจริงแล้ว
const VERIFIED_SENDER_LABELS = new Set(["ผู้ส่งที่ยืนยันแล้ว", "verified sender"]);

const PROVIDERS = [
  {
    id: "gmail",
    name: "Gmail",
    hosts: ["mail.google.com"],

    // ยืนยันแล้วว่าใช้งานได้จริง (เป็นชุดเดิมที่ใช้มาตั้งแต่ต้น)
    selectors: {
      subject: "h2.hP",
      body: "div.a3s",
      sender: "span.gD",
      message: "div.adn",
    },

    /** Gmail ผูกรหัสข้อความไว้กับ ancestor ของกล่องเนื้อหา */
    emailId(bodyEl) {
      const holder = closestAny(bodyEl, ["[data-message-id]", "[data-legacy-message-id]"]);
      if (!holder) return null;
      return holder.getAttribute("data-message-id") || holder.getAttribute("data-legacy-message-id");
    },

    /** span.gD เก็บที่อยู่อีเมลผู้ส่งไว้ในแอตทริบิวต์ email */
    senderAddress(senderEl) {
      return senderEl.getAttribute("email") || senderEl.innerText.trim();
    },

    /**
     * เครื่องหมายถูกสีฟ้า "ผู้ส่งที่ยืนยันแล้ว" (BIMI) ข้างชื่อผู้ส่ง (decisions.md ข้อ 29)
     * ยืนยันกับหน้าจริงแล้วด้วย scripts/gmail_auth_probe.js: เป็น span ที่มี aria-label / alt เป็นข้อความนี้
     * อยู่ในตารางหัวอีเมลเดียวกับ span.gD มีให้อ่านตั้งแต่เปิดอีเมล ไม่ต้องกดเปิดกล่องรายละเอียด
     * ค้นด้วยข้อความ ไม่ใช่คลาส (คลาสถูก minify) และค้นเฉพาะหัวอีเมล ข้ามเนื้อหาอีเมล
     * ผู้ส่งจึงปลอมเครื่องหมายด้วย HTML ในเนื้อหาไม่ได้ ข้อความภาษาอังกฤษยังไม่ได้ยืนยันกับหน้าจริง
     */
    senderVerified(senderEl) {
      if (!senderEl || senderEl.closest("div.a3s")) return false;
      const header = senderEl.closest("table");
      if (!header || header.closest("div.a3s")) return false;
      return [...header.querySelectorAll("[aria-label], [alt]")].some(
        (el) =>
          !el.closest("div.a3s") &&
          ["aria-label", "alt"].some((attr) => VERIFIED_SENDER_LABELS.has((el.getAttribute(attr) || "").trim().toLowerCase()))
      );
    },
  },

  {
    id: "outlook",
    name: "Outlook Web",
    hosts: ["outlook.live.com", "outlook.office.com", "outlook.office365.com"],

    // ============================================================
    // selector ชุดนี้ "ยังไม่ได้ยืนยันกับหน้าจริง"
    // เป็นเพียงตัวเลือกตั้งต้นที่อิงแอตทริบิวต์เชิงความหมาย (role / aria)
    // ซึ่งมักทนต่อการเปลี่ยน UI มากกว่าคลาสที่ถูก minify
    //
    // ก่อนใช้งานจริงต้องรันสคริปต์ scripts/selector_probe.js
    // ใน DevTools console ขณะเปิดอ่านอีเมลใน Outlook แล้วนำผลมาแก้ที่นี่
    // ============================================================
    selectors: {
      subject: ['div[role="heading"][aria-level="2"]', 'span[role="heading"]'],
      body: ["#UniqueMessageBody", 'div[role="document"]', "div.allowTextSelection"],
      sender: ['span[title*="@"]', 'button[title*="@"]'],
      message: ['div[role="main"]', 'div[role="listitem"]'],
    },

    /**
     * Outlook ไม่ได้วางรหัสข้อความไว้ใน DOM แบบที่ Gmail ทำ จึงคืน null
     * ไม่เป็นปัญหาเพราะ Email.contentKey() ถอยไปใช้ subject + bodyContent แทนเอง
     * และ backend ก็รับ email_id เป็น Optional อยู่แล้ว (backend/app/schemas.py)
     */
    emailId() {
      return null;
    },

    /** Outlook มักเก็บที่อยู่ผู้ส่งไว้ใน title ของ element ชื่อผู้ส่ง */
    senderAddress(senderEl) {
      return senderEl.getAttribute("title") || senderEl.innerText.trim();
    },

    /** ยังไม่ได้สำรวจว่า Outlook แสดงผลยืนยันผู้ส่งอย่างไร ถือว่าไม่ได้ยืนยัน (กฎลดคะแนนไม่ทำงาน) */
    senderVerified() {
      return false;
    },
  },
];

const Providers = {
  /** เลือกผู้ให้บริการจากโฮสต์ของหน้าปัจจุบัน ไม่รู้จัก = null (ส่วนขยายจะอยู่เฉย ๆ) */
  forHost(hostname) {
    const host = hostname || location.hostname;
    return PROVIDERS.find((provider) => provider.hosts.includes(host)) || null;
  },
};
