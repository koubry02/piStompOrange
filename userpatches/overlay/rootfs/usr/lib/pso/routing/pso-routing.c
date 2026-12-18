/*
 * pso-routing.lv2: the Split and Mixer blocks that make parallel paths in piStompOrange.
 *
 * Split: stereo in, up to four lanes out (A-D, stereo each). Lanes that aren't used are simply not wired.
 *   Type Y          every lane gets the full signal
 *   Type A/B        "Route to" leans the signal towards lane A or B (centre = both at full level)
 *   Type Crossover  lows to lane A, highs to lane B (Linkwitz-Riley 24 dB/oct at Frequency)
 *   Lanes C and D always get the full signal.
 * Mixer: up to four lanes in, stereo out, with level, pan and polarity for each lane and an output
 * level. Gains are smoothed so moving a control never clicks.
 */
#include <lv2/core/lv2.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define SPLIT_URI "https://github.com/koubry02/piStompOrange#split"
#define MERGE_URI "https://github.com/koubry02/piStompOrange#merge"

static inline float db2g(float db) { return db <= -59.9f ? 0.f : powf(10.f, db / 20.f); }

/* ----------------------------------------------------------------- biquad */
typedef struct { float b0, b1, b2, a1, a2, z1, z2; } Bq;

static void bq_set(Bq *f, int hp, float fc, float fs) {
    float w = 2.f * (float)M_PI * fc / fs, c = cosf(w), s = sinf(w), al = s / (2.f * 0.70710678f), a0 = 1.f + al;
    if (hp) { f->b0 = (1.f + c) / 2.f; f->b1 = -(1.f + c); } else { f->b0 = (1.f - c) / 2.f; f->b1 = 1.f - c; }
    f->b2 = f->b0;
    f->b0 /= a0; f->b1 /= a0; f->b2 /= a0; f->a1 = -2.f * c / a0; f->a2 = (1.f - al) / a0;
}

static inline float bq_run(Bq *f, float x) {
    float y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

/* ----------------------------------------------------------------- split */
/* in L/R, then four lanes A-D (L/R each), then controls */
enum { S_IN_L, S_IN_R, S_OUT0, S_TYPE = 10, S_ROUTE, S_FREQ, S_NPORTS };

typedef struct {
    float *p[S_NPORTS];
    float fs, ga, gb, last_freq;
    Bq lp[2][2], hp[2][2]; /* [channel][stage] */
} Split;

static LV2_Handle split_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)path; (void)f;
    Split *s = calloc(1, sizeof(Split));
    s->fs = (float)fs; s->ga = s->gb = 1.f; s->last_freq = -1.f;
    return s;
}

static void split_connect(LV2_Handle h, uint32_t port, void *data) { if (port < S_NPORTS) ((Split *)h)->p[port] = data; }

/* Lanes C and D always get the full signal; Type acts on lanes A and B. */
static void split_run(LV2_Handle h, uint32_t n) {
    Split *s = h;
    int type = (int)(*s->p[S_TYPE] + 0.5f);
    float route = *s->p[S_ROUTE] / 100.f, freq = *s->p[S_FREQ];
    float ta = 1.f, tb = 1.f;
    if (type == 1) { ta = route > 0 ? 1.f - route : 1.f; tb = route < 0 ? 1.f + route : 1.f; }
    if (type == 2 && freq != s->last_freq) {
        for (int c = 0; c < 2; c++) for (int k = 0; k < 2; k++) { bq_set(&s->lp[c][k], 0, freq, s->fs); bq_set(&s->hp[c][k], 1, freq, s->fs); }
        s->last_freq = freq;
    }
    for (uint32_t i = 0; i < n; i++) {
        s->ga += 0.002f * (ta - s->ga);
        s->gb += 0.002f * (tb - s->gb);
        for (int c = 0; c < 2; c++) {
            float x = s->p[S_IN_L + c][i], a, b;
            if (type == 2) {
                a = bq_run(&s->lp[c][1], bq_run(&s->lp[c][0], x));
                b = bq_run(&s->hp[c][1], bq_run(&s->hp[c][0], x));
            } else { a = x * s->ga; b = x * s->gb; }
            s->p[S_OUT0 + c][i] = a;      /* lane A */
            s->p[S_OUT0 + 2 + c][i] = b;  /* lane B */
            s->p[S_OUT0 + 4 + c][i] = x;  /* lane C */
            s->p[S_OUT0 + 6 + c][i] = x;  /* lane D */
        }
    }
}

/* ----------------------------------------------------------------- mixer */
/* four lanes in (L/R each), out L/R, then per lane: level, pan, polarity; then output level */
enum { M_IN0 = 0, M_OUT_L = 8, M_OUT_R, M_LANE0, M_LEVEL = 22, M_NPORTS };

typedef struct {
    float *p[M_NPORTS];
    float g[8]; /* smoothed gains: lane k -> L at 2k, -> R at 2k+1 */
} Merge;

static LV2_Handle merge_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)fs; (void)path; (void)f;
    Merge *m = calloc(1, sizeof(Merge));
    for (int i = 0; i < 8; i++) m->g[i] = 1.f;
    return m;
}

static void merge_connect(LV2_Handle h, uint32_t port, void *data) { if (port < M_NPORTS) ((Merge *)h)->p[port] = data; }

/* balance pan: centre leaves both sides at full level, so a mono lane stays where it was */
static void pan(float p, float *l, float *r) { p /= 100.f; *l = p > 0 ? 1.f - p : 1.f; *r = p < 0 ? 1.f + p : 1.f; }

static void merge_run(LV2_Handle h, uint32_t n) {
    Merge *m = h;
    float out = db2g(*m->p[M_LEVEL]), t[8];
    for (int k = 0; k < 4; k++) {
        float g = db2g(*m->p[M_LANE0 + 3 * k]) * out, l, r;
        if (*m->p[M_LANE0 + 3 * k + 2] > 0.5f) g = -g;
        pan(*m->p[M_LANE0 + 3 * k + 1], &l, &r);
        t[2 * k] = g * l; t[2 * k + 1] = g * r;
    }
    float *oL = m->p[M_OUT_L], *oR = m->p[M_OUT_R];
    for (uint32_t i = 0; i < n; i++) {
        float l = 0.f, r = 0.f;
        for (int k = 0; k < 4; k++) {
            m->g[2 * k] += 0.002f * (t[2 * k] - m->g[2 * k]);
            m->g[2 * k + 1] += 0.002f * (t[2 * k + 1] - m->g[2 * k + 1]);
            l += m->p[M_IN0 + 2 * k][i] * m->g[2 * k];
            r += m->p[M_IN0 + 2 * k + 1][i] * m->g[2 * k + 1];
        }
        oL[i] = l; oR[i] = r;
    }
}

static void cleanup(LV2_Handle h) { free(h); }

static const LV2_Descriptor split_desc = { SPLIT_URI, split_new, split_connect, NULL, split_run, NULL, cleanup, NULL };
static const LV2_Descriptor merge_desc = { MERGE_URI, merge_new, merge_connect, NULL, merge_run, NULL, cleanup, NULL };

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t i) {
    return i == 0 ? &split_desc : i == 1 ? &merge_desc : NULL;
}
