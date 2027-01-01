# What changed in Blood OS

The newest version is on top. The history of Mind OS, which Blood OS is a port of, is in
[docs/upstream/CHANGELOG.md](docs/upstream/CHANGELOG.md).

## 0.3.0

- The image for a stick is made of modules: `--image mini` is the system alone, `core` what there was before, `full` everything, and `--with` and `--without` choose single ones.
- `--add-file` puts files of your own on the image, such as a model; the image grows as needed, up to 4 GiB. Images pass `fsck.vfat`, and carry the licence and the notices.
- New optional programs: `lua` runs Lua programs, and `view` shows Markdown. What follows the name of a program reaches the program, also when there is a folder of the same name.
- The keyboard stays quick while a program writes a lot: 100,000 lines held it up for 13 seconds at a time in QEMU, now for less than one. Pressing Esc twice ends a busy program that does not react.
- Esc at the question whether to replace a file leaves that file alone; before, it could stop the copy that followed and delete it.

## 0.2.1

- The first start on a real computer, a desktop PC: screen, USB keyboard and mouse, `help` and `reboot` worked. Typing was slow there and the stick was not recognized as the boot drive; the next two points are about that. Tried there later the same day: typing is quick now, but the stick still got no `BOOT.LOG`.
- Typing stays quick in QEMU when a USB hub stops answering: it is asked briefly, and then less and less often.
- A USB drive that is slow to wake up is tried again for about 12 seconds, and the screen says so when the boot stick turns up.
- `hwtest` shows how long the start took and what held up the system, and the Tab key finishes a command or shows the ones that match.
- `docs/SECURITY-AUDIT.md` is more exact in points 9, 10, 13 and 17, and point 26 is withdrawn because it concerned this port only. That leaves 34 of the 35 points counted for 0.1.0.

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
