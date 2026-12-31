/* Stand-in for blood/rt when tests run on a normal machine: slots and memory are real, ports and
 * privileged instructions do nothing. */
#include <stdint.h>
#include <string.h>
#include <x86intrin.h>

#define SLOTS 65536
static uint64_t slots[SLOTS];
static uint64_t used = 4096;

uint64_t hw_slot_get(uint64_t i) { return __atomic_load_n(&slots[i], __ATOMIC_SEQ_CST); }
void hw_slot_set(uint64_t i, uint64_t v) { __atomic_store_n(&slots[i], v, __ATOMIC_SEQ_CST); }
uint64_t hw_slot_swap(uint64_t i, uint64_t v) { return __atomic_exchange_n(&slots[i], v, __ATOMIC_SEQ_CST); }
uint64_t hw_slot_cas(uint64_t i, uint64_t old, uint64_t v) {
    __atomic_compare_exchange_n(&slots[i], &old, v, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    return old;
}
uint64_t hw_slot_new(uint64_t n) {
    uint64_t first = __atomic_fetch_add(&used, n, __ATOMIC_SEQ_CST);
    if (first + n > SLOTS) __builtin_trap();
    return first;
}

uint8_t hw_mmio_r8(uint64_t a) { return *(volatile uint8_t *)a; }
uint16_t hw_mmio_r16(uint64_t a) { return *(volatile uint16_t *)a; }
uint32_t hw_mmio_r32(uint64_t a) { return *(volatile uint32_t *)a; }
uint64_t hw_mmio_r64(uint64_t a) { return *(volatile uint64_t *)a; }
void hw_mmio_w8(uint64_t a, uint8_t v) { *(volatile uint8_t *)a = v; }
void hw_mmio_w16(uint64_t a, uint16_t v) { *(volatile uint16_t *)a = v; }
void hw_mmio_w32(uint64_t a, uint32_t v) { *(volatile uint32_t *)a = v; }
void hw_mmio_w64(uint64_t a, uint64_t v) { *(volatile uint64_t *)a = v; }
void hw_mem_get(uint64_t from, uint8_t *to, size_t n) { if (n) memcpy(to, (void *)from, n); }
void hw_mem_put(uint64_t to, const uint8_t *from, size_t n) { if (n) memcpy((void *)to, from, n); }
void hw_mem_copy(uint64_t to, uint64_t from, uint64_t n) { if (n) memmove((void *)to, (void *)from, n); }
void hw_mem_fill(uint64_t to, uint8_t v, uint64_t n) { if (n) memset((void *)to, v, n); }

void hw_outw(uint16_t p, uint16_t v) { (void)p; (void)v; }
void hw_outl(uint16_t p, uint32_t v) { (void)p; (void)v; }
/* The clock chip stands at 2026-01-02 03:04:05, binary, 24 h; every other port reads as empty. */
static uint8_t clock_reg;
void hw_outb(uint16_t p, uint8_t v) { if (p == 0x70) clock_reg = v & 0x7F; }
uint8_t hw_inb(uint16_t p) {
    static const uint8_t clock[] = {[0] = 5, [2] = 4, [4] = 3, [7] = 2, [8] = 1, [9] = 26, [0x0A] = 0x26, [0x0B] = 0x06, [0x32] = 20};
    if (p == 0x71) return clock_reg < sizeof clock ? clock[clock_reg] : 0;
    return 0xFF;
}
uint16_t hw_inw(uint16_t p) { (void)p; return 0xFFFF; }
uint32_t hw_inl(uint16_t p) { (void)p; return 0xFFFFFFFF; }
void hw_insw(uint16_t p, uint8_t *b, size_t n) { (void)p; memset(b, 0xFF, n); }
void hw_outsw(uint16_t p, const uint8_t *b, size_t n) { (void)p; (void)b; (void)n; }

void hw_pause(void) {}
void hw_mfence(void) { __atomic_thread_fence(__ATOMIC_SEQ_CST); }
void hw_cli(void) {}
void hw_sti(void) {}
void hw_hlt(void) {}
void hw_sti_hlt(void) {}
uint64_t hw_rflags(void) { return 0; }
uint64_t hw_rdtsc(void) { return __rdtsc(); }
uint64_t hw_random(void) { return 0; }
uint64_t hw_rdmsr(uint32_t r) { (void)r; return 0; }
void hw_wrmsr(uint32_t r, uint64_t v) { (void)r; (void)v; }
void hw_cpuid(uint32_t a, uint32_t c, uint32_t *out, size_t n) { (void)a; (void)c; memset(out, 0, n * 4); }
uint64_t hw_read_cr0(void) { return 0; }
void hw_write_cr0(uint64_t v) { (void)v; }
uint64_t hw_read_cr2(void) { return 0; }
uint64_t hw_read_cr3(void) { return 0; }
void hw_write_cr3(uint64_t v) { (void)v; }
uint64_t hw_read_cr4(void) { return 0; }
void hw_write_cr4(uint64_t v) { (void)v; }
void hw_invlpg(uint64_t a) { (void)a; }
void hw_clflush(uint64_t a) { (void)a; }
