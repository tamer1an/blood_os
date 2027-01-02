# Reproducing Blood OS

> Changed version of the document of the same name in [Mind OS](https://github.com/AndriiDiakun/mind_os) by Andrii
> Diakun. It covers the port only. To repeat the measurements published for the Rust version, use the original
> repository and [its instructions](upstream/REPRODUCE.md).

## What you need

- Docker: the container in `blood/tools/Dockerfile` holds Blood 0.0.28, `clang`, `lld`, QEMU, OVMF and the Python
  packages. Blood is pinned by version and checksum, because it is young and changes between releases.
- Access to `/dev/kvm`, if possible. Without it QEMU works out every instruction itself, which takes about 60 times
  as long.

```sh
docker build -t blood-os-dev blood/tools
```

## Build and test

```sh
blood/tools/dev make -C blood all                 # target/blood/BOOTX64.EFI and the programs
blood/tools/dev make -C blood test                # checks and unit tests, with damaged data for every parser
blood/tools/dev python3 -m pytest tests -q -p no:cacheprovider   # tools, images, documents, source rules
blood/tools/dev make -C blood boot-test           # starts with three processors and looks at the log
blood/tools/dev make -C blood vm-test             # every scenario below
blood/tools/dev python3 blood/tools/vm_test.py target/blood editor mouse   # only some
```

Each scenario starts its own machine, uses it with keyboard and mouse, takes pictures (`target/blood/vm/<name>/`)
and checks the files left on the disk with other tools (`fsck.vfat`, `mtools`). Scenarios do not depend on each
other, so several can run at the same time. The names are the functions `test_*` in `blood/tools/vm_test.py`.

`chat` is tested with a tiny model made by `scripts/test_model.py`. With a real model in `target/models`, the
answers inside the system are also compared with the same engine on Linux.

## Numbers of the port

They were taken once, on one computer (a processor with AVX2, under WSL2), and only show the order of size:

| What | Blood OS | Mind OS on the same computer |
|---|---|---|
| Qwen2.5-Coder 0.5B Q4_K_M, engine as a Linux program, one core | 15.6 tokens/s | 18.0 tokens/s |
| Distance of the output values to the original's float calculation, SmolLM2 135M, ten prompts (RMS) | 0.151 | 0.177 (its 8-bit calculation) |

Speed on real hardware, or inside the system with hardware virtualisation, has not been measured. The original's
numbers from four real machines are in [upstream/MEASUREMENTS.md](upstream/MEASUREMENTS.md).

## An image in a window, without a stick

`blood/tools/try full` starts `dist/bloodos_usb_full.img` in a QEMU window, connected as a USB stick; `mini`, `core` or the
path of an image work too. It needs Docker and a Linux desktop, or WSL on Windows 11. It works on a copy, `target/try.img`.
Starting is much faster when your user may use `/dev/kvm`. A window cannot show faults of real USB hardware.
`python3 blood/tools/window.py line help` types into that window, and `window.py shot NAME` saves a picture of it in `target`.

## A stick for a real computer

`python run.py --dist` writes `dist/bloodos_usb.img` and `dist/bloodos_usb.zip` with a list of checksums. Secure Boot
has to be off. `--image mini`, `--image full`, `--with lua,view`, `--without demos` and `--add-file PATH` change what is on
it; the files then have the name of the image, as in `bloodos_usb_full.img`. The modules `lua` and `view` are downloaded
in part, once, with pinned hashes. The port has started on two real computers so far, briefly: use one without data you need, run `hwtest`, and please
report what happened.
