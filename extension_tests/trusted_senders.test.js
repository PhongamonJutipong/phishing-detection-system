// ผู้ส่งที่เชื่อถือ (decisions.md ข้อ 18): การเทียบโดเมนต้องไม่ปล่อยให้โดเมนหน้าตาคล้ายของจริงผ่าน
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadExtension } = require("./harness");

const cases = [
  ["alerts@examplebank.com", true],
  ["Example Bank <noreply@mail.examplebank.com>", true],   // subdomain ของโดเมนที่เชื่อถือ
  ["security@examplebank-secure.com", false],               // โดเมนหน้าตาคล้าย
  ["security@notexamplebank.com", false],                    // ลงท้ายเหมือนแต่ไม่ใช่ subdomain
  ["examplebank.com", false],                                // ไม่ใช่ที่อยู่อีเมล
  [null, false],
];

for (const [address, expected] of cases) {
  test(`matches(${JSON.stringify(address)}) is ${expected}`, () => {
    const { evaluate } = loadExtension();
    assert.equal(evaluate(`TrustedSenders.matches(${JSON.stringify(address)}, ["examplebank.com"])`), expected);
  });
}

test("add / remove keep a sorted, de-duplicated list in chrome.storage.local only", async () => {
  const { evaluate, chrome } = loadExtension();
  await evaluate(`TrustedSenders.add(" ExampleBank.com ")`);
  await evaluate(`TrustedSenders.add("examplebank.com")`);
  await evaluate(`TrustedSenders.add("anotherbank.co.th")`);
  assert.deepEqual(chrome.store.TRUSTED_SENDERS, ["anotherbank.co.th", "examplebank.com"]);
  assert.equal(await evaluate(`TrustedSenders.isTrusted("a@x.examplebank.com")`), true);
  await evaluate(`TrustedSenders.remove("examplebank.com")`);
  assert.deepEqual(chrome.store.TRUSTED_SENDERS, ["anotherbank.co.th"]);
});

test("corrupted storage value is treated as an empty list", async () => {
  const { evaluate } = loadExtension({ storage: { TRUSTED_SENDERS: "examplebank.com" } });
  assert.deepEqual(await evaluate(`TrustedSenders.list()`), []);
});
