// Node-RED's settings. Whoever signs in here also opens Blood OS after `login on`.
const crypto = require("crypto");
const fs = require("fs");
const net = require("net");

// With Home Assistant, Node-RED is in its sidebar, where the user has signed in already. This key proves that a request came from there.
const HOME = fs.existsSync("/layers/home");
const KEY = process.env.SIDEBAR_KEY || "";
delete process.env.SIDEBAR_KEY;
const digest = (text) => crypto.createHash("sha256").update(text).digest();
const admin = { username: "admin", permissions: "*" };

/** Asks the agent, which alone can read the password. */
const check = (name, password) => new Promise((done) => {
  let answer = "";
  net.connect("/run/login/check.sock", function () { this.write(`${name}\n${password}\n`); })
    .on("data", (data) => { answer += data; })
    .on("error", () => done(false))
    .on("close", () => done(answer === "ok\n"));
});

module.exports = {
  uiPort: 1880,
  uiHost: process.env.LAN ? "0.0.0.0" : "127.0.0.1",
  flowFile: "flows.json",
  ...(HOME && {
    nodesDir: ["/opt/bloodos/home/nodes"],
    // The nodes for Home Assistant keep their last state over a restart.
    contextStorage: { default: { module: "localfilesystem" } },
  }),
  credentialSecret: fs.readFileSync("/var/lib/nodered/secret", "utf8"),
  adminAuth: {
    type: "credentials",
    users: async (name) => (name === "admin" ? admin : null),
    authenticate: async (name, password) => (!/\n/.test(name + password) && (await check(name, password)) ? admin : null),
    ...(KEY && {
      tokenHeader: "x-bloodos-key",
      tokens: async (key) => (crypto.timingSafeEqual(digest(key), digest(KEY)) ? admin : null),
    }),
  },
  telemetry: { enabled: false, updateNotification: false },
  diagnostics: { enabled: true, ui: true },
  logging: { console: { level: "info", metrics: false, audit: false } },
  editorTheme: {
    page: { title: "Node-RED in Blood OS" },
    header: { title: "Node-RED in Blood OS" },
    tours: false,
    projects: { enabled: false },
  },
};
