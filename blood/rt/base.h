/* C library parts that the kernel (host.c) and the programs (user.c) share. Whoever includes this
 * defines `console_putc` first. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }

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

/* ---- formatted output, used only by the runtime's own trap reports ----------------------- */

struct sink { char *buf; size_t cap, len; };
static void put(struct sink *s, char c) {
    if (!s->buf) console_putc(c);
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
int putchar(int c) { console_putc((char)c); return c; }
