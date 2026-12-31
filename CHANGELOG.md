# What changed in Blood OS

The newest version is on top. The history of Mind OS, which Blood OS is a port of, is in
[docs/upstream/CHANGELOG.md](docs/upstream/CHANGELOG.md).

## 0.1.0

- Everything Mind OS 1.1.0 does runs in Blood: starting from UEFI, disks and file systems, USB, separate programs, the shell and editor, and local AI models with MindLM.
- 35 defects found in the original while porting it are avoided here; the list is in `docs/SECURITY-AUDIT.md`.
- The system has its own name, boot entry and log files, so it can be installed next to Mind OS.
- A look of its own: Kraplia the drop fills up while the system starts, and buttons, icons and colours follow one drawing style; `theme classic` keeps a flat background.
- The `about` command names the author of Mind OS and the author of the port, with links to both projects.
