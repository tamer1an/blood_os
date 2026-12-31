/* A position-independent program: code, constants and data in segments of their own. */
ENTRY(_start)
PHDRS
{
    code PT_LOAD FILEHDR PHDRS FLAGS(5);
    constants PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    dynamic PT_DYNAMIC FLAGS(4);
}
SECTIONS
{
    . = SIZEOF_HEADERS;
    .text : ALIGN(16) { *(.text .text.*) } :code
    . = ALIGN(4096);
    .rodata : { *(.rodata .rodata.*) } :constants
    .rela.dyn : { *(.rela.*) } :constants
    .dynsym : { *(.dynsym) } :constants
    .gnu.hash : { *(.gnu.hash) } :constants
    .hash : { *(.hash) } :constants
    .dynstr : { *(.dynstr) } :constants
    .dynamic : { *(.dynamic) } :constants :dynamic
    . = ALIGN(4096);
    .data : { *(.data .data.*) *(.got .got.plt) } :data
    .bss : { *(.bss .bss.*) *(COMMON) } :data
    /DISCARD/ : { *(.eh_frame .eh_frame_hdr) *(.comment) *(.note .note.*) }
}
