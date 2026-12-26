/*
 * Jam: the beat of the guitar, for the band (docs/BAND-PLAN.md, step 1). Not realtime: pso-jam's main thread feeds
 * it what the audio thread hands over, BT_HOP samples at a time (10 ms at 48 kHz).
 *
 *   Note starts: a 2048-point FFT every 10 ms, log magnitudes in twelfths of an octave (40 Hz to 8 kHz); the rise of
 *   each band over the loudest of its neighbours a frame ago (SuperFlux: a vibrato or a bend isn't a new note),
 *   summed, the running mean taken off. Ten times finer than the 43 ms chord analysis.
 *   Tempo: the onset curve's autocorrelation over the last seconds, read at each candidate tempo and its multiples
 *   (a comb), with a preference for 70 to 160 bpm. Several candidates are kept; half and double time are told apart
 *   by which beat level carries the strongest note starts. A tempo is taken once it agrees with itself for over a
 *   second and a half, at least two of its bars have been heard, and the comb is clearly peaked.
 *   Beats: dynamic programming over the onset curve at that tempo (the best chain of beats, each near one period
 *   after the last, landing on note starts) gives where the beats are; from then on each expected beat is pulled
 *   towards the note starts around it: the phase quickly, the tempo slowly and within a few percent of what was
 *   taken. A clear, lasting change of tempo (a new song) is taken again.
 */
#ifndef PSO_JAM_BEAT_H
#define PSO_JAM_BEAT_H
#include <complex.h>
#include <math.h>
#include <string.h>

#define BT_N 2048
#define BT_HOP 480                 /* at 48 kHz: 100 frames a second */
#define BT_LEN 1024                /* onset curve kept: about ten seconds */
#define BT_BANDS 96

typedef struct {
    float fs, fps;
    float win[BT_N], buf[BT_N];
    float band_prev[BT_BANDS];
    int band_lo[BT_BANDS + 1];
    float odf[BT_LEN];             /* onset strength per frame (ring) */
    long nf;                       /* frames so far */
    float mean, var;               /* running mean and spread of the raw onset strength */
    float level;                   /* the input's loudness, smoothed */
    double t;                      /* seconds analysed */
    /* tempo */
    double cand_bpm[4]; float cand_score[4]; int ncand;
    double est_bpm, est_since;     /* the current estimate and since when it has held (s) */
    float peak;                    /* how peaked the comb is (best against the median) */
    /* beats, once locked */
    int locked;
    double bpm0;                   /* the tempo taken */
    double period, next_beat;      /* seconds */
    double lock_t;
    long beats_played;
    double played_t;               /* the last beat handed to the band */
    int heard;                     /* frames of playing since the start (to know two bars have been heard) */
    double change_since, change_bpm;
} BeatTrack;

static inline void bt_init(BeatTrack *b, float fs) {
    memset(b, 0, sizeof *b);
    b->fs = fs; b->fps = fs / BT_HOP;
    for (int i = 0; i < BT_N; i++) b->win[i] = 0.5f - 0.5f * cosf(2.f * (float)M_PI * i / BT_N);
    float binhz = fs / BT_N;
    for (int k = 0; k <= BT_BANDS; k++) {
        float f = 40.f * powf(2.f, k / 12.f);
        int bin = (int)(f / binhz);
        if (k > 0 && bin <= b->band_lo[k - 1]) bin = b->band_lo[k - 1] + 1;
        b->band_lo[k] = bin;
    }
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

static inline float bt_odf_at(const BeatTrack *b, long f) {
    if (f < 0 || f >= b->nf || b->nf - f > BT_LEN) return 0.f;
    return b->odf[f % BT_LEN];
}

/* the autocorrelation of the onset curve over the last n frames, lags 0..maxlag */
static inline void bt_autocorr(const BeatTrack *b, int n, float *ac, int maxlag) {
    long end = b->nf;
    for (int L = 0; L <= maxlag; L++) {
        double s = 0;
        for (long f = end - n + L; f < end; f++) s += bt_odf_at(b, f) * bt_odf_at(b, f - L);
        ac[L] = (float)(s / (n - L + 1));
    }
}

static inline double bt_ac_at(const float *ac, int maxlag, double lag) {
    if (lag < 1 || lag >= maxlag - 1) return 0;
    int i = (int)lag; double fr = lag - i;
    return ac[i] + fr * (ac[i + 1] - ac[i]);
}

/* Tempo candidates from the last `secs` seconds: a comb over the autocorrelation, with a tempo preference. */
static inline void bt_tempo(BeatTrack *b, double secs) {
    int n = (int)(secs * b->fps);
    if (n > b->nf) n = (int)b->nf;
    if (n > BT_LEN - 1) n = BT_LEN - 1;
    int maxlag = (int)(b->fps * 60.0 / 40.0 * 4);   /* four beats at 40 bpm */
    if (maxlag > n - 1) maxlag = n - 1;
    static float ac[BT_LEN];
    bt_autocorr(b, n, ac, maxlag);
    static double sc[800];
    int ns = 0;
    double best = -1e30, sum = 0; double vals[800];
    for (double bpm = 50; bpm <= 220 && ns < 800; bpm *= 1.005, ns++) {
        double p = 60.0 / bpm * b->fps;
        double s = bt_ac_at(ac, maxlag, p) + 0.5 * bt_ac_at(ac, maxlag, 2 * p) + 0.33 * bt_ac_at(ac, maxlag, 3 * p)
                 + 0.25 * bt_ac_at(ac, maxlag, 4 * p);
        double prior = exp(-0.5 * pow(log2(bpm / 110.0) / 0.6, 2));
        s *= 0.35 + prior;
        sc[ns] = s; vals[ns] = bpm;
        if (s > best) best = s;
        sum += s > 0 ? s : 0;
    }
    /* peaks, best first */
    b->ncand = 0;
    for (int k = 0; k < 4; k++) {
        int bi = -1; double bv = 0;
        for (int i = 1; i + 1 < ns; i++) {
            if (sc[i] <= 0 || sc[i] < sc[i - 1] || sc[i] < sc[i + 1]) continue;
            int taken = 0;
            for (int j = 0; j < b->ncand; j++) if (fabs(log2(vals[i] / b->cand_bpm[j])) < 0.04) taken = 1;
            if (!taken && sc[i] > bv) { bv = sc[i]; bi = i; }
        }
        if (bi < 0) break;
        b->cand_bpm[b->ncand] = vals[bi]; b->cand_score[b->ncand] = (float)bv; b->ncand++;
    }
    double mean = sum / ns;
    b->peak = (float)(best / (mean + 1e-9));
}

/* Half or double: of a tempo and its double, which beat level the strongest note starts fall on. A strummed
 * eighth-note pattern accents the beats (bigger strums, chord changes); the in-between strums are lighter. */
static inline double bt_pick_level(BeatTrack *b, double bpm, int n) {
    double cands[3] = { bpm / 2, bpm, bpm * 2 };
    double best = bpm, bs = -1;
    for (int c = 0; c < 3; c++) {
        double bp = cands[c];
        if (bp < 55 || bp > 210) continue;
        double p = 60.0 / bp * b->fps;
        /* the phase whose grid catches the most onset strength, and how much more than the off-grid */
        double on = 0, off = 0;
        for (int ph = 0; ph < 16; ph++) {
            double o = p * ph / 16.0, s_on = 0, s_off = 0; int k = 0;
            for (double x = b->nf - n + o; x < b->nf; x += p, k++) {
                long f = (long)(x + 0.5);
                float v = bt_odf_at(b, f); if (bt_odf_at(b, f - 1) > v) v = bt_odf_at(b, f - 1); if (bt_odf_at(b, f + 1) > v) v = bt_odf_at(b, f + 1);
                s_on += v;
                long g = (long)(x + p / 2 + 0.5);
                float w = bt_odf_at(b, g); if (bt_odf_at(b, g - 1) > w) w = bt_odf_at(b, g - 1); if (bt_odf_at(b, g + 1) > w) w = bt_odf_at(b, g + 1);
                s_off += w;
            }
            if (k && s_on > on) { on = s_on / k; off = s_off / k; }
        }
        double contrast = on / (off + 1e-6);
        double prior = exp(-0.5 * pow(log2(bp / 110.0) / 0.6, 2));
        double s = contrast * (0.4 + prior);
        if (s > bs) { bs = s; best = bp; }
    }
    return best;
}

/* Where the beats are at this tempo: dynamic programming over the last n frames (Ellis), the last beat found. */
static inline double bt_last_beat(BeatTrack *b, double bpm, int n) {
    double p = 60.0 / bpm * b->fps;
    static double C[BT_LEN]; static int from[BT_LEN];
    long f0 = b->nf - n;
    double sd = sqrt(b->var) + 1e-6;
    double alpha = 100.0;
    for (int i = 0; i < n; i++) {
        double o = bt_odf_at(b, f0 + i) / sd;
        double bestv = -1e30; int bj = -1;
        int lo = i - (int)(2 * p), hi = i - (int)(p / 2);
        for (int j = lo > 0 ? lo : 0; j <= hi; j++) {
            double d = log((i - j) / p);
            double v = C[j] - alpha * d * d;
            if (v > bestv) { bestv = v; bj = j; }
        }
        C[i] = o + (bj >= 0 ? bestv : 0);
        from[i] = bj;
    }
    /* the last beat: the best end in the last period */
    int bi = n - 1; double bv = -1e30;
    for (int i = n - 1; i >= n - (int)p && i >= 0; i--) if (C[i] > bv) { bv = C[i]; bi = i; }
    return (f0 + bi) / (double)b->fps;
}

/* One hop of guitar (BT_HOP samples). */
static inline void bt_hop(BeatTrack *b, const float *x) {
    static float complex X[BT_N];
    memmove(b->buf, b->buf + BT_HOP, (BT_N - BT_HOP) * sizeof(float));
    memcpy(b->buf + BT_N - BT_HOP, x, BT_HOP * sizeof(float));
    double e = 0;
    for (int i = 0; i < BT_HOP; i++) e += x[i] * x[i];
    float rms = (float)sqrt(e / BT_HOP);
    b->level += 0.05f * (rms - b->level);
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
    /* take off the running mean (about a third of a second), keep the rise */
    b->mean += 0.03f * (flux - b->mean);
    float o = flux - b->mean; if (o < 0) o = 0;
    b->var += 0.01f * (o * o - b->var);
    if (rms < 2e-4f) o = 0;
    b->odf[b->nf % BT_LEN] = o;
    b->nf++;
    b->t = b->nf / (double)b->fps;
    if (rms > 2e-3f) b->heard++;
}

/* Called after each hop: finds the tempo, locks, follows. Returns 1 when a beat is due within `ahead` seconds and
 * hasn't been handed out yet (its time in *beat_t): the band schedules it. */
static inline int bt_step(BeatTrack *b, double ahead, double *beat_t) {
    if (!b->locked) {
        if (b->heard < (int)(1.2 * b->fps) || b->nf % 10) return 0;     /* re-estimate every 100 ms */
        double win = b->t < 8 ? b->t : 8;
        bt_tempo(b, win);
        if (!b->ncand) return 0;
        double bpm = bt_pick_level(b, b->cand_bpm[0], (int)(win * b->fps));
        if (b->est_bpm > 0 && fabs(log2(bpm / b->est_bpm)) < 0.03) { /* agrees */ }
        else { b->est_bpm = bpm; b->est_since = b->t; }
        double bar = 4 * 60.0 / b->est_bpm;
        int sure = b->t - b->est_since > 1.5 && b->heard / b->fps > 2 * bar * 0.8 && b->peak > 1.6;
        if (sure || (b->t > 10 && b->heard / b->fps > 4)) {
            b->bpm0 = b->est_bpm;
            b->period = 60.0 / b->bpm0;
            int n = (int)(win * b->fps);
            double last = bt_last_beat(b, b->bpm0, n);
            b->next_beat = last; while (b->next_beat < b->t) b->next_beat += b->period;
            b->locked = 1; b->lock_t = b->t; b->played_t = -1;
        }
        return 0;
    }
    /* follow: once a beat's surroundings have been heard (a fifth of a beat after it), pull towards the note starts */
    double window = 0.2 * b->period;
    static double pending = -1;
    if (pending < 0) pending = b->next_beat;
    if (b->t > pending + window) {
        long c = (long)(pending * b->fps);
        int w = (int)(window * b->fps);
        double sw = 0, st = 0, peakv = 0;
        for (long f = c - w; f <= c + w; f++) {
            float v = bt_odf_at(b, f);
            double d = (f - c) / (double)w;
            double g = exp(-2.0 * d * d) * v;
            sw += g; st += g * (f - c);
            if (v > peakv) peakv = v;
        }
        if (sw > 0 && peakv > 1.5 * sqrt(b->var)) {
            double err = st / sw / b->fps;                  /* s: positive, the playing is later than expected */
            b->next_beat += 0.35 * err;
            b->period += 0.08 * err;
            if (b->period < 60.0 / b->bpm0 / 1.05) b->period = 60.0 / b->bpm0 / 1.05;
            if (b->period > 60.0 / b->bpm0 * 1.05) b->period = 60.0 / b->bpm0 * 1.05;
        }
        pending += b->period;
        while (pending < b->t - window) pending += b->period;
    }
    /* the next beat to hand out */
    double nb = b->next_beat;
    while (nb < b->t - 0.5 * b->period) nb += b->period;
    b->next_beat = nb;
    if (nb <= b->t + ahead && nb > b->played_t + 0.5 * b->period) {
        b->played_t = nb;
        *beat_t = nb;
        b->next_beat = nb + b->period;
        return 1;
    }
    return 0;
}
#endif
