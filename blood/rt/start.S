/* Start of a program, the system call stub, and the jumps the Blood runtime unwinds a trap with. */
.text
.globl _start
_start:
    xor %ebp, %ebp
    and $-16, %rsp
    call rt_start
    ud2

/* (number, a, b, c, d) in the C calling convention. Blood declares it several times with different
 * types, and each declaration needs a name of its own. */
.globl sys_call, sys_plain, sys_path, sys_pair, sys_out, sys_in, sys_in_first, sys_in_last
sys_call:
sys_plain:
sys_path:
sys_pair:
sys_out:
sys_in:
sys_in_first:
sys_in_last:
    mov %rdi, %rax
    mov %rsi, %rdi
    mov %rdx, %rsi
    mov %rcx, %rdx
    mov %r8, %r10
    syscall
    ret

.globl _setjmp
_setjmp:
    mov %rbx, 0(%rdi)
    mov %rbp, 8(%rdi)
    mov %r12, 16(%rdi)
    mov %r13, 24(%rdi)
    mov %r14, 32(%rdi)
    mov %r15, 40(%rdi)
    lea 8(%rsp), %rax
    mov %rax, 48(%rdi)
    mov (%rsp), %rax
    mov %rax, 56(%rdi)
    xor %eax, %eax
    ret

.globl _longjmp
_longjmp:
    mov %esi, %eax
    test %eax, %eax
    jnz 1f
    inc %eax
1:  mov 0(%rdi), %rbx
    mov 8(%rdi), %rbp
    mov 16(%rdi), %r12
    mov 24(%rdi), %r13
    mov 32(%rdi), %r14
    mov 40(%rdi), %r15
    mov 48(%rdi), %rsp
    jmp *56(%rdi)

.section .rodata.build_stamp, "a"
.globl build_stamp, build_stamp_end
build_stamp: .incbin "stamp"
build_stamp_end:

/* The chat program enters Blood a second time, with a slice over a file the kernel mapped. */
.section .text.chat_on_image, "ax"
.globl chat_on_image
chat_on_image:
    jmp chat_session
