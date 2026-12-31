/* Host symbols the Blood runtime imports from Windows and its C library, for a machine that has
 * neither. Anything a kernel cannot honour halts with a message; it never reports false success. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

uint8_t hw_inb(uint16_t port);
void hw_outb(uint16_t port, uint8_t value);
int _fltused = 0;

/* ---- serial output and halt -------------------------------------------------------------- */

static void serial_putc(char c) {
    /* Bounded: a machine without a UART reads 0xFF or 0 forever. */
    for (int spin = 0; spin < 100000 && !(hw_inb(0x3FD) & 0x20); spin++) {}
    hw_outb(0x3F8, (uint8_t)c);
}
static void serial_write(const char *s, size_t n) { while (n--) serial_putc(*s++); }
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
static void serial_puts(const char *s) { serial_write(s, strlen(s)); }

_Noreturn void rt_halt(const char *why) {
    serial_puts("\n[rt] halted: ");
    serial_puts(why);
    serial_puts("\n");
    for (;;) __asm__ volatile("cli; hlt");
}

/* ---- memory primitives --------------------------------------------------------------------- */

void *memcpy(void *restrict d, const void *restrict s, size_t n) {
    void *r = d;
    __asm__ volatile("rep movsb" : "+D"(d), "+S"(s), "+c"(n) : : "memory");
    return r;
}
void *memset(void *d, int c, size_t n) {
    void *r = d;
    __asm__ volatile("rep stosb" : "+D"(d), "+c"(n) : "a"(c) : "memory");
    return r;
}
void *memmove(void *d, const void *s, size_t n) {
    if ((uintptr_t)d - (uintptr_t)s >= n) return memcpy(d, s, n);
    uint8_t *a = (uint8_t *)d + n;
    const uint8_t *b = (const uint8_t *)s + n;
    while (n--) *--a = *--b;
    return d;
}
int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *x = a, *y = b;
    for (; n--; x++, y++) if (*x != *y) return *x - *y;
    return 0;
}

/* ---- interrupt-safe spin lock ---------------------------------------------------------------- */

typedef struct { volatile int held; } lock_t;
static uint64_t lock_take(lock_t *l) {
    uint64_t flags;
    __asm__ volatile("pushfq; popq %0; cli" : "=r"(flags) : : "memory");
    while (__atomic_exchange_n(&l->held, 1, __ATOMIC_ACQUIRE)) __asm__ volatile("pause");
    return flags;
}
static void lock_give(lock_t *l, uint64_t flags) {
    __atomic_store_n(&l->held, 0, __ATOMIC_RELEASE);
    if (flags & 0x200) __asm__ volatile("sti");
}

/* ---- page source: 64 KiB granules over one region handed over by rt_heap_init ------------- */

#define GRANULE 65536ull
#define MAX_GRANULES 16384u /* 1 GiB */
static uint8_t *pages_base;
static uint32_t pages_count, pages_used, pages_peak;
static uint32_t run_len[MAX_GRANULES]; /* length at the first granule of a run, 0 elsewhere */
static uint8_t taken[MAX_GRANULES];
static lock_t pages_lock;

void rt_heap_init(uint64_t base, uint64_t bytes) {
    uint64_t start = (base + GRANULE - 1) & ~(GRANULE - 1);
    if (bytes < start - base + GRANULE) rt_halt("kernel heap region is too small");
    uint64_t count = (bytes - (start - base)) / GRANULE;
    pages_base = (uint8_t *)start;
    pages_count = count > MAX_GRANULES ? MAX_GRANULES : (uint32_t)count;
}
uint64_t hw_heap_used(void) { return pages_used * GRANULE; }
uint64_t hw_heap_peak(void) { return pages_peak * GRANULE; }
uint64_t hw_heap_size(void) { return pages_count * GRANULE; }

static void *pages_alloc(uint64_t bytes) {
    if (!bytes || bytes > pages_count * GRANULE) return 0;
    uint32_t need = (uint32_t)((bytes + GRANULE - 1) / GRANULE), run = 0;
    void *out = 0;
    uint64_t f = lock_take(&pages_lock);
    for (uint32_t i = 0; i < pages_count; i++) {
        run = taken[i] ? 0 : run + 1;
        if (run < need) continue;
        uint32_t first = i + 1 - need;
        for (uint32_t k = first; k <= i; k++) taken[k] = 1;
        run_len[first] = need;
        pages_used += need;
        if (pages_used > pages_peak) pages_peak = pages_used;
        out = pages_base + first * GRANULE;
        break;
    }
    lock_give(&pages_lock, f);
    return out;
}
static void pages_free(void *p) {
    uint64_t off = (uint64_t)((uint8_t *)p - pages_base);
    if ((uint8_t *)p < pages_base || off % GRANULE || off / GRANULE >= pages_count)
        rt_halt("free of an address the page source does not own");
    uint32_t first = (uint32_t)(off / GRANULE);
    uint64_t f = lock_take(&pages_lock);
    uint32_t n = run_len[first];
    run_len[first] = 0;
    for (uint32_t k = 0; k < n; k++) taken[first + k] = 0;
    pages_used -= n;
    lock_give(&pages_lock, f);
    if (!n) rt_halt("double free in the page source");
}

#define MEM_COMMIT 0x1000u
#define MEM_RESERVE 0x2000u
#define MEM_RELEASE 0x8000u
void *VirtualAlloc(void *addr, uint64_t bytes, uint32_t type, uint32_t protect) {
    (void)protect;
    if (addr) return (type & MEM_COMMIT) ? addr : 0; /* commit inside a reservation */
    if (!(type & (MEM_RESERVE | MEM_COMMIT))) return 0;
    void *p = pages_alloc(bytes);
    if (p) memset(p, 0, bytes); /* Windows promises zeroed pages */
    return p;
}
int VirtualFree(void *addr, uint64_t bytes, uint32_t type) {
    (void)bytes;
    if (type & MEM_RELEASE) pages_free(addr);
    return 1; /* decommit keeps the memory: a reservation is always backed here */
}

/* ---- malloc family: power-of-two free lists; large blocks go to the page source ----------- */

typedef struct block { uint64_t cls; struct block *next; } block_t; /* 16-byte header */
#define MIN_SHIFT 5
#define MAX_SHIFT 15
#define CLS_LARGE 0xB100D001ull
#define CLS_SMALL 0xB100D100ull
#define CLS_FREED 0xB100DEADull
static block_t *free_list[MAX_SHIFT + 1];
static uint8_t *carve, *carve_end;
static lock_t heap_lock;

void *malloc(size_t n) {
    if (n > (1ull << 40)) return 0;
    uint64_t want = n + sizeof(block_t);
    if (want > (1ull << MAX_SHIFT)) {
        block_t *b = pages_alloc(want);
        if (!b) return 0;
        b->cls = CLS_LARGE;
        return b + 1;
    }
    unsigned s = MIN_SHIFT;
    while ((1ull << s) < want) s++;
    uint64_t f = lock_take(&heap_lock);
    block_t *b = free_list[s];
    if (b) free_list[s] = b->next;
    else {
        if ((uint64_t)(carve_end - carve) < (1ull << s)) {
            carve = pages_alloc(GRANULE);
            carve_end = carve ? carve + GRANULE : 0;
        }
        if (carve) { b = (block_t *)carve; carve += 1ull << s; }
    }
    lock_give(&heap_lock, f);
    if (!b) return 0;
    b->cls = CLS_SMALL + s;
    return b + 1;
}
void free(void *p) {
    if (!p) return;
    block_t *b = (block_t *)p - 1;
    if (b->cls == CLS_LARGE) { b->cls = CLS_FREED; pages_free(b); return; }
    uint64_t s = b->cls - CLS_SMALL;
    if (s < MIN_SHIFT || s > MAX_SHIFT) rt_halt("free of a corrupted or already freed block");
    uint64_t f = lock_take(&heap_lock);
    b->cls = CLS_FREED;
    b->next = free_list[s];
    free_list[s] = b;
    lock_give(&heap_lock, f);
}
/* The pointer malloc returned is stored just below the aligned one. */
void *_aligned_malloc(size_t n, size_t align) {
    if (align < 16) align = 16;
    if (align & (align - 1) || n > (1ull << 40)) return 0;
    uint8_t *raw = malloc(n + align + sizeof(void *));
    if (!raw) return 0;
    uint64_t at = ((uint64_t)raw + sizeof(void *) + align - 1) & ~(uint64_t)(align - 1);
    ((void **)at)[-1] = raw;
    return (void *)at;
}
void _aligned_free(void *p) { if (p) free(((void **)p)[-1]); }

/* ---- thread-local storage: one table per execution context ------------------------------- */

#define MAX_TLS_VARS 256
#define MAX_CONTEXTS 64
struct emutls { size_t size, align; uint64_t index; const void *init; };
static void *tls_table[MAX_CONTEXTS][MAX_TLS_VARS];
static uint64_t tls_vars;
static lock_t tls_lock;
/* One context per CPU for ordinary kernel code and one for handlers that interrupted kernel code,
 * so a handler never sees half-updated runtime state. Before the per-CPU pages exist: context 0. */
static int percpu_ready;
uint64_t hw_percpu_get(uint64_t offset);
void hw_percpu_start(void) { percpu_ready = 1; }
uint64_t hw_cpu(void) {
    uint64_t cpu = percpu_ready ? hw_percpu_get(64) : 0;
    return cpu < MAX_CONTEXTS / 2 ? cpu : 0;
}
static uint32_t current_context(void) {
    if (!percpu_ready) return 0;
    return (uint32_t)hw_cpu() + (hw_percpu_get(96) ? MAX_CONTEXTS / 2 : 0);
}

void *__emutls_get_address(struct emutls *v) {
    uint32_t c = current_context();
    if (c >= MAX_CONTEXTS) rt_halt("execution context out of range");
    uint64_t i = __atomic_load_n(&v->index, __ATOMIC_ACQUIRE);
    if (!i) {
        uint64_t f = lock_take(&tls_lock);
        if (!v->index) __atomic_store_n(&v->index, ++tls_vars, __ATOMIC_RELEASE);
        i = v->index;
        lock_give(&tls_lock, f);
        if (i >= MAX_TLS_VARS) rt_halt("too many thread-local variables");
    }
    void *p = tls_table[c][i];
    if (!p) {
        p = _aligned_malloc(v->size, v->align);
        if (!p) rt_halt("out of memory for thread-local storage");
        if (v->init) memcpy(p, v->init, v->size); else memset(p, 0, v->size);
        tls_table[c][i] = p;
    }
    return p;
}

/* ---- formatted output, used only by the runtime's own trap reports ----------------------- */

struct sink { char *buf; size_t cap, len; };
static void put(struct sink *s, char c) {
    if (!s->buf) serial_putc(c);
    else if (s->len + 1 < s->cap) s->buf[s->len] = c;
    s->len++;
}
static void put_num(struct sink *s, uint64_t v, unsigned base, int neg, int width, char pad) {
    char t[24];
    int n = 0;
    do { t[n++] = "0123456789abcdef"[v % base]; v /= base; } while (v);
    if (neg) t[n++] = '-';
    for (int k = n; k < width; k++) put(s, pad);
    while (n) put(s, t[--n]);
}
static void format(struct sink *s, const char *f, va_list ap) {
    for (; *f; f++) {
        if (*f != '%') { put(s, *f); continue; }
        f++;
        char pad = ' ';
        int width = 0, prec = -1, wide = 0;
        if (*f == '0') { pad = '0'; f++; }
        while (*f >= '0' && *f <= '9') width = width * 10 + *f++ - '0';
        if (*f == '.') {
            f++; prec = 0;
            if (*f == '*') { prec = va_arg(ap, int); f++; }
            else while (*f >= '0' && *f <= '9') prec = prec * 10 + *f++ - '0';
        }
        while (*f == 'l' || *f == 'z' || *f == 'h') { if (*f != 'h') wide++; f++; }
        if (f[0] == 'I' && f[1] == '6' && f[2] == '4') { wide = 2; f += 3; }
        switch (*f) {
        case 's': {
            const char *t = va_arg(ap, const char *);
            if (!t) t = "(null)";
            for (int k = 0; (prec < 0 || k < prec) && t[k]; k++) put(s, t[k]);
            break;
        }
        case 'c': put(s, (char)va_arg(ap, int)); break;
        case 'd': case 'i': {
            int64_t v = wide ? va_arg(ap, int64_t) : va_arg(ap, int32_t);
            put_num(s, v < 0 ? 0 - (uint64_t)v : (uint64_t)v, 10, v < 0, width, pad);
            break;
        }
        case 'u': put_num(s, wide ? va_arg(ap, uint64_t) : va_arg(ap, uint32_t), 10, 0, width, pad); break;
        case 'x': put_num(s, wide ? va_arg(ap, uint64_t) : va_arg(ap, uint32_t), 16, 0, width, pad); break;
        case 'p': put_num(s, va_arg(ap, uint64_t), 16, 0, 16, '0'); break;
        case 0: return;
        default: put(s, *f);
        }
    }
}
int snprintf(char *b, size_t n, const char *f, ...) {
    char none;
    struct sink s = { n ? b : &none, n, 0 };
    va_list ap;
    va_start(ap, f);
    format(&s, f, ap);
    va_end(ap);
    if (n) b[s.len < n ? s.len : n - 1] = 0;
    return (int)s.len;
}
int printf(const char *f, ...) {
    struct sink s = { 0, 0, 0 };
    va_list ap;
    va_start(ap, f);
    format(&s, f, ap);
    va_end(ap);
    return (int)s.len;
}
int putchar(int c) { serial_putc((char)c); return c; }
int fflush(void *stream) { (void)stream; return 0; }
void *GetStdHandle(uint32_t which) { return (void *)(uint64_t)which; }
int WriteFile(void *h, const void *b, uint32_t n, uint32_t *written, void *overlapped) {
    (void)h; (void)overlapped;
    serial_write(b, n);
    if (written) *written = n;
    return 1;
}

/* ---- queries with an honest answer on bare metal ------------------------------------------- */

static uint32_t last_error[MAX_CONTEXTS];
uint32_t GetLastError(void) { return last_error[current_context()]; }
void SetLastError(uint32_t e) { last_error[current_context()] = e; }
uint32_t FlsAlloc(void *dtor) { (void)dtor; return 1; } /* contexts never exit */
int FlsSetValue(uint32_t slot, void *v) { (void)slot; (void)v; return 1; }
void *GetCurrentProcess(void) { return (void *)-1; }
void GetCurrentThreadStackLimits(uint64_t *low, uint64_t *high) {
    uint64_t here = (uint64_t)__builtin_frame_address(0);
    *low = here > 65536 ? here - 65536 : 0;
    *high = here + 4096;
}
int SetThreadStackGuarantee(uint32_t *bytes) { *bytes = 0; return 1; }
struct sysinfo { uint32_t arch, page; void *lo, *hi; uint64_t mask; uint32_t cpus, type, gran, lvl; };
void GetSystemInfo(struct sysinfo *i) {
    memset(i, 0, sizeof *i);
    i->arch = 9; i->page = 4096; i->hi = (void *)0x7FFFFFFEFFFFull;
    i->mask = 1; i->cpus = 1; i->gran = GRANULE;
}
uint16_t RtlCaptureStackBackTrace(uint32_t a, uint32_t b, void **c, uint32_t *d) {
    (void)a; (void)b; (void)c; (void)d; return 0; /* no unwind tables are registered */
}
void *RtlLookupFunctionEntry(uint64_t pc, uint64_t *base, void *h) { (void)pc; (void)base; (void)h; return 0; }
int GetModuleHandleExA(uint32_t f, const char *n, void **out) { (void)f; (void)n; *out = 0; return 0; }
uint32_t GetModuleFileNameA(void *m, char *b, uint32_t n) { (void)m; if (n) *b = 0; return 0; }
static uint16_t no_args_w[1];
uint16_t *GetCommandLineW(void) { return no_args_w; }
static char *no_args[1];
static char **no_args_at = no_args;
char ***__p___argv(void) { return &no_args_at; }
char ***__p__environ(void) { return &no_args_at; }

/* ---- calls a kernel must never reach --------------------------------------------------------- */

_Noreturn void _exit(int c) { (void)c; rt_halt("the runtime called _exit"); }
int TerminateProcess(void *p, uint32_t c) { (void)p; (void)c; rt_halt("the runtime terminated the process"); }
int WaitOnAddress(void *a, void *b, size_t n, uint32_t ms) {
    (void)a; (void)b; (void)n; (void)ms;
    __asm__ volatile("pause"); /* spurious wakes are allowed; the caller re-checks */
    return 1;
}
void WakeByAddressAll(void *a) { (void)a; }
int QueryPerformanceCounter(int64_t *v) { (void)v; rt_halt("std clock used in the kernel"); }
int QueryPerformanceFrequency(int64_t *v) { (void)v; rt_halt("std clock used in the kernel"); }
void GetSystemTimePreciseAsFileTime(void *t) { (void)t; rt_halt("std clock used in the kernel"); }

/* ---- kernel slots: the mutable globals Blood code reaches through the hw package ----------- */

#define SLOTS 65536
static uint64_t slots[SLOTS];
static uint64_t slots_used = 4096; /* the first ones belong to hw constants, see tools/slots.py */
static void slot_check(uint64_t i) { if (i >= SLOTS) rt_halt("kernel slot out of range"); }
uint64_t hw_slot_get(uint64_t i) { slot_check(i); return __atomic_load_n(&slots[i], __ATOMIC_SEQ_CST); }
void hw_slot_set(uint64_t i, uint64_t v) { slot_check(i); __atomic_store_n(&slots[i], v, __ATOMIC_SEQ_CST); }
uint64_t hw_slot_swap(uint64_t i, uint64_t v) { slot_check(i); return __atomic_exchange_n(&slots[i], v, __ATOMIC_SEQ_CST); }
uint64_t hw_slot_cas(uint64_t i, uint64_t old, uint64_t v) {
    slot_check(i);
    __atomic_compare_exchange_n(&slots[i], &old, v, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    return old;
}
uint64_t hw_slot_new(uint64_t n) {
    uint64_t first = __atomic_fetch_add(&slots_used, n, __ATOMIC_SEQ_CST);
    if (n > SLOTS || first > SLOTS - n) rt_halt("out of kernel slots");
    return first;
}
void hw_mem_get(uint64_t from, uint8_t *to, size_t n) { memcpy(to, (const void *)from, n); }
void hw_mem_put(uint64_t to, const uint8_t *from, size_t n) { memcpy((void *)to, from, n); }
void hw_mem_copy(uint64_t to, uint64_t from, uint64_t n) { memmove((void *)to, (const void *)from, n); }
void hw_mem_fill(uint64_t to, uint8_t v, uint64_t n) { memset((void *)to, v, n); }

uint64_t hw_dma_alloc(uint64_t n, uint64_t align) {
    void *p = _aligned_malloc(n, align);
    if (p) memset(p, 0, n);
    return (uint64_t)p;
}
void hw_dma_free(uint64_t a) { _aligned_free((void *)a); }

/* ---- entry code addresses and the calls from it into Blood ---------------------------------------- */

extern uint8_t entry_start[], entry_end[], vector_stubs[], syscall_entry[], ap_enter[];
extern uint8_t ap_real_start[], ap_real_end[], ap_protected_start[], ap_protected_end[], ap_long_start[], ap_long_end[];
/* Start and end of every file `assets.S` carries, from number 16 on. */
#define ASSETS_FROM 16
extern const uint64_t asset_table[], assets_len;
uint64_t hw_symbol(uint64_t which) {
    uint8_t *at[] = {entry_start, entry_end, vector_stubs, syscall_entry, ap_enter, ap_real_start, ap_real_end,
                     ap_protected_start, ap_protected_end, ap_long_start, ap_long_end};
    if (which >= ASSETS_FROM && which - ASSETS_FROM < assets_len) return asset_table[which - ASSETS_FROM];
    if (which >= sizeof at / sizeof *at) rt_halt("unknown entry symbol");
    return (uint64_t)at[which];
}

int32_t blood_last_trap_code(void);
const char *blood_last_trap_msg(void);
uint64_t interrupt_main(uint64_t frame, uint64_t fpu);
void ap_main(uint64_t cpu);
void panic_main(const uint8_t *message, uint64_t len);

/* Ends the machine's work after a trap in Blood code, or because `why` already says it all. The
 * first CPU to get here draws the panic screen; a second trap on the way there only halts. */
static _Noreturn void stop(const char *where) {
    static int stopping;
    static char text[512];
    __asm__ volatile("cli");
    const char *why = blood_last_trap_code() ? blood_last_trap_msg() : "it returned";
    if (!__atomic_exchange_n(&stopping, 1, __ATOMIC_SEQ_CST)) {
        int n = snprintf(text, sizeof text, "%s: %s", where, why);
        panic_main((const uint8_t *)text, n < (int)sizeof text ? (uint64_t)n : sizeof text - 1);
    }
    rt_halt(where);
}
uint64_t rt_interrupt(uint64_t frame, uint64_t fpu) {
    uint64_t r = interrupt_main(frame, fpu);
    if (blood_last_trap_code()) stop("an interrupt handler trapped");
    return r;
}
_Noreturn void rt_ap_main(uint64_t cpu) {
    ap_main(cpu);
    stop("an application processor stopped");
}

void hw_fill32(uint64_t to, uint32_t v, uint64_t n) {
    __asm__ volatile("rep stosl" : "+D"(to), "+c"(n) : "a"(v) : "memory");
}
void hw_trap(void) { __asm__ volatile("int3"); }
typedef uint64_t (*efi_fn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
uint64_t hw_efi_call(uint64_t function, const uint64_t *a, uint64_t n) {
    uint64_t v[10] = {0};
    if (n > 10) rt_halt("too many firmware call arguments");
    for (uint64_t i = 0; i < n; i++) v[i] = a[i];
    return ((efi_fn)function)(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9]);
}

/* ---- UEFI entry --------------------------------------------------------------------------------- */

typedef uint64_t (*alloc_pages_fn)(uint32_t type, uint32_t kind, uint64_t pages, uint64_t *addr);
uint64_t kernel_main(uint64_t image, uint64_t systab);
uint64_t rt_call_on(uint64_t stack_top, uint64_t image, uint64_t systab, uint64_t (*f)(uint64_t, uint64_t));

#define KERNEL_STACK_BYTES (1ull << 20)
uint64_t efi_main(uint64_t image, uint64_t systab) {
    uint64_t boot_services = *(uint64_t *)(systab + 96);
    alloc_pages_fn allocate = *(alloc_pages_fn *)(boot_services + 40);
    /* AllocateMaxAddress, EfiLoaderData: survives ExitBootServices and lies where every device can
     * reach it, because the heap also holds what the drivers share with their controllers. */
    for (uint64_t bytes = 64ull << 20; bytes >= 8ull << 20; bytes /= 2) {
        uint64_t base = 0xFFFFFFFFull;
        if (allocate(1, 2, (bytes + KERNEL_STACK_BYTES) / 4096, &base)) continue;
        rt_heap_init(base + KERNEL_STACK_BYTES, bytes);
        uint64_t status = rt_call_on(base + KERNEL_STACK_BYTES, image, systab, kernel_main);
        if (blood_last_trap_code()) stop("the kernel trapped");
        return status;
    }
    rt_halt("no memory for the kernel heap");
}
