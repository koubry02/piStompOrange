/*
 * Jam: the beat network, streaming (docs/BAND-PLAN.md). One frame in every 10 ms (what beat.h computes: 48 log
 * bands and the onset strength) in; out: how much this is a beat, and a downbeat, and how likely each tempo is
 * (BN_NT classes, 40 to 240 bpm). Causal dilated
 * convolutions (a TCN), trained on real guitar parts (scripts/band-train/train_beat.py), weights in
 * beatnet_model.h (written by that script; never edited by hand). Each layer keeps the past inputs it looks back at,
 * so a frame costs one pass: about 56,000 multiply-adds.
 */
#ifndef PSO_JAM_BEATNET_H
#define PSO_JAM_BEATNET_H
#include <math.h>
#include <string.h>
#include "beatnet_model.h"      /* BN_IN, BN_CH, BN_K, BN_L, BN_DIL[], weights */

#define BN_HIST 512              /* frames each layer keeps (more than (K-1) * the largest dilation, 256) */

typedef struct {
    float hist[BN_L][BN_HIST][BN_CH];   /* each layer's input, the last BN_HIST frames (ring) */
    long n;
    float out[2];                         /* beat, downbeat (0..1) */
    float tempo[BN_NT];                   /* this frame: how likely each tempo is (log, normalised) */
} BeatNet;

static inline void bn_init(BeatNet *b) { memset(b, 0, sizeof *b); }

static inline float bn_elu(float x) { return x > 0 ? x : expm1f(x); }

/* x: BN_IN features of this frame, normalised as in training (bands / 3, log1p(onset)) */
static inline void bn_frame(BeatNet *b, const float *x) {
    float h[BN_CH], y[BN_CH];
    for (int c = 0; c < BN_CH; c++) {
        float s = BN_INP_B[c];
        for (int i = 0; i < BN_IN; i++) s += BN_INP_W[c][i] * x[i];
        h[c] = s;
    }
    int slot = (int)(b->n % BN_HIST);
    for (int l = 0; l < BN_L; l++) {
        memcpy(b->hist[l][slot], h, sizeof h);
        int d = BN_DIL[l];
        for (int o = 0; o < BN_CH; o++) {
            float s = BN_B[l][o];
            for (int k = 0; k < BN_K; k++) {
                long back = (long)(BN_K - 1 - k) * d;          /* tap k looks back (K-1-k)*d frames */
                if (back > b->n) continue;                     /* before the start: zero padding */
                const float *in = b->hist[l][(int)((b->n - back) % BN_HIST)];
                const float *w = BN_W[l][o][k];
                for (int i = 0; i < BN_CH; i++) s += w[i] * in[i];
            }
            y[o] = s;
        }
        for (int c = 0; c < BN_CH; c++) h[c] += bn_elu(y[c]);
    }
    for (int o = 0; o < 2; o++) {
        float s = BN_OUT_B[o];
        for (int c = 0; c < BN_CH; c++) s += BN_OUT_W[o][c] * h[c];
        b->out[o] = 1.f / (1.f + expf(-s));
    }
    float mx = -1e30f, sum = 0;
    for (int o = 0; o < BN_NT; o++) {
        float s = BN_TEMPO_B[o];
        for (int c = 0; c < BN_CH; c++) s += BN_TEMPO_W[o][c] * h[c];
        b->tempo[o] = s; if (s > mx) mx = s;
    }
    for (int o = 0; o < BN_NT; o++) sum += expf(b->tempo[o] - mx);
    for (int o = 0; o < BN_NT; o++) b->tempo[o] -= mx + logf(sum);
    b->n++;
}
#endif
