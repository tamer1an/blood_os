# Every way into and out of the kernel after boot. This section is the only kernel code mapped in
# the page tables user programs run on, so nothing here may touch kernel data before the CR3 switch
# except the per-CPU page (through GS) and the stacks the TSS names.
#
# Per-CPU page, see os.memory.paging.layout:
#define KERNEL_CR3 0
#define USER_CR3 8
#define SYSCALL_STACK 16
#define USER_RSP 24
#define IRET_STACK 40
#define CPU 64
#define FPU_PTR 72
#define FPU_MASK 88
#define IRQ_DEPTH 96
#define KERNEL_RSP 104
#define KERNEL_RFLAGS 112
#define PERCPU_VA 0xFFFFFF8000000000
# Selectors, see os.interrupts.gdt:
#define KCODE 0x08
#define KDATA 0x10
#define UDATA 0x1B
#define UCODE 0x23

#define MSR_GS_BASE 0xC0000101
#define FPU_BYTES 1024

# Saved frame, from the stack pointer up: rax rbx rcx rdx rsi rdi rbp r8..r15, vector, error, then
# what the CPU pushed: rip cs rflags rsp ss.
#define F_VECTOR 120
#define F_CS 144

    .macro SAVE_REGS
    pushq %r15
    pushq %r14
    pushq %r13
    pushq %r12
    pushq %r11
    pushq %r10
    pushq %r9
    pushq %r8
    pushq %rbp
    pushq %rdi
    pushq %rsi
    pushq %rdx
    pushq %rcx
    pushq %rbx
    pushq %rax
    .endm
    .macro RESTORE_REGS
    popq %rax
    popq %rbx
    popq %rcx
    popq %rdx
    popq %rsi
    popq %rdi
    popq %rbp
    popq %r8
    popq %r9
    popq %r10
    popq %r11
    popq %r12
    popq %r13
    popq %r14
    popq %r15
    .endm

    .section .entry,"xr"
    .globl entry_start
    .p2align 12
entry_start:

# One 16-byte stub per vector: a zero stands in where the CPU pushes no error code.
    .globl vector_stubs
vector_stubs:
    .set v, 0
    .rept 256
    .p2align 4
    .if (v == 8) || ((v >= 10) && (v <= 14)) || (v == 17) || (v == 21) || (v == 29) || (v == 30)
    .else
    pushq $0
    .endif
    pushq $v
    jmp common_entry
    .set v, v+1
    .endr

    .p2align 4
default_mxcsr:
    .long 0x1F80

# rbx: 1 when a user program was interrupted. r12: 1 when GS must be swapped back. r13: CR3 to return to.
    .p2align 4
common_entry:
    SAVE_REGS
    pushq $2 # clears DF, AC, TF and NT, which a program could have set
    popfq
    testb $3, F_CS(%rsp)
    jz 1f
    swapgs
    lfence
    movl $1, %ebx
    movl $1, %r12d
    jmp 3f
# Interrupted kernel code. An exception may have hit the few instructions between a user entry and
# its swapgs, so look at GS itself instead of trusting the saved code segment.
1:  xorl %ebx, %ebx
    xorl %r12d, %r12d
    cmpq $32, F_VECTOR(%rsp)
    jae 2f
    movl $MSR_GS_BASE, %ecx
    rdmsr
    testl %edx, %edx
    js 2f
    swapgs
    movl $1, %r12d
2:  lfence
    incq %gs:IRQ_DEPTH
3:  movq %cr3, %r13
    movq %gs:KERNEL_CR3, %rax
    cmpq %rax, %r13
    je 4f
    movq %rax, %cr3
4:
entered:
    movq %rsp, %rbp
    subq $FPU_BYTES, %rsp
    andq $-64, %rsp
    xorl %eax, %eax # XRSTOR refuses a header with stray bits
    .irp off, 512,520,528,536,544,552,560,568
    movq %rax, \off(%rsp)
    .endr
    movl %gs:FPU_MASK, %eax
    testl %eax, %eax
    jz 5f
    xorl %edx, %edx
    xsave64 (%rsp)
    jmp 6f
5:  fxsave64 (%rsp)
6:  ldmxcsr default_mxcsr(%rip)
    movq %rbp, %rcx
    movq %rsp, %rdx
    subq $32, %rsp
    call rt_interrupt
    testq %rax, %rax
    jnz back_to_kernel
    addq $32, %rsp
    movl %gs:FPU_MASK, %eax
    testl %eax, %eax
    jz 7f
    xorl %edx, %edx
    xrstor64 (%rsp)
    jmp 8f
7:  fxrstor64 (%rsp)
8:  movq %rbp, %rsp
    testl %ebx, %ebx
    jnz 9f
    decq %gs:IRQ_DEPTH
9:  movq %cr3, %rax
    cmpq %rax, %r13
    je 10f
    movq %r13, %cr3
10: testl %r12d, %r12d
    jz 11f
    swapgs
11: RESTORE_REGS
    addq $16, %rsp
    iretq

# SYSCALL: rcx holds the return address, r11 the flags; interrupts are off (SFMASK). Builds the same
# frame an `int 0x80` would and leaves through IRETQ, which has none of SYSRET's non-canonical traps.
    .globl syscall_entry
    .p2align 4
syscall_entry:
    swapgs
    movq %rsp, %gs:USER_RSP
    movq %gs:SYSCALL_STACK, %rsp
    pushq $UDATA
    pushq %gs:USER_RSP
    pushq %r11
    pushq $UCODE
    pushq %rcx
    pushq $0
    pushq $0x80
    SAVE_REGS
    lfence
    movl $1, %ebx
    movl $1, %r12d
    movq %cr3, %r13
    movq %gs:KERNEL_CR3, %rax
    movq %rax, %cr3
    jmp entered

# hw_user_resume(context): runs a program from its saved registers (20 quadwords in frame order,
# without vector and error). Comes back through back_to_kernel when the program gives up the CPU.
    .globl hw_user_resume
    .p2align 4
hw_user_resume:
    pushq %rbx
    pushq %rbp
    pushq %rdi
    pushq %rsi
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $168, %rsp
    .irp n, 6,7,8,9,10,11,12,13,14,15
    movaps %xmm\n, (\n-6)*16(%rsp)
    .endr
    pushfq
    popq %gs:KERNEL_RFLAGS
    cli
    movq %rsp, %gs:KERNEL_RSP
    movq %gs:IRET_STACK, %rsp
    .irp off, 152,144,136,128,120,112,104,96,88,80,72,64,56,48,40,32,24,16,8,0
    pushq \off(%rcx)
    .endr
    movq %gs:FPU_PTR, %rcx
    movl %gs:FPU_MASK, %eax
    testl %eax, %eax
    jz 1f
    xorl %edx, %edx
    xrstor64 (%rcx)
    jmp 2f
1:  fxrstor64 (%rcx)
2:  movq %gs:USER_CR3, %rax
    movl $UDATA, %ecx
    movl %ecx, %ds
    movl %ecx, %es
    movq %rax, %cr3
    xorl %ecx, %ecx
    movl %ecx, %fs
    swapgs
    movl %ecx, %gs # what one program left in GS is not the next one's to read
    RESTORE_REGS
    iretq

# The program is done for now: drop the entry stack and return from hw_user_resume.
back_to_kernel:
    movq %gs:KERNEL_RSP, %rsp
    movl $KDATA, %eax
    movl %eax, %ds
    movl %eax, %es
    movl %eax, %ss
    .irp n, 6,7,8,9,10,11,12,13,14,15
    movaps (\n-6)*16(%rsp), %xmm\n
    .endr
    addq $168, %rsp
    pushq %gs:KERNEL_RFLAGS
    popfq
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rsi
    popq %rdi
    popq %rbp
    popq %rbx
    ret
    .globl entry_end
entry_end:

    .text
# hw_load_gdt(base, limit): also reloads every segment register and the task register.
    .globl hw_load_gdt
    .p2align 4
hw_load_gdt:
    subq $24, %rsp
    movw %dx, 6(%rsp)
    movq %rcx, 8(%rsp)
    lgdt 6(%rsp)
    addq $24, %rsp
    popq %rax
    pushq $KCODE
    pushq %rax
    movl $KDATA, %eax
    movl %eax, %ds
    movl %eax, %es
    movl %eax, %ss
    movl $0x28, %eax
    ltr %ax
    lretq
    .globl hw_load_idt
    .p2align 4
hw_load_idt:
    subq $24, %rsp
    movw %dx, 6(%rsp)
    movq %rcx, 8(%rsp)
    lidt 6(%rsp)
    addq $24, %rsp
    ret
    .globl hw_xsetbv
    .p2align 4
hw_xsetbv:
    movq %rcx, %rax
    movq %rcx, %rdx
    shrq $32, %rdx
    xorl %ecx, %ecx
    xsetbv
    xgetbv
    shlq $32, %rdx
    orq %rdx, %rax
    ret
    .globl hw_percpu_get
    .p2align 4
hw_percpu_get:
    movq %gs:(%rcx), %rax
    ret
    .globl hw_percpu_set
    .p2align 4
hw_percpu_set:
    movq %rdx, %gs:(%rcx)
    ret

# ---- application processor start-up, copied into one page below 1 MiB by os.interrupts.smp -------
# Offsets inside that page: 0x000 real mode, 0x100 protected mode, 0x200 long mode, 0x300 GDT,
# 0x328 GDTR, 0x400 CR3, 0x410 stack, 0x418 CPU number, 0x41C NX, 0x420 far pointer, 0x428 page.
    .globl ap_real_start
    .globl ap_real_end
    .p2align 4
ap_real_start:
    .code16
    cli
    cld
    movw %cs, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    inb $0x92, %al
    orb $2, %al
    andb $0xFE, %al
    outb %al, $0x92
    lgdtl 0x328
    movl %cr0, %eax
    orl $1, %eax
    movl %eax, %cr0
    ljmpl $0x08, $0x100
ap_real_end:
    .globl ap_protected_start
    .globl ap_protected_end
    .p2align 4
ap_protected_start:
    .code32
    movw $0x10, %ax
    movw %ax, %ds
    movw %ax, %ss
    movw %ax, %es
    movw %ax, %fs
    movw %ax, %gs
    movl 0x400, %ebx
    movl %ebx, %cr3
    movl %cr4, %eax
    orl $0x20, %eax
    movl %eax, %cr4
    movl $0xC0000080, %ecx
    rdmsr
    orl $0x100, %eax
    cmpl $0, 0x41C
    je 1f
    orl $0x800, %eax
1:  wrmsr
    movl %cr0, %eax
    andl $0x9FFFFFFF, %eax
    orl $0x80010001, %eax
    movl %eax, %cr0
    movl 0x428, %edx
    ljmpl *0x420
ap_protected_end:
    .globl ap_long_start
    .globl ap_long_end
    .p2align 4
ap_long_start:
    .code64
    movq 0x408(%rdx), %rax
    movq 0x410(%rdx), %rsp
    movl 0x418(%rdx), %ebx
    jmpq *%rax
ap_long_end:

# rbx: CPU number. Floating point and the per-CPU page come first: Blood code needs both.
    .globl ap_enter
    .p2align 4
ap_enter:
    movq %cr0, %rax
    andq $-13, %rax
    orq $0x22, %rax
    movq %rax, %cr0
    movq %cr4, %rax
    orq $0x600, %rax
    movq %rax, %cr4
    ldmxcsr default_mxcsr(%rip)
    movq %rbx, %rax
    shlq $12, %rax
    movabsq $PERCPU_VA, %rdx
    addq %rdx, %rax
    movq %rax, %rdx
    shrq $32, %rdx
    movl $MSR_GS_BASE, %ecx
    wrmsr
    movq %rbx, %gs:CPU
    xorl %ebp, %ebp
    andq $-16, %rsp
    subq $32, %rsp
    movq %rbx, %rcx
    call rt_ap_main
    ud2
