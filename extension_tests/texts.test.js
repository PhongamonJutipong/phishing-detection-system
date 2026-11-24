// ข้อความผู้ใช้ต้องมีครบทั้งไทยและอังกฤษ (โครงงานรองรับสองภาษานี้เท่านั้น)
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadExtension } = require("./harness");

test("i18n.js: Thai and English have exactly the same keys", () => {
  const { evaluate } = loadExtension({ files: ["i18n.js"] });
  const [th, en] = evaluate(`[Object.keys(I18N.th).sort(), Object.keys(I18N.en).sort()]`);
  assert.deepEqual(th.filter((k) => !en.includes(k)), [], "missing in en");
  assert.deepEqual(en.filter((k) => !th.includes(k)), [], "missing in th");
  assert.deepEqual(Object.keys(evaluate(`I18N`)).sort(), ["en", "th"], "no other languages");
});

test("popup.js: Thai and English have exactly the same keys", () => {
  // popup.js เรียก load() ตอนโหลด ต้องมี element ที่มันหาให้ครบ จึงอ่านเฉพาะตาราง POPUP_TEXT
  const fs = require("node:fs");
  const path = require("node:path");
  const { EXTENSION_DIR } = require("./harness");
  const source = fs.readFileSync(path.join(EXTENSION_DIR, "popup.js"), "utf8");
  const table = source.slice(0, source.indexOf("\nconst $ ="));
  const { evaluate } = loadExtension({ files: [] });
  const keys = evaluate(`(() => { ${table}; return [Object.keys(POPUP_TEXT.th).sort(), Object.keys(POPUP_TEXT.en).sort()]; })()`);
  assert.deepEqual(keys[0], keys[1]);
});
