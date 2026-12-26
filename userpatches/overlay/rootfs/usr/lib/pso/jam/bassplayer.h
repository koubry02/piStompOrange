/*
 * Jam: the bass player. A style writes one bass bar per part; played as written every bar it is a machine. Here the
 * band picks, from bars real bass players play (bass_library.h: thousands of songs' bass parts, the patterns many of
 * them share), the ones closest to what the style writes: every written note kept, a few more allowed. It settles on
 * one for the part (a groove), and varies it as a player does: at the end of a phrase a busier bar, now and then
 * another close one. Each note keeps how hard and how far off the grid the players put it.
 */
#ifndef PSO_JAM_BASSPLAYER_H
#define PSO_JAM_BASSPLAYER_H
#include <math.h>
#include <stdint.h>
#include "bass_library.h"

static inline int bp_on(char c) { return c != '.' && c != '-' && c != 0; }

/* how close a library bar is to the written one (higher is closer); -1e9 when it drops a written note */
static inline float bp_score(const char *W, const char *L, int *extra) {
    float s = 0; int ex = 0;
    for (int i = 0; i < 16; i++) {
        int w = bp_on(W[i]), l = bp_on(L[i]);
        if (w && l) s += 2.f + (W[i] == L[i]) * 0.5f;
        else if (w && !l) return -1e9f;                       /* the style's notes are its feel: all of them stay */
        else if (!w && l) { s -= L[i] == 'x' ? 0.4f : 1.5f; ex += L[i] != 'x'; }
        if (W[i] == '-' && L[i] == '.') s -= 0.3f;             /* a written held note cut short */
    }
    if (ex > 3) s -= 4.f * (ex - 3);                          /* a few more notes, never a different line */
    *extra = ex;
    return s;
}

/* A bar for the written bar W: busy 0 the closest grooves, 1 busier ones (a phrase's end). -1 when none fits. */
static inline int bp_pick(const char *W, float busy, uint32_t *rnd) {
    int best[12]; float bs[12]; int nb = 0;
    for (int k = 0; k < BL_N; k++) {
        int ex;
        float s = bp_score(W, BL_PAT[k], &ex);
        if (s < -1e8f || ex > 5) continue;                    /* nothing real this close: the written line plays */
        s += busy * 0.8f * (ex < 3 ? ex : 3);                  /* a little busier, at a phrase's end */
        s += 0.35f * logf(1.f + BL_SONGS[k]);                  /* what many players play */
        if (nb < 12) { best[nb] = k; bs[nb] = s; nb++; }
        else {
            int lo = 0; for (int i = 1; i < 12; i++) if (bs[i] < bs[lo]) lo = i;
            if (s > bs[lo]) { best[lo] = k; bs[lo] = s; }
        }
    }
    if (!nb) return -1;
    float mx = bs[0]; for (int i = 1; i < nb; i++) if (bs[i] > mx) mx = bs[i];
    float w[12], tot = 0;
    for (int i = 0; i < nb; i++) { w[i] = expf(1.5f * (bs[i] - mx)); tot += w[i]; }
    *rnd = *rnd * 1664525u + 1013904223u;
    float r = (*rnd >> 8) / 16777216.f * tot;
    for (int i = 0; i < nb; i++) { r -= w[i]; if (r <= 0) return best[i]; }
    return best[nb - 1];
}
#endif
