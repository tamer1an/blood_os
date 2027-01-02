// Home Assistant in Blood OS, seen from another computer: what a stranger gets, and what one sign-in opens.
// Usage: node home.js <address of Home Assistant> <address of Node-RED> <password file> <folder for pictures> [second]
// "second" looks for what the first run left behind, after a restart.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const puppeteer = require("puppeteer-core");

const [home, nodered, passwordFile, out, again] = process.argv.slice(2);
const password = fs.readFileSync(passwordFile, "utf8").trim();
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

async function until(what, test, seconds = 90) {
  const end = Date.now() + seconds * 1000;
  for (;;) {
    const value = await test().catch(() => null);
    if (value) return value;
    assert.ok(Date.now() < end, `not in time: ${what}`);
    await wait(500);
  }
}

async function strangers() {
  for (const place of ["api/", "api/config", "api/states", "api/error_log"]) {
    assert.equal((await fetch(`${home}/${place}`)).status, 401, `${place} is open to strangers`);
  }
  for (const app of ["nodered", "grocy"]) {
    const answer = await fetch(`${home}/api/ingress/${app}/`, { redirect: "manual" });
    assert.ok([302, 401, 403, 404].includes(answer.status) && !/api\/ingress/.test(answer.headers.get("location") ?? ""), `${app}: ${answer.status}`);
    const forged = await fetch(`${home}/api/ingress/${app}/`, { redirect: "manual", headers: { "x-bloodos-key": "guess", cookie: "ingress_token=x; ha_ingress_session=x" } });
    assert.notEqual(forged.status, 200, `${app} opens with a made-up cookie`);
  }
  for (const headers of [{}, { "x-bloodos-key": "" }, { "x-bloodos-key": "guess" }, { authorization: "Bearer guess" }]) {
    assert.equal((await fetch(`${nodered}/flows`, { headers })).status, 401, `Node-RED opens with ${JSON.stringify(headers)}`);
  }
  console.log("ok strangers get nothing");
}

/** A page inside Home Assistant's sidebar is a frame of its own. */
const frame = (page, app) => until(`the frame of ${app}`, async () => page.frames().find((f) => f.url().includes(`/api/ingress/${app}/`)));

async function main() {
  await strangers();
  const browser = await puppeteer.launch({ executablePath: "/usr/bin/chromium", args: ["--no-sandbox", "--disable-gpu"] });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 800 });
    const picture = (name) => page.screenshot({ path: path.join(out, `home-${name}${again ? "-again" : ""}.png`) });
    await page.goto(home, { waitUntil: "domcontentloaded" });
    const name = await page.waitForSelector('>>> input[name="username"]', { visible: true, timeout: 90000 });
    await picture("sign-in");
    const secret = await page.$('>>> input[name="password"]');
    await name.type("admin");
    await secret.type("wrong");
    await secret.press("Enter");
    await until("a wrong password is refused", () => page.$('>>> ha-alert[alert-type="error"]'), 30);
    await picture("wrong");
    console.log("ok a wrong password does not open it");

    const field = await page.waitForSelector('>>> input[name="password"]', { visible: true });
    await field.focus();
    await page.keyboard.down("Control");
    await page.keyboard.press("a");
    await page.keyboard.up("Control");
    await field.type(password);
    await picture("typed");
    await field.press("Enter");
    await page.waitForSelector(">>> ha-sidebar", { timeout: 90000 });
    await until("both apps in the sidebar", () => page.evaluate(() => {
      const text = (root) => [...root.querySelectorAll("*")].map((e) => (e.shadowRoot ? text(e.shadowRoot) : "")).join(" ") + root.textContent;
      const all = text(document);
      return all.includes("Node-RED") && all.includes("Grocy");
    }));
    await wait(3000);
    await picture("dashboard");
    // Nothing may cover the page: a question at the first start means that something is set up in a way it does not expect.
    const question = await page.$(">>> ha-dialog[open], >>> dialog[open]");
    assert.equal(question && (await question.isVisible()), null, "a dialogue is open, see home-dashboard.png");
    console.log("ok the password opens Home Assistant");

    await page.goto(`${home}/nodered`, { waitUntil: "domcontentloaded" });
    const editor = await frame(page, "nodered");
    await editor.waitForSelector("#red-ui-workspace-chart", { visible: true, timeout: 90000 });
    assert.equal(await editor.$("#node-dialog-login-username"), null, "Node-RED asks for a second sign-in");
    await wait(3000);
    await picture("nodered");
    console.log("ok Node-RED opens from the sidebar without a second sign-in");

    if (!again) {
      // The editor's own way to save: through the sidebar, as a user does it.
      const made = await editor.evaluate(async () => {
        const nodes = [
          { id: "b1", type: "http in", url: "/sun", method: "get", x: 100, y: 100, wires: [["b2"]] },
          { id: "b2", type: "api-current-state", server: "bloodoshomeassist", version: 3, name: "", outputs: 1, halt_if: "", halt_if_type: "str", halt_if_compare: "is",
            entity_id: "sun.sun", state_type: "str", blockInputOverrides: false, outputProperties: [{ property: "payload", propertyType: "msg", value: "", valueType: "entityState" }],
            for: "0", forType: "num", forUnits: "minutes", override_topic: false, state_location: "payload", override_payload: "msg", x: 300, y: 100, wires: [["b3"]] },
          { id: "b3", type: "http response", x: 500, y: 100, wires: [] },
        ];
        const answer = await fetch("flow", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: "check", nodes }) });
        return `${answer.status} ${await answer.text()}`;
      });
      assert.match(made, /^200 /);
    }
    const said = await until("the flow answers", async () => {
      const answer = await fetch(`${nodered}/sun`, { signal: AbortSignal.timeout(5000) });
      const text = await answer.text();
      return /^(above|below)_horizon$/.test(text) && text;
    });
    console.log(`ok a flow reads Home Assistant: the sun is ${said}`);

    await page.goto(`${home}/grocy`, { waitUntil: "domcontentloaded" });
    const grocy = await frame(page, "grocy");
    await grocy.waitForSelector("#sidebarResponsive, .navbar-sidenav", { timeout: 120000 });
    const product = await grocy.evaluate(async (create) => {
      const url = new URL("/api/ingress/grocy/api/objects/locations", location.href);
      const headers = { "Content-Type": "application/json" };
      if (create) {
        const made = await fetch(url, { method: "POST", headers, body: JSON.stringify({ name: "Blood OS shelf" }) });
        if (!made.ok) return `${made.status} ${await made.text()}`;
      }
      return JSON.stringify(await (await fetch(url)).json());
    }, !again);
    assert.match(product, /Blood OS shelf/);
    await wait(2000);
    await picture("grocy");
    console.log("ok Grocy opens from the sidebar and keeps what is entered");
  } catch (error) {
    await (await browser.pages()).at(-1).screenshot({ path: path.join(out, "home-failed.png") });
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
