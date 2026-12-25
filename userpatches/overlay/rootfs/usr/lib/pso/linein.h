/*
 * Reading the agent's commands line by line from stdin without blocking, for programs that also poll().
 * fgets() after poll() loses lines: stdio reads every line that has arrived into its own buffer, poll() then
 * says nothing is waiting, and the rest sit there until the next command comes. This reads the bytes itself.
 */
#ifndef PSO_LINEIN_H
#define PSO_LINEIN_H
#include <string.h>
#include <unistd.h>

typedef struct { char buf[8192]; size_t n; int eof; } LineIn;

/* After poll() said fd 0 is readable: take what is there. Returns 0 at end of input. */
static inline int linein_fill(LineIn *L) {
    if (L->n >= sizeof L->buf - 1) L->n = 0;                  /* a line far too long: dropped */
    ssize_t r = read(0, L->buf + L->n, sizeof L->buf - 1 - L->n);
    if (r <= 0) { L->eof = 1; return 0; }
    L->n += (size_t)r;
    return 1;
}

/* The next complete line (without its newline) into out; 0 when there is none yet. */
static inline int linein_next(LineIn *L, char *out, size_t cap) {
    char *nl = memchr(L->buf, '\n', L->n);
    if (!nl) return 0;
    size_t len = (size_t)(nl - L->buf);
    size_t k = len < cap - 1 ? len : cap - 1;
    memcpy(out, L->buf, k); out[k] = 0;
    memmove(L->buf, nl + 1, L->n - len - 1);
    L->n -= len + 1;
    return 1;
}
#endif
