/* Host symbols the Blood runtime imports from Linux and its C library, for programs that run on
 * the Blood OS kernel. A program has one thread, no signals and no shared libraries; whatever would
 * need them fails the way POSIX says it may. */
#include <stddef.h>
#include <stdint.h>

/* Every system call goes through one stub in start.S: number, then up to four arguments. */
int64_t sys_call(uint64_t n, uint64_t a, uint64_t b, uint64_t c, uint64_t d);
enum { SYS_READ, SYS_WRITE, SYS_EXIT, SYS_YIELD, SYS_UPTIME, SYS_BRK = 9 };

static void console_putc(char c) { sys_call(SYS_WRITE, 2, (uint64_t)&c, 1, 0); }
#include "base.h"

_Noreturn void _exit(int code) {
    sys_call(SYS_EXIT, (uint64_t)(uint32_t)code, 0, 0, 0);
    for (;;) __asm__ volatile("pause");
}
static _Noreturn void fail(const char *why) {
    static const char lead[] = "user: ";
    sys_call(SYS_WRITE, 2, (uint64_t)lead, sizeof lead - 1, 0);
    sys_call(SYS_WRITE, 2, (uint64_t)why, strlen(why), 0);
    sys_call(SYS_WRITE, 2, (uint64_t) "\n", 1, 0);
    _exit(101);
}

/* ---- heap: blocks carved from the program break ------------------------------------------------ */

/* Large blocks: a list of free ranges ordered by address, first fit, neighbours joined. Small ones:
 * power-of-two lists cut from 64 KiB blocks of the large kind. Every block has a 16-byte header. */
#define HEAP_MAX (32ull << 30)
#define PAGE 4096ull
#define GIVE_BACK (1ull << 20)
#define MIN_SHIFT 5
#define MAX_SHIFT 15
#define CARVE 65536ull
#define CLS_LARGE 0xB100D001ull
#define CLS_ALIGNED 0xB100D002ull
#define CLS_SMALL 0xB100D100ull
#define CLS_FREED 0xB100DEADull
typedef struct block { uint64_t cls; union { uint64_t size; struct block *next; }; } block_t;
typedef struct range { uint64_t size; struct range *next; } range_t;
static uint64_t heap_base, heap_end;
static range_t *ranges;
static block_t *small[MAX_SHIFT + 1];
static uint8_t *carve, *carve_end;

static int heap_grow(uint64_t bytes) {
    if (!heap_base) {
        int64_t at = sys_call(SYS_BRK, 0, 0, 0, 0);
        if (at <= 0) return 0;
        heap_base = heap_end = ((uint64_t)at + 15) & ~15ull;
    }
    if (bytes > HEAP_MAX - (heap_end - heap_base)) return 0;
    uint64_t want = (heap_end + bytes + PAGE - 1) & ~(PAGE - 1);
    if (sys_call(SYS_BRK, want, 0, 0, 0) != (int64_t)want) return 0;
    range_t *fresh = (range_t *)heap_end, **at = &ranges, *last = 0;
    uint64_t size = want - heap_end;
    heap_end = want;
    while (*at) { last = *at; at = &last->next; }
    if (last && (uint8_t *)last + last->size == (uint8_t *)fresh) { last->size += size; return 1; }
    fresh->size = size;
    fresh->next = 0;
    *at = fresh;
    return 1;
}
static void *range_take(uint64_t bytes) {
    for (;;) {
        uint64_t tail = 0;
        for (range_t **at = &ranges; *at; at = &(*at)->next) {
            range_t *r = *at;
            if (r->size < bytes) {
                tail = (uint64_t)r + r->size == heap_end ? r->size : 0;
                continue;
            }
            if (r->size - bytes >= 32) {
                range_t *rest = (range_t *)((uint8_t *)r + bytes);
                rest->size = r->size - bytes;
                rest->next = r->next;
                *at = rest;
            } else {
                bytes = r->size;
                *at = r->next;
            }
            ((block_t *)r)->size = bytes;
            return r;
        }
        if (!heap_grow(bytes - tail)) return 0;
    }
}
static void range_give(void *p, uint64_t bytes) {
    range_t *r = p, **at = &ranges, *before = 0;
    while (*at && *at < r) { before = *at; at = &before->next; }
    r->size = bytes;
    r->next = *at;
    *at = r;
    if (r->next && (uint8_t *)r + r->size == (uint8_t *)r->next) {
        r->size += r->next->size;
        r->next = r->next->next;
    }
    if (before && (uint8_t *)before + before->size == (uint8_t *)r) {
        before->size += r->size;
        before->next = r->next;
        r = before;
    }
    /* Memory at the end of the heap goes back to the system once there is enough of it. */
    if ((uint64_t)r + r->size != heap_end || r->size < GIVE_BACK) return;
    uint64_t keep = ((uint64_t)r + sizeof *r + PAGE - 1) & ~(PAGE - 1);
    if (sys_call(SYS_BRK, keep, 0, 0, 0) != (int64_t)keep) return;
    heap_end = keep;
    r->size = keep - (uint64_t)r;
}

void *malloc(size_t n) {
    if (n > HEAP_MAX) return 0;
    uint64_t want = ((uint64_t)n + sizeof(block_t) + 15) & ~15ull;
    if (want > (1ull << MAX_SHIFT)) {
        block_t *b = range_take(want);
        if (!b) return 0;
        b->cls = CLS_LARGE;
        return b + 1;
    }
    unsigned s = MIN_SHIFT;
    while ((1ull << s) < want) s++;
    block_t *b = small[s];
    if (b) small[s] = b->next;
    else {
        if ((uint64_t)(carve_end - carve) < (1ull << s)) {
            carve = range_take(CARVE);
            carve_end = carve ? carve + CARVE : 0;
        }
        if (!carve) return 0;
        b = (block_t *)carve;
        carve += 1ull << s;
    }
    b->cls = CLS_SMALL + s;
    return b + 1;
}
void free(void *p) {
    if (!p) return;
    block_t *b = (block_t *)p - 1;
    if (b->cls == CLS_ALIGNED) { b->cls = CLS_FREED; free(b->next); return; }
    if (b->cls == CLS_LARGE) { uint64_t size = b->size; b->cls = CLS_FREED; range_give(b, size); return; }
    uint64_t s = b->cls - CLS_SMALL;
    if (s < MIN_SHIFT || s > MAX_SHIFT) fail("free of a corrupted or already freed block");
    b->cls = CLS_FREED;
    b->next = small[s];
    small[s] = b;
}
static uint64_t usable(void *p) {
    block_t *b = (block_t *)p - 1;
    if (b->cls == CLS_LARGE) return b->size - sizeof *b;
    if (b->cls == CLS_ALIGNED) return usable(b->next) - (uint64_t)((uint8_t *)p - (uint8_t *)b->next);
    uint64_t s = b->cls - CLS_SMALL;
    if (s < MIN_SHIFT || s > MAX_SHIFT) fail("resize of a corrupted or freed block");
    return (1ull << s) - sizeof *b;
}
void *calloc(size_t n, size_t each) {
    size_t bytes;
    if (__builtin_mul_overflow(n, each, &bytes)) return 0;
    void *p = malloc(bytes);
    return p ? memset(p, 0, bytes) : 0;
}
void *realloc(void *p, size_t n) {
    if (!p) return malloc(n);
    if (!n) { free(p); return 0; }
    uint64_t have = usable(p);
    if (n <= have && n >= have / 4) return p;
    void *q = malloc(n);
    if (!q) return 0;
    memcpy(q, p, have < n ? have : n);
    free(p);
    return q;
}
int posix_memalign(void **out, size_t align, size_t n) {
    if (align < 8 || align & (align - 1)) return 22;
    if (align <= 16) { *out = malloc(n); return *out ? 0 : 12; }
    if (n > HEAP_MAX || align > HEAP_MAX) return 12;
    uint8_t *raw = malloc(n + align + sizeof(block_t));
    if (!raw) return 12;
    block_t *at = (block_t *)(((uint64_t)raw + sizeof(block_t) + align - 1) & ~(uint64_t)(align - 1));
    at[-1].cls = CLS_ALIGNED;
    at[-1].next = (block_t *)raw;
    *out = at;
    return 0;
}
/* What the program may still take, whatever the machine has. */
uint64_t rt_heap_left(void) { return HEAP_MAX - (heap_end - heap_base); }

/* The commit and minute of this build, from the file `stamp`. */
extern const uint8_t build_stamp[], build_stamp_end[];
uint64_t rt_stamp(uint8_t *out, size_t n) {
    size_t have = (size_t)(build_stamp_end - build_stamp);
    if (have > n) have = n;
    memcpy(out, build_stamp, have);
    return have;
}

/* ---- page mappings: the runtime falls back to malloc when these fail --------------------------- */

static int error_number;
int *__errno_location(void) { return &error_number; }
static int64_t refuse(int e) { error_number = e; return -1; }
void *mmap(void *at, size_t n, int prot, int flags, int fd, int64_t offset) {
    (void)at; (void)n; (void)prot; (void)flags; (void)fd; (void)offset;
    return (void *)refuse(12);
}
int munmap(void *at, size_t n) { (void)at; (void)n; return (int)refuse(22); }
int mprotect(void *at, size_t n, int prot) { (void)at; (void)n; (void)prot; return (int)refuse(22); }
int madvise(void *at, size_t n, int advice) { (void)at; (void)n; (void)advice; return 0; }

/* ---- one thread ---------------------------------------------------------------------------------- */

struct emutls { size_t size, align; void *at; const void *init; };
void *__emutls_get_address(struct emutls *v) {
    if (v->at) return v->at;
    void *p;
    if (posix_memalign(&p, v->align < 16 ? 16 : v->align, v->size)) fail("out of memory");
    if (v->init) memcpy(p, v->init, v->size); else memset(p, 0, v->size);
    return v->at = p;
}
#define KEYS 32
static const void *key_values[KEYS];
static uint32_t keys_used;
int pthread_key_create(uint32_t *key, void (*drop)(void *)) {
    (void)drop; /* the thread ends with the program */
    if (keys_used == KEYS) return 11;
    *key = keys_used++;
    return 0;
}
int pthread_setspecific(uint32_t key, const void *value) {
    if (key >= keys_used) return 22;
    key_values[key] = value;
    return 0;
}
uint64_t pthread_self(void) { return 1; }
int pthread_atfork(void (*a)(void), void (*b)(void), void (*c)(void)) { (void)a; (void)b; (void)c; return 0; }
int sched_yield(void) { sys_call(SYS_YIELD, 0, 0, 0, 0); return 0; }
int getpid(void) { return 1; }
int getppid(void) { return 0; }

/* ---- clock --------------------------------------------------------------------------------------- */

struct timespec { int64_t sec, nsec; };
int clock_gettime(int clock, struct timespec *t) {
    (void)clock;
    uint64_t ms = (uint64_t)sys_call(SYS_UPTIME, 0, 0, 0, 0);
    t->sec = (int64_t)(ms / 1000);
    t->nsec = (int64_t)(ms % 1000 * 1000000);
    return 0;
}
int nanosleep(const struct timespec *want, struct timespec *left) {
    uint64_t until = (uint64_t)sys_call(SYS_UPTIME, 0, 0, 0, 0) + (uint64_t)want->sec * 1000 +
                     (uint64_t)(want->nsec + 999999) / 1000000;
    while ((uint64_t)sys_call(SYS_UPTIME, 0, 0, 0, 0) < until) sys_call(SYS_YIELD, 0, 0, 0, 0);
    if (left) left->sec = left->nsec = 0;
    return 0;
}

/* ---- files, signals and libraries the runtime asks about --------------------------------------- */

static char *no_environment[1];
char **environ = no_environment;
int64_t write(int fd, const void *b, size_t n) {
    int64_t r = sys_call(SYS_WRITE, (uint64_t)fd, (uint64_t)b, n, 0);
    return r < 0 ? refuse((int)-r) : r;
}
int64_t read(int fd, void *b, size_t n) {
    int64_t r = sys_call(SYS_READ, (uint64_t)fd, (uint64_t)b, n, 0);
    return r < 0 ? refuse((int)-r) : r;
}
int open(const char *path, int flags, ...) { (void)path; (void)flags; return (int)refuse(38); }
int close(int fd) { (void)fd; return (int)refuse(9); }
int fcntl(int fd, int what, ...) { (void)fd; (void)what; return (int)refuse(38); }
int fstat(int fd, void *out) { (void)fd; (void)out; return (int)refuse(38); }
int64_t syscall(int64_t n, ...) { (void)n; return refuse(38); }
int getpagesize(void) { return (int)PAGE; }
uint64_t getauxval(uint64_t what) { (void)what; return 0; }
int sigprocmask(int how, const void *set, void *old) { (void)how; (void)set; (void)old; return 0; }
int atexit(void (*f)(void)) { (void)f; return 0; }
int fflush(void *stream) { (void)stream; return 0; }
void *dlsym(void *h, const char *name) { (void)h; (void)name; return 0; }
char *dlerror(void) { return 0; }
int raise(int signal) { (void)signal; _exit(101); }
int dprintf(int fd, const char *f, ...) {
    char text[256];
    struct sink s = { text, sizeof text, 0 };
    va_list ap;
    va_start(ap, f);
    format(&s, f, ap);
    va_end(ap);
    size_t n = s.len < sizeof text ? s.len : sizeof text - 1;
    sys_call(SYS_WRITE, (uint64_t)fd, (uint64_t)text, n, 0);
    return (int)n;
}
int bcmp(const void *a, const void *b, size_t n) { return memcmp(a, b, n); }
void *memchr(const void *s, int c, size_t n) {
    for (const uint8_t *p = s; n--; p++) if (*p == (uint8_t)c) return (void *)p;
    return 0;
}

/* ---- the two rounding functions a baseline CPU has no instruction for ------------------------- */

double trunc(double x) {
    uint64_t bits;
    memcpy(&bits, &x, sizeof bits);
    int whole = (int)(bits >> 52 & 0x7FF) - 1023; /* how many bits of the fraction count whole units */
    if (whole >= 52) return x;
    bits &= whole < 0 ? 1ull << 63 : ~0ull << (52 - whole);
    memcpy(&x, &bits, sizeof x);
    return x;
}
double floor(double x) {
    double t = trunc(x);
    return t > x ? t - 1.0 : t;
}
double ceil(double x) {
    double t = trunc(x);
    return t < x ? t + 1.0 : t;
}

/* ---- 16-bit floats, for a CPU that cannot convert them ------------------------------------------ */

static float as_float(uint32_t bits) { float x; memcpy(&x, &bits, sizeof x); return x; }
static uint32_t as_bits(float x) { uint32_t bits; memcpy(&bits, &x, sizeof bits); return bits; }

float __extendhfsf2(_Float16 x) {
    uint16_t half;
    memcpy(&half, &x, sizeof half);
    uint32_t sign = (uint32_t)(half & 0x8000) << 16, rest = half & 0x7FFF;
    if (rest >= 0x7C00) return as_float(sign | 0x7F800000 | (rest & 0x3FF) << 13 | (rest > 0x7C00) << 22);
    if (rest < 0x400) return as_float(sign | as_bits((float)rest * 0x1p-24f));
    return as_float(sign | ((rest << 13) + (112u << 23)));
}

/* To the nearest one, halves to the even one. */
_Float16 __truncsfhf2(float x) {
    uint32_t bits = as_bits(x), sign = bits >> 16 & 0x8000, rest = bits & 0x7FFFFFFF, half;
    if (rest > 0x7F800000) half = 0x7E00 | (rest >> 13 & 0x3FF);
    else if (rest >= 0x477FF000) half = 0x7C00;
    /* The sum has the precision of the smallest halves, so adding rounds. */
    else if (rest < 0x38800000) half = as_bits(as_float(rest) + 0.5f) - as_bits(0.5f);
    else half = (rest - (112u << 23) + 0xFFF + (rest >> 13 & 1)) >> 13;
    uint16_t out = (uint16_t)(sign | half);
    _Float16 y;
    memcpy(&y, &out, sizeof y);
    return y;
}

/* ---- memory that Blood code reaches by address -------------------------------------------------- */

/* What the CPU says about itself, and its time stamp counter. Any program may ask. */
void sys_cpuid(uint32_t leaf, uint32_t sub, uint32_t *out, size_t n) {
    uint32_t a = leaf, b, c = sub, d;
    __asm__ volatile("cpuid" : "+a"(a), "=b"(b), "+c"(c), "=d"(d));
    if (n >= 4) out[0] = a, out[1] = b, out[2] = c, out[3] = d;
}
uint64_t sys_rdtsc(void) {
    uint32_t low, high;
    __asm__ volatile("rdtsc" : "=a"(low), "=d"(high));
    return (uint64_t)high << 32 | low;
}

void mem_poke(uint64_t at, uint8_t v) { *(volatile uint8_t *)at = v; }

/* ---- start ----------------------------------------------------------------------------------------- */

int32_t blood_last_trap_code(void);
const char *blood_last_trap_msg(void);
/* The copy of the runtime that comes with the AVX2 half of chat; other programs have none. */
__attribute__((weak)) int32_t fast_last_trap_code(void);
__attribute__((weak)) const char *fast_last_trap_msg(void);
uint64_t user_main(void);
_Noreturn void rt_start(void) {
    uint64_t code = user_main();
    const char *trap = 0;
    if (blood_last_trap_code()) trap = blood_last_trap_msg();
    else if (fast_last_trap_code && fast_last_trap_code()) trap = fast_last_trap_msg();
    if (trap) {
        static const char lead[] = "user program panicked\n";
        sys_call(SYS_WRITE, 2, (uint64_t)lead, sizeof lead - 1, 0);
        fail(trap);
    }
    _exit((int)code);
}
