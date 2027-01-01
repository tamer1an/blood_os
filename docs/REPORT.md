# Porting an operating system from Rust to Blood

**Subtitle:** Bare-metal execution, defects found, and the limits of a port tested mostly in an emulator

**Author:** Andrii Trybynenko, independent, ORCID [0009-0008-6762-3671](https://orcid.org/0009-0008-6762-3671)

**Date and version:** 1 January 2027, second version, for Blood OS 0.2.1 (commit `5a252eb`). The first version, of December 2026, described 0.1.0. Technical report, not peer-reviewed. Licence: CC BY 4.0.

**Original work:** Blood OS is a port of Mind OS 1.1.0 by Andrii Diakun (ORCID 0009-0001-5573-1885) [1]. The architecture, the features and the MindLM inference engine are that author's work. Neither the port nor this report is endorsed by Andrii Diakun.

## Abstract

Blood is a young compiled language that checks memory use at compile time, stops on arithmetic overflow, and has no `unsafe`, no mutable globals and no inline assembly in ordinary code. It also has no bare-metal target. This report describes how Mind OS, an experimental x86-64 operating system of about 92,000 lines of Rust, was translated to it completely: UEFI loader, kernel, file systems, storage and USB drivers, isolated user programs and a language-model engine. Blood's Windows backend produces code that fits UEFI, and a runtime layer of about 1,750 lines of C and assembly supplies the rest. Kernel state moved from about 140 global variables to typed locks in numbered slots, and hardware access became an effect that function signatures declare. The work turned up 34 defects and weak points, most of them in logic that neither language checks. The integer path of the engine reached 87% of the original's speed in one run on one computer. The port passes its unit tests, fuzzing and scenarios in QEMU. On real hardware it has been started twice, briefly, on one desktop PC: screen, USB keyboard and mouse worked, and two faults showed that no test in QEMU had found.

## 1. Introduction

Studies of operating systems in safe languages mostly start from a new design: Theseus [3], RedLeaf [4] and Tock [5] in Rust, Biscuit [6] in Go. Here the design was fixed and the language changed. That isolates a practical question: what does an existing kernel need from a language that was not made for kernels, and what does the act of translating reveal about the kernel?

The report contributes:

1. a way to run Blood 0.0.28 without an operating system, without changing its compiler (section 3);
2. a mapping from Rust's kernel idioms to a language without globals, `unsafe` or trait objects (section 4);
3. a list of defects found while translating, sorted by whether the language could have prevented them (section 5);
4. the results of testing, with what they do not show, and what the first start on a real computer added (sections 6 and 7).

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

## 6. Evaluation

The tests in this table ran on 1 January 2027, on a clean copy of the commit named above, on one computer (Intel Core i7-7800X, Linux under WSL2). QEMU ran without hardware virtualisation, so its speeds say nothing about real machines.

| What | Result |
|---|---|
| Size | 92,000 lines of Rust with tests before; 77,000 lines of Blood with tests and 1,750 of C and assembly after. The port has parts the original does not, among them a small network stack |
| Kernel image with carried programs | 4,354,560 bytes |
| Unit tests | all 732 pass |
| Tests of tools, images, documents and source rules | all 119 pass |
| Start with three processors | passes |
| Scenarios in QEMU | all 24 pass |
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

### The first starts on a real computer

On 1 January 2027 version 0.2.0 was started from a USB stick on a desktop PC with MSI firmware. The screen, a USB keyboard, the mouse pointer and the commands `help` and `reboot` worked. Two things went wrong, although every scenario in QEMU passed at that time:

1. **Typing was slow, and letters got lost.** In QEMU the same symptom appears when a USB hub stops answering and the kernel waits for it again and again. Version 0.2.1 asks such a hub briefly and ever less often. Started on the same PC the same day, it no longer lagged. Whether a hub was the cause there is not proven.
2. **The stick was not recognized as the boot drive.** The firmware could read it, but the kernel wrote no log to it. Version 0.2.1 tries a slow stick again for about 12 seconds, which helps in QEMU. On that PC the stick then held the log of the UEFI stage but still not the kernel's, so the kernel most likely still does not recognize it. The cause is open.

A virtual device usually answers at once, so a test in QEMU says little about devices that are slow or fall silent. Two scenarios now imitate such devices. Files, programs, the network and language models have not been tried on real hardware.

## 7. Limitations

- **Almost no real hardware.** One PC, two short starts, and most likely the boot stick is still not recognized there. Firmware, controllers and timing of real machines differ from QEMU. Drivers that pass here may fail there. Touchpads on I2C have unit tests only, because QEMU has none.
- Replies inside the USB storage and controller drivers were reviewed and not fuzzed.
- Running out of kernel memory halts the machine.
- The speed comparison is one run on one computer, outside the system.
- Apart from comments by the original's author on five entries of the list, there was no independent review of the port or of the list of defects.
- The author of the port is not the author of the original. Descriptions of the original's intent may be wrong and are the responsibility of this report.

## 8. Conclusion

A kernel can be moved to a language that has no notion of one, with a small layer beneath it and without touching the compiler. The language made hardware access and shared state visible in signatures, and turned silent overflow into a stop. It did not find the defects that mattered most. Those came to light because every file had to be read again and the whole system was used by tests, and two more faults showed within minutes on a real computer. For projects that consider such a move, the tests may be worth more than the translation.

## Availability

Code of the port: <https://github.com/tamer1an/blood_os>, GPL-3.0-only, with instructions in `docs/REPRODUCE.md`. The version described here is archived on Zenodo. The original: <https://github.com/AndriiDiakun/mind_os>, GPL-3.0-only.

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
