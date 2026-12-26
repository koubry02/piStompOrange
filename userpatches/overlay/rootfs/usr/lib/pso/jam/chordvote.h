/*
 * Jam: the chord the band plays. The analysis reads a chord every hop (analysis.h); taken as it comes, it jumps (four
 * times as many changes as the music has, measured on GuitarSet). The band takes a chord the analysis has held for
 * `stand` seconds, never sooner than `min_beats` beats after its last change, and a new colour of the same root (a
 * power chord, a seventh) is no change. Single notes (a solo) change nothing: under a solo the band keeps the changes
 * it learned.
 */
#ifndef PSO_JAM_CHORDVOTE_H
#define PSO_JAM_CHORDVOTE_H
#include <string.h>
#include "analysis.h"

typedef struct {
    int root, qual;             /* the band's chord (-1: none yet) */
    double since;               /* when the band took it */
    float stand, min_beats;
} ChordVote;

static inline void cv_init(ChordVote *v) {
    memset(v, 0, sizeof *v);
    v->root = -1; v->stand = 0.25f; v->min_beats = 1.0f;
}

/* after each analysis hop; period: the beat's length in seconds (0: no tempo yet) */
static inline void cv_hear(ChordVote *v, const Analysis *a, int soloing, double period) {
    if (soloing || a->root < 0 || a->rms_slow < 3e-3f || a->solo_for > 0.4f) return;
    if (a->root == v->root) { v->qual = a->qual; return; }
    double held = a->t - a->chord_since;
    double gap = (period > 0 ? period : 0.5) * v->min_beats;
    if (held >= v->stand && (v->root < 0 || a->t - v->since >= gap)) {
        v->root = a->root; v->qual = a->qual; v->since = a->t;
    }
}
#endif
