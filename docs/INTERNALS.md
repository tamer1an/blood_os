# Blood OS — architecture and internals

> Changed version of the document of the same name in [Mind OS](https://github.com/AndriiDiakun/mind_os) by Andrii
> Diakun, whose architecture this is. Rewritten in December 2026 where the port to Blood differs.

This document describes how Blood OS is built, for readers of the code and for people who collect
logs. The user-facing overview is in [README](../README.md).

- [FEATURES](../FEATURES.md) — what works today in plain language.
- [CHANGELOG](../CHANGELOG.md) — what changed in each version.
- [REPORT](REPORT.md) — technical report on the port.
- [REPRODUCE](REPRODUCE.md) — how to build, test and repeat the port's numbers.
- [upstream](upstream/README.md) — the original's report and measurements of the Rust version, by Andrii Diakun.

## Contents

- [Repository layout](#repository-layout)
- [Boot sequence](#boot-sequence)
- [Memory and paging](#memory-and-paging)
- [Interrupts, timers and CPU state](#interrupts-timers-and-cpu-state)
- [Storage and filesystems](#storage-and-filesystems)
- [Input devices](#input-devices)
- [USB stack](#usb-stack)
- [Network](#network)
- [Ring 3 user space](#ring-3-user-space)
- [Linux in a virtual machine](#linux-in-a-virtual-machine)
- [Terminal, logs and diagnostics](#terminal-logs-and-diagnostics)
- [MindLM inference engine](#mindlm-inference-engine)
- [Installing to an internal ESP](#installing-to-an-internal-esp)
- [Images and modules](#images-and-modules)
- [QEMU stand and tests](#qemu-stand-and-tests)

## Repository layout

```
blood_os/
├── blood/
│   ├── kernel/            # Entry points of the kernel image
│   ├── os/                # Kernel
│   │   ├── drivers/       # ATA, AHCI, NVMe, PCI, USB, PS/2, I2C-HID, display
│   │   ├── fs/            # VFS, FAT16/32, exFAT, NTFS, partition tables
│   │   ├── memory/        # Frame allocator, page tables
│   │   ├── terminal/      # Terminal, editor, pager, dashboard, recovery commands
│   │   ├── user/          # ELF loader, Ring 3 processes, capabilities, syscalls
│   │   ├── units/         # Tests that need several parts, fuzzing
│   │   ├── utils/         # Timer, ACPI, AML, CMOS, logging, serial
│   │   └── vm/            # VT-x and AMD-V: one virtual CPU, its memory, its screen
│   ├── hw/                # The service through which the kernel touches the machine, locks
│   ├── rt/                # Assembly and C: boot, interrupt and syscall entry, runtime host symbols
│   ├── common/            # Shared by the kernel and Ring 3: messages, commands, palette
│   ├── user/              # Ring 3 programs: shell, chat, demos and syscall wrappers
│   ├── net/               # Network protocols: DHCP, DNS, TCP, HTTP
│   ├── lm/                # MindLM inference engine
│   ├── vmm/               # Devices of the virtual machine as pure code: interrupts, virtio, boot parameters
│   ├── host/              # MindLM on the development machine (not part of BOOTX64.EFI)
│   ├── rs/                # Helpers for text, numbers and lists
│   ├── assets/fonts/      # Bitmap fonts from u8g2
│   └── tools/             # Toolchain container, build helpers, boot and VM tests
├── linux/                 # Linux for the virtual machine: kernel configuration, files, Node-RED, a check from outside
├── modules/               # Optional programs for the image, a workspace of its own
├── scripts/               # Build console, QEMU stand, image and release tooling
├── tests/                 # Python tests of the tooling, images and source rules
├── docs/                  # This document, decisions (adr/), security audit, report, brand, upstream/ (the original's texts)
└── run.py                 # Build and test console
```

The kernel is Blood; [ADR 0001](adr/0001-blood-on-bare-metal.md) explains how it is built for UEFI and
[ADR 0002](adr/0002-state-and-hardware-access.md) where its state lives.

Build identity comes from `blood/tools/stamp.sh` (`<hash>[-dirty] <UTC>`), passed to the kernel
and the Ring 3 programs. `blood/user/versions.blood` stores an independent SemVer for `chat`, `shell`,
`init`, `hello` and `session`; an OS version bump does not change app versions. `chat --version`,
the chat log header and `info`/`about` show them.

## Boot sequence

The firmware starts `BOOTX64.EFI` as a UEFI application.

1. Save a session timestamp, open the GOP and choose a linear RGB/BGR pixel format with a
   backbuffer allocated through UEFI boot services.
2. Find the ACPI RSDP, read Secure Boot and SetupMode variables, and check for a pending recovery
   request.
3. Identify the boot volume in this order: `LoadedImageDevicePath`, the `DevicePath` on the loaded
   image device, the `DevicePath` on the SimpleFileSystem handle, or an unpartitioned FAT volume.
4. Write `BLOODOS.LOG` (UEFI stage) and `BLOODOS.ID` (the build stamp) to the boot volume.
5. Read the UEFI memory map, record the loaded image base and size, and call
   `ExitBootServices`.
6. Enter the kernel with the framebuffer, memory map, ACPI pointer, boot volume identity,
   runtime services and image range.

The kernel validates the memory map, reserves a heap of 64 MiB (less on small machines, at least 8 MiB), builds its own page tables, calibrates
the timer and enables the interrupt controllers. It then paints the boot screen, initialises USB,
I2C and storage, mounts the boot volume, writes the base `BOOT.LOG` snapshot and starts the shell
or recovery console. `F11` during the boot screen enters recovery; a crash loop after three quick
failures also switches to recovery.

## Memory and paging

- `memory::regions` translates the UEFI memory map into conventional RAM, executable, MMIO and
  trampoline regions. The kernel heap prefers a large conventional region below 4 GiB and
  above 1 MiB, which keeps 32-bit DMA controllers inside their address range and leaves low memory
  for the AP trampoline. The on-disk log records `MEM: heap <start>..<end>`.
- `memory::frame` manages physical pages, freed-frame reuse and 2 MiB blocks. The heap hands
  64 KiB granules to Blood's own allocator; running out of them halts the machine. Programs cannot take the
  last frames: a reserve stays for the kernel.
- `memory::paging` builds the kernel identity map with 2 MiB pages, marks non-executable ranges
  with NX, maps the framebuffer and MMIO as write-combining or uncached, and keeps the kernel image
  range executable independently of firmware memory types. Mutable page tables and TLB
  invalidation are guarded by a lock.
- `memory::paging::kpti` keeps per-CPU kernel/user CR3 pairs and switches address spaces at Ring 3
  boundaries. Each process owns its page-table hierarchy and releases it when it ends.

## Interrupts, timers and CPU state

- The kernel owns its GDT, TSS, IDT and exception handlers. Faults produce a register dump on
  screen and on COM1 when a UART is present.
- The PIC is remapped and masked; the local APIC drives the 100 Hz tick and the IOAPIC routes
  device interrupts. The APIC timer is calibrated through the RTC update-in-progress window, with a
  PIT fallback when the RTC is unavailable.
- Uptime uses a calibrated TSC clock with an APIC-tick fallback. Delays, timeouts and deadlines use
  the same monotonic source.
- `cpu::enable_float` enables FXSAVE or XSAVE/AVX depending on CPUID and XCR0 support. Per-process
  FPU/SIMD state is saved on syscall entry and timer preemption. `enable_protections` enables SMEP
  and SMAP when available and clears FSGSBASE for Ring 3.
- SMP discovery reads the MADT (ACPI entries of types 0 and 9), starts application processors
  through a low-memory real/protected/long-mode trampoline with INIT-SIPI-SIPI, and gives each CPU
  its own GDT, TSS, IST stacks, KPTI page and local APIC timer. Idle APs sleep in `hlt` and are
  woken by a reschedule IPI.
- The scheduler is preemptive in Ring 3: a timer-quantum expiry records a yield request, and
  processes run on any online CPU. Kernel mode is never preempted.

## Storage and filesystems

- `os.drivers.block` is the common block device, an enum with one dispatching function per operation. It covers ATA
  PIO, AHCI (IDENTIFY/READ/WRITE DMA with MSI or polling), NVMe (admin/IO queues, PRP lists, MSI-X
  or polling) and USB mass storage.
- AHCI and NVMe split 64-bit addresses for command tables and DMA buffers. The NVMe driver uses a
  queue depth of 8 and batches completions; AHCI uses 128-sector DMA transfers.
- VFS operations take a per-process `FsContext` containing the mount key, current directory node
  and `..` stack. Paths support drive prefixes, `/` and `\`, `.` and `..`, nested directories and
  Cyrillic names. Directory order and `ls` column layout are shared between filesystems and the
  terminal.
- Filesystem support: FAT16/FAT32 read/write with LFN, exFAT read/write with allocation bitmap and
  up-case table, NTFS read-only with MFT records, `$ATTRIBUTE_LIST` extension records, runlists and index entries. MBR and GPT partition
  tables, ESP/recovery/MSR/basic-data classification and volume labels are parsed in
  `fs::partition` and `fs::partition_label`.
- Drive probing is bounded by budgets and read limits so a slow or dead medium cannot block the
  terminal. Removable media can be removed and reconnected without reboot: drives keep stable
  letters and IDs, reads return `DriveOffline`, and the boot volume is rebound when it returns.

## Input devices

- `ps2` owns the i8042 controller, routes IRQ1 and IRQ12, and feeds a PS/2 keyboard and AUX
  mouse/touchpad. The driver resynchronises three-byte mouse packets and works with both mice and
  trackpads in fallback mode.
- USB HID devices are handled by `drivers::usb::hid`. Keyboards use the boot protocol; mice read
  the HID report descriptor through the control endpoint, parse it with `hid_core`, use report
  protocol, and fall back to boot protocol when the descriptor is unavailable. Keyboards are polled
  on every tick and their reports are merged into one queue.
- HID over I2C is discovered through ACPI AML namespace scanning for PNP0C50 devices, DesignWare
  and Intel LPSS controllers, and the HIDI2C descriptor protocol. Absolute coordinates are scaled
  to screen pixels; relative reports are merged with USB and PS/2 input through `MouseBatch`.

## USB stack

- Controllers are found through PCI class `0C/03`: UHCI, OHCI, EHCI and xHCI. Each driver offers
  the same operations: port scan, control/bulk/interrupt transfers, address or slot
  management, and port events.
- Shared enumeration and the hub driver support nested hubs, FS/LS devices behind high-speed hubs
  (split transactions on EHCI), port power and reset, and device descriptors.
- Mass storage uses the Bulk-Only Transport protocol with CBW/CSW, INQUIRY, READ CAPACITY, READ10,
  WRITE10 and Bulk-Only Reset recovery. Reads and writes are split by the controller transfer
  limit and FAT accesses are cached and batched.
- Hot-plug is edge-driven: root-port and hub changes become `Attached`/`Removed` events, failed
  probes are retried through a small work queue, and removed device records become tombstones so
  indices and drive letters do not shift. A reconnected device with the same key revives its
  record.
- DMA memory for the legacy controllers is allocated below 4 GiB because UHCI/OHCI/EHCI use 32-bit
  addresses; xHCI uses 64-bit structures and supports the full address space.

## Network

[ADR 0005](adr/0005-network-in-a-program.md) explains the division.

- `os/drivers/usb/net.blood` drives CDC-ECM adapters. It looks for one when somebody first asks, chooses the
  configuration that has the Ethernet function, and moves whole frames. The kernel puts the adapter's own
  hardware address into every frame sent.
- `XhciPipe` keeps receive buffers posted while the network is on; `take_stream` copies out one frame and posts the buffer
  again. The older controllers have no such stream, so an adapter there is reported as not supported.
- `SYS_NET` (46) needs `CAP_NET`: state, on and off, send, receive, random numbers, and 64 bytes in which the lease
  survives between two commands. Turning off or unplugging clears them.
- `blood/net` holds the protocols as pure functions over bytes: Ethernet, ARP, IPv4, ICMP, UDP, DHCP, DNS, one outgoing TCP
  connection, HTTP/1.1. Fragments and IP options are dropped, and data out of order waits to be sent again.
- `blood/user/net.blood` is the program behind `net`, `ping` and `get`. The kernel carries it as `kernel:net`, and gives it
  `CAP_NET` and `CAP_SYS_TTY_CONFIG` if the caller has `CAP_NET`. Programs from a disk never get `CAP_NET`.

## Ring 3 user space

- `blood/user` is one Blood library; every program links it with its own entry point
  ([ADR 0003](adr/0003-user-programs.md)). Its memory comes from `brk` and `mmap`.
- The ELF64 PIE loader validates program headers, relocations, W^X permissions and address ranges
  before mapping a process, and places PIE images in one of 16,777,216 4 KiB-aligned slots in the
  64 GiB image window (24 bits of TSC-derived entropy). Each process has its own address space,
  heap, stack (256 KiB), file table, working directory, FPU state and capability set.
- Syscalls enter through `syscall`/`sysret` and expose files, directories, processes
  (`spawn`/`wait`/`exec`), memory (`brk`, anonymous `mmap`, `mmap_file`/`map_fill`), terminal
  control, input events, language, reboot, and read-only system queries. Capabilities gate
  machine-wide operations (`CAP_SYS_BOOT`, `CAP_SYS_RAWIO`, `CAP_SYS_MOUNT`, `CAP_SYS_TIME`,
  `CAP_KILL`, `CAP_SYS_PTRACE`, `CAP_SYS_TTY_CONFIG`, `CAP_NET`); a process can drop rights irreversibly, and
  a program started by another one gets only `CAP_SYS_TTY_CONFIG`. The network program is the one exception.
- The shell, editor, file commands, model commands and `chat` are Ring 3 programs. The kernel
  editor is shared between the recovery console and Ring 3 through a kernel edit job, and the
  streaming file pager is shared the same way, so `cat`/`read` show long files page by page in both
  shells; the mouse wheel scrolls loaded history back and forward and loads the next page at the
  bottom.
- The 2 MiB user mappings are used for large `mmap_file` regions so model weights stay zero-copy
  and page-table overhead stays small.

## Linux in a virtual machine

[ADR 0007](adr/0007-linux-in-a-virtual-machine.md) explains the division.

- `os/vm/svm.blood` and `rt/svm.S` do on AMD processors what the next point says for Intel, in the same numbers
  ([ADR 0009](adr/0009-amd-processors.md)); `rt/vm.inc` is what both switches share.
- `os/vm/vmx.blood` and `rt/vmx.S` turn VT-x on and switch into the guest and back. `os/vm/vcpu.blood` holds the one virtual
  CPU: memory in 2 MiB blocks behind EPT, the registers the switch does not swap by itself, and the exits the kernel
  settles alone (control registers, EFER, PAT, XSETBV). Every other exit goes to the program.
- `SYS_VM` (47) needs `CAP_VM`: make the machine, run it until the next exit, its picture, input, messages and the lock.
  `SYS_DISK` (48) opens a file as a disk. `os/fs/fixed.blood` works out once where its sectors lie; until it is closed
  nobody can delete or replace it.
- `blood/vmm` has the local APIC in x2APIC mode with its timer, an I/O APIC, the 16550 serial port, virtio over MMIO
  (disk, network, keyboard and mouse), the decoder for the few instructions Linux uses on device memory, the answers to
  CPUID, and the boot parameters.
- `blood/user/linux` is the program. Called as `machine` it runs Linux; called with anything else it hands the words to the
  one that runs. Both meet in two mailboxes in the kernel (`os/vm/post.blood`).
- Inside, `/opt/bloodos/init` stacks the images with overlayfs, busybox starts the services, and `agent.js` talks to the
  program over the second serial port: a letter, a length, a text. Node-RED runs as user `nodered`, the browser as user
  `screen` in the compositor `cage`, and commands as user `blood`, who may use `sudo` as in WSL.
- Ctrl+Alt+B is caught in the keyboard driver (`os/vm/input.blood`), before Linux sees it. While the system is locked it does
  nothing.
- The password is made in the guest at its first start, shown once, and kept as a salted scrypt hash. One guess is
  checked at a time, and a wrong one takes a second. Only the agent can read the hash; the services ask it over the socket
  `/run/login/check.sock`. Every start ends the sessions of the screen.
- With the module `home` ([ADR 0008](adr/0008-home-assistant-without-docker.md)), `/opt/bloodos/box` starts Home Assistant as user `hass` and
  Grocy as user `grocy` from root folders of their own. `linux/home/prepare.js` writes their first files and accounts before each start. Logs
  are in `/run/bloodos`: `linux sudo tail /run/bloodos/homeassistant.log`. Before Linux ends, `stop` gives them up to 20 seconds to save.
- Linux gets the network only after `net on` or with `linux start lan`. Its firewall lets nothing in; `lan` opens port 1880, and 8123 with `home`.

To update Linux, change the versions and hashes in `linux/Dockerfile`, `linux/kernel.Dockerfile` and
`linux/nodered/package-lock.json` or `linux/home/package-lock.json`, then run `python run.py --linux-guest`.

## Terminal, logs and diagnostics

- The terminal has a dashboard mode and a transcript mode, EN/UK message catalogues, line editing
  (cursor movement, Home/End, Backspace/Delete in the middle of a line), a pager with mouse selection,
  the full-screen editor, a shared clipboard in `terminal/clipboard.blood`, mouse support, unique command
  history and a chat prompt. The boot screen shows the four stages
  and can display the live boot journal while Shift is held. `os/mascot.blood` draws the
  mascot, which fills up with the progress. After boot the `toon` theme draws a landscape of flat shapes with
  the colours of `blood/common/palette.blood` (rules in [BRAND](BRAND.md)); `theme classic` uses a flat
  background. Both themes share the same redraw path.
- Everything is drawn upright into the copy of the screen in RAM; `KernelDisplay.fb` has that shape and `KernelDisplay.screen`
  the one the firmware set. `rotate` changes `os.turn.WANTED`, the main loop then makes a turned display and a new layout, and
  only `flush_turned` and the picture of Linux know about the turn. Without the copy in RAM the picture cannot be turned.
- `BLOODOS.LOG` is written by the UEFI stage before `ExitBootServices`. `BOOT.LOG` is a kernel
  snapshot written at terminal readiness and refreshed with late snapshots while input is idle;
  `log` shows the live ring in RAM and `savelog` writes a snapshot on demand. Logs always go to the
  boot volume, not to the first disk found.
- `BOOT.LOG` includes build stamp, session time, machine details, memory map summary, USB and
  storage probes, VFS mounts, input readiness and boot timing. USB input counters and the boot log
  late snapshots help diagnose keyboards and removable media without a serial port.
- `os/safe.blood` decides after drive detection whether safe test mode is on: always when the system was started over
  USB or from a removable drive. It keeps one number, the drive that may be written, and
  `BlockDevice.write_sectors` asks for it, so no file system or command can go around it. Firmware variables are
  refused in `os/efi.blood`. If the boot drive cannot be told apart from another one, nothing may be written.
- `os/heat.blood` reads the processor's temperature sensor when `hwtest` asks.
- `os/hwtest.blood` builds the hardware report from what the drivers already know and saves it as `HWTEST.TXT`.
- `os/pace.blood` times the steps of the main loop (USB ports, pointer, keyboard, programs, screen,
  journal). One loop serves keyboard and
  screen, so a long step is felt as slow typing. Waits from 200 ms are logged as `PACE:`, and `hwtest` names each slow step.
- A hub that does not answer is asked for at most 120 ms, then again after 2, 4, .. 64 seconds (`usb/hub.blood`). USB drives
  that do not answer at the start go through the same queue as plugged-in ones, five tries in about 12 seconds.
- `blood/tools/usb_peer.py` plays a USB hub or stick over QEMU's `usb-redir` that can fall silent on command.
- Panic and fault screens show the message, file/line and the tail of the boot journal, and print
  the same details to COM1 when present. `reboot` tries ACPI reset, port `0xCF9`, the 8042 and a
  final triple fault. `shutdown` saves the log and powers off through ACPI S5 (with the
  `_S5` sleep types parsed from DSDT/SSDT and the FADT PM1 control blocks), then the UEFI runtime
  shutdown service and emulator power-off ports as fallbacks.

## MindLM inference engine

### Model families

- **Qwen2 / Qwen2.5-Coder** (`qwen2`): half-split RoPE and ChatML.
- **Qwen3** (`qwen3`): half-split RoPE, per-head q/k RMSNorm and hybrid thinking through the ChatML
  `\n\n` block; thinking is off by default and `--think` enables it.
- **Llama 3.2** (`llama`): adjacent-pair RoPE, Llama 3 prompt headers and Llama 3 RoPE scaling from
  `llama3` metadata or older `rope_freqs.weight` factors.
- **Gemma 3 4B** (`gemma3`): separate query/key/value head widths, per-head q/k RMSNorm,
  post-attention and post-FFN RMSNorm, GeGLU tanh, scaled embeddings, tied output weights,
  local/global RoPE with linear scaling, a 6-layer sliding-window pattern and the Gemma 3 user/model
  turn format. Vision tensors `v.*`/`mm.*` in multimodal files are ignored, so chat is text-only.
- **Mistral/Ministral** (`llama`): `[INST]`/`[/INST]` template, `</s>` stops and an optional system
  message folded into the first user turn.
- **SmolLM2** (`llama`): ChatML template with the model's default system message.
- **DeepSeek-R1-Distill** (`qwen2`): `<｜begin▁of▁sentence｜>`, `<｜User｜>`, `<｜Assistant｜>` and
  `<｜end▁of▁sentence｜>` chat format; the model generates its own thinking block.
- **Phi-4** (`phi3`): fused `attn_qkv` and `ffn_up` tensors through zero-copy row ranges, Silu,
  half-split RoPE and the `<|im_start|>role<|im_sep|>content<|im_end|>` chat format.

`blood/lm` depends on nothing but `rs`. It parses single-file
GGUF v3 metadata and tensors with checked sizes, bounded arrays, strings, tensor and metadata counts,
validated alignment and special-token ids inside the vocabulary. Byte-level BPE covers
`gpt2`/`qwen2`, `gpt2`/`deepseek-r1-qwen` and `gpt2`/`llama-bpe` (NFC), `gpt2`/`dbrx` (no NFC and
whitespace stripping around special tokens to match Phi-4), `gpt2`/`smollm` (no NFC, GPT-2 Digits and
ByteLevel pre-tokenizer, skipping byte symbols absent from the SmolLM2 vocabulary) and
`gpt2`/`tekken` (no NFC, case-aware Tekken pre-tokenizer with whole-token lookup before BPE merging);
SentencePiece SPM handles `llama`/`default`. Supported tensor types are F32, F16, BF16, Q4_0, Q5_0,
Q8_0, Q4_K, Q5_K and Q6_K. MoE, SSM, hybrid architectures, other tokenizer pre-tokenizers and split
GGUF files are rejected before weight loading.

### Compute and memory

- Inputs are rounded to 8 bits per block of 32 for Q4_0, Q5_0, Q8_0, Q4_K, Q5_K and Q6_K, on every CPU.
  `chat` holds its inner half twice, for SSE2 and for AVX2 with FMA/F16C, and picks one when it starts
  ([ADR 0004](adr/0004-one-int8-path.md)).
- Ring 3 reserves the model mapping with `mmap_file`, fills it from the file in chunks with `map_fill`
  (2 MiB pages above 2 MiB), and borrows tensor bytes directly; the full model is resident in RAM
  before inference and there is no second weight copy or eviction path. Before weights are mapped,
  GGUF metadata, architecture config and tokenizer are read through the streaming file source, so
  unsupported models fail without loading their tensors.
- A single `PreparedInput` scratch buffer is reused across projections per token and prefill uses
  strided output writes. The KV cache starts at 2048 tokens for fast loading and is fitted lower when
  free memory or the 32 GiB Ring 3 heap is short; `-c N`/`--ctx N` raises or lowers it up to the
  model's GGUF `context_length` and available memory, and values above the limit are rejected with a
  clear message. A hint under the loaded model shows the active context, model limit and the command
  to increase it.
- The KV cache stores 16-bit floats on every CPU, converted in hardware where F16C exists. Attention traverses the cache by KV head so each key/value is loaded once per GQA
  group, using AVX2/FMA dot, value accumulation and vectorized softmax on AVX2 CPUs. The attention
  code is split into cache, SIMD kernel and softmax modules.
- When a process exits with at least 128 MiB of 4 KiB-mapped memory (for example an 18 GiB KV cache),
  the teardown starts the localized `UNLOAD` progress kind before freeing pages; the terminal
  input row draws the unloading label with animated dots and elapsed seconds until teardown completes.
  With application processors online, CPU0 runs only the root process and child processes run on APs,
  so the terminal loop keeps repainting during teardown.

### Chat and sampling

- Chat prompt and stop markers come from the shared `ChatFormat` in `blood/lm`, chosen from
  `tokenizer.chat_template` markers with the architecture table as fallback.
  `ChatFormat.thinking_mode` distinguishes optional thinking (Qwen3), always-on thinking (DeepSeek)
  and no thinking hint (other formats).
- The sampler supports temperature, top-k and top-p nucleus filtering and applies repetition penalty
  once per distinct token. `ChatFormat` supplies each model's recommended sampling profile, while
  `--bench` selects the deterministic greedy profile; the chat log header records effective
  parameters.
- Typographic punctuation missing from the terminal font is mapped to ASCII only in the chat display
  stream, leaving saved logs unchanged. The model module is split into architecture, config, context,
  error, layer, forward, batch, fixtures and test files.
- `chat` supports `-v`, `-n N`, `-c N`, `--think`, `--ids`, `--log FILE`, `--version`, Esc
  cancellation and a Reset/exit prompt.

### Programs and limits

System programs are stored in `APPS` on the boot volume as `.mxe` files. For a plain name the loader
checks `APPS` first, then the current folder and the boot root; explicit paths are read directly. The
`.mxe` file is still ELF inside, and `.elf` files load when named explicitly. The engine is
single-threaded today; its design is described in the original's [PAPER](upstream/PAPER.md),
and what the port changed in [REPORT](REPORT.md).

## Installing to an internal ESP

`install` without arguments lists disks with a suitable FAT partition; `install <disk> check` is
a dry run, `install <disk>` copies the running `BOOTX64.EFI` to `\EFI\BloodOS\BOOTX64.EFI` and
creates a `Boot####` entry, and `uninstall <disk>` removes the file and the boot entries. The
target disk is always chosen explicitly; partitions are never formatted or repartitioned. The file
is read back and compared byte for byte after writing. The boot entry is encoded as a HardDrive
device-path node (GPT GUID or MBR signature plus partition geometry), a FilePath node and an End
node, with `NON_VOLATILE | BOOTSERVICE_ACCESS | RUNTIME_ACCESS` attributes. Secure Boot state is
reported to the user.

To test NVRAM updates in QEMU use a writable pflash image or run `install` twice and `uninstall`
in one session; firmware NVRAM is not persistent with the default `-bios OVMF.fd`.

## Images and modules

`scripts/modules.py` lists the modules and the images made of them; `python run.py --modules` prints both. A module is
programs in `APPS` and the files that go with them, and the kernel knows nothing about modules
([ADR 0006](adr/0006-modules-are-programs.md)). To add one:

1. Write a package in `modules/NAME` with `@export("NAME_main")`, following `modules/view`. Files in `modules/NAME/files`
   go to the root of the image, with the licences of its packages in `LICENSES/`.
2. Add `NAME` to `modules/workspace.blood`, to `MODULES` in `blood/Makefile` and to `scripts/modules.py`.
3. For a package from outside, run `blood pkg lock` in `target/blood/modules-src` after `make modules-source` and copy
   `package.lock` back to `modules/`.
4. Run `make -C blood modules-fetch modules-test modules`.

The modules `linux`, `home`, `chromium` and `rust` are different: they are files for the virtual machine, built with Docker from
`linux/` and put into the folder `LINUX`. `full` does not include them, `--image linux` and `--image home` do. Copying a newer version to a
stick with `--usb` leaves `LINUX/DATA.IMG` alone.

## QEMU stand and tests

- `python run.py --test` builds the EFI image, creates a FAT32 disk, boots QEMU/OVMF headless,
  waits for `BOOT.LOG` and verifies the FAT chain. The stand attaches an ATA whole-disk FAT32
  volume, an AHCI disk and an NVMe disk with marker files and 64-bit signatures. USB uses xHCI;
  EHCI, UHCI and OHCI paths are covered by separate QEMU configurations.
- `python run.py --check` checks the code and runs the unit tests (`make -C blood test`). Kernel code runs in
  them against `blood/hw/host/fake.c`, where memory is real and ports do nothing. The tests also feed random
  and damaged data to the parsers of disks, USB, HID, ACPI and AML.
- `blood/tools/dev make -C blood vm-test` uses the system in QEMU like a person would: every kind of disk and
  USB controller, hot-plug, exFAT and NTFS, programs, a hostile program, the editor, the mouse, recovery,
  installation, the network with a web server and with a hostile peer (`tools/net_peer.py`), and `chat` compared with the host tool when `target/models` has the model.
- `blood/tools/dev python3 blood/tools/linux_test.py target/blood` starts Linux inside Blood OS inside QEMU, and needs `/dev/kvm`
  with nested VT-x (only its test `amd`, run alone with `NO_KVM=1`, uses an AMD processor QEMU imitates): signing in with a wrong and the right password in both browsers, the lock, a crash and a restart of
  the guest, Rust, and the same with Home Assistant, also when it does not start. `linux/check/run home` opens Home
  Assistant, Node-RED and Grocy from outside, before and after a restart. `linux/check/run` looks at Node-RED from a second container with Puppeteer, compares the sign-in page
  with `linux/check/sign-in.png`, and checks that a flow survives a restart.
- `blood/tools/dev python3 -m pytest tests/` checks the tooling, the images and rules about the source.
- `python -m scripts.ui_probe` drives the QEMU monitor to send keys, capture screens and check the
  terminal; `scripts/timer_check.py` verifies the 100 Hz tick against the RTC second.
- What was tested, and on what, is in [README](../README.md) and [REPRODUCE](REPRODUCE.md).
