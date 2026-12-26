/*
 * Jam: what kind of music the guitar is playing, from what the band heard while it listened (docs/BAND-PLAN.md,
 * step 2). Features, gathered over the listening window and read once the tempo is known:
 *   the tempo; where the notes fall in the beat (on it, on the "and", the swung "and", the sixteenths);
 *   how many notes start per beat; how distorted it sounds; the chords' colours (power chords, sevenths, minor);
 *   how many notes sound at once (single lines against chords).
 * A small linear model (genre_model.h, trained by scripts/band-train/train_genre.py on real playing: GuitarSet and
 * Free Music Archive guitar parts; never IDMT, which is the test) turns them into a likelihood per kind of music.
 */
#ifndef PSO_JAM_GENRE_H
#define PSO_JAM_GENRE_H
#include <math.h>
#include <string.h>
#include "analysis.h"
#include "beat.h"
#include "genre_model.h"     /* GN_F features, GN_C kinds, GN_NAMES, GN_MEAN, GN_STD, GN_W, GN_B */

typedef struct {
    double n, power, seventh, minor, poly, drive, onsets;
} GenreHeard;

static inline void gn_init(GenreHeard *g) { memset(g, 0, sizeof *g); }

/* after each analysis hop while listening */
static inline void gn_hop(GenreHeard *g, const Analysis *a) {
    if (a->rms < 3e-3f) return;
    g->n += 1;
    if (a->root >= 0) {
        g->power += a->qual == CQ_POW; g->seventh += a->qual == CQ_DOM7; g->minor += a->qual == CQ_MIN;
    }
    g->poly += a->poly; g->drive += a->drive; g->onsets += a->onset_new;
}

/* the onsets' strength at a fraction of each beat heard, from frame `from` (the beat grid ends at `last`) */
static inline void gn_grid(const BeatTrack *b, double last, double period, long from, double *at, int nfrac, const double *frac) {
    int cnt = 0;
    for (int k = 0; k < nfrac; k++) at[k] = 0;
    for (int j = 1; ; j++) {
        double t0 = last - j * period;
        if ((long)(t0 * BT_FPS) < from || b->nf - (long)(t0 * BT_FPS) >= BT_LEN - 5) break;
        for (int k = 0; k < nfrac; k++) {
            long f = (long)((t0 + frac[k] * period) * BT_FPS + 0.5);
            float pk = 0;
            for (long g = f - 2; g <= f + 2; g++) if (bt_act(b, g)[2] > pk) pk = bt_act(b, g)[2];
            at[k] += pk;
        }
        cnt++;
    }
    for (int k = 0; k < nfrac && cnt; k++) at[k] /= cnt;
}

/* the features (GN_F of them), once the tracker has locked; seconds: how long it listened */
static inline void gn_features(const GenreHeard *g, const BeatTrack *b, double seconds, float *x) {
    static const double frac[6] = { 0.0, 0.25, 1.0 / 3, 0.5, 2.0 / 3, 0.75 };
    double at[6];
    gn_grid(b, b->next_beat, b->period, b->from, at, 6, frac);
    double e = at[0] + at[1] + at[2] + at[3] + at[4] + at[5] + 1e-6;
    double n = g->n > 0 ? g->n : 1;
    double beats = seconds / b->period;
    x[0] = (float)log2(60.0 / b->period / 110.0);
    x[1] = (float)(at[0] / e); x[2] = (float)(at[1] / e); x[3] = (float)(at[2] / e);
    x[4] = (float)(at[3] / e); x[5] = (float)(at[4] / e); x[6] = (float)(at[5] / e);
    x[7] = (float)(at[4] / (at[3] + at[4] + 1e-6));                  /* swing: the late "and" against the straight one */
    x[8] = (float)(g->onsets / (beats > 1 ? beats : 1));
    x[9] = (float)log(g->drive / n + 1e-4);
    x[10] = (float)(g->power / n); x[11] = (float)(g->seventh / n); x[12] = (float)(g->minor / n);
    x[13] = (float)(g->poly / n);
}

/* likelihood of each kind of music (softmax); returns the most likely */
static inline int gn_classify(const float *x, float *p) {
    float z[GN_C], mx = -1e30f, s = 0;
    for (int c = 0; c < GN_C; c++) {
        float v = GN_B[c];
        for (int f = 0; f < GN_F; f++) v += GN_W[c][f] * (x[f] - GN_MEAN[f]) / GN_STD[f];
        z[c] = v; if (v > mx) mx = v;
    }
    int best = 0;
    for (int c = 0; c < GN_C; c++) { p[c] = expf(z[c] - mx); s += p[c]; }
    for (int c = 0; c < GN_C; c++) { p[c] /= s; if (p[c] > p[best]) best = c; }
    return best;
}
#endif
