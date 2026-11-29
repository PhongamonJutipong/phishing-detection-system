// ผลจาก Google Safe Browsing (decisions.md ข้อ 27): ต้องมีบรรทัด "Advisory provided by Google" และข้อจำกัดของข้อมูล
// เฉพาะเมื่อคำเตือนมาจากข้อมูลของ Google และความยินยอมต้องถามใหม่เมื่อฉบับของข้อตกลงเปลี่ยน
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadExtension } = require("./harness");

const BODY = `<div class="a3s">Meeting minutes attached.</div>`;

function result(indicators) {
  return {
    risk_score: 0.01, risk_percentage: 1, risk_level: "dangerous", is_phishing: false, decision_threshold: 0.62,
    classification: "legitimate", language: "en", language_scores: { en: 0.01 }, sender_domain: null,
    highlights: [], suspicious_keywords: [], indicators, processing_time_ms: 5,
  };
}

async function openDetails(env, res) {
  env.window.__res = res;
  await env.evaluate(`(async () => {
    window.__ui = new UserInterface();
    await window.__ui.showResult(window.__res, document.querySelector("div.a3s"));
    window.__ui.showDetailedAnalysis();
  })()`);
  return env.window.document.querySelector(".pd-modal");
}

test("google match shows the required attribution link and the data notice", async () => {
  const env = loadExtension({ html: BODY });
  const modal = await openDetails(env, result([{ category: "safe_browsing_match", phrases: ["login.evil.example"] }]));
  const link = modal.querySelector("a.pd-google-attribution");
  assert.ok(link, "attribution link shown");
  assert.equal(link.textContent, "Advisory provided by Google");
  assert.equal(link.getAttribute("href"), "https://developers.google.com/safe-browsing/v4/advisory");
  assert.match(modal.querySelector(".pd-google-notice").textContent, /Google/);
  assert.match(modal.textContent, /login\.evil\.example/);
});

test("warnings from other sources never carry the google attribution", async () => {
  const env = loadExtension({ html: BODY });
  const modal = await openDetails(env, result([
    { category: "ip_address_link", phrases: ["185.23.44.10"] },
    { category: "safe_browsing_unavailable", phrases: [] },
  ]));
  assert.equal(modal.querySelector(".pd-google-attribution"), null);
  assert.equal(modal.querySelector(".pd-google-advisory"), null);
});

test("consent given to an older policy version counts as not asked", async () => {
  const old = loadExtension({ html: BODY, storage: { PRIVACY_CONSENT: "accepted" } });
  assert.equal(await old.evaluate("Config.currentConsent()"), null);

  const version = loadExtension().evaluate("Config.PRIVACY_POLICY_VERSION");
  const current = loadExtension({ html: BODY, storage: { PRIVACY_CONSENT: "accepted", PRIVACY_CONSENT_VERSION: version } });
  assert.equal(await current.evaluate("Config.currentConsent()"), "accepted");
  assert.equal(await current.evaluate("PrivacyConsent.ensure()"), true);
  assert.equal(current.window.document.querySelector(".pd-privacy"), null, "no dialog when already answered");
});

test("asking again records the current policy version", async () => {
  const env = loadExtension({ html: BODY, storage: { PRIVACY_CONSENT: "accepted" } });
  const answer = env.evaluate("PrivacyConsent.ensure()");
  await new Promise((r) => setTimeout(r, 0));
  const dialog = env.window.document.querySelector(".pd-privacy");
  assert.ok(dialog, "old consent is asked again");
  assert.match(dialog.textContent, /Google Safe Browsing/);
  dialog.querySelector(".pd-btn-accept").click();
  assert.equal(await answer, true);
  assert.equal(env.chrome.store.PRIVACY_CONSENT_VERSION, env.evaluate("Config.PRIVACY_POLICY_VERSION"));
  assert.equal(env.chrome.store.PRIVACY_CONSENT, "accepted");
});
