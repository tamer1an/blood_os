/* The guest's memory as `vmm.ram.Ram` reaches it. Every address comes from the guest, so every access is checked here:
 * outside the memory reads give ones, as on a real bus, and writes do nothing. Used by the program and by the tests. */
#include <stddef.h>
#include <stdint.h>

static uint8_t *base;
static uint64_t size;
static uint8_t own[1 << 20];

void ram_use(uint64_t at, uint64_t bytes) { base = (uint8_t *)at; size = bytes; }
/* One MiB of zeroes for a test. */
void ram_use_own(void) {
    for (size_t i = 0; i < sizeof own; i++) own[i] = 0;
    base = own;
    size = sizeof own;
}
static int fits(uint64_t at, uint64_t n) { return at <= size && n <= size - at; }
uint8_t ram_fits(uint64_t at, uint64_t n) { return (uint8_t)fits(at, n); }
/* Where the program itself sees the guest's address; only after `ram_fits`. */
uint64_t ram_at(uint64_t at) { return (uint64_t)base + at; }

#define ACCESS(bits) \
    uint##bits##_t ram_r##bits(uint64_t at) { \
        if (!fits(at, bits / 8)) return (uint##bits##_t)-1; \
        return __atomic_load_n((uint##bits##_t *)(base + at), __ATOMIC_ACQUIRE); \
    } \
    void ram_w##bits(uint64_t at, uint##bits##_t v) { \
        if (fits(at, bits / 8)) __atomic_store_n((uint##bits##_t *)(base + at), v, __ATOMIC_RELEASE); \
    }
ACCESS(8)
ACCESS(16)
ACCESS(32)
ACCESS(64)

uint8_t ram_get(uint64_t at, uint8_t *to, size_t n) {
    if (!fits(at, n)) return 0;
    for (size_t i = 0; i < n; i++) to[i] = ((volatile uint8_t *)base)[at + i];
    return 1;
}
uint8_t ram_put(uint64_t at, const uint8_t *from, size_t n) {
    if (!fits(at, n)) return 0;
    for (size_t i = 0; i < n; i++) ((volatile uint8_t *)base)[at + i] = from[i];
    return 1;
}
void ram_fence(void) { __atomic_thread_fence(__ATOMIC_SEQ_CST); }
