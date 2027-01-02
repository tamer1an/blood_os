# Spec: Linux inside Blood OS — V1

Status: in progress, January 2027. The owner of this fork set the goal and asked for no pauses, so the review stops of
the workflow are waived, as they were for `SPEC.md`. Tested means: in QEMU with nested virtualisation, unless a line says
otherwise.

## Objective

Blood OS cannot run Node.js, a browser or a Rust compiler, and porting them would take years. Instead it runs a small
Linux in a virtual machine, the way WSL 2 does on Windows. That Linux runs Node-RED and a browser. The user can switch
the screen between both systems, and can choose that Blood OS opens only after signing in to Node-RED.

## Capability map

| Module id | Responsibility | Depends on |
|---|---|---|
| vm-core | kernel: runs a virtual CPU for a program with `CAP_VM` (Intel VT-x, EPT) | user, memory |
| vm-machine | program `linux`: boot loader, interrupt controllers, serial port, disks, network | vm-core, net |
| guest-system | the Linux kernel, the Debian files, Node-RED; built by a script, versions pinned | - |
| vm-screen | the guest's screen, keyboard and mouse; switching between both systems | vm-machine |
| login | `login on`: after the start Blood OS opens with a Node-RED account | vm-screen, guest-system |
| guest-browsers | Ladybird (default) and Chromium (option) as layers | guest-system |
| guest-rust | Rust compiler (option) as a layer | guest-system |

Build order: vm-core -> vm-machine -> guest-system -> vm-screen -> guest-browsers, guest-rust -> login

## Assumptions

1. Intel CPUs first. AMD (SVM) is another instruction set with the same idea, and nothing here could test it.
2. One virtual CPU.
3. Without a USB network adapter the guest has no network. Node-RED and the browser still work, as both are inside.
4. Node-RED answers only inside the guest. `linux start lan` opens it to the network; the user has to ask for that.

## Commands

    Guest files:  python run.py --linux-guest          (needs Docker and the network; result in target/linux)
    Image:        python run.py --dist --image linux   (add --with chromium,rust)
    Test:         blood/tools/dev make -C blood test
    VM test:      blood/tools/dev python3 blood/tools/linux_test.py target/blood
    From outside: linux/check/run                      (Puppeteer, and a picture to compare with)

In Blood OS: `linux` (start, or go to its screen), `linux <command>` (run it there, as with `wsl`), `linux status`, `linux stop`, `linux password`, `login on|off|status`,
and Ctrl+Alt+B to go back to Blood OS.

## Project structure

    blood/os/vm/         VT-x, EPT and the system call; no device emulation in the kernel
    blood/vmm/           pure parts of the machine: boot parameters, APIC, virtio queues, instruction decoder; unit tests
    blood/user/linux/    the program that ties them to the system calls
    linux/               guest: kernel configuration, Dockerfile, Node-RED settings, versions and hashes
    blood/tools/linux_test.py

## Testing strategy

- Everything that reads what the guest wrote is a pure function in `blood/vmm`, tested with random and damaged input.
- QEMU: the guest boots, Node-RED signs in with the right password and refuses a wrong one, the screen switches, a flow
  survives a restart, Blood OS stays locked until the sign-in.
- Node-RED is driven by a real browser (Puppeteer) over the network; a picture of the login page is kept for comparison.

## Boundaries

- Always: the guest is hostile. No address, length or index from it is used unchecked; the kernel copies the guest's
  picture and interprets nothing the guest wrote.
- Always: pinned versions and SHA-256 for everything downloaded.
- Ask first: pushing, releases, changing CI.
- Never: a default password; a port open to the network without being asked for; a claim about real hardware that only
  QEMU has shown.

## Success criteria

1. `linux` starts Linux under Blood OS, and `uname` and Node.js run in it.
2. Node-RED's editor opens with the right account and is refused without it, checked with a browser.
3. Flows and the password survive a restart of Blood OS.
4. The guest's screen shows Node-RED in Ladybird by default, in Chromium when that layer is chosen; Ctrl+Alt+B returns.
5. With `login on`, Blood OS shows Node-RED's sign-in after the start and takes no command before it succeeds.
6. With the `rust` layer, `rustc` builds and runs a program in the guest.
7. A CPU without VT-x gets a clear message, and everything else works as before. All earlier tests still pass.

## Decisions with reasons

- Node-RED runs directly in the guest, not in Docker or LXC. The virtual machine is already the wall around it; a second
  one costs memory and start time and keeps out nobody new. The guest kernel has namespaces, control groups and overlayfs, but not the
  virtual network a container engine expects, so that would be a next step.
- `login` is a lock on the screen, not protection of data: whoever takes the stick can read it, and the recovery console
  (F11) stays reachable so that a broken guest locks nobody out.

## Out of scope (deferred)

- AMD CPUs, several virtual CPUs, sound, GPU acceleration, a shared folder, encrypted storage.
- Mind OS modules in Rust: the compiler is there, but none has been chosen.

## Open questions

- Which wired USB adapter the owner has, and whether their PC's firmware has VT-x turned on.
