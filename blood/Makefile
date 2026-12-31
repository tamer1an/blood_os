# Run through blood/tools/dev from the repository root: make -C blood [build|test|boot-test]
ROOT := $(abspath ..)
OUT := $(ROOT)/target/blood
CC := clang-19 --target=x86_64-unknown-windows
CFLAGS := -O2 -ffreestanding -fno-builtin -fno-stack-protector -mno-red-zone -mno-sse -mno-mmx -msoft-float -Wall -Wextra -Werror
KERNEL_SRC := $(shell find kernel os hw rs common lm -name '*.blood')
PROGRAMS := smoke fault hello session init shell
CARRIED := $(PROGRAMS:%=$(OUT)/user/%.elf) $(OUT)/user/none

.PHONY: build test boot-test vm-test clean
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
$(OUT)/user/none:
	@mkdir -p $(OUT)/user
	touch $@
$(OUT)/user/%.elf: $(ROOT)/target/%.elf
	@mkdir -p $(OUT)/user
	cp $< $@
# Built anew every time: it names the commit and the minute.
.PHONY: stamp
stamp:
	@mkdir -p $(OUT)
	@tools/stamp.sh > $(OUT)/stamp
$(OUT)/assets.obj: rt/assets.S stamp $(CARRIED) $(wildcard assets/fonts/*)
	$(CC) -I$(OUT) -Iassets/fonts -c $< -o $@
$(OUT)/BOOTX64.EFI: $(OUT)/host.obj $(OUT)/cpu.obj $(OUT)/entry.obj $(OUT)/assets.obj $(OUT)/kernel.lib
	lld-link /nologo /subsystem:efi_application /entry:efi_main /nodefaultlib /opt:ref /out:$@ $^

test:
	python3 tools/slots.py && blood check . && blood test .
boot-test: build
	python3 tools/boot_test.py $(OUT)
vm-test: build
	python3 tools/vm_test.py $(OUT)
clean:
	rm -rf $(OUT)
