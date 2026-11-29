/**
 * ตรวจว่าหน้า Gmail แสดงผลการยืนยันผู้ส่งไว้ตรงไหน และส่วนขยายอ่านได้หรือไม่
 * ใช้ก่อนตัดสินใจเพิ่มกติกา "ผู้ส่งที่ Gmail ยืนยันแล้ว" (เครื่องหมายถูกสีฟ้า / signed-by)
 *
 * วิธีใช้
 *   1. เปิดอ่านอีเมลจากผู้ส่งที่มีเครื่องหมายถูกสีฟ้าหลังชื่อ (เช่น อีเมลรหัสยืนยันจากบริการใหญ่)
 *   2. กด Ctrl+Shift+J เปิด DevTools ที่แท็บ Console
 *   3. คัดลอกไฟล์นี้ทั้งไฟล์ไปวางแล้วกด Enter รอบที่ 1 รันทันที
 *   4. ภายใน 8 วินาที กดลูกศรใต้ชื่อผู้ส่ง ("ถึง ฉัน ▾") ในหน้าอีเมลแล้วรอเฉย ๆ ห้ามคลิกกลับมาที่ Console
 *      รอบที่ 2 จะรันเองตอนกล่องรายละเอียดยังเปิดอยู่ (Gmail ปิดกล่องนี้ทันทีที่หน้าเว็บเสียโฟกัส
 *      ถ้ากลับไปคลิก Console เพื่อรันเอง กล่องจะปิดก่อนสคริปต์ได้อ่าน)
 *   5. คัดลอกผลทั้งสองรอบส่งกลับมา (ตรวจดูก่อนส่งได้ ไม่มีเนื้อหาอีเมล)
 *
 * สคริปต์นี้อ่านอย่างเดียว ไม่แก้หน้าเว็บ ไม่ส่งข้อมูลออกไปไหน และไม่พิมพ์เนื้อหาอีเมล
 * พิมพ์แค่โครงสร้าง (แท็ก คลาส ชื่อแอตทริบิวต์) กับข้อความสั้น ๆ ที่ตรงกับรูปแบบที่ค้นหา
 * เช่น ข้อความ tooltip ของเครื่องหมายยืนยัน และค่าหลังคำว่า signed-by ซึ่งเป็นชื่อโดเมน
 */
(function () {
function probeSenderAuth(round) {
  const VERIFY = /verif|ยืนยัน|ตรวจสอบแล้ว/i;
  const DETAIL_LABEL = /mailed-by|signed-by|security|ส่ง.{0,12}โดย|ลง.{0,8}โดย|ลงนาม|ความปลอดภัย/i;
  const ATTRS = ["aria-label", "data-tooltip", "title", "alt"];
  const short = (s, n = 120) => (s || "").replace(/\s+/g, " ").trim().slice(0, n);
  const describe = (el) =>
    el.tagName.toLowerCase() +
    (typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).join(".") : "");
  const visible = (el) => el.offsetParent !== null;

  console.log(`%csender auth probe รอบที่ ${round}`, "font-weight:bold;font-size:14px");
  const senders = [...document.querySelectorAll("span.gD")].filter(visible);
  console.log(`ชื่อผู้ส่ง (span.gD) ที่มองเห็น: ${senders.length}`);
  if (!senders.length) {
    console.warn("ไม่เจอชื่อผู้ส่ง ให้เปิดอ่านอีเมลก่อนแล้วรันใหม่");
    return;
  }
  const sender = senders[senders.length - 1];
  const header = sender.closest("table") || sender.closest("div.adn") || document.body;
  console.log("กรอบหัวอีเมลที่ใช้ค้น:", describe(header));

  // 1) เครื่องหมายยืนยันผู้ส่ง (BIMI) มักเป็นไอคอนข้างชื่อ มีข้อความอธิบายใน tooltip หรือ aria-label
  const badges = [];
  for (const el of header.querySelectorAll("*")) {
    for (const attr of ATTRS) {
      const value = el.getAttribute(attr);
      if (value && VERIFY.test(value)) {
        badges.push({ element: describe(el), attribute: attr, value: short(value), มองเห็น: visible(el) });
      }
    }
  }
  console.log("\n--- 1) เครื่องหมายยืนยันผู้ส่งในหัวอีเมล ---");
  if (badges.length) console.table(badges.slice(0, 20));
  else console.log("ไม่เจอแอตทริบิวต์ที่มีคำว่า verify / ยืนยัน ในหัวอีเมล");

  const icons = [...(sender.parentElement ? sender.parentElement.querySelectorAll("img, svg, [role=img]") : [])].map((el) => ({
    element: describe(el),
    alt: short(el.getAttribute("alt")),
    aria: short(el.getAttribute("aria-label")),
    tooltip: short(el.getAttribute("data-tooltip")),
  }));
  console.log("รูปหรือไอคอนที่อยู่ติดกับชื่อผู้ส่ง:");
  if (icons.length) console.table(icons);
  else console.log("ไม่มี");

  // 2) รายละเอียดผู้ส่ง (mailed-by / signed-by / security) จะมีใน DOM หลังกดลูกศรใต้ชื่อผู้ส่งเท่านั้น
  const details = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const text = short(walker.currentNode.nodeValue, 40);
    if (!text || text.length > 30 || !DETAIL_LABEL.test(text)) continue;
    const el = walker.currentNode.parentElement;
    if (!el || !visible(el) || el.closest("div.a3s")) continue; // ข้ามเนื้อหาอีเมล
    // ค่าอยู่ในแถวเดียวกับป้ายชื่อ (ไม่ใช่ช่องถัดไปเสมอ) จึงเอาข้อความทั้งแถวแล้วตัดป้ายชื่อออก
    const row = el.closest("tr") || el.parentElement || el;
    const value = short((row.innerText || "").replace(text, ""), 80);
    details.push({ label: text, element: describe(el), row: describe(row), value });
  }
  console.log("\n--- 2) รายละเอียดผู้ส่ง ---");
  if (details.length) console.table(details.slice(0, 20));
  else console.log("ไม่เจอ (รอบที่ 1 ไม่เจอเป็นเรื่องปกติ กล่องรายละเอียดยังไม่ได้เปิด)");
}

const WAIT_SECONDS = 8;
probeSenderAuth(1);
console.log(
  `%cภายใน ${WAIT_SECONDS} วินาที: กดลูกศรใต้ชื่อผู้ส่ง ("ถึง ฉัน ▾") ในหน้าอีเมล แล้วรอเฉย ๆ ห้ามคลิกกลับมาที่ Console`,
  "color:#d93025;font-weight:bold;font-size:13px"
);
setTimeout(() => probeSenderAuth(2), WAIT_SECONDS * 1000);
})();
