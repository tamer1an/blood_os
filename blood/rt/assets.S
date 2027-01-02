/* Files the kernel carries: user programs, fonts and the build stamp. hw_symbol(16 + 2 * n) is the
 * start of the n-th and the next number its end; `hw.SYM_*` names them. */
    .section .rdata,"dr"
    .macro asset file
    .p2align 4
9:  .incbin "\file"
8:
    .pushsection .rdata$t,"dr"
    .quad 9b, 8b
    .popsection
    .endm

    .pushsection .rdata$t,"dr"
    .p2align 3
    .globl asset_table
asset_table:
    .popsection

    asset "user/smoke.elf"
    asset "user/fault.elf"
    asset "user/hello.elf"
    asset "user/session.elf"
    asset "user/init.elf"
    asset "user/shell.elf"
    asset "user/net.elf"
    asset "user/linux.elf"
    asset "u8g2_font_6x10_tf.u8g2font"
    asset "u8g2_font_9x15_t_cyrillic.u8g2font"
    asset "u8g2_font_10x20_t_cyrillic.u8g2font"
    asset "u8g2_font_logisoso46_tf.u8g2font"
    asset "u8g2_font_logisoso58_tf.u8g2font"
    asset "user/none"
    asset "user/none"
    asset "user/none"
    asset "stamp"

    .pushsection .rdata$t,"dr"
1:
    .globl assets_len
assets_len:
    .quad (1b - asset_table) / 8
    .popsection
