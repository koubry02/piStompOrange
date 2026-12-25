/*
 * Looper core for piStompOrange: pso-looper.c runs it in JACK, scripts/looper-test tests it offline.
 *
 * Three tracks, stereo. Track 1 sets the loop; tracks 2 and 3 are rounded to whole multiples of it, so all
 * three stay in time. Every recording and overdub is a layer of its own, so undo and redo go back through
 * every overdub (as many as memory holds), and an overdub can let the older layers fade (decay, as tape loops
 * do). A layer may be shorter than its track (after Multiply): it repeats within it.
 *
 * Per track: EMPTY, ARMED (waits for the first note), RECORDING, PLAYING, OVERDUBBING, STOPPED, COUNTING (a bar of
 * clicks before the first loop records, with a tempo set and count-in on; pressing again stops it).
 * One-button use (a footswitch):
 *   EMPTY: record (or arm, with auto-record on). ARMED: record now. RECORDING: close the loop and play.
 *   PLAYING: overdub. OVERDUBBING: play. STOPPED: play from the top.
 * The loop's length when recording stops: with a tempo set, rounded to whole beats (a whole bar when one is
 * close); without one, as played (the control side may then work out the tempo from the loop: looper_tempo).
 *
 * Realtime safety: constant work per sample (one read per active layer), no allocation, no locks: memory is one
 * pool taken at the start, layers are carved from its top. The control side writes `cmd`/`cmd_track` only.
 * Clicks: recording, overdubbing, playing and stopping ramp over LOOPER_RAMP samples; a loop's ends are faded.
 */
#ifndef PSO_LOOPER_H
#define PSO_LOOPER_H
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define LOOPER_TRACKS 3
#define LOOPER_LAYERS 64          /* per looper, all tracks */
#define LOOPER_RAMP 96            /* 2 ms at 48 kHz */
#define LOOPER_PREROLL 960        /* 20 ms kept before an auto-record starts, so the pick's attack is there */

enum { LS_EMPTY, LS_ARMED, LS_RECORDING, LS_PLAYING, LS_OVERDUBBING, LS_STOPPED, LS_COUNTING };
enum { LC_NONE, LC_BUTTON, LC_RECORD, LC_PLAY, LC_OVERDUB, LC_STOP, LC_UNDO, LC_REDO, LC_CLEAR,
       LC_MULTIPLY, LC_REVERSE, LC_HALF, LC_FADE, LC_STOP_ALL, LC_PLAY_ALL, LC_CLEAR_ALL };

typedef struct {
    uint64_t off;                 /* pool index (interleaved L R) */
    uint32_t len;                 /* frames */
    int track, active;
    float gain, gain_to;          /* decay lowers gain_to; gain follows it smoothly */
} LoopLayer;

typedef struct {
    int state;
    uint32_t len, pos;            /* frames; pos: where the loop is (in its own forward time, in step with the
                                     master: track positions agree modulo the master's length) */
    uint32_t shift;               /* the master's position when this track began: content index = pos - shift */
    int top;                      /* layers of this track: indexes into layers[], in order */
    int ids[LOOPER_LAYERS];
    int n, active;                /* layers made, layers in use (undo lowers it, redo raises it) */
    int writing;                  /* layer index being recorded or overdubbed, -1 none */
    uint32_t done;                /* frames written to `writing` since it began (overdub: up to len) */
    int live;                     /* overdub taking sound (else: finishing its first round) */
    float in_g, out_g, fade;      /* ramps: recording input, output, slow fade (1 = full) */
    int fading;
    float level, level_to;
    int reverse, half;
    double hpos;                  /* half speed: fractional read position */
} LoopTrack;

typedef struct {
    float *pool;
    uint64_t cap, used;           /* floats */
    LoopLayer layers[LOOPER_LAYERS];
    int nlayers;
    LoopTrack t[LOOPER_TRACKS];
    float fs, bpm;
    int beats_per_bar;
    int autorec;                  /* EMPTY + record arms instead of recording */
    int countin;                  /* the first loop: a bar of clicks at the tempo, then it records on the downbeat */
    uint32_t count_pos, count_len; /* where the count-in is, and its length (frames) */
    float threshold;              /* auto-record: peak that starts it */
    float decay;                  /* overdub: older layers keep this much each round (1 = no fade) */
    float pre[LOOPER_PREROLL * 2];
    uint32_t pre_w;
    volatile int cmd, cmd_track;
    volatile int closed_track;    /* set when a recording closes, for the control side (tempo); -1 none */
} Looper;

static inline int looper_init(Looper *L, float fs, uint64_t pool_frames) {
    memset(L, 0, sizeof *L);
    L->fs = fs;
    L->cap = pool_frames * 2;
    L->pool = (float *)calloc(L->cap, sizeof(float));
    if (!L->pool) return -1;
    for (int k = 0; k < LOOPER_TRACKS; k++) {
        L->t[k].writing = -1; L->t[k].level = L->t[k].level_to = 1.f; L->t[k].fade = 1.f;
    }
    L->beats_per_bar = 4;
    L->threshold = 0.02f;         /* about -34 dBFS: a note, not hiss */
    L->decay = 1.f;
    L->closed_track = -1;
    return 0;
}

static inline void looper_free(Looper *L) { free(L->pool); L->pool = NULL; }

static inline float *looper_at(const Looper *L, const LoopLayer *y, uint32_t p) { return L->pool + y->off + 2ull * (p % y->len); }

static inline uint64_t looper_free_frames(const Looper *L) { return (L->cap - L->used) / 2; }

/* A new layer at the top of the pool, `frames` long (its sound is written as the loop plays). -1: no room. */
static inline int looper_new_layer(Looper *L, int k, uint32_t frames) {
    if (L->nlayers >= LOOPER_LAYERS || looper_free_frames(L) < frames || L->t[k].n >= LOOPER_LAYERS) return -1;
    LoopLayer *y = &L->layers[L->nlayers];
    y->off = L->used; y->len = frames; y->track = k; y->active = 1; y->gain = y->gain_to = 1.f;
    L->used += 2ull * frames;
    LoopTrack *t = &L->t[k];
    t->ids[t->n++] = L->nlayers;
    t->active = t->n;
    return L->nlayers++;
}

/* Layers above `active` were undone: a new overdub replaces them. Their memory comes back when they are
 * the top of the pool (the usual case). */
static inline void looper_drop_undone(Looper *L, int k) {
    LoopTrack *t = &L->t[k];
    while (t->n > t->active) {
        int id = t->ids[--t->n];
        L->layers[id].active = 0;
        if (id == L->nlayers - 1) { L->used = L->layers[id].off; L->nlayers--; }
    }
}

static inline void looper_free_track(Looper *L, int k) {
    LoopTrack *t = &L->t[k];
    for (int i = 0; i < t->n; i++) L->layers[t->ids[i]].active = 0;
    t->n = t->active = 0; t->len = t->pos = t->shift = 0; t->writing = -1; t->done = 0; t->live = 0;
    t->state = LS_EMPTY; t->reverse = t->half = 0; t->fading = 0; t->fade = 1.f;
    /* give back memory from the top of the pool for every layer no track uses any more */
    while (L->nlayers && !L->layers[L->nlayers - 1].active) { L->nlayers--; L->used = L->layers[L->nlayers].off; }
}

/* The master loop: track 1's length, or the first other track that has one. */
static inline uint32_t looper_master(const Looper *L, int except) {
    for (int k = 0; k < LOOPER_TRACKS; k++) if (k != except && L->t[k].len) return L->t[k].len;
    return 0;
}

static inline int looper_master_track(const Looper *L, int except) {
    for (int k = 0; k < LOOPER_TRACKS; k++) if (k != except && L->t[k].len) return k;
    return -1;
}

/* Where a new loop of n frames ends: a whole multiple of the master loop when there is one; else, with a tempo,
 * whole beats (a whole bar when within a beat of one, and at least one bar); else as played. */
static inline uint32_t looper_snap(const Looper *L, int k, uint32_t n) {
    uint32_t m = looper_master(L, k);
    if (m) {
        uint32_t x = (uint32_t)floor((double)n / m + 0.5);
        return (x < 1 ? 1 : x) * m;
    }
    if (L->bpm < 20.f || L->bpm > 400.f) return n;
    double beat = L->fs * 60.0 / L->bpm, bar = beat * L->beats_per_bar;
    double beats = floor(n / beat + 0.5), bars = floor(n / bar + 0.5);
    double r = fabs(bars * bar - n) <= beat * 0.5 && bars >= 1 ? bars * bar : beats * beat;
    if (r < bar) r = bar;
    return (uint32_t)(r + 0.5);
}

static inline void looper_fade_ends(Looper *L, LoopLayer *y) {
    uint32_t m = y->len, r = LOOPER_RAMP < m / 4 ? LOOPER_RAMP : m / 4;
    float *a = L->pool + y->off;
    for (uint32_t i = 0; i < r; i++) {
        float g = (float)i / r;
        a[2 * i] *= g; a[2 * i + 1] *= g;
        a[2 * (m - 1 - i)] *= g; a[2 * (m - 1 - i) + 1] *= g;
    }
}

static inline void looper_close_record(Looper *L, int k) {
    LoopTrack *t = &L->t[k];
    if (t->writing < 0) return;
    LoopLayer *y = &L->layers[t->writing];
    uint32_t n = t->done;
    if (n < (uint32_t)(L->fs * 0.1f)) {      /* a tap, not a loop */
        looper_free_track(L, k); return;
    }
    uint32_t m = looper_snap(L, k, n);
    uint64_t room = (L->cap - y->off) / 2;
    if (m > room) m = (uint32_t)(n < room ? n : room);
    if (m > n) memset(L->pool + y->off + 2ull * n, 0, 2ull * (m - n) * sizeof(float));
    y->len = m;
    L->used = y->off + 2ull * m;
    looper_fade_ends(L, y);
    t->len = m;
    /* rounded up: play on from where we are; rounded down: the extra is the start of the next round.
     * In step with the master: content index n is where the master's clock is now. */
    t->pos = (uint32_t)(((uint64_t)t->shift + (n < m ? n : n % m)) % m);
    t->writing = -1; t->done = 0;
    t->state = LS_PLAYING;
    L->closed_track = k;
}

static inline void looper_start_record(Looper *L, int k, int preroll) {
    LoopTrack *t = &L->t[k];
    uint32_t cap = (uint32_t)(looper_free_frames(L) > 0xffffffffull ? 0xffffffffu : looper_free_frames(L));
    if (cap < L->fs) return;                 /* no memory left */
    int id = looper_new_layer(L, k, cap);
    if (id < 0) return;
    t->writing = id; t->done = 0; t->in_g = preroll ? 1.f : 0.f;
    int mk = looper_master_track(L, k);
    t->shift = mk >= 0 ? L->t[mk].pos : 0;
    if (mk >= 0 && preroll) t->shift = (L->t[mk].pos + L->t[mk].len - LOOPER_PREROLL % L->t[mk].len) % L->t[mk].len;
    t->state = LS_RECORDING; t->out_g = 0.f; t->fade = 1.f; t->fading = 0;
    if (preroll) {                           /* the 20 ms before the note */
        float *d = L->pool + L->layers[id].off;
        for (uint32_t i = 0; i < LOOPER_PREROLL; i++) {
            uint32_t j = (L->pre_w + i) % LOOPER_PREROLL;
            float g = (float)i / LOOPER_PREROLL;
            d[2 * i] = L->pre[2 * j] * g; d[2 * i + 1] = L->pre[2 * j + 1] * g;
        }
        t->done = LOOPER_PREROLL;
    }
}

static inline void looper_start_overdub(Looper *L, int k) {
    LoopTrack *t = &L->t[k];
    if (t->writing >= 0) { t->live = 1; t->state = LS_OVERDUBBING; return; }   /* still finishing: carry on */
    if (t->reverse || t->half) return;       /* overdubs only at normal speed, forwards */
    looper_drop_undone(L, k);
    int id = looper_new_layer(L, k, t->len);
    if (id < 0) return;                      /* memory full: keeps playing */
    t->writing = id; t->done = 0; t->live = 1; t->in_g = 0.f;
    t->state = LS_OVERDUBBING;
}

static inline void looper_command(Looper *L, int k, int c) {
    if (k < 0 || k >= LOOPER_TRACKS) k = 0;
    LoopTrack *t = &L->t[k];
    switch (c) {
    case LC_BUTTON:
        switch (t->state) {
        case LS_EMPTY: looper_command(L, k, LC_RECORD); break;
        case LS_COUNTING: t->state = LS_EMPTY; break;
        case LS_ARMED: looper_start_record(L, k, 0); break;
        case LS_RECORDING: looper_close_record(L, k); break;
        case LS_PLAYING: looper_start_overdub(L, k); break;
        case LS_OVERDUBBING: t->live = 0; t->state = LS_PLAYING; break;
        case LS_STOPPED: looper_command(L, k, LC_PLAY); break;
        }
        break;
    case LC_RECORD:
        if (t->state == LS_RECORDING) looper_close_record(L, k);
        else if (t->state == LS_ARMED) looper_start_record(L, k, 0);
        else if (t->state == LS_COUNTING) t->state = LS_EMPTY;
        else if (t->state == LS_EMPTY) {
            if (L->autorec) t->state = LS_ARMED;
            else if (L->countin && L->bpm > 0.f && looper_master_track(L, k) < 0) {
                /* the first loop with a tempo: one bar counted in, so it starts on the one */
                L->count_len = (uint32_t)(L->fs * 60.0 / L->bpm * L->beats_per_bar);
                L->count_pos = 0;
                t->state = LS_COUNTING;
            } else looper_start_record(L, k, 0);
        }
        break;
    case LC_PLAY:
        if (t->state == LS_RECORDING) looper_close_record(L, k);
        else if (t->state == LS_OVERDUBBING) { t->live = 0; t->state = LS_PLAYING; }
        else if (t->state == LS_STOPPED) { t->pos = 0; t->hpos = 0; t->state = LS_PLAYING; t->fade = 1.f; t->fading = 0; }
        else if (t->state == LS_ARMED) t->state = LS_EMPTY;
        break;
    case LC_OVERDUB:
        if (t->state == LS_RECORDING) looper_close_record(L, k);
        if (t->state == LS_STOPPED) { t->pos = 0; t->hpos = 0; t->state = LS_PLAYING; }
        if (t->state == LS_PLAYING) looper_start_overdub(L, k);
        break;
    case LC_STOP:
        if (t->state == LS_RECORDING) looper_close_record(L, k);
        if (t->state == LS_PLAYING || t->state == LS_OVERDUBBING) { t->live = 0; t->state = LS_STOPPED; }
        if (t->state == LS_ARMED || t->state == LS_COUNTING) t->state = LS_EMPTY;
        break;
    case LC_FADE:                            /* slow fade (4 s), then stop */
        if (t->state == LS_PLAYING || t->state == LS_OVERDUBBING) { t->live = 0; t->state = LS_PLAYING; t->fading = 1; }
        break;
    case LC_UNDO:
        if (t->writing >= 0 && t->state != LS_RECORDING) {   /* an overdub still going: drop it */
            int id = t->writing;
            t->writing = -1; t->live = 0; t->done = 0;
            t->active--; t->n--;
            L->layers[id].active = 0;
            if (id == L->nlayers - 1) { L->used = L->layers[id].off; L->nlayers--; }
            if (t->state == LS_OVERDUBBING) t->state = LS_PLAYING;
        } else if (t->active > 1) {
            t->active--;
            L->layers[t->ids[t->active]].active = 0;
        }
        break;
    case LC_REDO:
        if (t->writing < 0 && t->active < t->n) {
            L->layers[t->ids[t->active]].active = 1;
            t->active++;
        }
        break;
    case LC_CLEAR:
        looper_free_track(L, k);
        break;
    case LC_MULTIPLY:                        /* twice as long: the loop repeats, an overdub can now span both */
        if ((t->state == LS_PLAYING || t->state == LS_STOPPED) && t->writing < 0 && t->len &&
            (uint64_t)t->len * 2 <= looper_free_frames(L) && t->len < 0x7fffffffu)
            t->len *= 2;
        break;
    case LC_REVERSE:
        if (t->writing < 0 && t->len) t->reverse = !t->reverse;
        break;
    case LC_HALF:
        if (t->writing < 0 && t->len) { t->half = !t->half; t->hpos = t->pos; }
        break;
    case LC_STOP_ALL:
        for (int j = 0; j < LOOPER_TRACKS; j++) looper_command(L, j, LC_STOP);
        break;
    case LC_PLAY_ALL:                        /* every track from the top together */
        for (int j = 0; j < LOOPER_TRACKS; j++)
            if (L->t[j].len && L->t[j].writing < 0) {
                L->t[j].pos = 0; L->t[j].hpos = 0; L->t[j].state = LS_PLAYING; L->t[j].fade = 1.f; L->t[j].fading = 0;
            }
        break;
    case LC_CLEAR_ALL:
        for (int j = 0; j < LOOPER_TRACKS; j++) looper_free_track(L, j);
        L->used = 0; L->nlayers = 0;
        break;
    }
}

static inline float looper_ramp(float g, float to, float step) {
    if (g < to) { g += step; return g > to ? to : g; }
    if (g > to) { g -= step; return g < to ? to : g; }
    return g;
}

/* One block: in L/R (what the preset plays) -> out L/R (the loops only; the live sound reaches the outputs on its
 * own). out may not alias in. */
static inline void looper_run(Looper *L, const float *il, const float *ir, float *ol, float *orr, uint32_t n) {
    int c = L->cmd;
    if (c) { int k = L->cmd_track; L->cmd = LC_NONE; looper_command(L, k, c); }
    const float ramp = 1.f / LOOPER_RAMP, fade_step = 1.f / (L->fs * 4.f);
    memset(ol, 0, n * sizeof(float)); memset(orr, 0, n * sizeof(float));
    /* the pre-roll ring and auto-record watch the input */
    float peak = 0.f;
    for (uint32_t i = 0; i < n; i++) {
        L->pre[2 * L->pre_w] = il[i]; L->pre[2 * L->pre_w + 1] = ir[i];
        L->pre_w = (L->pre_w + 1) % LOOPER_PREROLL;
        float a = fabsf(il[i]) > fabsf(ir[i]) ? fabsf(il[i]) : fabsf(ir[i]);
        if (a > peak) peak = a;
    }
    for (int k = 0; k < LOOPER_TRACKS; k++)
        if (L->t[k].state == LS_ARMED && peak >= L->threshold) {
            looper_start_record(L, k, 1);
            /* this block's own samples follow the pre-roll (which already ends with them): skip ahead */
            LoopTrack *t = &L->t[k];
            if (t->writing >= 0) {
                LoopLayer *y = &L->layers[t->writing];
                /* the ring held the last LOOPER_PREROLL samples including this block: they are written */
                (void)y;
                t->in_g = 1.f;
                t->done = LOOPER_PREROLL;
                t->state = LS_RECORDING;
                t->live = -1;                /* this block is already in: start writing at the next one */
            }
        }
    /* the count-in: a click on each beat (higher on the one), then recording starts exactly on the next downbeat */
    for (int k = 0; k < LOOPER_TRACKS; k++) {
        if (L->t[k].state != LS_COUNTING) continue;
        uint32_t beat = L->count_len / (uint32_t)(L->beats_per_bar > 0 ? L->beats_per_bar : 4);
        uint32_t click = (uint32_t)(L->fs * 0.03f);
        for (uint32_t i = 0; i < n; i++) {
            if (L->count_pos >= L->count_len) {
                looper_start_record(L, k, 0);
                LoopTrack *t = &L->t[k];
                if (t->writing >= 0) {        /* the rest of this block is the loop's first samples */
                    LoopLayer *y = &L->layers[t->writing];
                    t->in_g = 1.f;
                    for (uint32_t j = i; j < n && t->done < y->len; j++) {
                        float *d = L->pool + y->off + 2ull * t->done;
                        d[0] = il[j]; d[1] = ir[j]; t->done++;
                    }
                    t->live = -1;             /* this block is in: go on at the next one */
                }
                break;
            }
            uint32_t b = beat ? L->count_pos / beat : 0, in = beat ? L->count_pos % beat : 0;
            if (in < click) {
                float f = b == 0 ? 1500.f : 1000.f, env = 1.f - (float)in / click;
                float v = 0.25f * env * env * sinf(6.2831853f * f * in / L->fs);
                ol[i] += v; orr[i] += v;
            }
            L->count_pos++;
        }
    }
    for (int k = 0; k < LOOPER_TRACKS; k++) {
        LoopTrack *t = &L->t[k];
        if (t->state == LS_RECORDING) {
            if (t->live == -1) { t->live = 0; continue; }
            LoopLayer *y = &L->layers[t->writing];
            for (uint32_t i = 0; i < n; i++) {
                if (t->done >= y->len) { looper_close_record(L, k); break; }   /* memory full: it loops */
                t->in_g = looper_ramp(t->in_g, 1.f, ramp);
                float *d = L->pool + y->off + 2ull * t->done;
                d[0] = il[i] * t->in_g; d[1] = ir[i] * t->in_g;
                t->done++;
            }
            continue;
        }
        if (!t->len) continue;
        int playing = t->state == LS_PLAYING || t->state == LS_OVERDUBBING;
        for (uint32_t i = 0; i < n; i++) {
            t->out_g = looper_ramp(t->out_g, playing ? 1.f : 0.f, ramp);
            if (!playing && t->out_g <= 0.f) break;
            t->level = looper_ramp(t->level, t->level_to, 0.0005f);
            if (t->fading) {
                t->fade -= fade_step;
                if (t->fade <= 0.f) { t->fade = 0.f; t->fading = 0; t->state = LS_STOPPED; playing = 0; }
            }
            /* where to read: forwards, backwards, or at half speed */
            uint32_t p = t->pos;
            float frac = 0.f;
            if (t->half) { p = (uint32_t)t->hpos; frac = (float)(t->hpos - p); }
            uint32_t ci = (uint32_t)(((uint64_t)p + t->len - t->shift % t->len) % t->len);
            uint32_t rp = t->reverse ? t->len - 1 - ci : ci;
            uint32_t rq = t->reverse ? (rp == 0 ? t->len - 1 : rp - 1) : (rp + 1 >= t->len ? 0 : rp + 1);
            float y0 = 0.f, y1 = 0.f;
            for (int j = 0; j < t->n; j++) {
                LoopLayer *y = &L->layers[t->ids[j]];
                if (!y->active) continue;
                if (t->ids[j] == t->writing && t->done < t->len) {
                    /* the overdub layer so far holds only what it has reached since it began */
                    uint32_t start = (ci + t->len - t->done) % t->len;
                    uint32_t d = (rp + t->len - start) % t->len;
                    if (d >= t->done) continue;
                }
                y->gain = looper_ramp(y->gain, y->gain_to, 0.0002f);
                float *s = looper_at(L, y, rp);
                if (t->half) {
                    float *s2 = looper_at(L, y, rq);
                    y0 += (s[0] + (s2[0] - s[0]) * frac) * y->gain;
                    y1 += (s[1] + (s2[1] - s[1]) * frac) * y->gain;
                } else {
                    y0 += s[0] * y->gain; y1 += s[1] * y->gain;
                }
            }
            float g = t->out_g * t->level * t->fade;
            ol[i] += y0 * g; orr[i] += y1 * g;
            if (!playing) continue;
            /* overdub: the new layer gets what is played now; once round with it stopped, it is finished */
            if (t->writing >= 0) {
                t->in_g = looper_ramp(t->in_g, t->live == 1 ? 1.f : 0.f, ramp);
                LoopLayer *w = &L->layers[t->writing];
                float *d = L->pool + w->off + 2ull * ci;
                if (t->done < t->len) { d[0] = il[i] * t->in_g; d[1] = ir[i] * t->in_g; t->done++; }
                else { d[0] += il[i] * t->in_g; d[1] += ir[i] * t->in_g; }
                if (t->done >= t->len && t->live != 1 && t->in_g <= 0.f) { t->writing = -1; t->done = 0; }
            }
            if (t->half) {
                t->hpos += 0.5;
                if (t->hpos >= t->len) t->hpos -= t->len;
                t->pos = (uint32_t)t->hpos;
            } else {
                t->pos = t->pos + 1 >= t->len ? 0 : t->pos + 1;
            }
            if (t->pos == 0 && t->state == LS_OVERDUBBING && L->decay < 1.f) {
                /* round again while overdubbing: the older layers fade a little */
                for (int j = 0; j < t->n; j++)
                    if (t->ids[j] != t->writing) L->layers[t->ids[j]].gain_to *= L->decay;
            }
        }
    }
}

/* The tempo a loop most likely has, worked out from where its notes start (control side, not realtime):
 * the number of beats (2 to 32, between 60 and 180 bpm) whose beat grid the note starts fit best.
 * Returns the bpm, or 0 when the loop has no clear beat. */
static inline float looper_tempo(const Looper *L, int k, int *beats_out) {
    const LoopTrack *t = &L->t[k];
    if (!t->len || !t->n) return 0.f;
    const LoopLayer *y = &L->layers[t->ids[0]];
    uint32_t hop = (uint32_t)(L->fs / 200.f), m = y->len / hop;   /* 5 ms frames */
    if (m < 40) return 0.f;
    float *e = (float *)calloc(m, sizeof(float)), *f = (float *)calloc(m, sizeof(float));
    float *g = (float *)calloc(m, sizeof(float)), *lin = (float *)calloc(m, sizeof(float));
    if (!e || !f || !g || !lin) { free(e); free(f); free(g); free(lin); return 0.f; }
    for (uint32_t i = 0; i < m; i++) {
        double s = 0;
        for (uint32_t j = 0; j < hop; j++) { float *v = L->pool + y->off + 2ull * (i * hop + j); s += v[0] * v[0] + v[1] * v[1]; }
        lin[i] = (float)sqrt(s / hop);
        e[i] = (float)log1p(1000.0 * lin[i]);
    }
    for (uint32_t i = 0; i < m; i++) { g[i] = lin[i] - lin[(i + m - 1) % m]; if (g[i] < 0) g[i] = 0; }
    double mean = 0;
    for (uint32_t i = 0; i < m; i++) { f[i] = e[i] - e[(i + m - 1) % m]; if (f[i] < 0) f[i] = 0; mean += f[i]; }
    mean /= m;
    /* clear note starts: a held chord has one, a loop with a beat has many */
    float fmax = 0.f;
    for (uint32_t i = 0; i < m; i++) if (f[i] > fmax) fmax = f[i];
    int onsets = 0; uint32_t last = 0;
    for (uint32_t i = 1; i + 1 < m; i++)
        if (f[i] > 0.3f * fmax && f[i] >= f[i - 1] && f[i] >= f[i + 1] && (onsets == 0 || i - last >= 10)) { onsets++; last = i; }
    if (onsets < 4) { free(e); free(f); free(g); free(lin); return 0.f; }
    float best = 0.f, bpm = 0.f; int bb = 0;
    double sec = (double)y->len / L->fs;
    for (int b = 2; b <= 32; b++) {
        double tempo = b * 60.0 / sec;
        if (tempo < 60 || tempo > 180) continue;
        double period = (double)m / b, sc = 0, off_best = 0;
        for (int ph = 0; ph < 8; ph++) {     /* the grid may start anywhere within a beat */
            double o = period * ph / 8, s = 0, base = 0;
            for (int q = 0; q < b; q++) {
                int i0 = (int)(o + q * period);
                for (int d = -2; d <= 2; d++) s += f[(i0 + d + m) % m];
                int i1 = (int)(o + q * period + period / 2);
                for (int d = -2; d <= 2; d++) base += f[(i1 + d + m) % m];
            }
            if (s - base > off_best) off_best = s - base;
        }
        sc = off_best / (b * 5 * (mean + 1e-9));
        sc *= 1.0 - 0.15 * fabs(log2(tempo / 110.0));   /* a gentle pull towards common tempos */
        if (sc > best) { best = (float)sc; bpm = (float)tempo; bb = b; }
    }
    /* twice too fast? when every other beat is much stronger, the slower tempo is the beat */
    if (bb >= 4 && bb % 2 == 0 && bpm / 2 >= 60.f) {
        double period = (double)m / (bb / 2), on = 0, off = 0, bo = 0;
        for (int ph = 0; ph < 16; ph++) {
            double o = period * ph / 16, s1 = 0, s2 = 0;
            for (int q = 0; q < bb / 2; q++) {
                for (int d = -2; d <= 2; d++) {
                    s1 += g[((int)(o + q * period) + d + (int)m) % m];      /* loudness as is: accents count */
                    s2 += g[((int)(o + q * period + period / 2) + d + (int)m) % m];
                }
            }
            if (s1 - s2 > bo) { bo = s1 - s2; on = s1; off = s2; }
        }
        if (off < 0.6 * on) { bpm /= 2; bb /= 2; }
    }
    free(e); free(f); free(g); free(lin);
    if (best < 0.6f) return 0.f;
    if (beats_out) *beats_out = bb;
    return bpm;
}
#endif
