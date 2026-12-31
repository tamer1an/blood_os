/* A program that breaks at once: the kernel must end it and carry on. */
.text
.globl _start
_start:
    ud2
1:  jmp 1b
