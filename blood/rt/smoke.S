/* The kernel's own check of the program interface, run at every start. It gives the kernel bad
 * pointers, forbidden mappings and malformed paths, and leaves with a code that names the first
 * answer it did not expect. 0x600d means all is well. */
.set SYS_READ, 0
.set SYS_WRITE, 1
.set SYS_EXIT, 2
.set SYS_OPEN, 5
.set SYS_MMAP, 7
.set EFAULT, 14
.set EINVAL, 22

.macro leave code
    mov $\code, %edi
    mov $SYS_EXIT, %eax
    syscall
    jmp .
.endm
.macro expect_error number, code
    cmp $-\number, %rax
    je 1f
    leave \code
1:
.endm
.macro io number, fd, pointer, length
    mov $\number, %eax
    mov $\fd, %edi
    lea \pointer(%rip), %rsi
    mov $\length, %edx
    syscall
.endm
.macro bad_pointer number, fd, pointer, code
    mov $\number, %eax
    mov $\fd, %edi
    movabs $\pointer, %rsi
    mov $8, %edx
    syscall
    expect_error EFAULT, \code
.endm
.macro bad_path pointer, length, code
    mov $SYS_OPEN, %eax
    lea \pointer(%rip), %rdi
    mov $\length, %esi
    xor %edx, %edx
    syscall
    expect_error EINVAL, \code
.endm
.macro expect_kept code
    cmp %rbx, %rcx
    je 1f
    leave \code
1:
.endm

.text
.globl _start
_start:
    bad_pointer SYS_WRITE, 1, 0xFFFF800000000000, 0xBAD1
    bad_pointer SYS_READ, 0, 0xFFFF800000000000, 0xBAD2
    bad_pointer SYS_WRITE, 1, 0x0000100000000000, 0xBAD3
    bad_pointer SYS_READ, 0, 0x0000100000000000, 0xBAD4
    bad_pointer SYS_WRITE, 1, 0xFFFFFFFFFFFFFFFF, 0xBAD5

    /* Memory that can be written and run at once. */
    mov $SYS_MMAP, %eax
    xor %edi, %edi
    mov $4096, %esi
    mov $7, %edx
    syscall
    expect_error EINVAL, 0xBAD7

    bad_path nul_path, 8, 0xBAD8
    bad_path control_path, 8, 0xBAD9

    /* Reading into the program's own code. */
    io SYS_READ, 0, _start, 8
    expect_error EFAULT, 0xBAD6

    /* The loader has to have relocated this pointer. */
    lea message(%rip), %rax
    cmp %rax, message_at(%rip)
    je 1f
    leave 0xBADC
1:
    io SYS_WRITE, 1, message, 18
    io SYS_READ, 0, buffer, 64
    mov %rax, %r12
    test %rax, %rax
    jle 1f
    io SYS_WRITE, 1, echo, 6
    mov $SYS_WRITE, %eax
    mov $1, %edi
    lea buffer(%rip), %rsi
    mov %r12, %rdx
    syscall
1:
    /* Vector registers survive a system call, */
    movabs $0x1122334455667788, %rbx
    movq %rbx, %xmm0
    io SYS_WRITE, 1, echo, 1
    movq %xmm0, %rcx
    expect_kept 0xBADA
    /* and the timer interrupts of a long loop. */
    movabs $0x8899AABBCCDDEEFF, %rbx
    movq %rbx, %xmm1
    mov $0x2000000, %ecx
1:  loop 1b
    movq %xmm1, %rcx
    expect_kept 0xBADB
    leave 0x600D

.section .rodata, "a"
message: .ascii "hello from ring 3\n"
echo: .ascii "echo: "
nul_path: .ascii "bad\0path"
control_path: .ascii "bad\npath"
.data
.balign 8
message_at: .quad message
.bss
buffer: .skip 64
