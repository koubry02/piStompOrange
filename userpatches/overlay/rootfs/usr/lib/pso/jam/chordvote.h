/*
 * Jam: the chord the band plays. The analysis reads a chord every hop (analysis.h); taken as it comes, it jumps (four
 * times as many changes as the music has, measured on GuitarSet). Here the band decides once each half beat, from
 * everything heard in it (each hop's notes weighted by how loud they were, the lowest notes counting towards the
 * root), and a change has to be worth it: a causal hidden Markov model where staying is free and switching costs
 * `cost` (in the scores' units times `beta`). Single notes (a solo) don't count: under a solo the band keeps the
 * changes it learned. Settings chosen on GuitarSet (scripts/band-test/eval_chords.py); IDMT kept as the unseen test.
 */
#ifndef PSO_JAM_CHORDVOTE_H
#define PSO_JAM_CHORDVOTE_H
#include <string.h>
#include "analysis.h"

typedef struct {
    float ch[12], bass[12], e;  /* this half beat: notes and low notes heard (loudness weighted), and how much */
    double V[48];               /* the model's score for each chord being the one now (best: 0) */
    int root, qual;             /* the band's chord (-1: none yet) */
    float beta, cost, w_bass;
} ChordVote;

static inline void cv_init(ChordVote *v) {
    memset(v, 0, sizeof *v);
    v->root = -1; v->beta = 10.f; v->cost = 4.0f; v->w_bass = 0.3f;
}

/* after each analysis hop */
static inline void cv_hear(ChordVote *v, const Analysis *a, int soloing) {
    if (soloing || a->rms < 3e-3f) return;
    for (int i = 0; i < 12; i++) { v->ch[i] += a->chroma[i] * a->rms; v->bass[i] += a->bass_ch[i] * a->rms; }
    v->e += a->rms;
}

/* at each half beat (or every quarter second before there is a beat) */
static inline void cv_beat(ChordVote *v, const Analysis *a) {
    if (v->e > 0) {
        float C[12], B[12], cs = 0, bs = 0, sc[48];
        for (int i = 0; i < 12; i++) { cs += v->ch[i]; bs += v->bass[i]; }
        for (int i = 0; i < 12; i++) { C[i] = v->ch[i] / (cs + 1e-9f); B[i] = v->bass[i] / (bs + 1e-9f); }
        an_scores(C, a->drive, sc);
        double mx = -1e30, best = -1e30; int bi = 0;
        for (int i = 0; i < 48; i++) if (v->V[i] > mx) mx = v->V[i];
        for (int i = 0; i < 48; i++) {
            double stay = v->V[i], jump = mx - v->cost;
            v->V[i] = v->beta * (sc[i] + v->w_bass * B[i / 4]) + (stay > jump ? stay : jump);
            if (v->V[i] > best) { best = v->V[i]; bi = i; }
        }
        for (int i = 0; i < 48; i++) v->V[i] -= best;
        v->root = bi / 4; v->qual = bi % 4;
    }
    memset(v->ch, 0, sizeof v->ch); memset(v->bass, 0, sizeof v->bass); v->e = 0;
}
#endif
