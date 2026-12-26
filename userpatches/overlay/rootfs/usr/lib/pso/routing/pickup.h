/*
 * Pickup: turns the guitar's own pickup into another one (single coil, P90, humbucker, active) or into an acoustic
 * guitar. Included by pso-routing.c (same LV2 bundle). docs/PICKUP.md explains it; scripts/pickup-test tests it.
 *
 * A magnetic pickup with its pots and cable is a resonant low-pass: a peak somewhere between 1.5 kHz (a hot
 * humbucker into a long cable) and 5 kHz (a vintage single coil), then a steep roll-off. Most of what tells pickups
 * apart is that peak (its frequency and how sharp it is), so:
 *   - the guitar's own peak is found while it plays (Auto), or taken from the type chosen;
 *   - the block undoes it and puts the chosen pickup's in its place: one filter, the ratio of the two resonances
 *     (the classic circuit-inversion idea), level-matched in the middle so switching doesn't jump in volume;
 *   - Acoustic undoes it to a piezo's flat response, then adds a body (its air and top resonances).
 * What a pickup can't change (how the strings move, the two coils of a humbucker hearing a wider part of the
 * string) is approximated by the position EQ.
 *
 * Auto: the level in thirds of an octave from 630 Hz to 10 kHz is gathered while the guitar plays (a few seconds),
 * then fitted with "string tilt + one resonance"; the best peak frequency and sharpness are the guitar's. It keeps
 * listening (a pickup selector or a different guitar is followed within seconds) and starts from what the last
 * Pickup block found. Everything runs in the audio thread without allocation; the fit is a few thousand sums every
 * half second.
 */
#ifndef PSO_PICKUP_H
#define PSO_PICKUP_H
#include <math.h>
#include <string.h>

#define PICKUP_URI "https://github.com/koubry02/piStompOrange#pickup"

enum { PK_IN, PK_OUT, PK_SOURCE, PK_TARGET, PK_POSITION, PK_TONE, PK_MIX, PK_LEVEL, PK_FOUND_HZ, PK_FOUND_TYPE,
       PK_SURE, PK_NPORTS };

/* Loaded resonances (frequency, Q) of the pickup types, guitar volume up, a few metres of cable, a high-impedance
 * input: from published measurements (a Strat single coil about 2.2 H and 6 kOhm, a PAF 4 H and 8 kOhm, a Gibson
 * 498T 8 H) through the circuit model in scripts/pickup-test/pickups.py. Index 0 is unused (Auto / Acoustic). */
#define PK_NTYPES 7
static const float PK_F0[PK_NTYPES] = { 0, 4270, 3540, 2350, 2990, 2180, 5200 };
static const float PK_Q[PK_NTYPES]  = { 0, 1.35f, 1.20f, 1.30f, 1.55f, 1.15f, 0.90f };
/* source: 0 Auto, 1 single coil, 2 hot single coil, 3 P90, 4 humbucker, 5 hot humbucker, 6 active
 * target: 0 single coil, 1 hot single coil, 2 P90, 3 humbucker, 4 hot humbucker, 5 active, 6 acoustic */
#define PK_ACOUSTIC 6
/* more targets after these (their numbers never change: presets keep them): 7..16 real pickup families (pickup_named.h),
 * 17 acoustic small body, 18 acoustic jumbo, 19 piezo */
#include "pickup_named.h"
#define PK_T_NAMED 7
#define PK_T_SMALL 17
#define PK_T_JUMBO 18
#define PK_T_PIEZO 19
#define PK_TARGETS 20
static int pk_is_acoustic(int t) { return t == PK_ACOUSTIC || t == PK_T_SMALL || t == PK_T_JUMBO || t == PK_T_PIEZO; }
#define PK_GSET_F0 5700.0      /* GuitarSet's pickup (the body's reference), its resonance and sharpness */
#define PK_GSET_Q 1.3

typedef struct { double b0, b1, b2, a1, a2, z1, z2; } PkBq;

static inline double pk_bq_run(PkBq *q, double x) {
    double y = q->b0 * x + q->z1;
    q->z1 = q->b1 * x - q->a1 * y + q->z2;
    q->z2 = q->b2 * x - q->a2 * y;
    return y;
}

/* An analog second-order section (b2 s^2 + b1 s + b0) / (a2 s^2 + a1 s + a0), s in rad/s, to digital by the
 * bilinear transform, pre-warped at fw (Hz) so the resonances land where they should. */
static void pk_bq_analog(PkBq *q, double b2, double b1, double b0, double a2, double a1, double a0, double fs, double fw) {
    double w = 2 * M_PI * fw, K = w / tan(w / (2 * fs)), K2 = K * K;
    double A0 = a2 * K2 + a1 * K + a0;
    q->b0 = (b2 * K2 + b1 * K + b0) / A0;
    q->b1 = (2 * b0 - 2 * b2 * K2) / A0;
    q->b2 = (b2 * K2 - b1 * K + b0) / A0;
    q->a1 = (2 * a0 - 2 * a2 * K2) / A0;
    q->a2 = (a2 * K2 - a1 * K + a0) / A0;
}

static void pk_bq_unity(PkBq *q) { q->b0 = 1; q->b1 = q->b2 = q->a1 = q->a2 = 0; }

/* RBJ cookbook sections */
static void pk_bq_rbj(PkBq *q, int kind, double f, double Q, double db, double fs) {
    double A = pow(10, db / 40), w = 2 * M_PI * f / fs, c = cos(w), s = sin(w), al = s / (2 * Q), b0, b1, b2, a0, a1, a2;
    switch (kind) {
    case 0: /* peaking */
        b0 = 1 + al * A; b1 = -2 * c; b2 = 1 - al * A; a0 = 1 + al / A; a1 = -2 * c; a2 = 1 - al / A; break;
    case 1: { /* low shelf */
        double r = 2 * sqrt(A) * al;
        b0 = A * ((A + 1) - (A - 1) * c + r); b1 = 2 * A * ((A - 1) - (A + 1) * c); b2 = A * ((A + 1) - (A - 1) * c - r);
        a0 = (A + 1) + (A - 1) * c + r; a1 = -2 * ((A - 1) + (A + 1) * c); a2 = (A + 1) + (A - 1) * c - r; break; }
    case 2: { /* high shelf */
        double r = 2 * sqrt(A) * al;
        b0 = A * ((A + 1) + (A - 1) * c + r); b1 = -2 * A * ((A - 1) + (A + 1) * c); b2 = A * ((A + 1) + (A - 1) * c - r);
        a0 = (A + 1) - (A - 1) * c + r; a1 = 2 * ((A - 1) - (A + 1) * c); a2 = (A + 1) - (A - 1) * c - r; break; }
    case 3: /* band-pass, 0 dB peak */
        b0 = al; b1 = 0; b2 = -al; a0 = 1 + al; a1 = -2 * c; a2 = 1 - al; break;
    default: /* high-pass */
        b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2; a0 = 1 + al; a1 = -2 * c; a2 = 1 - al; break;
    }
    q->b0 = b0 / a0; q->b1 = b1 / a0; q->b2 = b2 / a0; q->a1 = a1 / a0; q->a2 = a2 / a0;
}

/* |H| of a section at f */
static double pk_bq_mag(const PkBq *q, double f, double fs) {
    double w = 2 * M_PI * f / fs, c1 = cos(w), s1 = sin(w), c2 = cos(2 * w), s2 = sin(2 * w);
    double nr = q->b0 + q->b1 * c1 + q->b2 * c2, ni = -(q->b1 * s1 + q->b2 * s2);
    double dr = 1 + q->a1 * c1 + q->a2 * c2, di = -(q->a1 * s1 + q->a2 * s2);
    return sqrt((nr * nr + ni * ni) / (dr * dr + di * di));
}

/* ---------------------------------------------------------------- the chain the sound goes through */
#include "pickup_body.h"
typedef struct {
    PkBq conv, cap, pos1, pos2, aper, hp, shelf, body[PK_BODY], guard;
    double gain;
    int acoustic;
} PkChain;

static double pk_chain_run(PkChain *c, double x) {
    double y = pk_bq_run(&c->conv, x);
    y = pk_bq_run(&c->cap, y);
    if (c->acoustic) {
        y = pk_bq_run(&c->hp, y);
        for (int i = 0; i < PK_BODY; i++) y = pk_bq_run(&c->body[i], y);
        y = pk_bq_run(&c->shelf, y);
    }
    y = pk_bq_run(&c->aper, y);
    y = pk_bq_run(&c->pos1, y);
    y = pk_bq_run(&c->pos2, y);
    y = pk_bq_run(&c->guard, y);
    return y * c->gain;
}

/* the chain's gain at f (all its filters) */
static double pk_chain_mag(const PkChain *c, double f, double fs) {
    double g = pk_bq_mag(&c->conv, f, fs) * pk_bq_mag(&c->cap, f, fs) * pk_bq_mag(&c->pos1, f, fs) *
               pk_bq_mag(&c->pos2, f, fs) * pk_bq_mag(&c->aper, f, fs) * pk_bq_mag(&c->guard, f, fs);
    if (c->acoustic) {
        g *= pk_bq_mag(&c->hp, f, fs) * pk_bq_mag(&c->shelf, f, fs);
        for (int i = 0; i < PK_BODY; i++) g *= pk_bq_mag(&c->body[i], f, fs);
    }
    return g;
}

/* A humbucker's two coils hear a wider stretch of string than one coil: the harmonics whose waves are short enough
 * to differ between them partly cancel, a gentle loss of top (-1 dB at 4 kHz, -3 dB at 8 kHz, averaged over notes;
 * scripts/pickup-test/pickups.py). One shelf, its own gain for each direction. */
#define PK_APER_F 6000.0
#define PK_APER_DB 3.0
static int pk_humbucking(int type) { return type == 4 || type == 5 || type == 6; }   /* source types (1..6) */

/* src_f0/src_q: the guitar's own resonance, src_hb whether it is a humbucker; target: 0..6; position 0 as is,
 * 1 neck (warmer), 2 bridge (brighter) */
static void pk_chain_design(PkChain *c, double fs, double sf, double sq, int src_hb, int target, int position, double tone) {
    memset(c, 0, sizeof *c);
    double nyq = 0.45 * fs, ws = 2 * M_PI * sf, num2 = 1 / (ws * ws), num1 = 1 / (ws * sq);
    tone = tone < 0 ? 0 : tone > 1 ? 1 : tone;
    if (pk_is_acoustic(target)) {
        /* turned into the pickup GuitarSet recorded with (its resonance, as Auto finds it on 30 of its takes: 5.7 kHz),
         * then the body a microphone hears against that same pickup (pickup_body.h): the body curve is measured
         * against that pickup, so undoing ours to a flat one first would count its top twice (+20 dB of fizz) */
        double wp = 2 * M_PI * fmin(PK_GSET_F0, nyq);
        pk_bq_analog(&c->conv, num2, num1, 1, 1 / (wp * wp), 1 / (wp * PK_GSET_Q), 1, fs, sqrt(sf * fmin(PK_GSET_F0, nyq)));
        double wc = 2 * M_PI * fmin(nyq, 12000.0);                  /* and a ceiling: nothing above 12 kHz is lifted */
        pk_bq_analog(&c->cap, 0, 0, 1, 1 / (wc * wc), 1 / (wc * 0.707), 1, fs, fmin(nyq, 12000.0));
        pk_bq_rbj(&c->hp, 4, PK_BODY_HP, 0.7, 0, fs);
        pk_bq_rbj(&c->shelf, 2, PK_BODY_SHELF_F, 0.7, PK_BODY_SHELF_DB - 9.0 * (1 - tone), fs);   /* tone darkens it */
        /* body size: the measured guitar is a dreadnought-sized steel string; a small body's air and top resonances
         * sit higher and weaker, a jumbo's lower and stronger. A piezo (under the saddle) hears the strings, not
         * the air: no body, its own midrange bite instead */
        double fk = target == PK_T_SMALL ? 1.22 : target == PK_T_JUMBO ? 0.88 : 1.0;
        double gk = target == PK_T_SMALL ? -4.0 : target == PK_T_JUMBO ? 2.5 : 0.0;
        for (int i = 0; i < PK_BODY; i++) {
            int low = PK_BODY_F[i] < 400;
            if (target == PK_T_PIEZO) pk_bq_unity(&c->body[i]);
            else pk_bq_rbj(&c->body[i], 0, low ? PK_BODY_F[i] * fk : PK_BODY_F[i], PK_BODY_Q[i],
                           PK_BODY_DB[i] + (low && PK_BODY_DB[i] > 0 ? gk : 0), fs);
        }
        if (target == PK_T_PIEZO) {
            pk_bq_rbj(&c->hp, 4, 90, 0.7, 0, fs);
            pk_bq_rbj(&c->body[0], 0, 1400, 1.0, 4.0, fs);              /* the quack */
            pk_bq_rbj(&c->body[1], 0, 250, 0.8, -3.0, fs);              /* thin in the low mids */
            pk_bq_rbj(&c->shelf, 2, 5000, 0.7, 3.0 - 6.0 * (1 - tone), fs);
        }
        c->acoustic = 1;
    } else {
        int t = target + 1;                                     /* into PK_F0 / PK_Q */
        int nm = target >= PK_T_NAMED && target < PK_T_NAMED + PK_NAMED ? target - PK_T_NAMED : -1;
        double f0t = nm >= 0 ? PK_NAMED_F0[nm] : PK_F0[t], q0t = nm >= 0 ? PK_NAMED_Q[nm] : PK_Q[t];
        double tf = f0t * (0.45 + 0.55 * tone), tq = q0t * (0.55 + 0.45 * tone);   /* the guitar's tone pot */
        double wt = 2 * M_PI * tf;
        pk_bq_analog(&c->conv, num2, num1, 1, 1 / (wt * wt), 1 / (wt * tq), 1, fs, sqrt(sf * tf));
        /* undoing a dark pickup lifts whatever it had smothered (and its hiss): a gentle ceiling */
        double fc = fmin(nyq, fmax(9000, 1.8 * tf));
        double wc = 2 * M_PI * fc;
        pk_bq_analog(&c->cap, 0, 0, 1, 1 / (wc * wc), 1 / (wc * 0.707), 1, fs, fc);
    }
    int nmd = target >= PK_T_NAMED && target < PK_T_NAMED + PK_NAMED ? target - PK_T_NAMED : -1;
    int dst_hb = pk_is_acoustic(target) ? 0 : nmd >= 0 ? PK_NAMED_HB[nmd] : pk_humbucking(target + 1);
    /* a Tele's bridge and neck pickups are what they are partly for where they sit: that position unless chosen */
    if (position == 0 && nmd == 1) position = 2;
    if (position == 0 && nmd == 2) position = 1;
    pk_bq_rbj(&c->aper, 2, PK_APER_F, 0.5, PK_APER_DB * (src_hb - dst_hb), fs);
    if (position == 1) {                                          /* neck: rounder, less bite */
        pk_bq_rbj(&c->pos1, 1, 220, 0.7, 2.5, fs);
        pk_bq_rbj(&c->pos2, 0, 2600, 0.9, -3.0, fs);
    } else if (position == 2) {                                   /* bridge: tighter lows, more bite */
        pk_bq_rbj(&c->pos1, 1, 260, 0.7, -4.0, fs);
        pk_bq_rbj(&c->pos2, 0, 1700, 0.9, 3.0, fs);
    } else {
        pk_bq_unity(&c->pos1);
        pk_bq_unity(&c->pos2);
    }
    pk_bq_unity(&c->guard);
    /* the same loudness in the middle of the guitar's range as before */
    double m = 0;
    for (double f = 300; f <= 1200; f *= 1.2) m += 20 * log10(pk_chain_mag(c, f, fs) + 1e-12);
    m /= 8;
    /* a brightness guard: an electric string has little above 5 kHz but hiss and fret noise, so however dark the
     * guitar and bright the target, the top is lifted at most 15 dB over the middle (12 for an acoustic) */
    double top = -1e9, lim = c->acoustic ? 12.0 : 15.0;
    for (double f = 5000; f <= fmin(12000.0, 0.45 * fs); f *= 1.1) {
        double d = 20 * log10(pk_chain_mag(c, f, fs) + 1e-12) - m;
        if (d > top) top = d;
    }
    if (top > lim) pk_bq_rbj(&c->guard, 2, 4500, 0.7, -(top - lim), fs);
    c->gain = pow(10, -m / 20);
}

/* ---------------------------------------------------------------- finding the guitar's own pickup */
/* Levels in thirds of an octave, gathered two ways while the guitar plays: in the first 40 ms after each pick
 * attack (where a plucked string's own spectrum is predictable: about -6 dB an octave, whatever the note) and over
 * everything played. Their shapes (each with its mean taken out) go through a small neural network trained on
 * thousands of simulated guitars (scripts/pickup-test/train.py: real pickups' measured coils, random cables, tone
 * settings, positions and playing), which gives the resonance. pickup_model.h holds the network. */
#define PK_BANDS 13
#define PK_NFEAT (2 * PK_BANDS)
static const double PK_BAND_F[PK_BANDS] = { 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000 };
#include "pickup_model.h"

typedef struct {
    PkBq band[PK_BANDS];
    double att[PK_BANDS], all[PK_BANDS], w_att, w_all;
    double fast, slow, seconds, since_fit;
    int gate, refractory;
    double f0, q, sure, hist[8];
    int nhist;
} PkFind;

/* what the last Pickup block found (the pedal runs one mod-host): a new block starts from it */
static double pk_last_f0, pk_last_q, pk_last_sure;

static void pk_find_init(PkFind *d, double fs, int remember) {
    memset(d, 0, sizeof *d);
    for (int b = 0; b < PK_BANDS; b++) pk_bq_rbj(&d->band[b], 3, fmin(PK_BAND_F[b], 0.45 * fs), 4.32, 0, fs);
    if (remember) { d->f0 = pk_last_f0; d->q = pk_last_q; d->sure = pk_last_sure; }
}

static int pk_features(const PkFind *d, float *out) {
    if (d->w_att <= 0 || d->w_all <= 0) return 0;
    double m1 = 0, m2 = 0, a[PK_BANDS], b[PK_BANDS];
    for (int i = 0; i < PK_BANDS; i++) {
        a[i] = 10 * log10(d->att[i] / d->w_att + 1e-20); m1 += a[i];
        b[i] = 10 * log10(d->all[i] / d->w_all + 1e-20); m2 += b[i];
    }
    m1 /= PK_BANDS; m2 /= PK_BANDS;
    for (int i = 0; i < PK_BANDS; i++) { out[i] = (float)(a[i] - m1); out[PK_BANDS + i] = (float)(b[i] - m2); }
    return 1;
}

/* the network: features -> (log2 of f0 / 3 kHz, ln Q) */
static void pk_model(const float *feat, double *f0, double *q) {
    float h[PK_HID];
    float x[PK_NFEAT];
    for (int i = 0; i < PK_NFEAT; i++) x[i] = (feat[i] - PK_MU[i]) / PK_SD[i];
    for (int j = 0; j < PK_HID; j++) {
        float s = PK_B1[j];
        for (int i = 0; i < PK_NFEAT; i++) s += PK_W1[j][i] * x[i];
        h[j] = tanhf(s);
    }
    float o[2];
    for (int k = 0; k < 2; k++) {
        float s = PK_B2[k];
        for (int j = 0; j < PK_HID; j++) s += PK_W2[k][j] * h[j];
        o[k] = s;
    }
    *f0 = 3000.0 * pow(2.0, o[0]);
    *q = exp(o[1]);
    if (*f0 < 1000) *f0 = 1000;
    if (*f0 > 12000) *f0 = 12000;
    if (*q < 0.5) *q = 0.5;
    if (*q > 4) *q = 4;
}

static void pk_find_fit(PkFind *d) {
    float feat[PK_NFEAT];
    if (!pk_features(d, feat)) return;
    double f0, q;
    pk_model(feat, &f0, &q);
    /* sure: enough attacks heard, and the last estimates agree */
    d->hist[d->nhist++ % 8] = log2(f0);
    int n = d->nhist < 8 ? d->nhist : 8;
    double m = 0, v = 0;
    for (int i = 0; i < n; i++) m += d->hist[i];
    m /= n;
    for (int i = 0; i < n; i++) v += (d->hist[i] - m) * (d->hist[i] - m);
    double spread = n > 1 ? sqrt(v / (n - 1)) : 1;
    double heard = d->w_att / (d->w_att + 0.04 * 48000.0 * 5);       /* about 5 attacks for half */
    double agree = spread < 0.1 ? 1 : spread > 0.5 ? 0 : (0.5 - spread) / 0.4;
    double sure = heard * (n >= 3 ? agree : 0.4);
    /* the estimate: the median of the last ones (an odd chord or a bend can't throw it) */
    double srt[8];
    for (int i = 0; i < n; i++) srt[i] = d->hist[i];
    for (int i = 1; i < n; i++) for (int j = i; j > 0 && srt[j] < srt[j - 1]; j--) { double t = srt[j]; srt[j] = srt[j - 1]; srt[j - 1] = t; }
    double med = n % 2 ? srt[n / 2] : 0.5 * (srt[n / 2 - 1] + srt[n / 2]);
    double fm = pow(2.0, med);
    if (d->sure <= 0.05 || d->f0 <= 0) { d->f0 = fm; d->q = q; }
    else {
        double a = 0.3 + 0.4 * sure;
        d->f0 = exp(log(d->f0) * (1 - a) + log(fm) * a);
        d->q = d->q * (1 - a) + q * a;
    }
    d->sure = d->sure * 0.5 + sure * 0.5;
    pk_last_f0 = d->f0; pk_last_q = d->q; pk_last_sure = d->sure;
}

/* Feed a block of the guitar's signal. Forgets slowly (about 10 s of playing), so a pickup selector or another
 * guitar is followed; estimates every half second of playing. */
static void pk_find_run(PkFind *d, const float *x, unsigned n, double fs) {
    double e_att[PK_BANDS] = {0}, e_all[PK_BANDS] = {0}, n_att = 0, n_all = 0;
    double ka = exp(-1 / (0.001 * fs)), kr = exp(-1 / (0.03 * fs)), ks = exp(-1 / (0.3 * fs));
    int gate_len = (int)(0.04 * fs), refr = (int)(0.08 * fs);
    for (unsigned i = 0; i < n; i++) {
        double v = x[i], a = fabs(v);
        d->fast = a > d->fast ? a + (d->fast - a) * ka : a + (d->fast - a) * kr;
        d->slow = d->fast + (d->slow - d->fast) * ks;
        if (d->refractory > 0) d->refractory--;
        if (!d->gate && !d->refractory && d->fast > 0.003 && d->fast > 2.0 * d->slow) {
            d->gate = gate_len; d->refractory = refr;
        }
        int on = d->fast > 0.0015;
        for (int b = 0; b < PK_BANDS; b++) {
            double y = pk_bq_run(&d->band[b], v), p = y * y;
            if (d->gate) e_att[b] += p;
            if (on) e_all[b] += p;
        }
        if (d->gate) { d->gate--; n_att++; }
        n_all += on;
    }
    if (n_all < 1) return;
    double keep = exp(-n_all / (10.0 * fs));
    for (int b = 0; b < PK_BANDS; b++) { d->att[b] = d->att[b] * keep + e_att[b]; d->all[b] = d->all[b] * keep + e_all[b]; }
    d->w_att = d->w_att * keep + n_att;
    d->w_all = d->w_all * keep + n_all;
    d->seconds += n_all / fs;
    d->since_fit += n_all / fs;
    if (d->since_fit >= 0.5 && d->seconds >= 1.0 && d->w_att > 0.04 * fs * 3) {
        d->since_fit = 0;
        pk_find_fit(d);
    }
}

/* tests and training: the features of a whole take, as the block sees them */
int pso_pickup_features(const float *x, unsigned n, double fs, float *out) {
    static PkFind d;
    pk_find_init(&d, fs, 0);
    for (unsigned i = 0; i < n; i += 256) pk_find_run(&d, x + i, n - i < 256 ? n - i : 256, fs);
    return pk_features(&d, out);
}

/* the type a resonance sounds like (1..5). Never "active": by its sound alone an active pickup can't be told from
 * a bright passive one, so Auto calls it by what it sounds like. */
static int pk_type_of(double f0, double q) {
    (void)q;
    int best = 4;
    double bd = 1e9;
    for (int t = 1; t <= 5; t++) {
        double d = fabs(log(f0 / PK_F0[t]));
        if (d < bd) { bd = d; best = t; }
    }
    return best;
}

/* ---------------------------------------------------------------- the plugin */
#define PK_FADE 2048
typedef struct {
    float *p[PK_NPORTS];
    double fs;
    PkChain ch[2];
    int cur, fading, fade_pos;
    float key[6];                  /* source f0, source q, target, position, tone: what the chain was designed for */
    PkFind find;
    double wet;                    /* Auto: 0 until the guitar's pickup is known, then 1 */
} Pickup;

static LV2_Handle pickup_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)path; (void)f;
    Pickup *k = calloc(1, sizeof(Pickup));
    if (!k) return NULL;
    k->fs = fs;
    pk_find_init(&k->find, fs, 1);
    k->wet = k->find.sure > 0.3 ? 1 : 0;
    k->key[0] = -1;
    return k;
}

static void pickup_connect(LV2_Handle h, uint32_t port, void *data) {
    if (port < PK_NPORTS) ((Pickup *)h)->p[port] = data;
}

static float pk_port(Pickup *k, int i, float dflt) { return k->p[i] ? *k->p[i] : dflt; }

static void pickup_run(LV2_Handle h, uint32_t n) {
    Pickup *k = h;
    const float *in = k->p[PK_IN];
    float *out = k->p[PK_OUT];
    if (!in || !out) return;
    int source = (int)lrintf(pk_port(k, PK_SOURCE, 0));
    int target = (int)lrintf(pk_port(k, PK_TARGET, 0));
    int position = (int)lrintf(pk_port(k, PK_POSITION, 0));
    float tone = pk_port(k, PK_TONE, 1), mix = pk_port(k, PK_MIX, 1), lv = pk_port(k, PK_LEVEL, 0);
    if (!(tone == tone)) tone = 1;                                  /* not a number: the default */
    if (!(mix == mix)) mix = 1;
    if (!(lv == lv)) lv = 0;
    mix = mix < 0 ? 0 : mix > 1 ? 1 : mix;
    float level = powf(10.f, (lv < -24 ? -24 : lv > 24 ? 24 : lv) / 20.f);
    if (source < 0 || source >= PK_NTYPES) source = 0;
    if (target < 0 || target >= PK_TARGETS) target = 0;
    if (position < 0 || position > 2) position = 0;

    pk_find_run(&k->find, in, n, k->fs);
    double sf, sq;
    int shb;
    if (source == 0) {
        if (k->find.sure > 0.3 && k->find.f0 > 0) { sf = k->find.f0; sq = k->find.q; }
        else { sf = PK_F0[4]; sq = PK_Q[4]; }                     /* a humbucker until it knows (heard dry meanwhile) */
        shb = pk_humbucking(pk_type_of(sf, sq));
    } else { sf = PK_F0[source]; sq = PK_Q[source]; shb = pk_humbucking(source); }
    if (k->p[PK_FOUND_HZ]) *k->p[PK_FOUND_HZ] = (float)k->find.f0;
    if (k->p[PK_FOUND_TYPE]) *k->p[PK_FOUND_TYPE] = k->find.f0 > 0 ? (float)pk_type_of(k->find.f0, k->find.q) : 0;
    if (k->p[PK_SURE]) *k->p[PK_SURE] = (float)k->find.sure;

    /* a new design when something moved enough to hear (the estimate wanders a little while it listens) */
    int redo = k->key[0] < 0 || fabs(log(sf / k->key[0])) > 0.04 || fabs(sq - k->key[1]) > 0.12 || (int)k->key[5] != shb ||
               (int)k->key[2] != target || (int)k->key[3] != position || fabsf(tone - k->key[4]) > 0.01f;
    if (redo && !k->fading) {
        int nx = 1 - k->cur;
        pk_chain_design(&k->ch[nx], k->fs, sf, sq, shb, target, position, tone);
        if (k->key[0] < 0) { k->cur = nx; }                      /* the first design: nothing to fade from */
        else { k->fading = 1; k->fade_pos = 0; }
        k->key[0] = (float)sf; k->key[1] = (float)sq; k->key[2] = (float)target; k->key[3] = (float)position; k->key[4] = tone; k->key[5] = (float)shb;
    }
    double wet_goal = (source != 0 || k->find.sure > 0.3) ? 1 : 0;
    for (uint32_t i = 0; i < n; i++) {
        double x = in[i], y = pk_chain_run(&k->ch[k->cur], x);
        if (k->fading) {
            double y2 = pk_chain_run(&k->ch[1 - k->cur], x), a = (double)k->fade_pos / PK_FADE;
            y = y * (1 - a) + y2 * a;
            if (++k->fade_pos >= PK_FADE) { k->cur = 1 - k->cur; k->fading = 0; }
        }
        k->wet += (wet_goal - k->wet) * 0.0005;
        double w = mix * k->wet;
        double o = (y * w + x * (1 - w)) * level;
        if (!isfinite(o)) {                                       /* never let a bad state out */
            memset(&k->ch, 0, sizeof k->ch); k->key[0] = -1; o = 0;
        }
        out[i] = (float)o;
    }
}

static void pickup_cleanup(LV2_Handle h) { free(h); }

/* tests: what the last block found, forgotten */
void pso_pickup_forget(void) { pk_last_f0 = pk_last_q = pk_last_sure = 0; }

#endif
