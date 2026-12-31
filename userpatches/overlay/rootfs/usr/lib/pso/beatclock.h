/*
 * One beat for the pedal's players. The metronome (pso-click), the band (pso-jam) and the looper (pso-looper) each say
 * where their "one" is, in JACK's frame time (the same number in every client, each cycle), so one that starts while
 * another plays joins it: the band comes in on the metronome's one, a loop starts and ends on the band's bar.
 *
 * A page of shared memory with a slot for each player, written by its audio thread once a cycle and read by the others'
 * audio threads: no locks (a sequence number around each write; a reader that meets one keeps what it had). A slot no
 * one has written for half a second is dead: its player stopped, crashed, or JACK restarted.
 *
 * Who follows whom: a player looks for a clock when it starts, and only then. Whoever was playing first leads, so two
 * can never follow each other.
 */
#ifndef PSO_BEATCLOCK_H
#define PSO_BEATCLOCK_H
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

enum { CK_LOOP, CK_BAND, CK_CLICK, CK_N };       /* the slots, in the order a starting player prefers them */

typedef struct {
    uint32_t seq;
    uint32_t one;           /* the frame of a bar's first beat (wraps, as JACK's frame time does) */
    double period;          /* frames per beat; 0: not playing */
    int32_t beats;          /* in a bar */
    int32_t steady;         /* keeps its own time (0: the band, following the player's) */
    uint32_t at;            /* the cycle it was written in */
    uint32_t pad[8];
} CkSlot;

typedef struct { CkSlot s[CK_N]; } CkPage;

/* a clock as read: where in its bar a frame falls */
typedef struct { int from; double period; int beats, steady; uint32_t one; } Clock;

/* The page (made by whoever comes first); NULL when it can't be had: every player then keeps its own time. */
static inline CkPage *ck_open(void) {
    const char *path = getenv("PSO_CLOCK") ? getenv("PSO_CLOCK") : "/dev/shm/pso-clock";
    int fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (fd < 0) return NULL;
    void *p = MAP_FAILED;
    if (!ftruncate(fd, sizeof(CkPage))) p = mmap(NULL, sizeof(CkPage), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    return p == MAP_FAILED ? NULL : (CkPage *)p;
}

/* `now`: this cycle's frame time (jack_last_frame_time). period 0: stopped. */
static inline void ck_put(CkPage *p, int slot, uint32_t now, uint32_t one, double period, int beats, int steady) {
    if (!p) return;
    CkSlot *s = &p->s[slot];
    uint32_t q = __atomic_load_n(&s->seq, __ATOMIC_RELAXED) | 1u;       /* odd: being written */
    __atomic_store_n(&s->seq, q, __ATOMIC_RELAXED);
    __atomic_thread_fence(__ATOMIC_RELEASE);
    s->one = one; s->period = period; s->beats = beats; s->steady = steady; s->at = now;
    __atomic_store_n(&s->seq, q + 1u, __ATOMIC_RELEASE);
}

/* One player's clock; 0 when it isn't playing. fs: the sample rate. */
static inline int ck_get(const CkPage *p, int slot, uint32_t now, float fs, Clock *c) {
    if (!p) return 0;
    const CkSlot *s = &p->s[slot];
    for (int k = 0; k < 4; k++) {
        uint32_t q = __atomic_load_n(&s->seq, __ATOMIC_ACQUIRE);
        if (q & 1u) continue;
        Clock x = { slot, s->period, s->beats, s->steady, s->one };
        uint32_t at = s->at;
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if (__atomic_load_n(&s->seq, __ATOMIC_RELAXED) != q) continue;
        int32_t age = (int32_t)(now - at);
        if (!(x.period > fs * 0.1 && x.period < fs * 4) || x.beats < 1 || x.beats > 16 || age < 0 || age > (int32_t)(fs / 2)) return 0;
        *c = x;
        return 1;
    }
    return 0;
}

/* beats since the clock's one at this frame, within its bar: 0 .. beats */
static inline double ck_beat(const Clock *c, uint32_t frame) {
    double b = fmod((int32_t)(frame - c->one) / c->period, c->beats);
    return b < 0 ? b + c->beats : b;
}

/* frames from this one to the clock's next one (0 when this is it) */
static inline double ck_to_one(const Clock *c, uint32_t frame) {
    double b = ck_beat(c, frame), left = b < 1e-6 ? 0 : (c->beats - b) * c->period;
    return left < 0.5 ? 0 : left;
}
#endif
