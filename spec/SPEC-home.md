# Spec: Home Assistant inside Blood OS — V1 (0.5.0)

Status: built and tested in QEMU, not committed, January 2027. A change to `SPEC-linux-guest.md`, which stays valid for everything not named here. The owner asked for
the best possible new version while away, so the review stops are waived; commits, pushes and releases still wait for them.

## Objective

Whoever starts `linux` gets a complete home centre instead of Node-RED alone: Home Assistant, with Node-RED and Grocy in its sidebar, behind
one sign-in. The sign-in also opens Blood OS after `login on`, as Node-RED's does today.

For: the owner, and people who want to try a smart home from a stick without setting up a server.

## Assumptions

1. Adapters in the network (Shelly, ESPHome, Hue bridge, Matter over Wi-Fi) are enough at first. **USB sticks for Zigbee or Z-Wave do not
   work**, as the virtual machine has no USB.
2. One virtual processor and up to 3 GiB of memory are enough. Measured in QEMU: 0.9 GiB in use with the browser open, and the sign-in is there
   after 60 to 76 seconds.
3. Without a network adapter everything still starts and the sidebar works.

## Ways considered

| Way | Verdict |
|---|---|
| Home Assistant OS or the Supervisor ("hassio") in the guest | No. It needs Docker, systemd and a system of its own, downloads its parts at the first start, and wants more than one slow processor. The guest's kernel has none of what containers' networks need |
| Docker in the guest with the official images | No. The engine costs memory and time at every start and protects nobody new: the virtual machine is already the wall |
| **The files of the official images, started without Docker** | Yes. The same programs, pinned by hash, each in its own root folder, with its own user |
| Home Assistant from PyPI on Debian | No. It needs a newer Python, and hundreds of packages would have to be built |
| A server in Blood, or v8-blood instead of Node.js | No. v8-blood is a JavaScript engine without Node's interfaces; Node-RED needs those |

## What changes

- New module `home` (file `LINUX/HOME.SQF`), an option on top of `linux`; new image `home` = `linux` + `home` + `chromium`.
- With it the guest's screen shows Home Assistant on port 8123. `linux start lan` opens 8123 as well as 1880.
- One password for everything, still the one Blood OS shows. Only the agent can read its hash; Home Assistant and Node-RED ask the agent, and only
  a right password opens Blood OS. (In 0.4.0 Node-RED checked it itself, so a flow could have opened Blood OS.)
- Node-RED and Grocy appear in the sidebar without a second sign-in. Called directly, Node-RED still asks and Grocy refuses.
- Node-RED has the Home Assistant nodes, already connected.
- The guest may use 3 GiB of memory when `home` is there.

## Success criteria

1. In QEMU, the image `home` shows Home Assistant's sign-in; a wrong password is refused, the right one opens the dashboard.
2. After `login on` and a restart, signing in to Home Assistant opens Blood OS, every time, also when "stay signed in" was used before.
3. From another computer (Puppeteer): strangers get nothing on 8123 and 1880; after one sign-in, Node-RED's editor and Grocy open from the sidebar.
4. A Node-RED flow reads a state from Home Assistant.
5. What was done in Home Assistant, Node-RED and Grocy is there after `linux stop` and a new start.
6. If Home Assistant does not start, Node-RED's sign-in appears instead, so `login on` locks nobody out.
7. The image `linux` without `home` behaves as before; all earlier tests pass.

## Boundaries

- Always: pinned images and hashes, as before. Services run as separate users that cannot read each other's files.
- Never: a default password (Grocy's own `admin`/`admin` must not open anything); analytics or cloud switched on for the user.

## Not doing

USB radios, Bluetooth, the add-on store, HACS, cloud access, HTTPS in the local network, Mosquitto and Zigbee2MQTT. An MQTT broker is the most likely next step.
