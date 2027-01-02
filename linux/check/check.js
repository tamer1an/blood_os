// Node-RED in Blood OS, seen from another computer: what a stranger gets, and what the password opens.
// Usage: node check.js <address> <password file> <folder for pictures>
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const puppeteer = require("puppeteer-core");
const { PNG } = require("pngjs");

const [url, passwordFile, out] = process.argv.slice(2);
const password = fs.readFileSync(passwordFile, "utf8").trim();
const reference = path.join(out, "reference.png");

/** Compares with the picture from the repository, as BackstopJS does. */
async function looksTheSame(page, name) {
  const { default: pixelmatch } = await import("pixelmatch");
  const file = path.join(out, `${name}.png`);
  await page.screenshot({ path: file });
  if (!fs.existsSync(reference)) return console.log(`no reference yet: look at ${file} and keep it as sign-in.png`);
  const [now, wanted] = [file, reference].map((f) => PNG.sync.read(fs.readFileSync(f)));
  assert.deepEqual([now.width, now.height], [wanted.width, wanted.height]);
  const diff = new PNG({ width: now.width, height: now.height });
  const wrong = pixelmatch(now.data, wanted.data, diff.data, now.width, now.height, { threshold: 0.1 });
  fs.writeFileSync(path.join(out, `${name}-diff.png`), PNG.sync.write(diff));
  assert.ok(wrong < now.width * now.height * 0.002, `${wrong} pixels differ from the reference, see ${name}-diff.png`);
}

async function main() {
  for (const place of ["flows", "settings/user", "nodes", "context/global"]) {
    assert.equal((await fetch(`${url}/${place}`)).status, 401, `${place} is open to strangers`);
  }
  console.log("ok strangers get nothing");

  const browser = await puppeteer.launch({ executablePath: "/usr/bin/chromium", args: ["--no-sandbox", "--disable-gpu"] });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(String(error)));
    await page.setViewport({ width: 1280, height: 800 });
    await page.goto(url, { waitUntil: "networkidle0" });
    await page.waitForSelector("#node-dialog-login-username", { visible: true });
    await page.evaluate(() => document.activeElement.blur());
    await looksTheSame(page, "sign-in");
    console.log("ok the sign-in looks as it should");

    await page.type("#node-dialog-login-username", "admin");
    await page.type("#node-dialog-login-password", "wrong");
    const before = Date.now();
    await page.click("#node-dialog-login-submit");
    await page.waitForFunction(() => /failed/i.test(document.querySelector("#node-dialog-login").innerText));
    assert.ok(Date.now() - before >= 1000, "a wrong password is answered without a delay");
    console.log("ok a wrong password does not open it");

    await page.$eval("#node-dialog-login-password", (field) => (field.value = ""));
    await page.type("#node-dialog-login-password", password);
    await page.click("#node-dialog-login-submit");
    await page.waitForSelector("#red-ui-workspace-chart", { visible: true, timeout: 60000 });
    await page.screenshot({ path: path.join(out, "editor.png") });
    console.log("ok the password opens the editor");

    const body = new URLSearchParams({ client_id: "node-red-admin", grant_type: "password", scope: "*", username: "admin", password });
    const { access_token } = await (await fetch(`${url}/auth/token`, { method: "POST", body })).json();
    const flow = {
      label: "check",
      nodes: [
        { id: "a1", type: "http in", url: "/hello", method: "get", x: 100, y: 100, wires: [["a2"]] },
        { id: "a2", type: "function", func: "msg.payload = `hello ${6 * 7}`; return msg;", outputs: 1, x: 300, y: 100, wires: [["a3"]] },
        { id: "a3", type: "http response", x: 500, y: 100, wires: [] },
      ],
    };
    const headers = { Authorization: `Bearer ${access_token}`, "Content-Type": "application/json" };
    const made = await fetch(`${url}/flow`, { method: "POST", headers, body: JSON.stringify(flow) });
    assert.equal(made.status, 200, await made.text());
    // The answer to the request comes before the flow runs.
    let said = "";
    for (let i = 0; i < 40 && said !== "hello 42"; i++) {
      await new Promise((done) => setTimeout(done, 250));
      said = await (await fetch(`${url}/hello`)).text();
    }
    assert.equal(said, "hello 42");
    console.log("ok a flow runs and answers");
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
