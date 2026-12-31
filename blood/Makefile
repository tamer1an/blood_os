# Run through blood/tools/dev from the repository root: make -C blood [build|all|test|boot-test|vm-test]
ROOT := $(abspath ..)
OUT := $(ROOT)/target/blood
CC := clang-19 --target=x86_64-unknown-windows
CFLAGS := -O2 -ffreestanding -fno-builtin -fno-stack-protector -mno-red-zone -mno-sse -mno-mmx -msoft-float -Wall -Wextra -Werror
KERNEL_SRC := $(shell find kernel os hw rs common lm -name '*.blood')
USER_CC := clang-19 --target=x86_64-unknown-linux-elf
USER_CFLAGS := -O2 -ffreestanding -fno-builtin -fno-stack-protector -fPIE -ffunction-sections -fdata-sections -Wall -Wextra -Werror
USER_SRC := $(shell find user rs common lm net -name '*.blood')
# The kernel carries these; `smoke` and `fault` are assembly.
PROGRAMS := smoke fault hello session init shell net
# These are read from the APPS directory of a disk.
DISK_PROGRAMS := $(OUT)/user/hello.elf $(OUT)/user/session.elf $(OUT)/user/chat.elf
CARRIED := $(PROGRAMS:%=$(OUT)/user/%.elf) $(OUT)/user/none

.PHONY: build all test boot-test vm-test clean
build: $(OUT)/BOOTX64.EFI
# With the programs that go on the disk.
all: build $(DISK_PROGRAMS)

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
$(OUT)/user/%.o: rt/%.c rt/base.h
	@mkdir -p $(OUT)/user
	$(USER_CC) $(USER_CFLAGS) -c $< -o $@
$(OUT)/user/%.o: rt/%.S
	@mkdir -p $(OUT)/user
	$(USER_CC) -c $< -o $@
# Built anew every time: it names the commit and the minute.
.PHONY: stamp
stamp:
	@mkdir -p $(OUT)
	@tools/stamp.sh > $(OUT)/stamp
$(OUT)/user/start.o: rt/start.S stamp
	@mkdir -p $(OUT)/user
	$(USER_CC) -I$(OUT) -c $< -o $@
$(OUT)/user/programs.a: $(USER_SRC) tools/clang-user
	@mkdir -p $(OUT)/user
	cd user && BLOOD_CC=$(CURDIR)/tools/clang-user blood build user --emit staticlib --target linux-x64 -o $@
LINK_USER := ld.lld-19 -pie --no-dynamic-linker --gc-sections --strip-all -z norelro -z noexecstack -T rt/user.ld
$(OUT)/user/smoke.elf $(OUT)/user/fault.elf: $(OUT)/user/%.elf: $(OUT)/user/%.o rt/user.ld
	$(LINK_USER) -o $@ $<
$(OUT)/user/%.elf: $(OUT)/user/start.o $(OUT)/user/user.o $(OUT)/user/programs.a rt/user.ld
	$(LINK_USER) --defsym=user_main=$*_main -o $@ $(OUT)/user/start.o $(OUT)/user/user.o $(OUT)/user/programs.a
# Chat has its inner half a second time, for CPUs with AVX2. Only three of its names stay visible.
FAST := chat_session blood_last_trap_code blood_last_trap_msg
$(OUT)/user/fast.a: $(USER_SRC) tools/clang-user
	@mkdir -p $(OUT)/user
	cd user && BLOOD_CPU=x86-64-v3 BLOOD_CC=$(CURDIR)/tools/clang-user blood build user --emit staticlib --target linux-x64 -o $@
$(OUT)/user/fast.o: $(OUT)/user/fast.a
	ld.lld-19 -r $(FAST:%=-u %) -o $@ $<
	llvm-objcopy-19 $(FAST:%=--keep-global-symbol=%) $@
	llvm-objcopy-19 $(foreach name,$(FAST),--redefine-sym $(name)=fast_$(name:blood_%=%)) $@
$(OUT)/user/chat.elf: $(OUT)/user/start.o $(OUT)/user/user.o $(OUT)/user/chat.o $(OUT)/user/fast.o $(OUT)/user/programs.a rt/user.ld
	$(LINK_USER) --defsym=user_main=chat_main -o $@ $(filter %.o %.a,$^)
$(OUT)/assets.obj: rt/assets.S stamp $(CARRIED) $(wildcard assets/fonts/*)
	$(CC) -I$(OUT) -Iassets/fonts -c $< -o $@
$(OUT)/BOOTX64.EFI: $(OUT)/host.obj $(OUT)/cpu.obj $(OUT)/entry.obj $(OUT)/assets.obj $(OUT)/kernel.lib
	lld-link /nologo /subsystem:efi_application /entry:efi_main /nodefaultlib /opt:ref /out:$@ $^

test:
	python3 tools/slots.py && blood check . && blood test .
boot-test: build
	python3 tools/boot_test.py $(OUT)
# MindLM for the development machine, for comparisons and measurements.
$(OUT)/mindlm: $(shell find host rs lm -name '*.blood')
	BLOOD_CPU=$(or $(MINDLM_CPU),x86-64-v3) blood build host --release -o $@
vm-test: build $(DISK_PROGRAMS) $(OUT)/user/torture.elf $(OUT)/mindlm
	python3 tools/vm_test.py $(OUT)
clean:
	rm -rf $(OUT)
