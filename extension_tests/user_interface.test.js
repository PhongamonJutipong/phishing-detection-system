// การแสดงผล: ระดับมาจากหลังบ้าน ป้ายของผู้ส่งที่เชื่อถือ และปุ่มเชื่อถือ/เลิกเชื่อถือ
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadExtension } = require("./harness");

const BODY = `<div class="a3s">Please verify your password now.</div>`;

function result(overrides = {}) {
  return {
    risk_score: 0.9, risk_percentage: 90, risk_level: "dangerous", is_phishing: true, decision_threshold: 0.5,
    classification: "phishing", language: "en", language_scores: { en: 0.9 }, sender_domain: "examplebank.com",
    highlights: [{ phrase: "password", reason: "model_keyword", weight: 1 }], suspicious_keywords: ["password"],
    indicators: [], processing_time_ms: 5, ...overrides,
  };
}

async function show(env, res) {
  env.window.__res = res;
  await env.evaluate(`(async () => {
    window.__ui = new UserInterface();
    await window.__ui.showResult(window.__res, document.querySelector("div.a3s"));
  })()`);
}

test("highlights follow the server level, not a local score threshold", async () => {
  const env = loadExtension({ html: BODY });
  // คะแนนต่ำแต่หลังบ้านยกเป็นสีเหลือง (เช่นเพราะลิงก์หลอก) ต้องไฮไลต์
  await show(env, result({ risk_score: 0.1, risk_percentage: 10, risk_level: "suspicious" }));
  assert.equal(env.window.document.querySelectorAll("mark.pd-highlight").length, 1);
  // คะแนนสูงแต่หลังบ้านลดเป็นปลอดภัย (ผู้ส่งที่เชื่อถือ) ต้องไม่ไฮไลต์
  await show(env, result({ risk_level: "safe", indicators: [{ category: "trusted_sender", phrases: ["examplebank.com"] }] }));
  assert.equal(env.window.document.querySelectorAll("mark.pd-highlight").length, 0);
});

test("badge says the sender is trusted instead of showing a bare high score in green", async () => {
  const env = loadExtension({ html: BODY });
  await show(env, result({ risk_level: "safe", indicators: [{ category: "trusted_sender", phrases: ["examplebank.com"] }] }));
  const badge = env.window.document.querySelector(".pd-badge");
  assert.ok(badge.className.includes("pd-level-safe"));
  assert.match(badge.querySelector(".pd-badge-level").textContent, /trust|เชื่อถือ/i);
  assert.match(badge.querySelector(".pd-badge-score").textContent, /\b90%/);
});

test("badge leads with the risk level and shows a rounded score capped at 99", async () => {
  const env = loadExtension({ html: BODY });
  await show(env, result({ risk_percentage: 99.99 }));
  const badge = env.window.document.querySelector(".pd-badge");
  assert.match(badge.querySelector(".pd-badge-level").textContent, /Dangerous|อันตราย/);
  const score = badge.querySelector(".pd-badge-score").textContent;
  assert.match(score, /\b99%/);
  assert.doesNotMatch(score, /99\.99|100%/);
});

test("trust button stores the domain and re-scans", async () => {
  const env = loadExtension({ html: BODY });
  await show(env, result());
  let rescans = 0;
  env.window.__ui.onRetry = () => { rescans += 1; };
  env.evaluate(`window.__ui.showDetailedAnalysis()`);
  const button = env.window.document.querySelector(".pd-trust-btn");
  assert.ok(button, "trust button shown when sender_domain is known");
  assert.match(button.textContent, /examplebank\.com/);
  button.click();
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(env.chrome.store.TRUSTED_SENDERS, ["examplebank.com"]);
  assert.equal(rescans, 1);
  assert.equal(env.window.document.querySelector(".pd-overlay"), null, "details window closed");
});

test("already-trusted result offers to stop trusting", async () => {
  const env = loadExtension({ html: BODY, storage: { TRUSTED_SENDERS: ["examplebank.com"] } });
  await show(env, result({ indicators: [{ category: "trusted_sender_not_applied", phrases: ["account-check.net"] }] }));
  env.evaluate(`window.__ui.showDetailedAnalysis()`);
  env.window.document.querySelector(".pd-trust-btn").click();
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(env.chrome.store.TRUSTED_SENDERS, []);
});

test("no trust button when the server could not read a sender domain", async () => {
  const env = loadExtension({ html: BODY });
  await show(env, result({ sender_domain: null }));
  env.evaluate(`window.__ui.showDetailedAnalysis()`);
  assert.equal(env.window.document.querySelector(".pd-trust-btn"), null);
});
