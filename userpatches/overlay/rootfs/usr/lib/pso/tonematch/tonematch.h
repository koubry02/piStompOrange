/*
 * Tone match: what a guitar sounds like, read from a recording. Used on a song (the guitar picked out of the mix)
 * and on the pedal's own output (the player through a preset), so the two can be compared.
 *
 *  - Picking the guitar out of a song, per STFT bin: where it sits (TM_MIDDLE: the middle, TM_SIDES: what differs
 *    between left and right, as double-tracked rhythm guitars do, TM_ALL), then harmonic-percussive separation (a
 *    median across time against a median across frequency; Fitzgerald 2010) keeps the sustained, pitched part and
 *    leaves the drums; under 80 Hz (the bass and kick) and over 12 kHz (cymbals) is not looked at.
 *  - The tone: the long-term average spectrum in third-octave bands 80 Hz to 10 kHz (dB, level taken out), over the
 *    frames where the guitar plays. How driven it is: spectral flatness in 500 Hz-5 kHz (a clean note is a comb of
 *    harmonics; distortion fills between them) and the share of energy over 2 kHz. Effects: the echo (the envelope's
 *    autocorrelation at 120-900 ms, when it stands out), the room (how slowly the level falls after a note stops),
 *    and movement (how much the band levels swing at 0.5-8 Hz: chorus, phaser, tremolo).
 * Everything works on blocks of samples already in memory (the caller records); no allocation in the JACK thread.
 */
#ifndef PSO_TONEMATCH_H
#define PSO_TONEMATCH_H
#include <complex.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define TM_N 4096
#define TM_HOP 1024
#define TM_BANDS 21                 /* third octaves, 80 Hz .. 8 kHz centres */
#define TM_MEDT 17                  /* frames in the time median (about 0.36 s at 48 kHz) */
#define TM_MEDF 17                  /* bins in the frequency median */
#define TM_AC 16                    /* the echo profile: attack self-similarity at 16 lags, 100-900 ms */

enum { TM_ALL, TM_MIDDLE, TM_SIDES, TM_LEFT, TM_RIGHT };

typedef struct {
    float ltas[TM_BANDS];           /* dB, mean taken out */
    float level;                    /* dB of the guitar part, before the mean was taken out */
    float flatness;                 /* 0 clean .. 1 noise; distortion pushes it up */
    float bright;                   /* share of energy over 2 kHz (dB against 200 Hz-2 kHz) */
    float echo_ms, echo;            /* the echo's time and how clear it is (0..1) */
    float fill;                     /* how far the level dips 0.3 s after a note's peak (dB, 0 = the gap is filled) */
    float room;                     /* decay after notes, dB per second (smaller is a bigger room) */
    float move, move_hz;            /* an LFO's line in the level or balance (prominence; over 12.5 is an LFO) and its rate */
    float playing;                  /* share of frames where the guitar plays */
    float ac[TM_AC];                /* the echo profile (attacks against themselves later), when has_ac */
    int has_ac;
    int frames;
} TMTone;

static const float TM_CENTRES[TM_BANDS] = { 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
                                            2000, 2500, 3150, 4000, 5000, 6300, 8000 };

static void tm_fft(float complex *x, int n) {
    for (int i = 1, j = 0; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { float complex t = x[i]; x[i] = x[j]; x[j] = t; }
    }
    for (int len = 2; len <= n; len <<= 1) {
        float complex w = cexpf(-2.f * (float)M_PI * I / len);
        for (int i = 0; i < n; i += len) {
            float complex u = 1;
            for (int j = 0; j < len / 2; j++) {
                float complex a = x[i + j], b = x[i + j + len / 2] * u;
                x[i + j] = a + b; x[i + j + len / 2] = a - b; u *= w;
            }
        }
    }
}

static int tm_cmpf(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }
static float tm_median(float *v, int n) { qsort(v, n, sizeof *v, tm_cmpf); return v[n / 2]; }

/*
 * The tone of a stereo recording (l, r: n samples at fs; r may be l for mono). where: TM_ALL, TM_MIDDLE or TM_SIDES.
 * Works in passes over a magnitude spectrogram it allocates (frames x bins), freed before it returns.
 * Returns 0, or -1 when there is too little to go on (under 2 s, or nothing playing).
 */
static int tm_tone(const float *l, const float *r, long n, float fs, int where, TMTone *out) {
    memset(out, 0, sizeof *out);
    int nb = TM_N / 2;
    long nf = n >= TM_N ? (n - TM_N) / TM_HOP + 1 : 0;
    if (nf < (long)(2.0 * fs / TM_HOP)) return -1;
    float *S = calloc((size_t)nf * nb, sizeof(float));      /* magnitudes, the guitar part */
    float *H = calloc((size_t)nf * nb, sizeof(float));
    float complex *X = malloc(sizeof(float complex) * TM_N), *Y = malloc(sizeof(float complex) * TM_N);
    float *win = malloc(sizeof(float) * TM_N);
    if (!S || !H || !X || !Y || !win) { free(S); free(H); free(X); free(Y); free(win); return -1; }
    for (int i = 0; i < TM_N; i++) win[i] = 0.5f - 0.5f * cosf(2.f * (float)M_PI * i / TM_N);
    float binhz = fs / TM_N;
    int k_lo = (int)(80 / binhz), k_hi = (int)(12000 / binhz);
    if (k_hi > nb - 1) k_hi = nb - 1;
    /* 1. where it sits */
    for (long f = 0; f < nf; f++) {
        const float *a = l + f * TM_HOP, *b = r + f * TM_HOP;
        for (int i = 0; i < TM_N; i++) { X[i] = a[i] * win[i]; Y[i] = b[i] * win[i]; }
        tm_fft(X, TM_N); tm_fft(Y, TM_N);
        float *row = S + f * nb;
        for (int k = k_lo; k <= k_hi; k++) {
            float m = cabsf(X[k] + Y[k]) * 0.5f, s = cabsf(X[k] - Y[k]) * 0.5f;
            float v;
            float ml = cabsf(X[k]), mr = cabsf(Y[k]);
            if (where == TM_LEFT) v = ml > mr * 1.4f ? ml - mr : 0.f;          /* panned hard left: mostly there */
            else if (where == TM_RIGHT) v = mr > ml * 1.4f ? mr - ml : 0.f;
            else if (where == TM_SIDES) v = s;
            else if (where == TM_MIDDLE) v = m > s ? sqrtf(m * m - s * s) : 0.f;   /* what both sides share */
            else v = 0.5f * (cabsf(X[k]) + cabsf(Y[k]));
            row[k] = v;
        }
    }
    /* 2. the sustained part: a soft mask from the time median against the frequency median */
    float tmp[TM_MEDT > TM_MEDF ? TM_MEDT : TM_MEDF];
    for (long f = 0; f < nf; f++) {
        for (int k = k_lo; k <= k_hi; k++) {
            int c = 0;
            for (long t = f - TM_MEDT / 2; t <= f + TM_MEDT / 2; t++) if (t >= 0 && t < nf) tmp[c++] = S[t * nb + k];
            float h = tm_median(tmp, c);
            c = 0;
            for (int q = k - TM_MEDF / 2; q <= k + TM_MEDF / 2; q++) if (q >= k_lo && q <= k_hi) tmp[c++] = S[f * nb + q];
            float p = tm_median(tmp, c);
            float m = h * h / (h * h + p * p + 1e-20f);
            H[f * nb + k] = S[f * nb + k] * m;
        }
    }
    /* 3. per frame: band energies, whether the guitar plays, flatness, brightness */
    int bk[TM_BANDS + 1];
    for (int b = 0; b <= TM_BANDS; b++) {
        float edge = (b < TM_BANDS ? TM_CENTRES[b] : TM_CENTRES[TM_BANDS - 1] * 1.26f) / 1.122f;
        bk[b] = (int)(edge / binhz + 0.5f);
        if (bk[b] < k_lo) bk[b] = k_lo;
    }
    float *fe = calloc((size_t)nf, sizeof(float));                    /* frame energy (dB) */
    float *fr = calloc((size_t)nf, sizeof(float));                    /* the same before the harmonic filter */
    float *br_raw = calloc((size_t)nf, sizeof(float));                /* its high-mid against low-mid balance */
    float *flux = calloc((size_t)nf, sizeof(float));                  /* note attacks: rises in the raw 1-6 kHz spectrum */
    float *band = calloc((size_t)nf * TM_BANDS, sizeof(float));       /* band energy (power) */
    double fl_sum = 0, br_sum = 0; int fl_n = 0;
    float peak = -200;
    for (long f = 0; f < nf; f++) {
        float *h = H + f * nb;
        double e = 0;
        for (int b = 0; b < TM_BANDS; b++) {
            double s = 0;
            for (int k = bk[b]; k < bk[b + 1] && k <= k_hi; k++) s += (double)h[k] * h[k];
            band[f * TM_BANDS + b] = (float)s; e += s;
        }
        fe[f] = 10.f * log10f((float)e + 1e-20f);
        if (fe[f] > peak) peak = fe[f];
        /* unfiltered: the harmonic filter's time median smooths away a fast LFO */
        double er = 0, lo = 0, hi = 0;
        float *sr = S + f * nb;
        for (int k = bk[0]; k < bk[TM_BANDS] && k <= k_hi; k++) {
            double v = (double)sr[k] * sr[k]; er += v;
            float hz = k * binhz;
            if (hz >= 400 && hz < 1000) lo += v; else if (hz >= 1500 && hz < 4000) hi += v;
        }
        fr[f] = 10.f * log10f((float)er + 1e-20f);
        if (f > 0) {
            /* the harmonic filter takes attacks away (they are what an echo repeats): read them in the raw spectrum */
            float *pr = S + (f - 1) * nb; double fx = 0;
            for (int k = (int)(1000 / binhz); k < (int)(6000 / binhz) && k <= k_hi; k++) {
                float d = logf(sr[k] + 1e-6f) - logf(pr[k] + 1e-6f);
                if (d > 0) fx += d;
            }
            flux[f] = (float)fx;
        }
        br_raw[f] = 10.f * log10f((float)((hi + 1e-20) / (lo + 1e-20)));
    }
    /* the guitar plays where a frame is within 30 dB of the loudest ones (the 95th percentile, not one spike) */
    float *sorted = malloc(sizeof(float) * nf);
    memcpy(sorted, fe, sizeof(float) * nf);
    qsort(sorted, nf, sizeof(float), tm_cmpf);
    float loud = sorted[(long)(nf * 0.95)];
    free(sorted);
    float gate = loud - 30.f;
    double lt[TM_BANDS] = {0}; long on = 0;
    for (long f = 0; f < nf; f++) {
        if (fe[f] < gate) continue;
        on++;
        for (int b = 0; b < TM_BANDS; b++) lt[b] += band[f * TM_BANDS + b];
        /* flatness 500 Hz - 5 kHz, of the spectrum against its own outline (a running mean over about a third of
         * an octave): only how far the space between harmonics is filled counts (distortion), not the slope (an
         * EQ or a cab tilts the outline, it doesn't fill the gaps) */
        int a0 = (int)(500 / binhz), a1 = (int)(5000 / binhz);
        double lg = 0, ar = 0; int c = 0;
        for (int k = a0; k < a1; k++) {
            int w = k / 8 + 2;                               /* about a ninth of an octave each side */
            double loc = 0; int lc = 0;
            for (int q = k - w; q <= k + w; q++) if (q >= k_lo && q <= k_hi) { loc += H[f * nb + q]; lc++; }
            float v = (float)((H[f * nb + k] + 1e-9) / (loc / lc + 1e-9));
            lg += logf(v + 1e-6f); ar += v; c++;
        }
        if (c && ar > 0) { fl_sum += expf((float)(lg / c)) / (ar / c); fl_n++; }
        double lo = 0, hi = 0;
        for (int b = 0; b < TM_BANDS; b++) { if (TM_CENTRES[b] >= 2000) hi += band[f * TM_BANDS + b]; else if (TM_CENTRES[b] >= 200) lo += band[f * TM_BANDS + b]; }
        br_sum += 10.0 * log10((hi + 1e-20) / (lo + 1e-20));
    }
    if (on < 10) { free(S); free(H); free(X); free(Y); free(win); free(fe); free(band); free(fr); free(br_raw); free(flux); return -1; }
    double mean = 0;
    for (int b = 0; b < TM_BANDS; b++) { out->ltas[b] = 10.f * log10f((float)(lt[b] / on) + 1e-20f); mean += out->ltas[b]; }
    mean /= TM_BANDS;
    for (int b = 0; b < TM_BANDS; b++) out->ltas[b] -= (float)mean;
    out->level = (float)mean;
    out->flatness = fl_n ? (float)(fl_sum / fl_n) : 0.f;
    out->bright = (float)(br_sum / on);
    out->playing = (float)on / nf;
    out->frames = (int)nf;
    /* 4. the echo: repeats of each note's attack at a fixed time. The attack curve (rises of the level) is
     *    autocorrelated; an echo is a peak that stands out from the lags around it (a rhythm makes broad humps, an
     *    echo a sharp spike), and shows again at twice its time (the second repeat). */
    {
        float *on = calloc((size_t)nf, sizeof(float));
        int l0 = (int)(0.12 * fs / TM_HOP), l1 = (int)(0.9 * fs / TM_HOP);
        int L = l1 * 2 + 4;
        float *R = calloc((size_t)L + 1, sizeof(float)), *Rf = calloc((size_t)L + 1, sizeof(float));
        /* two attack curves: the rises of the guitar's level (for the echo heard: it reads best there), and the
         * rises in the raw spectrum (for the echo profile: the attacks a delay repeats, before the harmonic filter) */
        for (int which = 0; which < 2; which++) {
            float *RR = which ? Rf : R;
            for (long f = 1; f < nf; f++) {
                float d = fe[f] - fe[f - 1];
                on[f] = which ? (fe[f] > gate ? flux[f] : 0.f) : (d > 0 && fe[f] > gate ? d : 0.f);
            }
            double m = 0; for (long f = 0; f < nf; f++) m += on[f]; m /= nf;
            double r0 = 0; for (long f = 0; f < nf; f++) r0 += (on[f] - m) * (on[f] - m);
            for (int lag = 1; lag <= L && lag < nf / 2; lag++) {
                double rr = 0; for (long f = 0; f + lag < nf; f++) rr += (on[f] - m) * (on[f + lag] - m);
                RR[lag] = r0 > 0 ? (float)(rr / r0) : 0.f;
            }
        }
        float best = 0; int bl = 0;
        for (int lag = l0; lag <= l1 && 2 * lag + 2 <= L; lag++) {
            float around = 0; int c = 0;
            for (int q = lag - 4; q <= lag + 4; q++) if (q != lag && q != lag - 1 && q != lag + 1 && q > 0) { around += R[q]; c++; }
            float prom = R[lag] - (c ? around / c : 0);
            float second = R[2 * lag] - 0.5f * (R[2 * lag - 3] + R[2 * lag + 3]);
            float v = prom + 0.5f * (second > 0 ? second : 0);
            if (v > best) { best = v; bl = lag; }
        }
        out->echo = best < 0 ? 0 : best > 1 ? 1 : best;
        out->echo_ms = bl * TM_HOP * 1000.f / fs;
        /* the echo profile: R averaged in 16 slices of 100-900 ms. Alone it can't tell a delay from a riff that
         * repeats; against a render of the same riff (the player played along) the difference is the delay */
        for (int i = 0; i < TM_AC; i++) {
            float a0 = (0.1f + 0.8f * i / TM_AC) * fs / TM_HOP, a1 = (0.1f + 0.8f * (i + 1) / TM_AC) * fs / TM_HOP;
            double acc = 0; int c = 0;
            for (int lag = (int)a0; lag < (int)a1 + 1 && lag <= L; lag++) { acc += Rf[lag]; c++; }
            out->ac[i] = c ? (float)(acc / c) : 0.f;
        }
        out->has_ac = 1;
        /* how much the sound fills the gaps between notes (delay, reverb, sustain): the level 0.3 s after each
         * peak, against the peak */
        double fill = 0; int fc = 0;
        int k3 = (int)(0.3 * fs / TM_HOP);
        for (long f = 1; f + k3 < nf; f++) {
            if (fe[f] > gate + 6 && fe[f] >= fe[f - 1] && fe[f] >= fe[f + 1]) {
                float low = fe[f + 1]; for (int q = 1; q <= k3; q++) if (fe[f + q] < low) low = fe[f + q];
                fill += low - fe[f]; fc++;
            }
        }
        out->fill = fc ? (float)(fill / fc) : 0.f;           /* dB, negative: 0 is no dip at all */
        free(on); free(R); free(Rf);
    }
    /* 5. the room: after the guitar's level drops by 10 dB within a frame or two, how fast it keeps falling */
    {
        double slope = 0; int c = 0;
        float fps = fs / TM_HOP;
        for (long f = 2; f + 8 < nf; f++) {
            if (fe[f - 2] > gate + 10 && fe[f - 2] - fe[f] > 10) {
                float d = (fe[f] - fe[f + 6]) / (6.f / fps);   /* dB per second over the next six frames */
                if (d > 0) { slope += d; c++; }
            }
        }
        out->room = c ? (float)(slope / c) : 0.f;
    }
    /* 6. movement (tremolo, chorus, phaser): the level (tremolo) and the balance between low-mid and high-mid bands
     *    (phaser, chorus, vibe) wobbling while a note is held. */
    {
        float *bal = calloc((size_t)nf, sizeof(float));
        float lp = 0;
        for (long f = 0; f < nf; f++) {
            double lo = 0, hi = 0;
            for (int b = 6; b < 12; b++) lo += band[f * TM_BANDS + b];
            for (int b = 13; b < 19; b++) hi += band[f * TM_BANDS + b];
            float v = 10.f * log10f((float)((hi + 1e-20) / (lo + 1e-20)));
            lp += 0.1f * (v - lp);
            bal[f] = fe[f] > gate ? v - lp : 0.f;
        }
        /* An LFO is a sharp line in the spectrum of the level (or of the balance) at 2-12 Hz; playing makes a broad
         * spread with the rhythm's own line much less sharp. Measured: the highest line against the median there. */
        float best = 0, best_hz = 0;
        for (int which = 0; which < 2; which++) {
            int ne = 1; while (ne < nf) ne <<= 1;
            if (ne > 8192) ne = 8192;
            float complex *E = calloc((size_t)ne, sizeof(float complex));
            float sm = 0; int first = 1;
            long cnt = nf < ne ? nf : ne;
            for (long f = 0; f < cnt; f++) {
                float v = which ? br_raw[f] : fr[f];
                if (first) { sm = v; first = 0; }
                sm += 0.04f * (v - sm);                          /* slower than 1 Hz: the phrase, taken out */
                float w = 0.5f - 0.5f * cosf(2.f * (float)M_PI * f / (cnt - 1));
                E[f] = (v - sm) * w;
            }
            tm_fft(E, ne);
            float fps = fs / TM_HOP;
            int k0 = (int)(2.f * ne / fps), k1 = (int)(12.f * ne / fps);
            if (k1 >= ne / 2) k1 = ne / 2 - 1;
            int nk = k1 - k0 + 1;
            if (nk > 8) {
                float *mag = malloc(sizeof(float) * nk), *srt = malloc(sizeof(float) * nk);
                float top = 0; int tk = k0;
                for (int k = k0; k <= k1; k++) { mag[k - k0] = cabsf(E[k]); if (mag[k - k0] > top) { top = mag[k - k0]; tk = k; } }
                memcpy(srt, mag, sizeof(float) * nk);
                float med = tm_median(srt, nk);
                float prom = med > 0 ? top / med : 0;
                if (prom > best) { best = prom; best_hz = tk * fps / ne; }
                free(mag); free(srt);
            }
            free(E);
        }
        out->move = best;                                       /* 5-11.5 for playing alone, over 12.5 with a 2-12 Hz LFO */
        out->move_hz = best_hz;
        free(bal);
    }
    free(S); free(H); free(X); free(Y); free(win); free(fe); free(band); free(fr); free(br_raw); free(flux);
    return 0;
}

/* How far two tones are apart: the spectra (dB, bands weighted by how much they matter to the ear), how driven,
 * and the effects. 0 is the same. */
static float tm_distance(const TMTone *a, const TMTone *b) {
    double d = 0, w = 0;
    for (int i = 0; i < TM_BANDS; i++) {
        float wt = TM_CENTRES[i] < 150 ? 0.5f : TM_CENTRES[i] > 6000 ? 0.6f : 1.f;
        float x = a->ltas[i] - b->ltas[i];
        d += wt * x * x; w += wt;
    }
    float spec = sqrtf((float)(d / w));                       /* dB rms */
    float drive = fabsf(a->flatness - b->flatness) * 55.f;    /* 0.1 flatness apart counts as 5.5 dB (clean 0.35 .. fuzz 0.67) */
    float echo = fabsf(a->echo - b->echo) * 6.f;
    float fill = fabsf(a->fill - b->fill) * 0.25f;            /* 4 dB of gap filled counts as 1 dB */
    float ma = a->move > 12.5f ? 1.f : 0.f, mb = b->move > 12.5f ? 1.f : 0.f;   /* there or not: its size depends on the playing */
    float move = fabsf(ma - mb) * 3.f;
    float prof = 0;
    if (a->has_ac && b->has_ac) {                              /* how the attacks repeat: an echo, a delay's repeats */
        double e = 0; for (int i = 0; i < TM_AC; i++) e += (a->ac[i] - b->ac[i]) * (a->ac[i] - b->ac[i]);
        prof = 12.f * sqrtf((float)(e / TM_AC));
    }
    return spec + drive + echo + fill + move + prof;
}

/* The match EQ: what to add to `mine` to sound like `want`, in the ten Eq10 bands (31 Hz .. 16 kHz), dB, smoothed
 * and limited to +-max; scaled by amount (0..1). */
static void tm_match_eq(const TMTone *want, const TMTone *mine, float amount, float max, float eq10[10]) {
    static const float C10[10] = { 31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000 };
    float diff[TM_BANDS];
    for (int i = 0; i < TM_BANDS; i++) diff[i] = want->ltas[i] - mine->ltas[i];
    for (int j = 0; j < 10; j++) {
        /* the third-octave bands within an octave of this centre, weighted by closeness (log distance) */
        double s = 0, w = 0;
        for (int i = 0; i < TM_BANDS; i++) {
            float oct = fabsf(log2f(TM_CENTRES[i] / C10[j]));
            if (oct > 1.f) continue;
            float wt = 1.f - oct;
            s += wt * diff[i]; w += wt;
        }
        float g = w > 0 ? (float)(s / w) : 0.f;
        if (C10[j] < 60 || C10[j] > 12000) g *= 0.5f;          /* the ends: we only half know them */
        g *= amount;
        eq10[j] = g > max ? max : g < -max ? -max : g;
    }
}

/*
 * The guitars in a song. A song can hold several: rhythm guitars left and right (or double-tracked on both sides), a
 * lead in the middle, a clean verse and a driven chorus. Each place is tried (both sides, left, right, middle); a
 * place counts when the guitar there is within 15 dB of the loudest place and doesn't sound like one already found
 * (the same take heard twice). Then, in each place, the song is cut in 6 s windows; windows that sound alike
 * (by tm_distance) make one section, and sections that sound alike, apart in time, are one part.
 */
#define TM_MAXPARTS 6
typedef struct {
    int where;                      /* TM_SIDES, TM_LEFT, TM_RIGHT, TM_MIDDLE */
    float from, to;                 /* seconds: where it plays most (its longest stretch) */
    float share;                    /* share of the song it plays in */
    TMTone tone;
} TMPart;

static int tm_parts(const float *l, const float *r, long n, float fs, TMPart *parts, int maxp) {
    static const int places[4] = { TM_SIDES, TM_LEFT, TM_RIGHT, TM_MIDDLE };
    TMTone whole[4]; int ok[4];
    float best = -200;
    for (int i = 0; i < 4; i++) {
        ok[i] = tm_tone(l, r, n, fs, places[i], &whole[i]) == 0 && whole[i].playing > 0.1f;
        if (ok[i] && whole[i].level > best) best = whole[i].level;
    }
    /* left or right alone, when "both sides" already holds the same guitar louder, is that guitar */
    int np = 0;
    long win = (long)(6.0 * fs), hop = (long)(3.0 * fs);
    for (int i = 0; i < 4 && np < maxp; i++) {
        if (!ok[i] || whole[i].level < best - 15.f) continue;
        int dup = 0;
        for (int j = 0; j < np; j++) if (tm_distance(&whole[i], &parts[j].tone) < 3.f) dup = 1;
        if (dup) continue;
        /* sections in time */
        int nw = n > win ? (int)((n - win) / hop) + 1 : 1;
        if (nw > 64) nw = 64;
        TMTone w[64]; int wok[64], lab[64];
        for (int k = 0; k < nw; k++) {
            long o = (long)k * hop;
            wok[k] = tm_tone(l + o, r + o, n - o < win ? n - o : win, fs, places[i], &w[k]) == 0 && w[k].level > whole[i].level - 12.f;
            lab[k] = -1;
        }
        /* group: each window joins the first group (by its first window's tone) it sounds like, else starts one */
        int ng = 0, rep[TM_MAXPARTS], cnt[TM_MAXPARTS];
        for (int k = 0; k < nw; k++) {
            if (!wok[k]) continue;
            int g = -1;
            for (int q = 0; q < ng; q++) if (tm_distance(&w[k], &w[rep[q]]) < 5.f) { g = q; break; }
            if (g < 0 && ng < TM_MAXPARTS) { g = ng; rep[ng] = k; cnt[ng] = 0; ng++; }
            if (g >= 0) { lab[k] = g; cnt[g]++; }
        }
        if (!ng) {                                   /* too short to cut: the whole song is one part */
            parts[np].where = places[i]; parts[np].from = 0; parts[np].to = n / fs; parts[np].share = whole[i].playing;
            parts[np].tone = whole[i]; np++;
            continue;
        }
        for (int q = 0; q < ng && np < maxp; q++) {
            if (cnt[q] < 2 && ng > 1) continue;      /* one window on its own: a fill, a moment */
            /* its tone over all its windows: the longest run of them, measured as one piece */
            int bs = -1, bl = 0;
            for (int k = 0; k < nw; k++) {
                if (lab[k] != q) continue;
                int e = k; while (e + 1 < nw && lab[e + 1] == q) e++;
                if (e - k + 1 > bl) { bl = e - k + 1; bs = k; }
                k = e;
            }
            long o = (long)bs * hop, len = (long)(bl - 1) * hop + win;
            if (o + len > n) len = n - o;
            TMTone t;
            if (tm_tone(l + o, r + o, len, fs, places[i], &t)) t = w[rep[q]];
            int dup2 = 0;
            for (int j = 0; j < np; j++) if (tm_distance(&t, &parts[j].tone) < 3.f) dup2 = 1;
            if (dup2) continue;
            parts[np].where = places[i]; parts[np].from = o / fs; parts[np].to = (o + len) / fs;
            parts[np].share = (float)cnt[q] / nw; parts[np].tone = t; np++;
        }
    }
    return np;
}
#endif
