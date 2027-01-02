# ADR 0008: Home Assistant from its official image, without Docker

Status: proposed, 2027-01-02

## Context

Linux in Blood OS showed Node-RED alone. The owner wanted a home centre: Home Assistant ("hassio"), with Node-RED and Grocy in it and one web
sign-in that also opens Blood OS. The guest has one slow processor, no USB, and at most 3 GiB of memory.

## Decision

- **The files of the official images are used, but not Docker.** Home Assistant and the Grocy app of the Home Assistant community are pinned by
  hash and unpacked into root folders of their own. The script `box` starts each one there with its own user, its own view of files and
  processes, and no way to gain rights. They share the network of the guest.
- **The sidebar is made by `hass_ingress`**, a small custom component, also pinned. It does what the Supervisor's "ingress" does.
- **One password, checked in one place.** Only the agent, which runs as root, can read its hash. Home Assistant (with its own
  `command_line` sign-in) and Node-RED ask the agent over a socket, and the agent itself tells Blood OS when the password was right.
- **A key for each app, made at every start,** proves to Node-RED and Grocy that a request came through the sidebar. Asked directly, Node-RED wants the
  password and Grocy refuses.
- **The screen in front of the computer forgets its sign-in at every start.** Otherwise "keep me logged in" would leave `login on` closed for
  ever, as nobody would type the password that opens it.
- **Node-RED is the way out.** When Home Assistant has not offered our sign-in for four minutes, the screen shows Node-RED's own.
  An answer alone is not enough: after a mistake in its configuration, Home Assistant answers but knows no password.
- **Root writes into a service's folder only with the rights of that service**, and the firewall lets only the right user answer on ports 8123,
  1880 and 8099, so that a hijacked service cannot show a false sign-in page.
- **A new password ends all sessions of the account.**
- It is a module of its own, `home`. The image `linux` stays as small as it was.

## Alternatives rejected

- Home Assistant OS or the Supervisor: they need Docker, systemd and a system of their own, and fetch their parts at the first start.
- Docker in the guest: more memory and a longer start, and the virtual machine is already the wall.
- Home Assistant from PyPI: it needs a newer Python than Debian 13 has, and hundreds of packages would have to be built.
- v8-blood as a replacement for Node.js: it is a JavaScript engine in Blood, without Node's files, network and modules, so Node-RED cannot run on
  it. It may become a small `js` command one day.
- Code from ReBIOS: its licence (GPL version 2 only) does not fit ours (version 3 only). As reading it is useful, above all for AMD's SVM.

## Consequences

- There is no add-on store. Another app needs a place in `linux/Dockerfile`, a service, and a line in `linux/home/package.yaml`.
- Zigbee and Z-Wave sticks and Bluetooth do not work. Devices in the network can.
- `hass_ingress` is made by one person and reaches into Home Assistant, so each update of Home Assistant has to be tested with
  `linux/check/run home`.
- Node-RED has an administrator's token for Home Assistant: who can change flows can do everything there. That is the same in the Supervisor.
- A right password opens the locked screen wherever it is typed, also on a phone in the network after `linux start lan`.
- Grocy is for administrators only, as its pages have the same address as Home Assistant's. A hijacked Grocy could still act for the
  administrator who opens it; that would need an address of its own.
- Who can reach the sign-in over the network can slow it down with many wrong passwords. Guessing it stays hopeless (59 bits).
- The browser on the screen has no developer tools and takes no extensions, and it forgets who was signed in on any page.
- The connection in the local network is not encrypted (`http://`).
