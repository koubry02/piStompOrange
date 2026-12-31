/*
 * Where a first loop starts and ends, from what was played (control side, not realtime).
 *
 * A phone or a foot is late: the button comes after the music. So the loop is not what lies between two presses but the
 * bars that were played: from the first note, as many whole bars as cover the last one. Two cases:
 *   - A beat was heard while recording (a count-in, the metronome, the band's drums): its bars are known; only how many.
 *   - None was: the tempo comes from the playing. Every tempo (50 to 200 bpm) is scored by the onsets' autocorrelation at
 *     one to four beats, by how close the notes fall to its half beats counted from the first, and by a gentle
 *     preference for usual tempos. Each of the best ones is then tried with every number of bars: a loop is mostly 1, 2,
 *     4 or 8 bars long, no note is left outside, its last bar has something in it, and the button comes at its end or up
 *     to a few seconds after. The best pair wins, and its tempo is made exact on the notes themselves.
 * A last strike right on the one after the loop (many players end that way) is not part of it.
 *
 * Chosen and measured on GuitarSet (real players; docs in SPEC, the looper): scripts/looper-test/eval_end.py.
 */
#ifndef PSO_LOOPEND_H
#define PSO_LOOPEND_H
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define LE_FPS 200                    /* the sound's level, every 5 ms */
#define LE_ONS 4096                   /* notes looked at */
#define LE_LO 50.0                    /* bpm */
#define LE_NP 500                     /* tempos tried: LE_LO * 2^(i * 0.004), two octaves */

/* The weights, chosen on GuitarSet's players 0 to 3 (eval_end.py): the autocorrelation, the notes on the grid, the
 * usual tempo and its width in octaves, a last bar with nothing in it, how late the button comes. */
#define LE_WC 2.0
#define LE_WT 6.0
#define LE_CTR 108.0
#define LE_OCT 0.55
#define LE_EMPTY 2.0
#define LE_LATE 0.6

/* The level of the recording so far, frame by frame: the sound, and its treble (a pick's attack). Kept up while it is
 * being recorded, so little is left to do when the button comes. */
typedef struct {
    float *lev[2]; int cap, m;
    uint64_t off; int id;             /* the recording it is of */
    float x1, x2;                     /* the last two samples */
} LoopEnv;

static inline int le_init(LoopEnv *e, double seconds) {
    memset(e, 0, sizeof *e);
    e->cap = (int)(seconds * LE_FPS) + 2; e->id = -1;
    e->lev[0] = (float *)calloc(e->cap, sizeof(float)); e->lev[1] = (float *)calloc(e->cap, sizeof(float));
    return e->lev[0] && e->lev[1] ? 0 : -1;
}

static inline void le_start(LoopEnv *e) { e->m = 0; e->x1 = e->x2 = 0; }

/* p: the recording (interleaved stereo), n frames of it so far */
static inline void le_feed(LoopEnv *e, const float *p, uint32_t n, float fs) {
    int hop = (int)(fs / LE_FPS);
    while (e->m < e->cap && (uint64_t)(e->m + 1) * hop <= n) {
        const float *x = p + 2ull * e->m * hop;
        float a = 0, b = 0, x1 = e->x1, x2 = e->x2;
        for (int i = 0; i < hop; i++) {
            float s = 0.5f * (x[2 * i] + x[2 * i + 1]), d = s - 2 * x1 + x2;
            a += s * s; b += d * d;
            x2 = x1; x1 = s;
        }
        e->x1 = x1; e->x2 = x2;
        e->lev[0][e->m] = sqrtf(a / hop); e->lev[1][e->m] = sqrtf(b / hop);
        e->m++;
    }
}

static inline int le_cmpf(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }

/* the mean of the loudest `k` of v[0..m) */
static inline float le_top(const float *v, int m, int k, float *tmp) {
    memcpy(tmp, v, m * sizeof(float));
    qsort(tmp, m, sizeof(float), le_cmpf);
    if (k < 1) k = 1;
    if (k > m) k = m;
    double s = 0;
    for (int i = m - k; i < m; i++) s += tmp[i];
    return (float)(s / k);
}

/* How strongly a note starts in each frame: the rise of the level over the loudest of 10 and 15 ms before, for the
 * sound and for its treble; a rise that is small next to the playing (a string beating as it dies) counts for little. */
static inline void le_onsets(const LoopEnv *e, float *f, float *tmp) {
    int m = e->m;
    memset(f, 0, m * sizeof(float));
    for (int b = 0; b < 2; b++) {
        const float *v = e->lev[b];
        float pk = le_top(v, m, m / 50, tmp) + 1e-9f;
        for (int i = 0; i < m; i++) tmp[i] = logf(v[i] / pk + 0.03f);
        for (int i = 0; i < m; i++) {
            int p2 = i >= 2 ? i - 2 : 0, p3 = i >= 3 ? i - 3 : 0;
            float was = tmp[p2] > tmp[p3] ? tmp[p2] : tmp[p3], lw = v[p2] > v[p3] ? v[p2] : v[p3];
            float up = tmp[i] - was, big = (v[i] - lw) / pk / 0.06f;
            if (up > 0 && big > 0) f[i] += up * (big > 1 ? 1 : big);
        }
    }
}

typedef struct {
    uint32_t start, len;              /* frames: the loop, in the recording (len 0: could not tell) */
    float bpm; int beats;             /* its tempo and length in beats; 0 when a beat was heard (it has that one) */
    double beat;                      /* frames per beat */
} LoopEnd;

/* How usual a loop of b bars is. */
static inline double le_bars_prior(int b) {
    switch (b) {
    case 1: return -1.6; case 2: return -0.3; case 4: return 0; case 8: return -0.2; case 16: return -0.6;
    case 3: return -2.2; case 6: return -1.8; case 12: return -1.2;
    }
    return -3.0;
}

/* n: frames recorded when the button came. beat: frames per beat when one was heard (0: none). at_one: the recording
 * began on the beat's one (nothing is cut from its start). bars: how many are wanted (0: as many as were played).
 * hint: a tempo it may well be in (the preset's), 0 none. */
static inline LoopEnd le_find(const LoopEnv *e, uint32_t n, float fs, double beat, int at_one, int bars, int bpb, double hint) {
    LoopEnd out = { 0, 0, 0, 0, 0 };
    int hop = (int)(fs / LE_FPS), m = e->m;
    if (m < LE_FPS / 5 || bpb < 1) return out;
    float *f = (float *)malloc(m * sizeof(float)), *tmp = (float *)malloc(m * sizeof(float)), *g = NULL;
    int *on = (int *)malloc(LE_ONS * sizeof(int));
    if (!f || !tmp || !on) goto done;
    le_onsets(e, f, tmp);
    /* the notes: peaks over a share of the strongest, 60 ms apart or more */
    float th = 0.22f * le_top(f, m, m / 200, tmp);
    int no = 0;
    for (int i = 0; i + 1 < m; i++) {
        if (f[i] <= th || (i && f[i] < f[i - 1]) || f[i] <= f[i + 1]) continue;
        if (no && i - on[no - 1] < 12) { if (f[i] > f[on[no - 1]]) on[no - 1] = i; }
        else if (no < LE_ONS) on[no++] = i;
    }
    /* a recording that starts loud, with no note in its first tenth of a second, began on one (strummed on the press) */
    if (no && no < LE_ONS && on[0] > 20 && e->lev[0][1] > 0.12f * le_top(e->lev[0], m, m / 50, tmp)) {
        memmove(on + 1, on, no * sizeof(int));
        on[0] = 0; no++;
        if (f[0] < f[on[1]]) f[0] = f[on[1]];
    }
    if (!no || (no < 3 && beat <= 0)) goto done;
    int s = at_one ? 0 : on[0], last = on[no - 1];
    double nf = (double)n / hop - s;               /* the button, in frames from the start */
    /* the notes as strengths: no single one decides */
    for (int i = 0; i < no; i++) tmp[i] = f[on[i]];
    qsort(tmp, no, sizeof(float), le_cmpf);
    float cap = 2 * (no & 1 ? tmp[no / 2] : 0.5f * (tmp[no / 2 - 1] + tmp[no / 2]));

    static const double SG = 6.0;                  /* how close to a half beat a note is on it: 30 ms */
    double ll[LE_NP], per[LE_NP]; int np = 0;
    if (beat > 0) { per[0] = beat / hop; ll[0] = 0; np = 1; }
    else {
        /* the onsets a little blurred, and their autocorrelation (of the first minute) */
        int s0 = s >= 2 ? s - 2 : 0, L = last + 8 - s0;
        if (s0 + L > m) L = m - s0;
        if (L > 60 * LE_FPS) L = 60 * LE_FPS;
        int maxlag = (int)(60 / LE_LO * LE_FPS * 4) + 2;
        g = (float *)calloc(L + maxlag + 2, sizeof(float));
        if (!g) goto done;
        float *ac = g + L;
        double hn[9], hs = 0, mean = 0;
        for (int j = 0; j < 9; j++) { hn[j] = 0.5 - 0.5 * cos(2 * M_PI * j / 8); hs += hn[j]; }
        for (int i = 0; i < L; i++) {
            double v = 0;
            for (int j = -4; j <= 4; j++) { int q = s0 + i + j; if (q >= 0 && q < m) v += hn[j + 4] * f[q]; }
            g[i] = (float)(v / hs); mean += g[i];
        }
        for (int i = 0; i < L; i++) g[i] -= (float)(mean / L);
        for (int lag = 0; lag < maxlag && lag < L; lag++) {
            float v = 0;
            for (int i = lag; i < L; i++) v += g[i] * g[i - lag];
            ac[lag] = v;                           /* overwrites nothing of g: ac starts after it */
        }
        double a0 = ac[0] + 1e-9, comb[LE_NP], cm = 1e-9, wsum = 0;
        for (int i = 0; i < no; i++) wsum += f[on[i]] < cap ? f[on[i]] : cap;
        #define LE_AC(x) ({ double x_ = (x); int i_ = (int)x_; double r_ = x_ - i_; \
                            x_ < L - 2 && i_ + 1 < maxlag ? (ac[i_] * (1 - r_) + ac[i_ + 1] * r_) / a0 : 0.0; })
        for (int i = 0; i < LE_NP; i++) {
            double p = per[i] = 60.0 / (LE_LO * pow(2, i * 0.004)) * LE_FPS;
            comb[i] = LE_AC(p) + 0.6 * LE_AC(2 * p) + 0.3 * LE_AC(3 * p) + 0.5 * LE_AC(4 * p);
            if (comb[i] > cm) cm = comb[i];
        }
        for (int i = 0; i < LE_NP; i++) {
            double p = per[i], gr = 0, c = comb[i] / cm, base = 4 * SG * 0.886 * 2 / p, bpm = 60.0 * LE_FPS / p;
            for (int j = 0; j < no; j++) {
                double h = (on[j] - s) / p * 2, d = fabs(h - floor(h + 0.5)) * p / 2;
                if (d < 3 * SG) gr += (f[on[j]] < cap ? f[on[j]] : cap) * exp(-(d / SG) * (d / SG));
            }
            double o = log2(bpm / LE_CTR) / LE_OCT;
            ll[i] = LE_WC * log(c > 0.05 ? c : 0.05) + LE_WT * (gr / (wsum + 1e-9) - (base < 1 ? base : 1)) - 0.5 * o * o;
            if (hint > 0) { double h = log2(bpm / hint) / 0.03; ll[i] += exp(-h * h); }
        }
        np = LE_NP;
    }

    double best = -1e9, bp = 0; int bb = 0;
    double floor_ll = -1e9;
    for (int i = 0; i < np; i++) if (ll[i] > floor_ll) floor_ll = ll[i];
    floor_ll -= 8;                                 /* tempos far behind can't win */
    for (int i = 0; i < np; i++) {
        if (ll[i] < floor_ll) continue;
        double p = per[i], bar = p * bpb;
        int b0 = bars > 0 ? bars : 1, b1 = bars > 0 ? bars : (int)(nf / bar) + 1;
        if (b1 > 64) b1 = 64;
        for (int b = b0; b <= b1; b++) {
            double E = b * bar, late = (nf - E) / LE_FPS;
            if (E < LE_FPS * 0.8) continue;
            double w = 1.2 * exp(-(late / 0.12) * (late / 0.12)), q = ll[i];
            if (!bars) q += le_bars_prior(b);
            if (late >= 0) { if (late > 1) w -= 0.35 * (late - 1); if (late > bar / LE_FPS) w -= late - bar / LE_FPS; }
            else { double x = -late * LE_FPS / p - 0.15; if (x > 0) w -= 6 * x; }
            q += LE_LATE * w;
            double lim = E - (0.12 * p < 14 ? 0.12 * p : 14);
            int past = 0, inlast = 0;
            for (int j = no - 1; j >= 0 && on[j] - s > E - bar - 0.15 * p; j--) { inlast = 1; if (on[j] - s > lim) past++; }
            if (!bars && b > 1 && !inlast) q -= LE_EMPTY;
            if (past) {
                double k = last - s;               /* one strike on the next one closes the loop; more were meant to be in it */
                if (past == 1 && fabs(k - E) < (0.2 * p < 20 ? 0.2 * p : 20)) q -= 0.5 + (late > 1 ? 0.6 * (late - 1) : 0);
                else q -= 4 * past;
            }
            if (q > best) { best = q; bp = p; bb = b; }
        }
    }
    if (!bb) goto done;
    if (beat <= 0) {
        /* the tempo exactly: the line through the notes that fall on half beats */
        double p = bp;
        for (int r = 0; r < 3; r++) {
            double a = 0, c = 0; int k = 0;
            for (int j = 0; j < no; j++) {
                double t = on[j] - s, h = floor(t / p * 2 + 0.5);
                if (h < 1 || fabs(t - h * p / 2) >= 0.12 * p) continue;
                double w = f[on[j]] < cap ? f[on[j]] : cap;
                a += w * t * h / 2; c += w * h * h / 4; k++;
            }
            if (k < 3) break;
            double pn = a / c;
            if (fabs(pn / p - 1) > 0.03) break;
            p = pn;
        }
        bp = p;
        out.bpm = (float)(60.0 * LE_FPS / bp); out.beats = bb * bpb;
    }
    out.beat = bp * hop;
    /* the loop starts just before its first note, so the attack is whole; its last moments are that much shorter */
    int pre = (int)(0.012f * fs);
    out.start = s * hop > pre ? (uint32_t)(s * hop - pre) : 0;
    if (at_one) out.start = 0;
    out.len = (uint32_t)(bb * bpb * (beat > 0 ? beat : out.beat) + 0.5);
done:
    free(f); free(tmp); free(on); free(g);
    return out;
}

/* A later track: how many rounds of the first loop (`master` frames) it takes. The nearest number, but a last round with
 * nothing played in it was only the button coming late. */
static inline uint32_t le_rounds(const LoopEnv *e, uint32_t n, float fs, uint32_t master) {
    uint32_t k = (uint32_t)floor((double)n / master + 0.5);
    if (k < 1) k = 1;
    int hop = (int)(fs / LE_FPS), m = e->m;
    float *f = (float *)malloc((m + 1) * sizeof(float)), *tmp = (float *)malloc((m + 1) * sizeof(float));
    if (f && tmp && m > 2 && k > 1) {
        le_onsets(e, f, tmp);
        float th = 0.22f * le_top(f, m, m / 200, tmp);
        int last = 0;
        for (int i = 1; i < m; i++) if (f[i] > th) last = i;
        double slack = 0.1 * master < 0.2 * fs ? 0.1 * master : 0.2 * fs;
        while (k > 1 && (double)last * hop < (k - 1.0) * master + slack) k--;
    }
    free(f); free(tmp);
    return k * master;
}

/* What rang on after the loop's end is heard at its start, as it would be if the playing went round: from the end to the
 * next note, or half a bar, fading. p: the recording, n frames of it; the loop is [start, start + len). */
static inline void le_wrap_tail(const LoopEnv *e, float *p, uint32_t n, float fs, uint32_t start, uint32_t len, double beat) {
    uint64_t end = (uint64_t)start + len;
    int hop = (int)(fs / LE_FPS), m = e->m;
    if (end + hop * 4 >= n || !len) return;
    uint32_t tail = (uint32_t)(n - end), most = beat > 0 ? (uint32_t)(2 * beat) : (uint32_t)fs;
    if (tail > most) tail = most;
    if (tail > len / 2) tail = len / 2;
    float *f = (float *)malloc((m + 1) * sizeof(float)), *tmp = (float *)malloc((m + 1) * sizeof(float));
    if (f && tmp && m > 2) {
        le_onsets(e, f, tmp);
        float th = 0.15f * le_top(f, m, m / 200, tmp);
        for (int i = (int)(end / hop); i < m && (uint64_t)i * hop < end + tail; i++)
            if (f[i] > th) { int64_t cut = (int64_t)(i - 3) * hop - (int64_t)end; tail = cut > 0 ? (uint32_t)cut : 0; break; }
        if (tail > (uint32_t)(0.02f * fs))
            for (uint32_t i = 0; i < tail; i++) {
                float g = 1.f - (float)i / tail; g *= g;
                p[2 * (start + (uint64_t)i)] += g * p[2 * (end + i)];
                p[2 * (start + (uint64_t)i) + 1] += g * p[2 * (end + i) + 1];
            }
    }
    free(f); free(tmp);
}
#endif
