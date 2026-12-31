# Run through blood/tools/dev from the repository root: make -C blood [build|test|boot-test]
ROOT := $(abspath ..)
OUT := $(ROOT)/target/blood
CC := clang-19 --target=x86_64-unknown-windows
CFLAGS := -O2 -ffreestanding -fno-builtin -fno-stack-protector -mno-red-zone -mno-sse -mno-mmx -msoft-float -Wall -Wextra -Werror
KERNEL_SRC := $(shell find kernel -name '*.blood')

.PHONY: build test boot-test clean
build: $(OUT)/BOOTX64.EFI

$(OUT)/%.obj: rt/%.c
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -c $< -o $@
$(OUT)/%.obj: rt/%.S
	@mkdir -p $(OUT)
	$(CC) -c $< -o $@
$(OUT)/kernel.lib: $(KERNEL_SRC) tools/clang
	@mkdir -p $(OUT)
	cd kernel && BLOOD_CC=$(CURDIR)/tools/clang blood build kernel --emit cdylib --target windows-x64 -o $@
$(OUT)/BOOTX64.EFI: $(OUT)/host.obj $(OUT)/cpu.obj $(OUT)/kernel.lib
	lld-link /nologo /subsystem:efi_application /entry:efi_main /nodefaultlib /opt:ref /out:$@ $^

test:
	python3 tools/slots.py && blood check . && blood test .
boot-test: build
	python3 tools/boot_test.py $(OUT)
clean:
	rm -rf $(OUT)
