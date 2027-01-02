# ADR 0007: Linux runs in a virtual machine, and its devices in a program

Status: accepted, 2027-01-02

## Context

Node-RED, a web browser and a Rust compiler cannot run on Blood OS. Each needs Node.js, hundreds of system calls of Linux,
or both. Porting one of them would be a project larger than this system. Windows solved the same problem with WSL 2: a
real Linux in a small virtual machine.

## Decision

- **The kernel does only what needs its rights** (`blood/os/vm`): it switches VT-x on, keeps one virtual CPU and the page
  tables of its memory, and copies the guest's picture to the screen. It does not interpret anything the guest wrote.
- **Every device is emulated in Ring 3**, in the program `kernel:linux` (`blood/user/linux`): interrupt controllers, clock,
  two serial ports, and virtio for disks, network, keyboard and mouse. A mistake there ends Linux, not the system. Only
  this program gets `CAP_VM`, and no program from a disk can take its place.
- **What reads the guest's data is pure code** in the package `blood/vmm`, so unit tests can feed it random and hostile input.
- **Linux starts directly**, without firmware: the program writes the boot parameters and page tables and enters the
  kernel in 64-bit mode. Devices are named on the command line, so there is no PCI and no ACPI.
- **The files are read-only images**, one for the base and one for each option, with one writable image on top
  (`DATA.IMG`). Updating the system replaces the images and keeps what the user did.
- **Node-RED runs directly in the guest.** The virtual machine is already the wall around it. Docker or LXC would cost
  memory and start time and keep out nobody new.

## Alternatives rejected

- Emulating the system calls of Linux, like WSL 1: thousands of details, and a browser uses most of them.
- Device emulation in the kernel: faster, but each mistake would be one in the kernel.
- QEMU as the program: it needs a C library, threads and hundreds of files itself.
- Linux next to Blood OS with a restart between them: no switching, and no sign-in that opens Blood OS.

## Consequences

- It needs an Intel processor with VT-x and EPT, as in nearly every Core of the last ten years, and VT-x
  has to be on in the firmware. AMD's SVM is different and came the same day, see ADR 0009.
- One virtual CPU. Drawing is done by the processor, so the browser is slow.
- Linux takes 512 MiB to 2 GiB of memory while it runs, and never more than three quarters of what is free.
- While Linux runs it has the network adapter, and `net`, `ping` and `get` say so.
- `login on` is a lock on the screen, not protection of data. Who has the stick can read it in another computer, and the
  recovery console stays open so that a broken guest locks nobody out. On a computer without VT-x there is no lock.
- Before the sign-in the browser on the lock screen can be used, also for other pages.
- Tested in QEMU only, where VT-x itself was virtual.

## Known problem

Once in about 180 starts in QEMU the guest's kernel crashed while starting, because a page of its memory had been filled
with zeroes. Many more starts did not show it again, neither under load nor with the same steps, and the cause is not known: it can be a
mistake here or in one of the layers of virtual machines below. A guest whose kernel crashes starts
again by itself, but not more than three times in a row before it was ready. One that is silent for two minutes
is started anew as well. 

It happened twice more on 2 January 2027, while version 0.5.0 was made, always in the first seconds and while another virtual machine was being
started on the same computer. The third one says the most: the processor stopped at an instruction that uses no memory (`endbr64`) as if it
had read zeroes there (`00 00`, an addition to address 0), but the dump, read a moment later, shows the right bytes. So the memory was right, and
the processor used an outdated translation to another page. Our own tables for the guest do not change after they are made. Suspects are
the way the guest moves between processors (`Vm.bind`) and the layers below: KVM on Hyper-V, as in WSL 2. Since then 42 starts, 12 of them with the
memory of the computer being rearranged on purpose, did not show it. Later that day one more start stood still without a word after
`systemd-udevd`, in 300 seconds. The next step is a computer without Hyper-V underneath.
`blood/tools/linux_test.py target/blood often` repeats the start and keeps the memory of a machine that failed.
