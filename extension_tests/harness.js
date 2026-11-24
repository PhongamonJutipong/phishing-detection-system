// โหลด content script ของส่วนขยายลงหน้าจำลองด้วย jsdom ตามลำดับเดียวกับ manifest.json
//
// ใช้ <script> จริง (runScripts: "dangerously") ไม่ใช้ eval เพราะ class/const ระดับบนสุด
// ต้องอยู่ใน scope ร่วมกันเหมือนในเบราว์เซอร์ ชื่อซ้ำข้ามไฟล์จึงจะพังให้เห็นในเทสต์ด้วย
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM, VirtualConsole } = require("jsdom");

const EXTENSION_DIR = path.resolve(__dirname, "..", "extension");
const manifest = JSON.parse(fs.readFileSync(path.join(EXTENSION_DIR, "manifest.json"), "utf8"));

// ค่าจากหน้าต่าง jsdom เป็นอ็อบเจกต์ของอีก realm (prototype คนละตัวกับของ Node)
// assert.deepStrictEqual จึงมองว่าไม่เท่ากันแม้ค่าตรงกัน ต้อง clone เป็นค่าธรรมดาก่อน
const plain = (value) => (value === undefined ? undefined : JSON.parse(JSON.stringify(value)));

/** chrome.storage.local ในหน่วยความจำ — serialize ค่าเหมือนของจริง ไม่ได้เก็บ reference */
function fakeChrome(initial = {}) {
  const store = plain(initial);
  const pick = (keys) => {
    if (keys == null) return plain(store);
    const list = Array.isArray(keys) ? keys : [keys];
    return plain(Object.fromEntries(list.filter((k) => k in store).map((k) => [k, store[k]])));
  };
  return {
    store,
    storage: {
      local: {
        get: async (keys) => pick(keys),
        set: async (items) => Object.assign(store, plain(items)),
        remove: async (keys) => [].concat(keys).forEach((k) => delete store[k]),
      },
      onChanged: { addListener() {} },
    },
    runtime: { sendMessage: async () => ({}), onMessage: { addListener() {} } },
  };
}

/**
 * html: เนื้อหา body ของหน้าจำลอง | files: ไฟล์ที่จะโหลด (ค่าเริ่มต้น content script ทั้งหมดยกเว้น content.js
 * ซึ่งเป็นตัวเริ่มสแกนอัตโนมัติ) | storage: ค่าเริ่มต้นของ chrome.storage.local
 */
function loadExtension({ html = "", url = "https://mail.google.com/mail/u/0/#inbox/abc", files, storage } = {}) {
  const errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (e) => errors.push(String(e.detail || e.message || e)));
  const dom = new JSDOM(`<!doctype html><body>${html}</body>`, { url, runScripts: "dangerously", virtualConsole });
  const { window } = dom;
  const chrome = fakeChrome(storage);
  window.chrome = chrome;

  const run = (code, name) => {
    const script = window.document.createElement("script");
    script.textContent = `${code}\n//# sourceURL=${name}`;
    window.document.head.append(script);
  };
  const list = files || manifest.content_scripts[0].js.filter((f) => f !== "content.js");
  for (const file of list) run(fs.readFileSync(path.join(EXTENSION_DIR, file), "utf8"), file);

  /**
   * รันโค้ดในหน้าแล้วคืนค่าเป็นข้อมูลธรรมดา (ผ่าน window เพราะ class ระดับบนสุดไม่ได้เป็น property ของ window)
   * ถ้าโค้ดคืน Promise จะคืน Promise ของค่าที่ clone แล้ว
   */
  const evaluate = (code) => {
    window.__out = undefined;
    run(`window.__out = (${code});`, "evaluate.js");
    const out = window.__out;
    return out && typeof out.then === "function" ? Promise.resolve(out).then(plain) : plain(out);
  };
  return { window, chrome, errors, evaluate, files: list };
}

module.exports = { EXTENSION_DIR, manifest, loadExtension };
