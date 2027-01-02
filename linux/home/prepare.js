// Before every start of Home Assistant, as root: its first files, the two users, and the line between it and Node-RED.
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const { keep, RENEWED } = require("/opt/bloodos/account.js");

const CONFIG = "/var/lib/homeassistant";
const STORE = `${CONFIG}/.storage`;
const NODERED = "/var/lib/nodered";
const LINK = "/var/lib/bloodos-link.json";
const HERE = __dirname;

const owner = (folder) => { const { uid, gid } = fs.statSync(folder); return [uid, gid]; };
const [hass, nodered] = [owner(CONFIG), owner(NODERED)];
const id = () => crypto.randomBytes(16).toString("hex");

/** Does something in a folder with the rights of its owner. A program there could have left a link to a file of root's. */
function as([uid, gid], action) {
  process.setegid(gid);
  process.seteuid(uid);
  try {
    return action();
  } finally {
    process.seteuid(0);
    process.setegid(0);
  }
}
process.setgroups([]);

const write = (file, text, who) => as(who, () => keep(file, text));
const json = (file, value, who) => write(file, JSON.stringify(value, null, 2), who);
// An empty file, left by a power cut, is none; a pipe would never end.
const has = (file, who) => as(who, () => { const found = fs.statSync(file, { throwIfNoEntry: false }); return !!found?.isFile() && found.size > 0; });
const first = (file, text, who) => { if (!has(file, who)) write(file, text, who); };

as(hass, () => fs.mkdirSync(STORE, { recursive: true, mode: 0o700 }));
first(`${CONFIG}/configuration.yaml`, fs.readFileSync(path.join(HERE, "configuration.yaml"), "utf8"), hass);
first(`${CONFIG}/automations.yaml`, "[]\n", hass);
first(`${CONFIG}/scripts.yaml`, "{}\n", hass);
first(`${CONFIG}/scenes.yaml`, "[]\n", hass);
// The sidebar component belongs to the system and is renewed with it; other custom components are the user's.
as(hass, () => {
  const custom = `${CONFIG}/custom_components`;
  fs.mkdirSync(custom, { recursive: true });
  if (!fs.lstatSync(`${custom}/ingress`, { throwIfNoEntry: false })) fs.symlinkSync("/bloodos/ingress", `${custom}/ingress`);
});
// Nothing to ask at the first start: the account is there, and analytics stay off.
first(`${STORE}/onboarding`, JSON.stringify({ version: 4, minor_version: 1, key: "onboarding",
  data: { done: ["user", "core_config", "analytics", "integration"] } }), hass);

// Node-RED's own user in Home Assistant, as the Supervisor makes one for its apps.
if (!has(LINK, [0, 0])) json(LINK, { user: id(), token: id(), key: crypto.randomBytes(64).toString("hex") }, [0, 0]);
const link = JSON.parse(fs.readFileSync(LINK, "utf8"));

const file = `${STORE}/auth`;
/** A store that cannot be read is set aside: without it there is a new account, with it nobody could sign in. */
function stored() {
  if (!has(file, hass)) return null;
  try {
    const store = JSON.parse(as(hass, () => fs.readFileSync(file, "utf8")));
    if (Object.values(store.data).every(Array.isArray) && store.data.credentials && store.data.refresh_tokens && store.data.users) return store;
  } catch { /* set aside */ }
  console.log("the accounts of Home Assistant cannot be read, beginning with new ones");
  as(hass, () => fs.renameSync(file, `${file}.broken`));
  return null;
}
const store = stored() ?? { version: 1, minor_version: 1, key: "auth",
  data: { users: [], groups: [{ id: "system-admin", name: "Administrators" }, { id: "system-users", name: "Users" }, { id: "system-read-only", name: "Read Only" }], credentials: [], refresh_tokens: [] } };
const { data } = store;
const user = (more) => ({ group_ids: ["system-admin"], is_owner: false, is_active: true, system_generated: false, local_only: false, ...more });
if (!data.credentials.some((c) => c.auth_provider_type === "command_line" && c.data.username === "admin")) {
  const admin = user({ id: id(), name: "admin", is_owner: !data.users.some((u) => u.is_owner) });
  data.users.push(admin);
  data.credentials.push({ id: id(), user_id: admin.id, auth_provider_type: "command_line", auth_provider_id: null, data: { username: "admin" } });
}
if (!data.users.some((u) => u.id === link.user)) data.users.push(user({ id: link.user, name: "Node-RED", system_generated: true }));
// The screen in front of the computer asks for the password after every start; phones and other computers stay signed in.
const here = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?\//;
data.refresh_tokens = data.refresh_tokens.filter((t) => t.id !== link.token && !here.test(t.client_id ?? ""));
// A new password ends everything the old one opened.
const renewed = fs.existsSync(RENEWED);
const account = data.credentials.find((c) => c.auth_provider_type === "command_line" && c.data.username === "admin").user_id;
if (renewed) data.refresh_tokens = data.refresh_tokens.filter((t) => t.user_id !== account);
data.refresh_tokens.push({ id: link.token, user_id: link.user, client_id: null, client_name: null, client_icon: null, token_type: "system",
  created_at: new Date().toISOString().replace("Z", "+00:00"), access_token_expiration: 1800, token: crypto.randomBytes(64).toString("hex"),
  jwt_key: link.key, last_used_at: null, last_used_ip: null, expire_at: null, credential_id: null, version: null });
json(file, store, hass);
if (renewed) fs.rmSync(RENEWED);

// Node-RED begins with the connection to Home Assistant; it encrypts the key itself when flows are saved.
if (!has(`${NODERED}/flows.json`, nodered)) {
  const part = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
  const now = Math.floor(Date.now() / 1000);
  const body = `${part({ alg: "HS256", typ: "JWT" })}.${part({ iss: link.token, iat: 0, exp: now + 50 * 365 * 86400 })}`;
  const access = `${body}.${crypto.createHmac("sha256", link.key).update(body).digest("base64url")}`;
  json(`${NODERED}/flows_cred.json`, { bloodoshomeassist: { host: "http://127.0.0.1:8123", access_token: access } }, nodered);
  json(`${NODERED}/flows.json`, [
    { id: "bloodoshomeflow01", type: "tab", label: "Home", disabled: false, info: "" },
    { id: "bloodoshomeassist", type: "server", name: "Home Assistant", addon: false },
  ], nodered);
}
