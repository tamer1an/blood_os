// The guest's end of the line to Blood OS, its second serial port. Messages both ways: a letter, two bytes of length,
// highest first, and that many bytes of text.
//
// From Blood OS: R command to run, K stop that command, P new password, O start ("lan" opens it to the network), S stop.
// To Blood OS:   H here, N the front page answers, W first password, P new password, L signed in, O output, E exit code, A address.
const { execFileSync, spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const net = require("net");
const os = require("os");
const account = require("/opt/bloodos/account.js");

const LINE = "/dev/ttyS1";
const CHECK = "/run/login/check.sock";
// What is open to the network on request.
const HOME = fs.existsSync("/layers/home");
const OPEN = HOME ? "{ 8123, 1880 }" : "{ 1880 }";
const PATIENCE = 240_000;
execFileSync("stty", ["-F", LINE, "115200", "raw", "-echo", "clocal", "-crtscts"]);
const line = fs.openSync(LINE, "r+");

function tell(kind, text = "") {
  const bytes = Buffer.from(text);
  for (let at = 0; at === 0 || at < bytes.length; at += 1024) {
    const part = bytes.subarray(at, at + 1024);
    fs.writeSync(line, Buffer.concat([Buffer.from([kind.charCodeAt(0), part.length >> 8, part.length & 255]), part]));
  }
}

const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const password = async (kind) => tell(kind, await account.create());

let child = null;
function run(command) {
  if (child) return tell("E", "busy");
  const [user] = fs.readFileSync("/etc/passwd", "utf8").split("\n").filter((entry) => entry.startsWith("blood:")).map((entry) => entry.split(":"));
  child = spawn("/bin/bash", ["-lc", command], {
    uid: +user[2], gid: +user[3], cwd: "/home/blood", detached: true, stdio: ["ignore", "pipe", "pipe"],
    env: { HOME: "/home/blood", USER: "blood", LOGNAME: "blood", LANG: "C.UTF-8", TERM: "dumb", PATH: "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" },
  });
  child.stdout.on("data", (data) => tell("O", data));
  child.stderr.on("data", (data) => tell("O", data));
  child.on("error", (error) => { child = null; tell("E", error.code); });
  child.on("close", (code, signal) => { child = null; tell("E", signal || String(code)); });
}

function start(mode) {
  if (fs.existsSync("/run/bloodos/ready")) return;
  if (mode === "lan") {
    fs.writeFileSync("/run/bloodos/lan", "");
    execFileSync("nft", ["add", "element", "inet", "bloodos", "open", OPEN]);
  }
  fs.writeFileSync("/run/bloodos/ready", "1");
  show();
}

/** Whether a page is there and can do its work. Home Assistant in its recovery mode answers, but knows no password. */
const works = (port) => new Promise((done) => {
  const asked = http.get(`http://127.0.0.1:${port}${port === 8123 ? "/auth/providers" : "/"}`, { timeout: 5000 }, (answer) => {
    let text = "";
    answer.on("data", (data) => { text += data; }).on("error", () => done(false)).on("close", () => done(port !== 8123 || text.includes('"command_line"')));
  });
  asked.on("timeout", () => asked.destroy()).on("error", () => done(false));
});

/** Chooses the page on the screen. Home Assistant that does not work for four minutes must not lock anybody out: then it is Node-RED. */
async function show() {
  let front = 0;
  let address = "";
  let good = Date.now();
  for (;;) {
    let page = front;
    if (front !== 1880) {
      if (HOME && (await works(8123))) {
        good = Date.now();
        page = 8123;
      } else if ((!HOME || Date.now() - good > PATIENCE) && (await works(1880))) page = 1880;
    }
    if (page !== front) {
      fs.writeFileSync("/run/front", String(page));
      if (front) spawn("pkill", ["-u", "screen"]).on("error", () => {});
      else tell("N");
      front = page;
    }
    // The address matters only to somebody who wants to reach it from outside.
    const now = Object.values(os.networkInterfaces()).flat().find((entry) => entry.family === "IPv4" && !entry.internal)?.address;
    const next = front && now ? `${now}:${front}` : "";
    if (next !== address) tell("A", (address = next));
    await wait(front ? 2000 : 250);
  }
}

const actions = {
  R: run,
  K: () => { if (child) try { process.kill(-child.pid, "SIGKILL"); } catch { /* it has just ended */ } },
  P: async () => {
    await password("P");
    // Whoever is signed in with the old one is not any more.
    spawn("pkill", ["-u", HOME ? "hass,nodered" : "nodered"]).on("error", () => {});
  },
  O: start,
  S: () => execFileSync("busybox", ["poweroff"]),
};

// Home Assistant and Node-RED ask here whether a name and a password are right, a line each. A right one also opens Blood OS.
// One password is worked out at a time. A wrong one is answered a second later, without holding up the next question.
let turn = Promise.resolve();
function question(from) {
  let text = "";
  from.setTimeout(5000, () => from.destroy());
  from.on("error", () => {});
  from.on("data", (data) => {
    text += data;
    const [name, password, rest] = text.split("\n");
    if (text.length > 1024) return from.destroy();
    if (rest === undefined) return;
    from.removeAllListeners("data").setTimeout(0);
    const checked = name === "admin" ? (turn = turn.then(() => !from.destroyed && account.check(password).catch(() => false))) : Promise.resolve(false);
    checked.then(async (right) => {
      if (right) tell("L"); else await wait(1000);
      from.end(right ? "ok\n" : "no\n");
    });
  });
}

fs.rmSync(CHECK, { force: true });
net.createServer(question).listen(CHECK, () => {
  fs.chownSync(CHECK, 0, fs.statSync("/run/login").gid);
  fs.chmodSync(CHECK, 0o660);
});

(async () => {
  const { uid, gid } = fs.statSync("/var/lib/nodered");
  if (!fs.existsSync("/var/lib/nodered/secret")) {
    // Not through a link that a flow may have left there.
    fs.rmSync("/var/lib/nodered/secret", { force: true });
    const file = fs.openSync("/var/lib/nodered/secret", "wx", 0o600);
    fs.writeSync(file, require("crypto").randomBytes(32).toString("hex"));
    fs.fchownSync(file, uid, gid);
    fs.closeSync(file);
  }
  if (!account.there()) await password("W");
  tell("H");
  let waiting = Buffer.alloc(0);
  fs.createReadStream(null, { fd: line, highWaterMark: 1024 }).on("data", (data) => {
    waiting = Buffer.concat([waiting, data]);
    while (waiting.length >= 3 && waiting.length >= 3 + waiting.readUInt16BE(1)) {
      const end = 3 + waiting.readUInt16BE(1);
      const [kind, text] = [String.fromCharCode(waiting[0]), waiting.toString("utf8", 3, end)];
      waiting = waiting.subarray(end);
      Promise.resolve().then(() => actions[kind]?.(text)).catch((error) => console.error("bloodos agent:", error.message));
    }
  });
})();
