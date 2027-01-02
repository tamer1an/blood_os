// The one account of this Linux, for Home Assistant and Node-RED. Only a salted hash of its password is kept, and only root
// reads it. Run as a program by root, it makes a new one.
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

const FILE = "/var/lib/bloodos-password";
const RENEWED = "/var/lib/bloodos-renewed";
// Without the letters and digits that are easily mistaken for each other.
const LETTERS = "abcdefghjkmnpqrstuvwxyz23456789";

/** Writes a file so that after a power cut there is either the old one or the whole new one. */
function keep(name, text) {
  fs.rmSync(`${name}.new`, { force: true });
  fs.writeFileSync(`${name}.new`, text, { mode: 0o600, flag: "wx", flush: true });
  fs.renameSync(`${name}.new`, name);
  const folder = fs.openSync(path.dirname(name), "r");
  fs.fsyncSync(folder);
  fs.closeSync(folder);
}

const hash = (password, salt) => new Promise((done, failed) =>
  crypto.scrypt(password, salt, 32, { N: 16384, r: 8, p: 1 }, (error, key) => (error ? failed(error) : done(key))));

/** Makes and keeps a new password of 12 characters, 59 bits, in groups of four. */
exports.create = async () => {
  const text = Array.from({ length: 12 }, () => LETTERS[crypto.randomInt(LETTERS.length)]).join("").replace(/(.{4})(?=.)/g, "$1-");
  const salt = crypto.randomBytes(16);
  const line = `${salt.toString("hex")} ${(await hash(text, salt)).toString("hex")}\n`;
  // Home Assistant ends all sessions of the old password when it sees this, see home/prepare.js.
  fs.writeFileSync(RENEWED, "");
  keep(FILE, line);
  return text;
};

exports.check = async (password) => {
  const [salt, key] = fs.readFileSync(FILE, "utf8").trim().split(" ").map((part) => Buffer.from(part, "hex"));
  return key.length === 32 && crypto.timingSafeEqual(await hash(password, salt), key);
};

/** An empty file, left by a power cut, is none. */
exports.there = () => { try { return /^[0-9a-f]{32} [0-9a-f]{64}\n$/.test(fs.readFileSync(FILE, "utf8")); } catch { return false; } };

exports.keep = keep;
exports.RENEWED = RENEWED;

if (require.main === module) exports.create().then((text) => console.log(text));
