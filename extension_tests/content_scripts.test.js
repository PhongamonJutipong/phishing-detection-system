// content script ทุกไฟล์ต้องโหลดร่วมกันได้ และ EmailScanner ต้องเก็บลิงก์ให้หลังบ้านตรวจได้ถูกต้อง
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadExtension } = require("./harness");

const GMAIL = `
<div class="adn"><h2 class="hP">Please review your account</h2>
<span class="gD" email="support@examplestore.com">Example Store</span>
<div class="a3s">Dear customer, please review your account.
  <a href="https://examplestore.account-check.net/verify">www.examplestore.com/account</a>
  <a href="https://examplestore.account-check.net/verify">www.examplestore.com/account</a>
  <a href="/relative/path">relative</a>
  <a href="mailto:help@examplestore.com">help@examplestore.com</a>
  <a href="tel:+6621234567">call</a>
  <a href="javascript:void(0)">js</a>
  <a href="https://example.com/${"x".repeat(2100)}">too long</a>
  <a href="https://example.com/t">${"y".repeat(600)}</a>
</div></div>`;

test("content scripts load together without errors (no clashing top-level names)", () => {
  const { errors, files } = loadExtension();
  assert.deepEqual(errors, []);
  assert.ok(files.includes("email_scanner.js") && files.includes("config.js"));
});

test("collectLinks keeps web links with their visible text and respects the API limits", () => {
  const { evaluate, errors } = loadExtension({ html: GMAIL });
  const links = evaluate(`new EmailScanner({}, Providers.forHost("mail.google.com")).collectLinks(document.querySelector("div.a3s"))`);
  assert.deepEqual(errors, []);
  const hrefs = links.map((l) => l.href);
  assert.equal(hrefs.filter((h) => h.includes("account-check")).length, 1, "duplicates dropped");
  assert.equal(links.find((l) => l.href.includes("account-check")).text, "www.examplestore.com/account");
  assert.ok(hrefs.includes("https://mail.google.com/relative/path"), "relative href made absolute");
  assert.ok(!hrefs.some((h) => /^(mailto|tel|javascript):/.test(h)), "non-web links skipped");
  assert.ok(hrefs.every((h) => h.length <= 2048), "over-long href skipped (backend would answer 422)");
  assert.ok(links.every((l) => l.text.length <= 500), "text capped at 500");
});

test("collectLinks stops at 200 links", () => {
  const anchors = Array.from({ length: 250 }, (_, i) => `<a href="https://example.com/${i}">l${i}</a>`).join("");
  const { evaluate } = loadExtension({ html: `<div class="a3s">${anchors}</div>` });
  const count = evaluate(`new EmailScanner({}, null).collectLinks(document.querySelector("div.a3s")).length`);
  assert.equal(count, 200);
});

test("Email.getDetails sends links and the trusted flag in the shape the API expects", () => {
  const { evaluate } = loadExtension();
  const details = evaluate(`new Email({ subject: "s", sender: "a@b.com", bodyContent: "x",
    links: [{ href: "https://b.com", text: "b.com" }], trustedSender: true }).getDetails()`);
  assert.deepEqual(details.links, [{ href: "https://b.com", text: "b.com" }]);
  assert.equal(details.trusted_sender, true);
  for (const key of ["email_id", "subject", "sender", "body_content", "time_stamp"]) assert.ok(key in details, key);
});

test("unknown mail host means no provider, so nothing is scanned", () => {
  const { evaluate } = loadExtension({ url: "https://example.com/" });
  assert.equal(evaluate(`Providers.forHost()`), null);
});

// เครื่องหมายผู้ส่งที่ยืนยันแล้วของ Gmail (decisions.md ข้อ 29) โครงสร้างตามที่ scripts/gmail_auth_probe.js เจอบนหน้าจริง
const BADGE = `<span class="bcd" aria-label="ผู้ส่งที่ยืนยันแล้ว"><img class="bce" alt="ผู้ส่งที่ยืนยันแล้ว"></span>`;
const header = (extra) => `<div class="adn"><table class="cf ix"><tr><td>
  <span class="gD" email="security@examplebank.com">Example Bank</span>${extra}</td></tr></table>`;
const verifiedOf = (html) =>
  loadExtension({ html }).evaluate(`Providers.forHost("mail.google.com").senderVerified(document.querySelector("span.gD"))`);

test("Gmail verified-sender badge in the email header is detected by its text", () => {
  assert.equal(verifiedOf(`${header(BADGE)}<div class="a3s">Your code is 123456</div></div>`), true);
  assert.equal(verifiedOf(`${header("")}<div class="a3s">Your code is 123456</div></div>`), false);
});

test("a fake badge inside the email body never counts", () => {
  assert.equal(verifiedOf(`${header("")}<div class="a3s">${BADGE}</div></div>`), false);
  // แม้เนื้อหาจะอยู่ในตารางเดียวกับหัวอีเมล
  const sameTable = `<div class="adn"><table><tr><td><span class="gD" email="a@b.com">A</span>
    <div class="a3s">${BADGE}</div></td></tr></table></div>`;
  assert.equal(verifiedOf(sameTable), false);
});

test("Email.getDetails sends the verified flag, defaulting to false", () => {
  const { evaluate } = loadExtension();
  assert.equal(evaluate(`new Email({ bodyContent: "x", senderVerified: true }).getDetails().sender_verified`), true);
  assert.equal(evaluate(`new Email({ bodyContent: "x" }).getDetails().sender_verified`), false);
  assert.equal(evaluate(`Providers.forHost("outlook.live.com").senderVerified()`), false);
});
