# Intel VT-x instructions, see os/vm. Microsoft x64 convention: rcx, rdx, r8, r9; no red zone.
# The instructions report failure in CF or ZF; the functions here return 1 for success and 0 for failure.
#include "vm.inc"
    .text
    .macro RESULT
    seta %al # neither CF nor ZF
    movzbl %al, %eax
    ret
    .endm

# hw_vmxon(physical address of the region)
FN hw_vmxon
    pushq %rcx
    vmxon (%rsp)
    popq %rcx # leaves the flags alone
    RESULT
FN hw_vmclear
    pushq %rcx
    vmclear (%rsp)
    popq %rcx
    RESULT
FN hw_vmptrld
    pushq %rcx
    vmptrld (%rsp)
    popq %rcx
    RESULT
# hw_vmread(field): 0 for a field the CPU does not have
FN hw_vmread
    xorl %eax, %eax
    vmreadq %rcx, %rax
    ret
# hw_vmwrite(field, value)
FN hw_vmwrite
    vmwriteq %rdx, %rcx
    RESULT
# hw_invept(EPT pointer): forgets what this CPU remembers about one guest's memory
FN hw_invept
    pushq $0
    pushq %rcx
    movl $1, %eax
    invept (%rsp), %rax
    popq %rcx
    popq %rdx
    RESULT

# hw_vm_enter(state, resume): runs the guest until the next exit. Interrupts must be off. Returns 1 after an exit and 0
# when the CPU refused to enter. `state` (see os.vm.vcpu): registers in the order of their numbers, then:
#define HOST_RSP 0x6C14
FN hw_vm_enter
    KEEP_HOST
    # An exit sets both limits to 64 KiB. What follows the tables in memory is no descriptor, so the limits come back below.
    sgdt 192(%rsp)
    sidt 208(%rsp)
    movw %ds, 220(%rsp)
    movw %es, 222(%rsp)
    movq %rcx, 24(%rsp)
    movzbl %dl, %ebx
    movq %rcx, %rsi
    movq $0, S_DONE(%rsi)
    cmpq %rsp, S_HOST_RSP(%rsi)
    je 1f
    movl $HOST_RSP, %eax
    vmwriteq %rsp, %rax
    movq %rsp, S_HOST_RSP(%rsi)
1:  GUEST_FPU
    movq S_CR2(%rsi), %rax
    movq %rax, %cr2
    # Empties the buffers a guest could read by speculation; a no-op on CPUs without that defect.
    movw $0x10, 204(%rsp)
    verw 204(%rsp)
    cmpq $0, %rbx
    movq 0(%rsi), %rax
    GUEST_REGISTERS
    jne 5f
    vmlaunch
    jmp 6f
5:  vmresume
# Refused: the registers still hold the guest's values, nothing ran.
6:  movq 24(%rsp), %rsi
    jmp 8f
    .globl vm_exit
    .p2align 4
vm_exit:
    movq %rax, 16(%rsp)
    movq 24(%rsp), %rax
    SAVE_REGISTERS
    movq 16(%rsp), %rcx
    movq %rcx, 0(%rax)
    movq $1, S_DONE(%rax)
    movq %rax, %rsi
    FILL_RETURNS
    movq %cr2, %rax
    movq %rax, S_CR2(%rsi)
8:  lgdt 192(%rsp)
    lidt 208(%rsp)
    movw 220(%rsp), %ds
    movw 222(%rsp), %es
    HOST_AGAIN
# hw_nmi(): hands an NMI that ended the guest's turn to the kernel's own handler
FN hw_nmi
    int $2
    ret
