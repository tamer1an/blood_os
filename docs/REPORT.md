# Porting an operating system from Rust to Blood

**Subtitle:** Bare-metal execution, defects found, and the limits of a port tested mostly in an emulator

**Author:** Andrii Trybynenko, independent, ORCID [0009-0008-6762-3671](https://orcid.org/0009-0008-6762-3671)

**Date and version:** 2 January 2027, third version, for Blood OS 0.5.0. The first version, of December 2026, described 0.1.0, the second 0.2.1. New here: Linux in a virtual machine (section 6), a second real computer, and new test results (section 7). Technical report, not peer-reviewed. Licence: CC BY 4.0.

**Original work:** Blood OS is a port of Mind OS 1.1.0 by Andrii Diakun (ORCID 0009-0001-5573-1885) [1]. The architecture, the features and the MindLM inference engine are that author's work. Neither the port nor this report is endorsed by Andrii Diakun.

## Abstract

Blood is a young compiled language that checks memory use at compile time, stops on arithmetic overflow, and has no `unsafe`, no mutable globals and no inline assembly in ordinary code. It also has no bare-metal target. This report describes how Mind OS, an experimental x86-64 operating system of about 92,000 lines of Rust, was translated to it completely: UEFI loader, kernel, file systems, storage and USB drivers, isolated user programs and a language-model engine. Blood's Windows backend produces code that fits UEFI, and a runtime layer of about 2,100 lines of C and assembly supplies the rest. Kernel state moved from about 140 global variables to typed locks in numbered slots, and hardware access became an effect that function signatures declare. The work turned up 34 defects and weak points, most of them in logic that neither language checks. The integer path of the engine reached 87% of the original's speed in one run on one computer. The port has since grown a small virtual machine monitor that runs Linux on Intel and AMD processors, with all its devices in an isolated program; this has been tested in QEMU only. The port passes its unit tests, fuzzing and scenarios in QEMU. On real hardware it has been started a few times, briefly, on a desktop PC and a handheld computer. That showed two faults that no test in QEMU had found; the fix for one is confirmed on one of the two machines.

## 1. Introduction

Studies of operating systems in safe languages mostly start from a new design: Theseus [3], RedLeaf [4] and Tock [5] in Rust, Biscuit [6] in Go. Here the design was fixed and the language changed. That isolates a practical question: what does an existing kernel need from a language that was not made for kernels, and what does the act of translating reveal about the kernel?

The report contributes:

1. a way to run Blood 0.0.28 without an operating system, without changing its compiler (section 3);
2. a mapping from Rust's kernel idioms to a language without globals, `unsafe` or trait objects (section 4);
3. a list of defects found while translating, sorted by whether the language could have prevented them (section 5);
4. a virtual machine monitor split between a small kernel part and an isolated program (section 6);
5. the results of testing, with what they do not show, and what the first starts on real computers added (sections 7 and 8).

It does not present new operating-system or inference algorithms. Those of Mind OS are described in the original report [2].

## 2. The original and the language

Mind OS 1.1.0 starts from a single UEFI file. It has its own drivers for ATA, AHCI, NVMe and four kinds of USB controller, reads and writes FAT and exFAT, reads NTFS, runs programs in Ring 3 with limited rights, and carries MindLM, which runs GGUF language models. Its author has tested it on four real machines. Those results belong to the Rust version and are not repeated here.

Blood [7] checks ownership at compile time, like Rust. Four differences matter for a kernel:

| | Rust | Blood 0.0.28 |
|---|---|---|
| Overflow in release builds | wraps | stops the program |
| Direct memory access | `unsafe` blocks | none; foreign functions behind a declared service |
| Mutable global state | `static` with interior mutability | none |
| Effects such as input and output | not visible in a signature | declared with `needs` |

## 3. Running without an operating system

Blood can emit a library for `windows-x64`. Its object files are COFF and use the calling convention that UEFI uses, and that convention has no red zone, so an interrupt cannot damage the stack of a running function. The build therefore replaces the final link step of the compiler with a wrapper that archives the objects, and `lld-link` joins them with the runtime layer into an EFI application. Three compiler options do the rest: floating-point registers are kept out of kernel code, thread-local variables become a function call, and the red zone is off.

Blood's runtime expects about 45 functions of the host system. The layer in `blood/rt` provides them. Calls that a kernel cannot honour, such as starting a process of the host, halt with a message and never report success.

User programs go the other way: they are built for `linux-x64`, linked as position-independent ELF files, and run on a small replacement for the C library that uses the system calls of the kernel.

The method depends on details of one compiler version, which is why the version is pinned by checksum. A bare-metal target in the compiler would make it unnecessary.

## 4. Translating the kernel

**Hardware.** One service, `hw.Hw`, stands for the machine. Every function that touches it says so in its signature, directly or through what it calls. Code that only computes is visibly separate and is tested on an ordinary computer.

**State.** The original has about 140 global items. In the port each has a numbered slot. Simple values are atomics; everything else is a lock that also checks the type of its content. A script checks that slots do not overlap.

**Variety.** Rust's trait objects for disks, file systems and USB hosts became enumerations with one dispatching function per operation, because traits in Blood may not perform effects.

**The engine.** MindLM has separate kernels in the original for AVX2, SSE4.1 and plain processors. The port has one set in portable vectors, compiled twice, and picks one when the program starts. Inputs are always rounded to 8 bits. That gives up some accuracy on old processors and makes the whole-number part of the calculation the same on all of them.

**Order of work.** The Rust version stayed runnable until every part had its counterpart, and was used as the reference for behaviour. The port was written with Claude Code, an AI programming assistant, under the author's direction. This includes the code, the tests and drafts of this report. Statements about how the port behaves rest on tests in the repository that anyone can repeat; the comparison of the two engines also needs a build of the original.

## 5. Defects found

Reading each file closely enough to translate it, and then testing the result, turned up 34 defects and weak points, listed in the repository [8]. A few of them are not errors but places that were hardened. Version 0.1.0 of this report counted 35; one was withdrawn on 1 January 2027, because it concerned the port's own font decoder. Some appeared in review, some through scenarios in QEMU checked with other tools such as `fsck.vfat`, and some through random data. They were found in the version that was ported; nobody checked whether each can be exploited on a real machine, and a few may already be known to the original's author.

They fall into groups by what could have prevented them:

| Group | Examples | Would the language prevent it? |
|---|---|---|
| Hardware protocol | AHCI writes without the Write bit; interrupt controller flag in the wrong bit | No |
| Isolation between kernel and program | missing `swapgs`; the kernel's code and constants mapped into program page tables; rights inherited from the shell | No |
| Lifetime of memory shared with devices | transfers into memory of the caller after a timeout; ring used after release | No: a device is outside what a compiler sees |
| Limits and resources | programs could take every free page or fill the kernel heap | No |
| File-system rules | wrong parent entry in FAT32; volume size taken from the partition table | No |
| Unchecked numbers from outside | overflow of mouse movements | Partly: checked arithmetic turns a wrong value into a stop |

The main observation is negative and useful: almost none of these defects are violations that a memory-safe language excludes. They lie in what the kernel tells the hardware, what it promises to programs, and what it believes about data. The benefit came from a second careful reading and from tests that use the whole system, more than from the change of language.

Checked arithmetic cuts both ways. A mistake cannot continue with a wrong value, but in a kernel the stop is itself a denial of service. Fuzzing was therefore needed to make sure that data from outside cannot cause one.

## 6. Linux in a virtual machine

Node-RED, a web browser or Home Assistant would each need hundreds of system calls of Linux. Instead of imitating them, version 0.4.0 runs a real Linux in a virtual machine, as WSL 2 does on Windows. This part is new and has no counterpart in Mind OS.

The kernel does only what needs its rights: it switches the processor's virtualisation on, keeps one virtual processor and the page tables of its memory, and copies the guest's picture to the screen. Interrupt controllers, clock, serial ports and the virtio devices for disks, network, keyboard and mouse are emulated by a program in Ring 3, which is the only one with the right to do so. What reads the guest's data is code without effects, so unit tests can feed it random input. A mistake there ends Linux and not the system.

Version 0.5.0 adds a second engine for AMD processors. Two points may be of use to others who write one:

- The guest has to run with AMD's extension switched on, so the instructions of the extension itself must be intercepted. Left free, `VMLOAD` and `VMSAVE` would reach any address of the real memory.
- AMD's extension has no timer that ends the guest's turn, as Intel's has. With the kernel's clock of 100 ticks a second alone, a busy guest woke up late. Setting the processor's own timer once to the guest's next deadline helped: 100 naps of one millisecond took about 0.8 instead of 1.5 seconds on an emulated processor.

There is an unsolved fault. In QEMU, itself running in a virtual machine, the guest's kernel crashed three times in all while starting, at first once in about 180 starts. In the case examined most closely the processor acted as if it had read zeroes at an address where memory, read a moment later, held the right bytes. The cause may lie in this work or in the layers below. The guest is started again by itself, at most three times.

## 7. Evaluation

The tests in this table ran on 2 January 2027 on one computer (Intel Core i7-7800X, Linux under WSL2). QEMU is a virtual machine, so its speeds say little about real ones.

| What | Result |
|---|---|
| Size | 92,000 lines of Rust with tests before; 84,000 lines of Blood with tests and 2,100 of C and assembly after. The port has parts the original does not, among them a small network stack and the virtual machine monitor |
| Kernel image with carried programs | 4,759,552 bytes |
| Unit tests | all 777 pass |
| Tests of tools, images, documents and source rules | all 155 pass |
| Start with three processors | passes |
| Scenarios in QEMU | all 32 pass |
| Linux inside, Intel, with nested virtualisation | start, sign-in and lock, restart after a crash, turned screen, Home Assistant, and a processor without virtualisation: all pass |
| Linux inside, AMD, processor emulated in software | start and commands pass; Home Assistant not tried |
| Hostile system calls | 30,000 with random arguments, no stop of the kernel |
| Damaged data | FAT32, exFAT, NTFS, partition tables, USB, HID, ACPI and AML, no stop |

Line counts are of files, with comments and blank lines, and show scale only. The scenarios cover the supported kinds of disk and USB controller, plugging and unplugging, the shell, editor and mouse, recovery, installation to a second disk and removal, a network adapter with damaged packets, and a chat with a very small model.

The engine was compared with the original outside the system, as a Linux program on one core. These numbers are from version 0.1.0 and were not measured again:

| Measure | Port | Original |
|---|---|---|
| Qwen2.5-Coder 0.5B Q4_K_M, tokens per second | 15.6 | 18.0 |
| RMS distance of outputs from the original's float path, SmolLM2 135M, ten prompts | 0.151 | 0.177 (its 8-bit path) |
| Same most likely token as the float path, ten prompts | 9 | 8 |

Each speed is a single run. Ten prompts are too few to rank the two for accuracy; they show that the port does not stand out as worse.

### The first starts on real computers

On 1 January 2027 version 0.2.0 was started from a USB stick on a desktop PC with MSI firmware. The screen, a USB keyboard, the mouse pointer and the commands `help` and `reboot` worked. Two things went wrong, although every scenario in QEMU passed at that time:

1. **Typing was slow, and letters got lost.** In QEMU the same symptom appears when a USB hub stops answering and the kernel waits for it again and again. Version 0.2.1 asks such a hub briefly and ever less often. Started on the same PC the same day, it no longer lagged. Whether a hub was the cause there is not proven.
2. **The stick was not recognized as the boot drive.** The firmware could read it, but the kernel wrote no log to it. Version 0.2.1 tries a slow stick again for about 12 seconds, which helps in QEMU. On that PC the stick then held the log of the UEFI stage but still not the kernel's, so the kernel most likely still does not recognize it.

On 2 January 2027 version 0.2.1 was started from the same stick on a Steam Deck (AMD) in a dock. The screen (800x1280, shown upright, so turned by 90 degrees), a USB keyboard and `hwtest` worked, and the built-in NVMe drive was found. The stick was again not recognized. It is a Silicon Motion model, `090c:1000`, for which Linux has a rule: two seconds of pause after its device descriptor and 0.2 seconds inside reading its configuration. Version 0.5.0 has the same rule and reads the configuration only once. An imitation of such a stick fails in QEMU before this change, with the same message as on the Steam Deck, and works after it. The same day a test build of 0.5.0, still without the AMD engine, started from that stick on the same Steam Deck: `hwtest` lists it as the boot drive and names no failure. On the desktop PC the fix has not been tried. Later that day the author used the system on the Steam Deck again and saw no fault. No log of that start was kept, so it is mentioned here and not counted as a result.

A virtual device usually answers at once, so a test in QEMU says little about devices that are slow or fall silent. Several scenarios now imitate such devices. There is no recorded test of programs, the network, language models or Linux inside on real hardware.

## 8. Limitations

- **Almost no real hardware.** Two computers, a few short starts, and the boot stick was not recognized on either at first; the fix in 0.5.0 is confirmed on one of them. Firmware, controllers and timing of real machines differ from QEMU. Drivers that pass here may fail there. Touchpads on I2C have unit tests only, because QEMU has none.
- Every recorded result of the AMD engine comes from QEMU's imitation of an AMD processor. That tests its logic, not its behaviour with real caches and timing.
- Linux inside sometimes crashed while starting, and the cause is not known (section 6).
- Replies inside the USB storage and controller drivers were reviewed and not fuzzed.
- Running out of kernel memory halts the machine.
- The speed comparison is one run on one computer, outside the system.
- Apart from comments by the original's author on five entries of the list, there was no independent review of the port or of the list of defects.
- The author of the port is not the author of the original. Descriptions of the original's intent may be wrong and are the responsibility of this report.

## 9. Conclusion

A kernel can be moved to a language that has no notion of one, with a small layer beneath it and without touching the compiler. The language made hardware access and shared state visible in signatures, and turned silent overflow into a stop. It did not find the defects that mattered most. Those came to light because every file had to be read again and the whole system was used by tests, and two more faults showed within minutes on a real computer. For projects that consider such a move, the tests may be worth more than the translation.

## Availability

Code of the port: <https://github.com/tamer1an/blood_os>, GPL-3.0-only, with instructions in `docs/REPRODUCE.md`. The version described here is archived on Zenodo; all versions: [doi:10.5281/zenodo.25840299](https://doi.org/10.5281/zenodo.25840299). The original: <https://github.com/AndriiDiakun/mind_os>, GPL-3.0-only.

## Acknowledgements

Thanks to Andrii Diakun for publishing Mind OS under a free licence and for clear rules on forks and attribution.

## References

1. A. Diakun. *Mind OS*, version 1.1.0. Zenodo, 2026. [doi:10.5281/zenodo.25729381](https://doi.org/10.5281/zenodo.25729381). All versions: [doi:10.5281/zenodo.25349303](https://doi.org/10.5281/zenodo.25349303).
2. A. Diakun. *Mind OS: an AI-native operating system in Rust with an integrated LLM inference engine*. Technical report, 2026. In the original repository, `docs/PAPER.md`.
3. K. Boos, N. Liyanage, R. Ijaz, L. Zhong. *Theseus: an Experiment in Operating System Structure and State Management*. OSDI 2020.
4. V. Narayanan, T. Huang, D. Detweiler, D. Appel, Z. Li, G. Zellweger, A. Burtsev. *RedLeaf: Isolation and Communication in a Safe Operating System*. OSDI 2020.
5. A. Levy, B. Campbell, B. Ghena, D. B. Giffin, P. Pannuto, P. Dutta, P. Levis. *Multiprogramming a 64 kB Computer Safely and Efficiently*. SOSP 2017.
6. C. Cutler, M. F. Kaashoek, R. T. Morris. *The benefits and costs of writing a POSIX kernel in a high-level language*. OSDI 2018.
7. Anomaly. *The Blood programming language*, version 0.0.28. <https://github.com/anomalyco/blood>.
8. *Security audit*. In the repository of the port, `docs/SECURITY-AUDIT.md`.
