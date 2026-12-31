/* Chat enters Blood a second time, with a slice over the model the kernel mapped. That part of the
 * program is linked twice: for any x86-64 CPU and, with every name changed, for one with AVX2. */
#include <cpuid.h>
#include <stddef.h>
#include <stdint.h>

typedef uint64_t session(const uint8_t *image, size_t len, const uint8_t *raw, size_t raw_len,
                         const uint8_t *path, size_t path_len);
session chat_session, fast_chat_session;

#define HAS(word, mask) (((word) & (mask)) == (mask))

/* What clang may use for x86-64-v3, and whether the kernel saves the wide registers. */
static int fast_cpu(void) {
    uint32_t a, b, c, d;
    if (!__get_cpuid(1, &a, &b, &c, &d)
        || !HAS(c, bit_FMA | bit_CMPXCHG16B | bit_MOVBE | bit_POPCNT | bit_OSXSAVE | bit_AVX | bit_F16C))
        return 0;
    uint32_t low, high;
    __asm__ volatile("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    if (!HAS(low, 6u)) return 0;
    if (!__get_cpuid_count(7, 0, &a, &b, &c, &d) || !HAS(b, bit_BMI | bit_AVX2 | bit_BMI2)) return 0;
    return __get_cpuid(0x80000001, &a, &b, &c, &d) && HAS(c, bit_LZCNT);
}

uint64_t chat_on_image(const uint8_t *image, size_t len, const uint8_t *raw, size_t raw_len,
                       const uint8_t *path, size_t path_len) {
    return (fast_cpu() ? fast_chat_session : chat_session)(image, len, raw, raw_len, path, path_len);
}
