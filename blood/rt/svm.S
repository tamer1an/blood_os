# AMD-V (SVM) instructions, see os/vm/svm.blood. Written from AMD's manual, volume 2, chapter 15. Microsoft x64 convention.
#include "vm.inc"
#define VMCB_RAX 0x5F8
    .text
# hw_svm_enter(state, address of the VMCB): runs the guest until the next exit. Interrupts must be off.
FN hw_svm_enter
    KEEP_HOST
    movq %rcx, 24(%rsp)
    movq %rcx, %rsi
    movq %rdx, 16(%rsp)
    movq $1, S_DONE(%rsi)
    GUEST_FPU
    # From here to `stgi` nothing interrupts this CPU, whatever it is.
    clgi
    # FS, GS, the task register and what SYSCALL and SYSENTER use are switched by hand, the rest by the CPU.
    movq S_HOST_AREA(%rsi), %rax
    vmsave %rax
    movq 16(%rsp), %rax
    vmload %rax
    movq 0(%rsi), %rcx
    movq %rcx, VMCB_RAX(%rax)
    GUEST_REGISTERS
    # With interrupts on in the host, one that arrives ends the guest's turn; it is taken after `stgi` and `sti`.
    sti
    vmrun %rax
    cli
    # The CPU has put back our stack and %rax.
    movq 24(%rsp), %rax
    SAVE_REGISTERS
    movq %rax, %rsi
    movq 16(%rsp), %rax
    vmsave %rax
    movq VMCB_RAX(%rax), %rcx
    movq %rcx, 0(%rsi)
    movq S_HOST_AREA(%rsi), %rax
    vmload %rax
    FILL_RETURNS
    stgi
    HOST_AGAIN

# hw_breakpoints(four quadwords, load): the addresses of hardware breakpoints, which nothing switches by itself
FN hw_breakpoints
    testb %dl, %dl
    jz 1f
    .irp n, 0,1,2,3
    movq \n*8(%rcx), %rax
    movq %rax, %db\n
    .endr
    ret
1:  .irp n, 0,1,2,3
    movq %db\n, %rax
    movq %rax, \n*8(%rcx)
    .endr
    ret
