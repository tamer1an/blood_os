# CPU instructions Blood cannot express. Microsoft x64 convention: rcx, rdx, r8, r9; no red zone.
    .text
    .macro FN name
    .globl \name
    .p2align 4
\name:
    .endm

FN hw_outb
    movl %ecx, %r8d
    movl %edx, %eax
    movl %r8d, %edx
    outb %al, %dx
    ret
FN hw_outw
    movl %ecx, %r8d
    movl %edx, %eax
    movl %r8d, %edx
    outw %ax, %dx
    ret
FN hw_outl
    movl %ecx, %r8d
    movl %edx, %eax
    movl %r8d, %edx
    outl %eax, %dx
    ret
FN hw_inb
    movl %ecx, %edx
    xorl %eax, %eax
    inb %dx, %al
    ret
FN hw_inw
    movl %ecx, %edx
    xorl %eax, %eax
    inw %dx, %ax
    ret
FN hw_inl
    movl %ecx, %edx
    inl %dx, %eax
    ret
# hw_insw(port, buffer, bytes)
FN hw_insw
    pushq %rdi
    movq %rdx, %rdi
    movl %ecx, %edx
    movq %r8, %rcx
    shrq $1, %rcx
    cld
    rep insw
    popq %rdi
    ret
# hw_outsw(port, buffer, bytes)
FN hw_outsw
    pushq %rsi
    movq %rdx, %rsi
    movl %ecx, %edx
    movq %r8, %rcx
    shrq $1, %rcx
    cld
    rep outsw
    popq %rsi
    ret

# Device memory: one access of exactly the named width, never merged or split.
FN hw_mmio_r8
    movzbl (%rcx), %eax
    ret
FN hw_mmio_r16
    movzwl (%rcx), %eax
    ret
FN hw_mmio_r32
    movl (%rcx), %eax
    ret
FN hw_mmio_r64
    movq (%rcx), %rax
    ret
FN hw_mmio_w8
    movb %dl, (%rcx)
    ret
FN hw_mmio_w16
    movw %dx, (%rcx)
    ret
FN hw_mmio_w32
    movl %edx, (%rcx)
    ret
FN hw_mmio_w64
    movq %rdx, (%rcx)
    ret
FN hw_mfence
    mfence
    ret

FN hw_cli
    cli
    ret
FN hw_sti
    sti
    ret
FN hw_hlt
    hlt
    ret
FN hw_sti_hlt
    sti
    hlt
    ret
FN hw_pause
    pause
    ret
FN hw_rflags
    pushfq
    popq %rax
    ret
FN hw_rdtsc
    rdtsc
    shlq $32, %rdx
    orq %rdx, %rax
    ret
# RDRAND with ten tries; 0 when the CPU lacks it or it keeps failing.
FN hw_random
    pushq %rbx
    movl $1, %eax
    xorl %ecx, %ecx
    cpuid
    popq %rbx
    btl $30, %ecx
    jnc 2f
    movl $10, %ecx
1:  rdrand %rax
    jc 3f
    decl %ecx
    jnz 1b
2:  xorl %eax, %eax
3:  ret
FN hw_rdmsr
    rdmsr
    shlq $32, %rdx
    orq %rdx, %rax
    ret
FN hw_wrmsr
    movl %edx, %eax
    shrq $32, %rdx
    wrmsr
    ret
# hw_cpuid(leaf, subleaf, out: [u32; 4], len)
FN hw_cpuid
    pushq %rbx
    movq %r8, %r9
    movl %ecx, %eax
    movl %edx, %ecx
    cpuid
    movl %eax, (%r9)
    movl %ebx, 4(%r9)
    movl %ecx, 8(%r9)
    movl %edx, 12(%r9)
    popq %rbx
    ret
FN hw_read_cr0
    movq %cr0, %rax
    ret
FN hw_write_cr0
    movq %rcx, %cr0
    ret
FN hw_read_cr2
    movq %cr2, %rax
    ret
FN hw_read_cr3
    movq %cr3, %rax
    ret
FN hw_write_cr3
    movq %rcx, %cr3
    ret
FN hw_read_cr4
    movq %cr4, %rax
    ret
FN hw_write_cr4
    movq %rcx, %cr4
    ret
FN hw_clflush
    clflush (%rcx)
    ret
FN hw_invlpg
    invlpg (%rcx)
    ret

# The Blood runtime saves a landing point per exported call and jumps back to it on a trap.
# Layout: rbx rbp rdi rsi r12 r13 r14 r15 rsp rip.
FN _setjmp
    movq %rbx, 0(%rcx)
    movq %rbp, 8(%rcx)
    movq %rdi, 16(%rcx)
    movq %rsi, 24(%rcx)
    movq %r12, 32(%rcx)
    movq %r13, 40(%rcx)
    movq %r14, 48(%rcx)
    movq %r15, 56(%rcx)
    leaq 8(%rsp), %rax
    movq %rax, 64(%rcx)
    movq (%rsp), %rax
    movq %rax, 72(%rcx)
    xorl %eax, %eax
    ret
FN longjmp
    movl %edx, %eax
    testl %eax, %eax
    jnz 1f
    incl %eax
1:  movq 0(%rcx), %rbx
    movq 8(%rcx), %rbp
    movq 16(%rcx), %rdi
    movq 24(%rcx), %rsi
    movq 32(%rcx), %r12
    movq 40(%rcx), %r13
    movq 48(%rcx), %r14
    movq 56(%rcx), %r15
    movq 64(%rcx), %rsp
    jmpq *72(%rcx)

# Kernel stacks are fully mapped, so there are no guard pages to probe.
FN __chkstk
    ret

# rt_call_on(stack top, a, b, f): f(a, b) on another stack.
FN rt_call_on
    pushq %rbp
    movq %rsp, %rbp
    leaq -32(%rcx), %rsp
    movq %r9, %rax
    movq %rdx, %rcx
    movq %r8, %rdx
    callq *%rax
    movq %rbp, %rsp
    popq %rbp
    ret
