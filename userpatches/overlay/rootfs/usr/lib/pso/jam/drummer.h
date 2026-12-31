/*
 * The band's drummer, trained on real drummers (scripts/jam-test/train_drummer.py: the Groove MIDI Dataset, Magenta,
 * CC BY 4.0). A small network (two layers of 128) reads a bar as the style writes it, how hard the guitarist plays and
 * the kind of music, and plays it as a drummer would: ghost notes and extra hi-hats where a drummer adds them, each
 * hit's strength, and how far ahead or behind the grid it lands. Once a bar, at the bar line: about 90,000 multiply-
 * adds, a fraction of a millisecond on the A53, no allocation (the weights are read once at the start).
 *
 * Only for bars of four beats of sixteenths (what it learned); triplet and 3/4 styles play as written.
 */
#ifndef PSO_DRUMMER_H
#define PSO_DRUMMER_H
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DRM_C 9                 /* kick, snare, closed hat, open hat, low/mid/high tom, crash, ride */
#define DRM_S 16
#define DRM_G 10                /* rock funk jazz latin hiphop soul punk country pop reggae */
#define DRM_MAXH 256

typedef struct {
    int nin, nh, nout;
    float *w1, *b1, *w2, *b2, *w3, *b3;
} JamDrummer;

static const char *DRM_GROUPS[DRM_G] = { "rock", "funk", "jazz", "latin", "hiphop", "soul", "punk", "country", "pop", "reggae" };

static inline int drummer_group(const char *name) {
    for (int g = 0; g < DRM_G; g++) if (!strcmp(name, DRM_GROUPS[g])) return g;
    return -1;
}

/* Reads drummer.bin; 0 when it is there and the right shape. */
static inline int drummer_load(JamDrummer *D, const char *path) {
    memset(D, 0, sizeof *D);
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    char magic[8]; int hdr[5];
    int ok = fread(magic, 1, 8, f) == 8 && !memcmp(magic, "PSODRUM1", 8) && fread(hdr, sizeof(int), 5, f) == 5 &&
             hdr[3] == DRM_C && hdr[4] == DRM_S && hdr[0] == DRM_C * DRM_S + 1 + DRM_G && hdr[1] > 0 && hdr[1] <= DRM_MAXH &&
             hdr[2] == 3 * DRM_C * DRM_S;
    if (ok) {
        D->nin = hdr[0]; D->nh = hdr[1]; D->nout = hdr[2];
        size_t n = (size_t)D->nin * D->nh + D->nh + (size_t)D->nh * D->nh + D->nh + (size_t)D->nh * D->nout + D->nout;
        float *w = (float *)malloc(n * sizeof(float));
        ok = w && fread(w, sizeof(float), n, f) == n;
        if (ok) {
            D->w1 = w; w += (size_t)D->nin * D->nh; D->b1 = w; w += D->nh;
            D->w2 = w; w += (size_t)D->nh * D->nh; D->b2 = w; w += D->nh;
            D->w3 = w; w += (size_t)D->nh * D->nout; D->b3 = w;
        } else free(w);
    }
    fclose(f);
    if (!ok) memset(D, 0, sizeof *D);
    return ok ? 0 : -1;
}

/* score[c][s]: 1 where the style writes a hit. Out: hit chance, strength (0..1), timing (fraction of a sixteenth,
 * -0.5 early .. 0.5 late) for every drum class and sixteenth. */
static inline void drummer_play(const JamDrummer *D, const float score[DRM_C][DRM_S], float intensity, int group,
                                float p[DRM_C][DRM_S], float vel[DRM_C][DRM_S], float off[DRM_C][DRM_S]) {
    float x[DRM_C * DRM_S + 1 + DRM_G], h1[DRM_MAXH], h2[DRM_MAXH];
    memset(x, 0, sizeof x);
    for (int c = 0; c < DRM_C; c++) for (int s = 0; s < DRM_S; s++) x[c * DRM_S + s] = score[c][s];
    x[DRM_C * DRM_S] = intensity;
    if (group >= 0 && group < DRM_G) x[DRM_C * DRM_S + 1 + group] = 1.f;
    for (int j = 0; j < D->nh; j++) h1[j] = D->b1[j];
    for (int i = 0; i < D->nin; i++) {
        if (x[i] == 0.f) continue;                    /* the score is mostly rests: skip them */
        const float *w = D->w1 + (size_t)i * D->nh;
        for (int j = 0; j < D->nh; j++) h1[j] += x[i] * w[j];
    }
    for (int j = 0; j < D->nh; j++) { h1[j] = h1[j] > 0 ? h1[j] : 0; h2[j] = D->b2[j]; }
    for (int i = 0; i < D->nh; i++) {
        if (h1[i] == 0.f) continue;
        const float *w = D->w2 + (size_t)i * D->nh;
        for (int j = 0; j < D->nh; j++) h2[j] += h1[i] * w[j];
    }
    for (int j = 0; j < D->nh; j++) h2[j] = h2[j] > 0 ? h2[j] : 0;
    int n = DRM_C * DRM_S;
    float zz[3 * DRM_C * DRM_S];                      /* (nout is checked at load) */
    for (int o = 0; o < D->nout; o++) zz[o] = D->b3[o];
    for (int i = 0; i < D->nh; i++) {                 /* row by row: the weights read in order */
        if (h2[i] == 0.f) continue;
        const float *w = D->w3 + (size_t)i * D->nout;
        for (int o = 0; o < D->nout; o++) zz[o] += h2[i] * w[o];
    }
    for (int o = 0; o < D->nout; o++) {
        float z = zz[o];
        int k = o % n, c = k / DRM_S, s = k % DRM_S;
        if (o < n) p[c][s] = 1.f / (1.f + expf(-z));
        else if (o < 2 * n) vel[c][s] = 1.f / (1.f + expf(-z));
        else off[c][s] = 0.5f * tanhf(z);
    }
}
#endif
