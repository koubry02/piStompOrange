/*
 * Jam: listening to the guitar (not realtime: pso-jam's main thread runs it on what the audio thread hands over).
 *
 *   Chords: every hop (about 43 ms) a 8192-point Hann FFT of the dry guitar gives a chroma vector (energy per pitch
 *   class, 70 Hz to 2 kHz, each peak's harmonics counted once towards its fundamental's class); smoothed over about
 *   a quarter second, it is matched against major, minor, power-chord and dominant-seventh templates. A chord is
 *   reported once it has won several hops in a row with a clear margin, and held through quiet moments.
 *   Key: the chroma of everything played, against Krumhansl-Kessler major and minor profiles.
 *   Note starts: spectral flux of the magnitude spectrum (log-compressed), with an adaptive threshold.
 *   Tempo: from the first few seconds of note starts (autocorrelation of the flux, 60 to 180 bpm, the beat grid
 *   that fits the note starts best); then each note start near the expected beat or half beat nudges the phase
 *   and, a little, the tempo (a phase-locked loop), so the band drifts with you but doesn't jump at every note.
 *   Level: the guitar's RMS, against the range the player has used (learnt), for "play harder, the band goes up".
 */
#ifndef PSO_JAM_ANALYSIS_H
#define PSO_JAM_ANALYSIS_H
#include <complex.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "chordnet.h"
#define AN_N 8192
#define AN_HOP 2048
#define AN_NB 72                  /* the log-frequency spectrum: one bin a semitone, C2 (65 Hz) to B7 (3951 Hz) */
#define AN_NB_LO 36               /* its first note (MIDI) */
#define AN_CTX 3                  /* hops of it the chord network reads: this one and the two before */
#ifndef AN_MIX
#define AN_MIX 0.35f              /* chords from the network's notes (chordnet.h), blended with the spectrum's peaks:
                                     better than either alone (weight chosen on GuitarSet's held-out player); 0: peaks */
#endif
#define AN_FLUX_LEN 1024          /* note-start function history, in hops (about 44 s) */

enum { CQ_NONE = -1, CQ_MAJ, CQ_MIN, CQ_POW, CQ_DOM7 };

typedef struct {
    float fs;
    float win[AN_N];
    float buf[AN_N];              /* the last AN_N input samples */
    float prev_mag[AN_N / 2];
    float chroma[12], chroma_s[12], key_hist[12];
    float flux[AN_FLUX_LEN];      /* note-start strength per hop */
    double flux_t[AN_FLUX_LEN];   /* the time of each hop (s) */
    int nflux;
    double t;                     /* seconds of input analysed */
    float flux_mean;
    /* the chord being reported, the candidate, how many hops it has won */
    int root, qual, cand_root, cand_qual, cand_n;
    float confidence;
    double chord_since;
    /* level */
    float rms, rms_slow, lo, hi;
    float db_short, db_long;      /* the guitar's level in dB: the last two seconds, the last twenty */
    long db_n;                    /* hops heard so far (both start as the plain average of everything heard) */
    double last_onset;
    float onset_strength;
    int onset_new;                /* a note started in the last hop */
    /* tempo (after a lock): period in s, the time of a beat */
    double period, beat_t;
    int locked;
    int key_root, key_minor;
    float silence;                /* seconds since the guitar was last clearly heard */
    float poly, poly_s;           /* how many notes sound at once (pitch classes that carry the sound), smoothed */
    float solo_for;               /* seconds of single-note playing */
    float chords_for;             /* seconds of several notes at once (chords again) */
    float drive;                  /* how distorted the guitar sounds: energy 2-6 kHz against 80 Hz-1 kHz, smoothed */
    float spec[AN_CTX][AN_NB];    /* the log-frequency spectrum of the last AN_CTX hops, 0..1 (spec[0]: this hop) */
    float dchroma[12];            /* the chord's notes as the network hears them (chordnet.h), summing to 1 */
    float chord_ch[12];           /* what chords are read from: dchroma and the peaks' chroma, blended (AN_MIX) */
    float bass_ch[12];            /* this hop: the lowest notes (peaks under 260 Hz, the lowest counting most), by pitch class */
} Analysis;

static const char *NOTE_NAMES[12] = { "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B" };

static inline void an_init(Analysis *a, float fs) {
    memset(a, 0, sizeof *a);
    a->fs = fs;
    for (int i = 0; i < AN_N; i++) a->win[i] = 0.5f - 0.5f * cosf(2.f * (float)M_PI * i / AN_N);
    a->root = a->cand_root = -1; a->qual = a->cand_qual = CQ_NONE;
    a->lo = 1.f; a->hi = 0.f;
    a->key_root = -1;
}

/* in-place radix-2 FFT */
static inline void an_fft(float complex *x, int n) {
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

/* chord templates: weights per pitch class above the root */
static inline float an_template(int q, int pc) {
    switch (q) {
    case CQ_MAJ: return pc == 0 ? 1.f : pc == 4 ? 0.8f : pc == 7 ? 0.9f : 0.f;
    case CQ_MIN: return pc == 0 ? 1.f : pc == 3 ? 0.8f : pc == 7 ? 0.9f : 0.f;
    case CQ_POW: return pc == 0 ? 1.f : pc == 7 ? 1.f : 0.f;
    case CQ_DOM7: return pc == 0 ? 1.f : pc == 4 ? 0.7f : pc == 7 ? 0.8f : pc == 10 ? 0.7f : 0.f;
    }
    return 0.f;
}

static const float KK_MAJ[12] = { 6.35f, 2.23f, 3.48f, 2.33f, 4.38f, 4.09f, 2.52f, 5.19f, 2.39f, 3.66f, 2.29f, 2.88f };
static const float KK_MIN[12] = { 6.33f, 2.68f, 3.52f, 5.38f, 2.60f, 3.53f, 2.54f, 4.75f, 3.98f, 2.69f, 3.34f, 3.17f };

static inline float an_corr(const float *x, const float *p, int shift) {
    float mx = 0, mp = 0;
    for (int i = 0; i < 12; i++) { mx += x[i]; mp += p[i]; }
    mx /= 12; mp /= 12;
    float sxy = 0, sxx = 0, syy = 0;
    for (int i = 0; i < 12; i++) {
        float dx = x[(i + shift) % 12] - mx, dy = p[i] - mp;
        sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
    }
    return sxy / (sqrtf(sxx * syy) + 1e-9f);
}

/* Find the tempo from the note starts since from_t: returns 1 and sets period/beat_t when there is a clear beat.
 * The autocorrelation of the note-start function at a beat, two beats and a bar (strums and chord changes repeat
 * there), at half a beat a little, with a broad preference for 70 to 150 bpm; then the beat grid's phase that
 * the strongest note starts fall on. */
static inline int an_find_tempo(Analysis *a, double from_t) {
    double hop = AN_HOP / (double)a->fs;
    int n = a->nflux < AN_FLUX_LEN ? a->nflux : AN_FLUX_LEN;
    int start = a->nflux - n;
    static float f[AN_FLUX_LEN], ac[AN_FLUX_LEN];
    int m = 0; double t0 = 0;
    for (int i = start; i < a->nflux; i++) {
        double t = a->flux_t[i % AN_FLUX_LEN];
        if (t < from_t) continue;
        if (!m) t0 = t;
        f[m++] = a->flux[i % AN_FLUX_LEN];
    }
    if (m < (int)(2.5 / hop)) return 0;
    int onsets = 0;
    double mean = 0;
    for (int i = 0; i < m; i++) mean += f[i];
    mean /= m;
    for (int i = 1; i + 1 < m; i++) if (f[i] > 1.5 * mean && f[i] >= f[i - 1] && f[i] > f[i + 1]) onsets++;
    if (onsets < 5) return 0;
    int maxlag = m * 3 / 4;
    for (int L = 1; L < maxlag; L++) {
        double s2 = 0;
        for (int i = 0; i + L < m; i++) s2 += (f[i] - mean) * (f[i + L] - mean);
        ac[L] = (float)(s2 / (m - L));
    }
    #define ACI(x) ((x) < 1 || (x) >= maxlag - 1 ? 0.0 : (double)ac[(int)(x)] + ((x) - (int)(x)) * (ac[(int)(x) + 1] - ac[(int)(x)]))
    double best = -1e30, best_bpm = 0;
    for (double bpm = 60; bpm <= 190; bpm += 0.25) {
        double p = 60.0 / bpm / hop;
        double sc = ACI(p) + 0.6 * ACI(2 * p) + 0.5 * ACI(4 * p) + 0.25 * ACI(p / 2);
        double prior = exp(-0.5 * pow(log2(bpm / 105.0) / 0.55, 2));
        sc *= 0.5 + prior;
        if (sc > best) { best = sc; best_bpm = bpm; }
    }
    if (best <= 0 || best_bpm == 0) return 0;
    /* refine: the peak of the beat's own autocorrelation near it */
    double p = 60.0 / best_bpm / hop, bp = p, bv = -1e30;
    for (double q = p * 0.97; q <= p * 1.03; q += 0.02) {
        double v = ACI(q) + 0.5 * ACI(2 * q) + 0.5 * ACI(4 * q) / 1.0;
        if (v > bv) { bv = v; bp = q; }
    }
    p = bp;
    /* the phase: where the beat grid catches the most note-start strength */
    double best_ph = 0, bs = -1;
    for (int ph = 0; ph < 32; ph++) {
        double o = p * ph / 32.0, sum = 0;
        for (double x = o; x < m - 1; x += p) {
            int i = (int)(x + 0.5);
            float v = f[i]; if (i + 1 < m && f[i + 1] > v) v = f[i + 1]; if (i > 0 && f[i - 1] > v) v = f[i - 1];
            sum += v;
        }
        if (sum > bs) { bs = sum; best_ph = o; }
    }
    a->period = p * hop;
    a->beat_t = t0 + best_ph * hop;
    a->beat_t += floor((a->t - a->beat_t) / a->period) * a->period;
    a->locked = 1;
    return 1;
}

/* How well each chord (root * 4 + quality: major, minor, power, seventh) fits a chroma; drive: how distorted the
 * guitar sounds (a driven amp makes a third of its own, so a triad must show a clearer one). */
static inline void an_scores(const float *chroma, float drive, float *sc) {
    for (int r = 0; r < 12; r++)
        for (int q = CQ_MAJ; q <= CQ_DOM7; q++) {
            float s = 0, norm = 0;
            for (int pc = 0; pc < 12; pc++) { float w = an_template(q, pc); s += w * chroma[(r + pc) % 12]; norm += w * w; }
            /* notes outside the chord count against it */
            float out = 0; for (int pc = 0; pc < 12; pc++) if (an_template(q, pc) == 0) out += chroma[(r + pc) % 12];
            s = s / sqrtf(norm) - 0.6f * out;
            /* a triad needs a real third (at least about a third as strong as the root; distortion always leaves a trace): else a power chord */
            float need = drive > 0.08f ? 0.55f : 0.35f;
            if ((q == CQ_MAJ || q == CQ_MIN) && chroma[(r + (q == CQ_MAJ ? 4 : 3)) % 12] < need * chroma[r]) s -= 0.12f;
            if (q == CQ_DOM7) s -= 0.09f;               /* a seventh chord needs its seventh clearly there */
            sc[r * 4 + q] = s;
        }
}

/* A note started at t: if near a beat (or half beat), pull the phase and, gently, the tempo towards it. */
static inline void an_follow(Analysis *a, double t, float strength) {
    if (!a->locked) return;
    double ph = (t - a->beat_t) / a->period;
    double frac = ph - floor(ph + 0.5);            /* -0.5 .. 0.5 beats off the nearest beat */
    double half = ph * 2 - floor(ph * 2 + 0.5);    /* off the nearest half beat */
    double err = fabs(frac) < 0.18 ? frac : (fabs(half) < 0.12 ? half / 2 : 9);
    if (err > 1) return;
    double w = strength > 2 * a->flux_mean ? 1.0 : 0.5;
    a->beat_t += err * a->period * 0.25 * w;       /* phase */
    a->period *= 1.0 + err * 0.02 * w;             /* tempo: at most about 0.4 % a note */
    if (a->period < 60.0 / 200) a->period = 60.0 / 200;
    if (a->period > 60.0 / 50) a->period = 60.0 / 50;
}

/* One hop of input (AN_HOP samples). */
static inline void an_hop(Analysis *a, const float *x) {
    static float complex X[AN_N];
    memmove(a->buf, a->buf + AN_HOP, (AN_N - AN_HOP) * sizeof(float));
    memcpy(a->buf + AN_N - AN_HOP, x, AN_HOP * sizeof(float));
    double e = 0;
    for (int i = 0; i < AN_HOP; i++) e += x[i] * x[i];
    a->rms = (float)sqrt(e / AN_HOP);
    a->t += AN_HOP / (double)a->fs;
    for (int i = 0; i < AN_N; i++) X[i] = a->buf[i] * a->win[i];
    an_fft(X, AN_N);
    float binhz = a->fs / AN_N;
    /* note-start strength: spectral flux below 6 kHz, log-compressed */
    float flux = 0;
    int kmax = (int)(6000 / binhz);
    static float mag[AN_N / 2];
    for (int k = 1; k < AN_N / 2; k++) mag[k] = cabsf(X[k]);
    for (int k = 2; k < kmax; k++) {
        float v = logf(1 + 100 * mag[k]), p = logf(1 + 100 * a->prev_mag[k]);
        if (v > p) flux += v - p;
    }
    memcpy(a->prev_mag, mag, sizeof mag);
    if (a->rms > 3e-3f) {
        double lo = 0, hi = 0;
        for (int k = (int)(80 / binhz); k < (int)(1000 / binhz); k++) lo += mag[k] * mag[k];
        for (int k = (int)(2000 / binhz); k < kmax; k++) hi += mag[k] * mag[k];
        float d = (float)(hi / (lo + 1e-12));
        a->drive += 0.05f * (d - a->drive);
    }
    a->flux_mean += 0.02f * (flux - a->flux_mean);
    int slot = a->nflux % AN_FLUX_LEN;
    float prevf = a->nflux ? a->flux[(a->nflux - 1) % AN_FLUX_LEN] : 0;
    a->flux[slot] = flux; a->flux_t[slot] = a->t; a->nflux++;
    /* a note start: the flux above its running mean, and above the last hop */
    a->onset_new = 0;
    if (flux > 1.8f * a->flux_mean + 0.5f && flux > prevf && a->rms > 1e-3f && a->t - a->last_onset > 0.09) {
        a->onset_new = 1; a->onset_strength = flux; a->last_onset = a->t;
        an_follow(a, a->t, flux);
    }
    /* level, and the player's range */
    a->rms_slow += 0.1f * (a->rms - a->rms_slow);
    if (a->rms > 2e-3f) {
        float d = 20.f * log10f(a->rms);
        a->db_n++;
        float k = 1.f / (float)a->db_n;                     /* until there is enough to average over: the mean so far */
        a->db_short += (k > 0.022f ? k : 0.022f) * (d - a->db_short);   /* about 2 s */
        a->db_long += (k > 0.0022f ? k : 0.0022f) * (d - a->db_long);   /* about 20 s */
    }
    /* silence: well under how the player has been playing (a ringing chord's tail counts as stopped) */
    float quiet = a->db_long != 0 ? powf(10.f, (a->db_long - 24.f) / 20.f) : 2e-3f;
    if (quiet < 2e-3f) quiet = 2e-3f;
    if (a->rms > quiet) a->silence = 0; else a->silence += AN_HOP / a->fs;
    if (a->rms_slow > 2e-3f) {
        if (a->rms_slow > a->hi) a->hi = a->rms_slow; else a->hi += 0.0005f * (a->rms_slow - a->hi);
        if (a->rms_slow < a->lo) a->lo = a->rms_slow; else a->lo += 0.0005f * (a->rms_slow - a->lo);
    }
    /* the log-frequency spectrum (the chord network's input): each FFT bin's energy shared between the two nearest
     * semitones, in dB under the hop's loudest semitone, 70 dB of range mapped to 0..1 */
    {
        memmove(a->spec[1], a->spec[0], (AN_CTX - 1) * sizeof a->spec[0]);
        double E[AN_NB] = { 0 };
        int ka = (int)(440.0 * pow(2.0, (AN_NB_LO - 0.5 - 69) / 12.0) / binhz), kb = (int)(440.0 * pow(2.0, (AN_NB_LO + AN_NB - 0.5 - 69) / 12.0) / binhz) + 1;
        if (ka < 1) ka = 1;
        if (kb > AN_N / 2 - 1) kb = AN_N / 2 - 1;
        for (int k = ka; k <= kb; k++) {
            float m = 69.f + 12.f * log2f(k * binhz / 440.f) - AN_NB_LO, fl = floorf(m), w = m - fl;
            int i = (int)fl;
            double e = (double)mag[k] * mag[k];
            if (i >= 0 && i < AN_NB) E[i] += e * (1 - w);
            if (i + 1 >= 0 && i + 1 < AN_NB) E[i + 1] += e * w;
        }
        double mx = 1e-20;
        for (int i = 0; i < AN_NB; i++) if (E[i] > mx) mx = E[i];
        for (int i = 0; i < AN_NB; i++) {
            float v = 1.f + (float)(10.0 * log10((E[i] + 1e-20) / mx)) / 70.f;
            a->spec[0][i] = v < 0 ? 0 : v;
        }
    }
    /* chroma: peaks from 70 Hz to 2 kHz; a peak that is a harmonic of a lower peak goes to that one */
    float ch[12] = { 0 };
    int k0 = (int)(70 / binhz), k1 = (int)(2000 / binhz);
    float peak_f[64], peak_m[64]; int np = 0;
    float mmax = 0; for (int k = k0; k < k1; k++) if (mag[k] > mmax) mmax = mag[k];
    for (int k = k0 + 1; k < k1 && np < 64; k++)
        if (mag[k] > mag[k - 1] && mag[k] >= mag[k + 1] && mag[k] > mmax * 0.05f) {
            float al = mag[k - 1], be = mag[k], ga = mag[k + 1];
            float d = 0.5f * (al - ga) / (al - 2 * be + ga + 1e-12f);
            peak_f[np] = (k + d) * binhz; peak_m[np] = be; np++;
        }
    for (int i = 0; i < np; i++) {
        float f = peak_f[i], m = peak_m[i];
        for (int j = 0; j < i; j++) {                 /* a harmonic (2nd to 10th) of a lower peak? (distortion makes
                                                         the 5th and 7th harmonics loud: a major third and a flat seventh) */
            float r = f / peak_f[j], h = floorf(r + 0.5f);
            if (h >= 2 && h <= 10 && fabsf(r - h) < 0.025f * h && peak_m[j] > m * 0.25f) { m *= 0.1f; break; }
        }
        float midi = 69 + 12 * log2f(f / 440.f);
        int pc = ((int)lrintf(midi) % 12 + 12) % 12;
        ch[pc] += sqrtf(m);
    }
    float sum = 0; for (int i = 0; i < 12; i++) sum += ch[i];
    if (sum > 0) for (int i = 0; i < 12; i++) ch[i] /= sum;
    memcpy(a->chroma, ch, sizeof ch);
    cn_run(&a->spec[0][0], a->dchroma);
    for (int i = 0; i < 12; i++) a->chord_ch[i] = AN_MIX * a->dchroma[i] + (1 - AN_MIX) * ch[i];
    /* the low notes: what a chord's root usually is (peaks are in rising frequency: the first strong one is the lowest) */
    memset(a->bass_ch, 0, sizeof a->bass_ch);
    {
        float w = 1.f, bsum = 0;
        for (int i = 0; i < np && peak_f[i] < 260.f; i++) {
            if (peak_m[i] < mmax * 0.15f) continue;
            int pc = ((int)lrintf(69 + 12 * log2f(peak_f[i] / 440.f)) % 12 + 12) % 12;
            a->bass_ch[pc] += w * sqrtf(peak_m[i]); w *= 0.5f;
        }
        for (int i = 0; i < 12; i++) bsum += a->bass_ch[i];
        if (bsum > 0) for (int i = 0; i < 12; i++) a->bass_ch[i] /= bsum;
    }
    /* how many notes at once: pitch classes holding a real share of this hop's sound */
    if (a->rms > 3e-3f && sum > 0) {
        int nc = 0; for (int i = 0; i < 12; i++) if (ch[i] > 0.12f) nc++;
        a->poly = (float)nc;
        a->poly_s += 0.08f * (a->poly - a->poly_s);
        if (a->poly_s < 2.2f) a->solo_for += AN_HOP / a->fs; else a->solo_for = 0;
        if (a->poly_s > 3.0f) a->chords_for += AN_HOP / a->fs; else a->chords_for = 0;
    }
    float k = a->rms > 3e-3f ? 0.35f : 0.f;           /* quiet: keep what was heard */
    for (int i = 0; i < 12; i++) { a->chroma_s[i] += k * (a->chord_ch[i] - a->chroma_s[i]); a->key_hist[i] += ch[i] * a->rms; }
    /* the best chord */
    float best = -1, second = -1; int br = -1, bq = CQ_NONE;
    static float sc[48];
    an_scores(a->chroma_s, a->drive, sc);
    for (int i = 0; i < 48; i++) {
        if (sc[i] > best) { second = best; best = sc[i]; br = i / 4; bq = i % 4; } else if (sc[i] > second) second = sc[i];
    }
    if (a->rms_slow > 3e-3f && br >= 0 && a->solo_for < 0.4f) {
        if (br == a->cand_root && bq == a->cand_qual) a->cand_n++; else { a->cand_root = br; a->cand_qual = bq; a->cand_n = 1; }
        if (a->cand_n >= 3 && (br != a->root || bq != a->qual)) {
            a->root = br; a->qual = bq; a->chord_since = a->t;
        }
        a->confidence = best - second;
    }
    /* the key, from everything played */
    float kb = -2; int kr = -1, km = 0;
    for (int r = 0; r < 12; r++) {
        float c1 = an_corr(a->key_hist, KK_MAJ, r), c2 = an_corr(a->key_hist, KK_MIN, r);
        if (c1 > kb) { kb = c1; kr = r; km = 0; }
        if (c2 > kb) { kb = c2; kr = r; km = 1; }
    }
    a->key_root = kr; a->key_minor = km;
}

static inline const char *an_chord_name(int root, int qual, char *buf) {
    if (root < 0) { strcpy(buf, ""); return buf; }
    static const char *suffix[] = { "", "m", "5", "7" };
    strcpy(buf, NOTE_NAMES[root]);
    strcat(buf, suffix[qual >= 0 && qual <= 3 ? qual : 0]);
    return buf;
}
#endif
