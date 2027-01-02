# What both engines for virtual machines, vmx.S and svm.S, do in the same way around a turn of the guest.
# The state page (see os.vm.vcpu): registers in the order of their numbers, then:
#define S_CR2 128
#define S_HOST_RSP 136
#define S_FPU 144
#define S_FPU_MASK 152
#define S_XCR0 160
#define S_HOST_XCR0 168
#define S_DONE 176
#define S_HOST_AREA 184
#define FRAME 232
    .macro FN name
    .globl \name
    .p2align 4
\name:
    .endm
# Saves what a C function must keep.
    .macro KEEP_HOST
    pushq %rbx
    pushq %rbp
    pushq %rdi
    pushq %rsi
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $FRAME, %rsp
    .irp n, 6,7,8,9,10,11,12,13,14,15
    movaps %xmm\n, (\n-6)*16+32(%rsp)
    .endr
    .endm
# The guest's floating-point state; %rsi is the state page.
    .macro GUEST_FPU
    movq S_XCR0(%rsi), %rax
    cmpq S_HOST_XCR0(%rsi), %rax
    je 2f
    xorl %ecx, %ecx
    xorl %edx, %edx
    xsetbv
2:  movq S_FPU(%rsi), %rdi
    movq S_FPU_MASK(%rsi), %rax
    testq %rax, %rax
    jz 3f
    xorl %edx, %edx
    # The guest may have switched a component off; the full set is what was saved.
    movq S_XCR0(%rsi), %rcx
    cmpq S_HOST_XCR0(%rsi), %rcx
    je 31f
    pushq %rax
    movq S_HOST_XCR0(%rsi), %rax
    xorl %ecx, %ecx
    xsetbv
    popq %rax
    xrstor64 (%rdi)
    movq S_XCR0(%rsi), %rax
    xorl %ecx, %ecx
    xorl %edx, %edx
    xsetbv
    jmp 4f
31: xrstor64 (%rdi)
    jmp 4f
3:  fxrstor64 (%rdi)
4:
    .endm
# All but %rax and %rsp.
    .macro GUEST_REGISTERS
    movq 8(%rsi), %rcx
    movq 16(%rsi), %rdx
    movq 24(%rsi), %rbx
    movq 40(%rsi), %rbp
    movq 56(%rsi), %rdi
    movq 64(%rsi), %r8
    movq 72(%rsi), %r9
    movq 80(%rsi), %r10
    movq 88(%rsi), %r11
    movq 96(%rsi), %r12
    movq 104(%rsi), %r13
    movq 112(%rsi), %r14
    movq 120(%rsi), %r15
    movq 48(%rsi), %rsi
    .endm
# The same, with the state page in %rax.
    .macro SAVE_REGISTERS
    movq %rcx, 8(%rax)
    movq %rdx, 16(%rax)
    movq %rbx, 24(%rax)
    movq %rbp, 40(%rax)
    movq %rsi, 48(%rax)
    movq %rdi, 56(%rax)
    movq %r8, 64(%rax)
    movq %r9, 72(%rax)
    movq %r10, 80(%rax)
    movq %r11, 88(%rax)
    movq %r12, 96(%rax)
    movq %r13, 104(%rax)
    movq %r14, 112(%rax)
    movq %r15, 120(%rax)
    .endm
    .macro FILL_RETURNS
    # The guest's calls must not steer the kernel's returns: fill the CPU's list of return addresses.
    movl $16, %ecx
7:  call 71f
    pause
    lfence
71: call 72f
    pause
    lfence
72: decl %ecx
    jnz 7b
    addq $256, %rsp
    .endm
# Takes the floating-point state back and returns S_DONE.
    .macro HOST_AGAIN
    movq S_XCR0(%rsi), %rax
    cmpq S_HOST_XCR0(%rsi), %rax
    je 9f
    movq S_HOST_XCR0(%rsi), %rax
    xorl %ecx, %ecx
    xorl %edx, %edx
    xsetbv
9:  movq S_FPU(%rsi), %rdi
    movq S_FPU_MASK(%rsi), %rax
    testq %rax, %rax
    jz 10f
    xorl %edx, %edx
    xsave64 (%rdi)
    jmp 11f
10: fxsave64 (%rdi)
11: cld
    movq S_DONE(%rsi), %rax
    .irp n, 6,7,8,9,10,11,12,13,14,15
    movaps (\n-6)*16+32(%rsp), %xmm\n
    .endr
    addq $FRAME, %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rsi
    popq %rdi
    popq %rbp
    popq %rbx
    ret
    .endm
