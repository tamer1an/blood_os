# Licences in this repository

Different kinds of material carry different licences, and two people hold the copyright: Andrii Diakun in Mind OS
and everything taken from it, Andrii Trybynenko in what the port added or changed.

| Material | Author | Licence | File |
|---|---|---|---|
| Source code (`blood/`, `linux/`, `modules/`, `scripts/`, `tests/`, `run.py`) | Andrii Diakun; port by Andrii Trybynenko | GNU GPL v3.0 only | [LICENSE](LICENSE) |
| Documents of the port (`README*.md`, `FEATURES.md`, `docs/INTERNALS.md`, `docs/REPRODUCE.md`: changed upstream texts; `CHANGELOG.md`, `docs/SECURITY-AUDIT.md`, `docs/BRAND.md`, `docs/adr/`, `spec/`, `tasks/`: new) | as named | GNU GPL v3.0 only | [LICENSE](LICENSE) |
| Report on the port (`docs/REPORT.md`, `docs/report/`) | Andrii Trybynenko | CC BY 4.0 | this file |
| Logo, mascot, screenshots and brand pictures (`docs/brand/`, `docs/screenshots/`) | Andrii Trybynenko | CC BY 4.0 | this file |
| Rules for forks (`FORKING.md`, `FORKING.uk.md`) | Andrii Diakun, unchanged | GNU GPL v3.0 only | [LICENSE](LICENSE) |
| Texts about the original (`docs/upstream/`) | Andrii Diakun, unchanged | GNU GPL v3.0 only; `PAPER.md` CC BY 4.0 | [docs/upstream](docs/upstream/README.md) |
| Images of the original (`docs/upstream/concepts/`, `docs/upstream/screenshots/`, `social-preview.png`) | Andrii Diakun, unchanged | CC BY 4.0 | [docs/upstream](docs/upstream/README.md) |
| Blood runtime, packages of the modules, parts of `modules/luarun`, bitmap fonts | see NOTICE | MIT; public domain and SIL OFL 1.1 | [NOTICE](NOTICE) |
| Linux, Debian, Node.js, Node-RED, Ladybird, Chromium and Rust: not in this repository, only on images with the module `linux` | their authors | their own, mostly GPL, MIT, BSD and Apache 2.0 | [linux/LICENSES.txt](linux/LICENSES.txt) |

## Code — GPL-3.0-only

`GPL-3.0-only` means version 3 of the GNU General Public License, with no "or any later version" clause. The full
text is in [LICENSE](LICENSE). In short: you may use, study, modify and redistribute the code, including
commercially, as long as derivative works stay under the same licence and keep the notices. There is no warranty.

## Reports and images — CC BY 4.0

The Creative Commons Attribution 4.0 International licence is at <https://creativecommons.org/licenses/by/4.0/>. You
may share and adapt, including commercially, if you give credit, link to the licence and say what you changed.

For the port:

```text
Andrii Trybynenko, "Porting an operating system from Rust to Blood", technical report, 2026, CC BY 4.0.
Kraplia and the Blood OS logo by Andrii Trybynenko, CC BY 4.0.
Source: https://github.com/tamer1an/blood_os
```

For the original:

```text
Andrii Diakun, "Mind OS: an AI-native operating system in Rust with an integrated LLM inference engine",
technical report, v1.1.0, CC BY 4.0. Source: https://github.com/AndriiDiakun/mind_os
UI concept / screenshot by Andrii Diakun (Mind OS), CC BY 4.0. Source: https://github.com/AndriiDiakun/mind_os
```

## Names and marks

Licences cover code, texts and images, not identity. The name **Mind OS** (identifier `mind_os`) and its logo belong
to Andrii Diakun; this repository uses them only to name the original. A changed version of Blood OS should in turn
take its own name and logo, and keep both authors in its notices. See [FORKING.md](FORKING.md).
