# What changed in Blood OS

The newest version is on top. The history of Mind OS, which Blood OS is a port of, is in
[docs/upstream/CHANGELOG.md](docs/upstream/CHANGELOG.md).

## 0.2.0

- Safe test mode: when the system starts from a USB stick, it writes only to that stick; every other drive and the boot entries of the computer stay as they are.
- The `hwtest` command shows what was found in the computer and which input devices have answered, and leaves the report as `HWTEST.TXT` on the stick.
- A first network: with a USB Ethernet adapter, `net on` gets an address, `ping` checks another computer, and `get` shows a page or saves it to a file. The network is off until you turn it on, and only `http://` works.
- Internal SATA drives are found even if the firmware never touched them.

## 0.1.0

- Everything Mind OS 1.1.0 does runs in Blood: starting from UEFI, disks and file systems, USB, separate programs, the shell and editor, and local AI models with MindLM.
- 35 defects found in the original while porting it are avoided here; the list is in `docs/SECURITY-AUDIT.md`.
- The system has its own name, boot entry and log files, so it can be installed next to Mind OS.
- A look of its own: Kraplia the drop fills up while the system starts, and buttons, icons and colours follow one drawing style; `theme classic` keeps a flat background.
- The `about` command names the author of Mind OS and the author of the port, with links to both projects.
