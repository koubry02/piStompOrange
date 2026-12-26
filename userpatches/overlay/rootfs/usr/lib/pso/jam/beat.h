/*
 * Jam: the beat of the guitar, for the band (docs/BAND-PLAN.md, step 1). Not realtime: pso-jam's main thread feeds
 * it what the audio thread hands over, BT_HOP samples at a time (10 ms at 48 kHz).
 *
 *   What it hears: a 2048-point FFT every 10 ms, log magnitudes in 96 bands of a semitone (40 Hz to 10 kHz) and the
 *   onset strength (each band's rise over the loudest of its neighbours a frame ago, summed, its running mean off).
 *   The beat network (beatnet.h, trained on real guitar playing) turns that into how much each frame is a beat and a
 *   downbeat, a little early (40 ms) so the band lands on the beat, and how likely each tempo is.
 *   Listening: each tempo from 40 to 240 bpm is scored by the comb (the beat output's autocorrelation at one to four
 *   beats), the network's tempo head, and a gentle preference for usual tempos. Once the same tempo has led for a
 *   second and a half and two of its bars have been heard, the band comes in; the downbeat output says where the
 *   bar's one is.
 *   Playing: dynamic programming over the beat output says where the beats are; then each expected beat is pulled
 *   towards the output's peak around it: the phase quickly, the tempo slowly, within 5 % of the tempo taken.
 *   scripts/band-train/decode.py is the same in Python (the tests compare them).
 */
#ifndef PSO_JAM_BEAT_H
#define PSO_JAM_BEAT_H
#include <complex.h>
#include <math.h>
#include <string.h>
#include "beatnet.h"

#define BT_N 2048
#define BT_HOP 480                 /* at 48 kHz: 100 frames a second */
#define BT_FPS 100.0
#define BT_LEN 1100                /* frames kept: eleven seconds */
#define BT_BANDS 96
#define BT_SHIFT -0.015            /* the beats found are this much before the beat heard (the onsets' peaks come a
                                      * little late; measured on GuitarSet players never trained on: decode.P["lead"]) */

typedef struct {
    float fs;
    float win[BT_N], buf[BT_N];
    float band_prev[BT_BANDS];
    int band_lo[BT_BANDS + 1];
    float mean;                    /* the onset strength's running mean */
    float act[BT_LEN][3];          /* per frame (ring): the network's beat and downbeat, and the note onsets */
    float tlog[BT_LEN][BN_NT];     /* its tempo head (log-likelihoods) per frame (ring) */
    float feat[BN_IN];             /* this frame's features as heard (before the network's scaling) */
    long nf;                       /* frames heard */
    double t;                      /* seconds heard (the same clock as the frames: frame f is at f / BT_FPS) */
    BeatNet net;
    /* listening (from frame `from`, when the band was armed) */
    long from;
    double est_bpm, est_since; float sure;
    /* playing */
    int locked;
    double bpm0, period, next_beat, lock_t, played_t, check_t;
    int bar_pos;                   /* after the lock: how many beats past the bar's one the first beat is (-1: unsure) */
    double prior_bpm;              /* the tempo the chosen style is usually played at (0: none) */
    long lock_f;                   /* the frame it locked at */
    int re_t, re_p;                /* re-checks in a row that disagreed with the tempo, with the beat's place */
    double phase_scale;            /* the beat-finding signal's scale (onsets: 1 / their loudest while listening) */
    float bar_sure;
} BeatTrack;

static inline void bt_init(BeatTrack *b, float fs) {
    memset(b, 0, sizeof *b);
    b->fs = fs;
    for (int i = 0; i < BT_N; i++) b->win[i] = 0.5f - 0.5f * cosf(2.f * (float)M_PI * i / BT_N);
    float binhz = fs / BT_N;
    for (int k = 0; k <= BT_BANDS; k++) {
        int bin = (int)(40.f * powf(2.f, k / 12.f) / binhz);
        if (k > 0 && bin <= b->band_lo[k - 1]) bin = b->band_lo[k - 1] + 1;
        b->band_lo[k] = bin;
    }
    bn_init(&b->net);
}

/* Listen afresh (the band armed again): forget the tempo, keep hearing. */
static inline void bt_listen(BeatTrack *b) {
    b->from = b->nf; b->locked = 0; b->est_bpm = 0; b->sure = 0; b->bar_pos = -1; b->bar_sure = 0;
}

static inline void bt_fft(float complex *x, int n) {
    for (int i = 1, j = 0; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { float complex t = x[i]; x[i] = x[j]; x[j] = t; }
    }
    for (int len = 2; len <= n; len <<= 1) {
        float complex w = cexpf(-2.f * (float)M_PI * I / len);
        for (int i = 0; i < n; i += len) {
            float complex u = 1.f;
            for (int k = 0; k < len / 2; k++) {
                float complex p = x[i + k], q = x[i + k + len / 2] * u;
                x[i + k] = p + q; x[i + k + len / 2] = p - q;
                u *= w;
            }
        }
    }
}

/* this frame's features: 48 bands (each the mean of two neighbours) and the onset strength */
static inline void bt_features(BeatTrack *b, const float *x, float *feat) {
    static float complex X[BT_N];
    memmove(b->buf, b->buf + BT_HOP, (BT_N - BT_HOP) * sizeof(float));
    memcpy(b->buf + BT_N - BT_HOP, x, BT_HOP * sizeof(float));
    for (int i = 0; i < BT_N; i++) X[i] = b->buf[i] * b->win[i];
    bt_fft(X, BT_N);
    float band[BT_BANDS];
    for (int k = 0; k < BT_BANDS; k++) {
        float s = 0;
        for (int j = b->band_lo[k]; j < b->band_lo[k + 1] && j < BT_N / 2; j++) s += crealf(X[j]) * crealf(X[j]) + cimagf(X[j]) * cimagf(X[j]);
        band[k] = log10f(1.f + 1000.f * sqrtf(s));
    }
    float flux = 0;
    for (int k = 0; k < BT_BANDS; k++) {
        float p = b->band_prev[k];
        if (k > 0 && b->band_prev[k - 1] > p) p = b->band_prev[k - 1];
        if (k + 1 < BT_BANDS && b->band_prev[k + 1] > p) p = b->band_prev[k + 1];
        if (band[k] > p) flux += band[k] - p;
    }
    memcpy(b->band_prev, band, sizeof band);
    b->mean += 0.03f * (flux - b->mean);
    float o = flux - b->mean; if (o < 0) o = 0;
    for (int k = 0; k < 48; k++) feat[k] = 0.5f * (band[2 * k] + band[2 * k + 1]);
    feat[48] = o;
}

static inline const float *bt_act(const BeatTrack *b, long f) {
    static const float zero[3] = { 0, 0, 0 };
    if (f < 0 || f >= b->nf || b->nf - f >= BT_LEN) return zero;
    return b->act[f % BT_LEN];
}

/* autocorrelation of output `col` over the last n frames (mean taken off), lags 0..maxlag */
static inline void bt_autocorr(const BeatTrack *b, int col, int n, float *ac, int maxlag) {
    double m = 0;
    for (long f = b->nf - n; f < b->nf; f++) m += bt_act(b, f)[col];
    m /= n;
    for (int L = 0; L <= maxlag; L++) {
        double s = 0;
        for (long f = b->nf - n + L; f < b->nf; f++) s += (bt_act(b, f)[col] - m) * (bt_act(b, f - L)[col] - m);
        ac[L] = (float)(s / (n - L));
    }
}

static inline double bt_ac_at(const float *ac, int maxlag, double lag) {
    if (lag < 0 || lag >= maxlag) return 0;
    int i = (int)lag; double fr = lag - i;
    return ac[i] + fr * (ac[i + 1] - ac[i]);
}

/* The decoder's settings (scripts/band-train/decode.py P, chosen on GuitarSet players the model never heard) */
#define BT_W_ONS 1.0               /* the comb over the note onsets */
#define BT_W_NET 0.0               /* the comb over the network's beat output */
#define BT_W_HEAD 0.5              /* the network's tempo head */
#define BT_PHASE_COL 2             /* where the beats are found: 0 the network's beat output, 2 the onsets */
#define BT_W_PRIOR 1.0             /* the preference for the style's tempo: its weight, centre and width (octaves) */
#define BT_PRIOR_BPM 110.0         /* with no style chosen; else the style's own tempo (b->prior_bpm) */
#define BT_PRIOR_OCT 0.5
#define BT_COMB_FLOOR 0.02
#define BT_SURE 0.0
#ifndef BT_PERIOD_GAIN
#define BT_PERIOD_GAIN 0.02        /* following: how much of a beat's timing error goes into the tempo (steady: a drummer
                                    * keeps time, it doesn't chase every note) */
#endif
#ifndef BT_PHASE_GAIN
#define BT_PHASE_GAIN 0.2          /* ... and into where the next beat falls */
#endif
#ifndef BT_RANGE
#define BT_RANGE 0.03              /* the tempo stays within this share of the one taken */
#endif
#ifndef BT_RECHECK_TEMPO
#define BT_RECHECK_TEMPO 0         /* the two-second re-check may change the tempo */
#endif
#ifndef BT_RECHECK_PHASE
#define BT_RECHECK_PHASE 1         /* ... and move the beat */
#endif

/* the best tempo over the last n frames, and how clearly it stands out: the comb (the beat output's autocorrelation
 * at one to four beats), the tempo head's log-likelihoods averaged since listening began, a gentle prior; summed */
/* the comb over column col of the last n frames: its autocorrelation at one to four beats, for each tempo of the
 * grid (ns of them), as the log of its share of the best (no less than BT_COMB_FLOOR), times w, added to sc */
static inline void bt_comb(BeatTrack *b, int col, int n, double w, double *sc, int ns) {
    static float ac[BT_LEN];
    static double c[700];
    int maxlag = (int)(BT_FPS * 60 / 40 * 4); if (maxlag > n - 2) maxlag = n - 2;
    bt_autocorr(b, col, n, ac, maxlag);
    double cmax = 1e-12;
    for (int i = 0; i < ns; i++) {
        double bpm = 40 * pow(2, i * 0.004), p = 60.0 / bpm * BT_FPS;
        c[i] = bt_ac_at(ac, maxlag, p) + 0.6 * bt_ac_at(ac, maxlag, 2 * p) + 0.3 * bt_ac_at(ac, maxlag, 3 * p) + 0.4 * bt_ac_at(ac, maxlag, 4 * p);
        if (c[i] > cmax) cmax = c[i];
    }
    for (int i = 0; i < ns; i++) { double v = c[i] / cmax; sc[i] += w * log(v < BT_COMB_FLOOR ? BT_COMB_FLOOR : v); }
}

static inline double bt_tempo(BeatTrack *b, int n, float *sure) {
    static double sc[700], tmp[700];
    int ns = 0;
    for (double e = 0; e < 2.585 && ns < 700; e += 0.004) sc[ns++] = 0;
    if (BT_W_ONS > 0) bt_comb(b, 2, n, BT_W_ONS, sc, ns);
    if (BT_W_NET > 0) bt_comb(b, 0, n, BT_W_NET, sc, ns);
    long h0 = b->nf - n + (n / 2 < 100 ? n / 2 : 100);     /* the tempo head, from a second in */
    double head[BN_NT] = { 0 }; int hn = 0;
    for (long f = h0; f < b->nf; f++) {
        if (b->nf - f >= BT_LEN) continue;
        const float *t = b->tlog[f % BT_LEN];
        for (int k = 0; k < BN_NT; k++) head[k] += t[k];
        hn++;
    }
    for (int k = 0; k < BN_NT && hn; k++) head[k] /= hn;
    int bi = 0;
    for (int i = 0; i < ns; i++) {
        double bpm = 40 * pow(2, i * 0.004);
        double v = sc[i];
        if (hn) {                                            /* the head, between its classes (log spaced) */
            double x = log(bpm / 40.0) / log(6.0) * (BN_NT - 1);
            int k = (int)x; if (k < 0) k = 0; if (k > BN_NT - 2) k = BN_NT - 2;
            double fr = x - k; if (fr < 0) fr = 0; if (fr > 1) fr = 1;
            v += BT_W_HEAD * (head[k] + fr * (head[k + 1] - head[k]));
        }
        double o = log2(bpm / (b->prior_bpm > 0 ? b->prior_bpm : BT_PRIOR_BPM)) / BT_PRIOR_OCT;
        v -= BT_W_PRIOR * 0.5 * o * o;
        sc[i] = v;
        if (v > sc[bi]) bi = i;
    }
    memcpy(tmp, sc, ns * sizeof(double));
    for (int i = 1; i < ns; i++) for (int j = i; j > 0 && tmp[j] < tmp[j - 1]; j--) { double t = tmp[j]; tmp[j] = tmp[j - 1]; tmp[j - 1] = t; }
    *sure = (float)(sc[bi] - tmp[ns / 2]);
    return 40 * pow(2, bi * 0.004);
}

/* the last beat in the last n frames at this tempo: dynamic programming over the beat output (Ellis) */
static inline double bt_last_beat(const BeatTrack *b, int n, double bpm) {
    double p = 60.0 / bpm * BT_FPS;
    static double C[BT_LEN];
    long f0 = b->nf - n;
    for (int i = 0; i < n; i++) {
        double best = 0;
        int lo = (int)(i - 2 * p), hi = (int)(i - p / 2);
        if (lo < 0) lo = 0;
        for (int j = lo; j <= hi; j++) {
            double d = log((i - j) / p), v = C[j] - 60.0 * d * d;
            if (v > best) best = v;
        }
        C[i] = bt_act(b, f0 + i)[BT_PHASE_COL] * b->phase_scale + best;
    }
    int k0 = n - (int)p; if (k0 < 0) k0 = 0;
    int bk = k0; for (int i = k0; i < n; i++) if (C[i] > C[bk]) bk = i;
    return (f0 + bk) / BT_FPS;
}

/* One hop of guitar (BT_HOP samples). */
static inline void bt_hop(BeatTrack *b, const float *x) {
    float in[BN_IN];
    bt_features(b, x, b->feat);
    for (int k = 0; k < 48; k++) in[k] = b->feat[k] / 3.f;      /* scaled as in training (train_beat.normalise) */
    in[48] = log1pf(b->feat[48]);
    bn_frame(&b->net, in);
    b->act[b->nf % BT_LEN][0] = b->net.out[0];
    b->act[b->nf % BT_LEN][1] = b->net.out[1];
    b->act[b->nf % BT_LEN][2] = in[48];                        /* log1p of the onset strength */
    memcpy(b->tlog[b->nf % BT_LEN], b->net.tempo, sizeof b->net.tempo);
    b->nf++;
    b->t = b->nf / BT_FPS;
}

/* Where the bar's one is: the downbeat output summed at each of the heard beats, by their place in a bar of `beats`.
 * Sets bar_pos (the place of the beat at `last`, 0 = the one) when one place clearly stands out. */
static inline void bt_find_one(BeatTrack *b, double last, int beats) {
    double sum[8] = { 0 }; int cnt[8] = { 0 };
    if (beats < 2 || beats > 8) return;
    for (int j = 0; ; j++) {
        double t = last - j * b->period;
        long f = (long)(t * BT_FPS + 0.5);
        if (f < b->from || b->nf - f >= BT_LEN) break;
        float pk = 0;
        for (long g = f - 3; g <= f + 3; g++) if (bt_act(b, g)[1] > pk) pk = bt_act(b, g)[1];
        sum[j % beats] += pk; cnt[j % beats]++;
    }
    int best = 0; double mean = 0;
    for (int i = 0; i < beats; i++) { if (cnt[i]) sum[i] /= cnt[i]; mean += sum[i]; }
    mean /= beats;
    for (int i = 1; i < beats; i++) if (sum[i] > sum[best]) best = i;
    b->bar_sure = (float)(sum[best] / (mean + 1e-6));
    /* j beats before `last` is the one: `last` is j beats past it */
    b->bar_pos = cnt[best] >= 2 && sum[best] > 0.15 && b->bar_sure > 1.5f ? best : -1;
}

/* After each hop. Listening: returns 0 until sure, then locks (b->locked, b->bpm0, the first beat). Playing: returns 1
 * with *beat_t when the next beat falls within `ahead` seconds (each beat once): the band schedules it. Times are
 * seconds on the frames' clock. min_listen / max_listen: how long to hear before deciding (it decides by max_listen);
 * beats: the bar the band plays (for finding the one). */
static inline int bt_step_bar(BeatTrack *b, double ahead, double *beat_t, double min_listen, double max_listen, int beats) {
    double heard = (b->nf - b->from) / BT_FPS;
    if (!b->locked) {
        if (heard < min_listen || (b->nf - b->from) % 10) return 0;
        int n = (int)(b->nf - b->from); if (n > BT_LEN - 1) n = BT_LEN - 1;
        float sure;
        double bpm = bt_tempo(b, n, &sure);
        if (b->est_bpm <= 0 || fabs(log2(bpm / b->est_bpm)) > 0.03) { b->est_bpm = bpm; b->est_since = heard; }
        b->sure = sure;
        double bar = 4 * 60.0 / b->est_bpm;
        if ((heard - b->est_since >= 1.5 && heard >= 2 * bar && sure > BT_SURE) || heard >= max_listen) {
            b->bpm0 = b->est_bpm; b->period = 60.0 / b->bpm0;
            b->phase_scale = 1.0;
            if (BT_PHASE_COL == 2) {
                float mx = 1e-9f;
                for (long f = b->nf - n; f < b->nf; f++) if (bt_act(b, f)[2] > mx) mx = bt_act(b, f)[2];
                b->phase_scale = 1.0 / mx;
            }
            double last = bt_last_beat(b, n, b->bpm0);
            bt_find_one(b, last, beats);
            b->next_beat = last;
            while (b->next_beat < b->t) { b->next_beat += b->period; if (b->bar_pos >= 0) b->bar_pos = (b->bar_pos + 1) % beats; }
            b->locked = 1; b->lock_t = b->t; b->played_t = -1; b->check_t = b->next_beat;
            b->lock_f = b->nf; b->re_t = b->re_p = 0;
        }
        return 0;
    }
    /* every two seconds, a fresh look at the last eight: the tempo, and where the beat is. Two looks in a row that
     * disagree with what the band plays, and it moves: a drummer who finds they have drifted, or took the wrong beat */
    if (b->nf - b->lock_f >= 200 && (b->nf - b->lock_f) % 200 == 0) {
        int n = (int)(b->nf - b->from); if (n > 800) n = 800;
        float sure;
        double bpm2 = bt_tempo(b, n, &sure), cur = 60.0 / b->period;
        if (BT_RECHECK_TEMPO && fabs(log2(bpm2 / cur)) > 0.04) {
            if (++b->re_t >= 2) { b->bpm0 = bpm2; b->period = 60.0 / bpm2; b->re_t = 0; b->check_t = b->next_beat; }
        } else b->re_t = 0;
        int np = n < 400 ? n : 400;
        double last = bt_last_beat(b, np, 60.0 / b->period);
        double d = fmod(last - b->next_beat, b->period);
        if (d > 0.5 * b->period) d -= b->period;
        if (d < -0.5 * b->period) d += b->period;
        if (BT_RECHECK_PHASE && fabs(d) > 0.12 * b->period) {
            if (++b->re_p >= 2) { b->next_beat += d; b->check_t = b->next_beat; b->re_p = 0; }
        } else b->re_p = 0;
    }
    /* follow: a beat whose surroundings have been heard pulls the next one */
    double w = 0.2 * b->period;
    if (b->check_t > b->next_beat + 0.5 * b->period) b->check_t = b->next_beat;
    if (b->t > b->check_t + w) {
        double check = b->check_t;
        long c = (long)(check * BT_FPS); int ww = (int)(w * BT_FPS);
        float pk = 0; long at = c;
        for (long f = c - ww; f <= c + ww; f++) { float v = bt_act(b, f)[BT_PHASE_COL] * (float)b->phase_scale; if (v > pk) { pk = v; at = f; } }
        if (pk > 0.3f) {
            double err = (at - c) / BT_FPS, p0 = 60.0 / b->bpm0;
            b->next_beat += BT_PHASE_GAIN * err;
            b->period += BT_PERIOD_GAIN * err;
            if (b->period < p0 / (1 + BT_RANGE)) b->period = p0 / (1 + BT_RANGE);
            if (b->period > p0 * (1 + BT_RANGE)) b->period = p0 * (1 + BT_RANGE);
        }
        b->check_t = check + b->period;
        if (b->check_t < b->next_beat - 0.5 * b->period) b->check_t = b->next_beat;
    }
    while (b->next_beat < b->t - 0.5 * b->period) b->next_beat += b->period;
    if (b->next_beat <= b->t + ahead && b->next_beat > b->played_t + 0.5 * b->period) {
        *beat_t = b->next_beat + BT_SHIFT;
        b->played_t = b->next_beat;
        b->next_beat += b->period;
        return 1;
    }
    return 0;
}

static inline int bt_step(BeatTrack *b, double ahead, double *beat_t, double min_listen, double max_listen) {
    return bt_step_bar(b, ahead, beat_t, min_listen, max_listen, 4);
}
#endif
