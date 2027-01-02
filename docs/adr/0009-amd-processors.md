# ADR 0009: AMD processors get an engine of their own for virtual machines

Status: accepted, 2027-01-02

## Context

Linux inside (ADR 0007) needed Intel's VT-x. The one real computer on which Blood OS recognizes its boot stick so far, a
Steam Deck, has an AMD processor. AMD's SVM (AMD-V) does the same job with other instructions, another control block and
other numbers. The idea to support it came from the feature list of ReBIOS, a system under GPL-2.0-only, whose code cannot
be used here. Its source was not opened; what is here was written from AMD's Architecture Programmer's Manual, volume 2.

## Decision

- **One interface, two engines.** `os/vm/vcpu.blood` owns the virtual CPU and its memory; `os/vm/svm.blood` runs it on AMD.
  It hands over reasons, events and port accesses in Intel's numbers, so the program that emulates the devices, and the
  guest's files, are the same for both. A reason without a counterpart becomes a number above 0x4000 and ends the guest.
- **The switch is shared where the work is the same**: `rt/vm.inc` has the registers and the floating-point state, `vmx.S`
  and `svm.S` the rest. The Intel half compiles to exactly the machine code it was before.
- **Every SVM instruction of the guest is intercepted** and answered as an unknown one. The guest has to run with SVM on, and
  `VMSAVE` and `VMLOAD` would otherwise reach any address of the real memory.
- **The kernel's own clock wakes the guest.** SVM has no timer that ends a turn. When the guest's deadline comes before the next
  tick, which can be 10 ms away, the CPU's timer is set to that deadline once and the tick afterwards comes when it was due.
- **Linux is told the speed of the clock** on its command line, because it believes the CPUID leaf for it only from Intel.

## Alternatives rejected

- A common layer that hides both instruction sets, as big hypervisors have: more code than the second engine.
- Translating nothing and teaching the program both sets of numbers: two paths through every device.

## Consequences

- Nested paging is required, which AMD processors have had since about 2008. Without it, or with "SVM Mode" off in the
  firmware, the system says so.
- Tested only on a processor QEMU imitates in software, including its SVM (`NO_KVM=1 blood/tools/linux_test.py <folder> amd`). That
  shows the logic is right. It says nothing about speed, and little about what real processors keep in their caches.
- Zen 2 processors can leak register contents between programs ("Zenbleed", CVE-2023-20593) unless the firmware has
  AMD's update. Blood OS does not check for it.
