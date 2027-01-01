# ADR 0006: an image is made of modules, and a module is a program

Status: accepted, 2027-01-01

## Context

One image fitted nobody: most people need no test programs, and some want more than the system has. Another project,
[rezk2ll/blood-os](https://github.com/rezk2ll/blood-os) (MIT), has useful parts in Blood, among them programs in Lua and
a view for Markdown.

## Decision

- The system is one file, `BOOTX64.EFI`, with the shell, the editor and the network program. That is the image `mini`.
- A module is one or more programs in `APPS` and the files that belong to them. The kernel knows no modules: the shell
  starts any program by its name. `scripts/modules.py` lists them and the images `mini`, `core` and `full`.
- Modules with packages from outside live in `modules/`, a workspace of its own. The system builds without them and
  without a network. `package.lock` pins each package by its hash, and only `make modules-fetch` downloads.
- A module runs in Ring 3 with the rights of any program from a disk.

## What was taken over

- From rezk2ll/blood-os: the way a Lua program's functions reach the system. Drawing, sound and the file system of that
  project were not taken, as they belong to its desktop.
- From Blood's own packages: `lua`, and `md` with `html` and `ansi`. `md` has more tests than the page code of
  rezk2ll/blood-os and writes for a terminal.

## Alternatives rejected

- Modules inside the kernel file, chosen at build time: every combination would be another kernel to test.
- Loadable kernel modules: their mistakes would stop the machine.
- Its desktop, browser or kernel drivers: they are tied to its boot loader, its screen and its file system.
- A smaller file system for `mini`: FAT32 needs 65525 clusters, so an image cannot be smaller than about 34 MB. FAT16
  could, but some firmware starts sticks only from FAT32.

## Consequences

- An image is 36 MB unless its files need more. Making one takes about twice its size in memory.
- Esc ends a Lua program that prints or calls a function of the system. One that does neither ends after two billion
  steps, ten seconds to about a minute, or when Esc is pressed twice: then the kernel ends the session after ten
  seconds and the shell starts again. This second Esc now works for every program that reports itself busy.
- The `lua` package frees no memory during a run and keeps what was printed, so a program ends with an error when it has
  used 64 MB in all. A million printed lines are too many.
- A program says itself whether it is busy, and Esc pressed twice ends only one that does. A program that is stuck
  without having said so, or that opens the editor again and again, has to be ended with a restart. `lua` and `view`
  always say so.
- Every image carries the licence and the notices, which the image before modules did not.
- Nobody has tried the modules on real hardware.
