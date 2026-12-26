/*
 * pso-routing.lv2: the Split and Mixer blocks that make parallel paths in piStompOrange.
 *
 * Split: stereo in, up to four lanes out (A-D, stereo each). Lanes that aren't used are simply not wired.
 *   Type Y          every lane gets the full signal
 *   Type A/B        "Route to" leans the signal towards lane A or B (centre = both at full level)
 *   Type Crossover  lows to lane A, highs to lane B (Linkwitz-Riley 24 dB/oct at Frequency)
 *   Lanes C and D always get the full signal.
 * Mixer: up to four lanes in, stereo out, with level, pan and polarity for each lane and an output
 * level. Gains are smoothed so moving a control never clicks.
 * In: one interface input's trim (mono), with hum and noise removal. Out: level, balance and mute for a
 * pair of interface outputs, and each jack's own level. Both have a master (the pedal's master input and output,
 * set by the agent on every In and Out, not part of a preset).
 *
 * Every control port starts out pointing at its default, so a port the host never connects (mod-host still
 * running the plugin's older description after an update) reads as its default instead of crashing; run
 * does nothing until the audio ports are connected. The app keeps In and Out out of the chain view and shows them on the In/Out
 * sockets instead.
 *
 * Pickup (pickup.h): makes the guitar's pickup sound like another one, or like an acoustic guitar.
 *
 * Hum and noise on In work sample by sample, with no added delay:
 *   Hum    narrow notches on the mains frequency and its harmonics up to the 20th (the buzz of a single
 *          coil reaches well past 1 kHz); 3 Hz wide up to the 4th harmonic, wider in step above it. Auto
 *          listens for 50 Hz or 60 Hz hum, learns which harmonics carry it and notches only those (a harmonic
 *          with no hum on it keeps the guitar's tone). Manual 50 Hz or 60 Hz notches every harmonic. Both
 *          follow the mains as it drifts (49.5 to 50.5 Hz, 59.4 to 60.6 Hz), so the high harmonics, which
 *          drift 20 times as far, stay in their notches.
 *   Noise  the signal is split at 2 kHz (the two halves add back exactly). Each half is turned down only
 *          while it is close to its own noise floor: between notes the whole input goes down (a soft
 *          gate), and as a note dies away its top end, where the hiss is, goes down first. The release
 *          follows the playing: fast after a note stopped short, slow while a note dies away. Auto learns
 *          the floor from the quietest moments of the last ten seconds and picks the depth from it;
 *          Manual takes a level and a depth.
 *   A preset change makes a new In: it starts from what the last one learnt (mains, harmonics, floor), so
 *   the hum and hiss don't come back for a few seconds after every change.
 */
#include <lv2/core/lv2.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "pickup.h"

#define SPLIT_URI "https://github.com/koubry02/piStompOrange#split"
#define MERGE_URI "https://github.com/koubry02/piStompOrange#merge"
#define IN_URI    "https://github.com/koubry02/piStompOrange#in"
#define OUT_URI   "https://github.com/koubry02/piStompOrange#out"

/* A control value as a gain: never more than +36 dB, and a value that isn't a number (a corrupt preset, a confused
 * host) is 0 dB: one NaN in a filter would silence the chain until the audio restarts. */
static inline float db2g(float db) {
    if (!(db == db)) return 1.f;
    if (db > 36.f) db = 36.f;
    return db <= -59.9f ? 0.f : powf(10.f, db / 20.f);
}
/* a control value kept in its range (not a number: its default) */
static inline float clampf(float v, float lo, float hi, float d) { return !(v == v) ? d : v < lo ? lo : v > hi ? hi : v; }

/* Control ports point at their default until the host connects them. */
static void defaults(float **p, float *def, const float *d, int n) { for (int i = 0; i < n; i++) { def[i] = d[i]; p[i] = &def[i]; } }
static int audio_ok(float *const *p, const int *a, int n) { for (int i = 0; i < n; i++) if (!p[a[i]]) return 0; return 1; }

/* ----------------------------------------------------------------- biquad */
typedef struct { float b0, b1, b2, a1, a2, z1, z2; } Bq;

static void bq_set(Bq *f, int hp, float fc, float fs) {
    float w = 2.f * (float)M_PI * fc / fs, c = cosf(w), s = sinf(w), al = s / (2.f * 0.70710678f), a0 = 1.f + al;
    if (hp) { f->b0 = (1.f + c) / 2.f; f->b1 = -(1.f + c); } else { f->b0 = (1.f - c) / 2.f; f->b1 = 1.f - c; }
    f->b2 = f->b0;
    f->b0 /= a0; f->b1 /= a0; f->b2 /= a0; f->a1 = -2.f * c / a0; f->a2 = (1.f - al) / a0;
}

static inline float bq_run(Bq *f, float x) {
    float y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

/* ----------------------------------------------------------------- split */
/* in L/R, then four lanes A-D (L/R each), then controls */
enum { S_IN_L, S_IN_R, S_OUT0, S_TYPE = 10, S_ROUTE, S_FREQ, S_NPORTS };

typedef struct {
    float *p[S_NPORTS], def[S_NPORTS];
    float fs, ga, gb, last_freq;
    Bq lp[2][2], hp[2][2]; /* [channel][stage] */
} Split;

static LV2_Handle split_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)path; (void)f;
    Split *s = calloc(1, sizeof(Split));
    if (!s) return NULL;                                  /* out of memory: the host is told, nothing crashes */
    s->fs = (float)fs; s->ga = s->gb = 1.f; s->last_freq = -1.f;
    static const float dv[S_NPORTS] = { [S_TYPE] = 0.f, [S_ROUTE] = 0.f, [S_FREQ] = 800.f };
    defaults(s->p, s->def, dv, S_NPORTS);
    for (int i = 0; i < S_TYPE; i++) s->p[i] = NULL;
    return s;
}

static void split_connect(LV2_Handle h, uint32_t port, void *data) { if (port < S_NPORTS) ((Split *)h)->p[port] = data; }

/* Lanes C and D always get the full signal; Type acts on lanes A and B. */
static void split_run(LV2_Handle h, uint32_t n) {
    Split *s = h;
    static const int audio[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9 };
    if (!audio_ok(s->p, audio, 10)) return;
    int type = (int)(*s->p[S_TYPE] + 0.5f);
    float route = clampf(*s->p[S_ROUTE], -100.f, 100.f, 0.f) / 100.f, freq = clampf(*s->p[S_FREQ], 40.f, 0.45f * s->fs, 800.f);
    float ta = 1.f, tb = 1.f;
    if (type == 1) { ta = route > 0 ? 1.f - route : 1.f; tb = route < 0 ? 1.f + route : 1.f; }
    if (type == 2 && freq != s->last_freq) {
        for (int c = 0; c < 2; c++) for (int k = 0; k < 2; k++) { bq_set(&s->lp[c][k], 0, freq, s->fs); bq_set(&s->hp[c][k], 1, freq, s->fs); }
        s->last_freq = freq;
    }
    for (uint32_t i = 0; i < n; i++) {
        s->ga += 0.002f * (ta - s->ga);
        s->gb += 0.002f * (tb - s->gb);
        for (int c = 0; c < 2; c++) {
            float x = s->p[S_IN_L + c][i], a, b;
            if (type == 2) {
                a = bq_run(&s->lp[c][1], bq_run(&s->lp[c][0], x));
                b = bq_run(&s->hp[c][1], bq_run(&s->hp[c][0], x));
            } else { a = x * s->ga; b = x * s->gb; }
            s->p[S_OUT0 + c][i] = a;      /* lane A */
            s->p[S_OUT0 + 2 + c][i] = b;  /* lane B */
            s->p[S_OUT0 + 4 + c][i] = x;  /* lane C */
            s->p[S_OUT0 + 6 + c][i] = x;  /* lane D */
        }
    }
}

/* ----------------------------------------------------------------- mixer */
/* four lanes in (L/R each), out L/R, then per lane: level, pan, polarity; then output level */
enum { M_IN0 = 0, M_OUT_L = 8, M_OUT_R, M_LANE0, M_LEVEL = 22, M_NPORTS };

typedef struct {
    float *p[M_NPORTS], def[M_NPORTS];
    float g[8]; /* smoothed gains: lane k -> L at 2k, -> R at 2k+1 */
} Merge;

static LV2_Handle merge_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)fs; (void)path; (void)f;
    Merge *m = calloc(1, sizeof(Merge));
    if (!m) return NULL;
    for (int i = 0; i < 8; i++) m->g[i] = 1.f;
    static const float dv[M_NPORTS] = { 0 };   /* levels 0 dB, centre, polarity normal */
    defaults(m->p, m->def, dv, M_NPORTS);
    for (int i = 0; i < M_LANE0; i++) m->p[i] = NULL;
    return m;
}

static void merge_connect(LV2_Handle h, uint32_t port, void *data) { if (port < M_NPORTS) ((Merge *)h)->p[port] = data; }

/* balance pan: centre leaves both sides at full level, so a mono lane stays where it was */
static void pan(float p, float *l, float *r) { p = clampf(p, -100.f, 100.f, 0.f) / 100.f; *l = p > 0 ? 1.f - p : 1.f; *r = p < 0 ? 1.f + p : 1.f; }

static void merge_run(LV2_Handle h, uint32_t n) {
    Merge *m = h;
    static const int audio[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9 };
    if (!audio_ok(m->p, audio, 10)) return;
    float out = db2g(*m->p[M_LEVEL]), t[8];
    for (int k = 0; k < 4; k++) {
        float g = db2g(*m->p[M_LANE0 + 3 * k]) * out, l, r;
        if (*m->p[M_LANE0 + 3 * k + 2] > 0.5f) g = -g;
        pan(*m->p[M_LANE0 + 3 * k + 1], &l, &r);
        t[2 * k] = g * l; t[2 * k + 1] = g * r;
    }
    float *oL = m->p[M_OUT_L], *oR = m->p[M_OUT_R];
    for (uint32_t i = 0; i < n; i++) {
        float l = 0.f, r = 0.f;
        for (int k = 0; k < 4; k++) {
            m->g[2 * k] += 0.002f * (t[2 * k] - m->g[2 * k]);
            m->g[2 * k + 1] += 0.002f * (t[2 * k + 1] - m->g[2 * k + 1]);
            l += m->p[M_IN0 + 2 * k][i] * m->g[2 * k];
            r += m->p[M_IN0 + 2 * k + 1][i] * m->g[2 * k + 1];
        }
        oL[i] = l; oR[i] = r;
    }
}

/* --------------------------------------------------------------- in */
/* In: in, out, gain (dB), hum, noise, threshold (dB), depth (dB);
 * out: hum found (Hz), noise floor (dB), harmonics being removed; then the master input (dB);
 * then the pickup (pickup.h, built into the input): on, your pickup, sounds like, position, tone; out: what Auto
 * found (Hz, type) and how sure it is. */
enum { I_IN, I_OUT, I_GAIN, I_HUM, I_NOISE, I_THRESH, I_DEPTH, I_HUM_FOUND, I_FLOOR, I_HUM_LINES, I_MASTER,
       I_PU, I_PU_SOURCE, I_PU_TARGET, I_PU_POSITION, I_PU_TONE, I_PU_FOUND_HZ, I_PU_FOUND_TYPE, I_PU_SURE, I_NPORTS };
enum { HUM_OFF, HUM_AUTO, HUM_50, HUM_60 };
enum { NOISE_OFF, NOISE_AUTO, NOISE_MANUAL };
#define NH 20         /* harmonics listened to and notched: up to 1 kHz (50) or 1.2 kHz (60) */
#define SEGS 5        /* noise floor: the quietest of the last SEGS segments of SEG_S seconds */
#define SEG_S 2.0

/* double: the notches sit very close to the unit circle */
typedef struct { double b0, b1, b2, a1, a2, z1, z2; } Bd;

static void bd_notch(Bd *f, double fc, double bw, double fs) {
    double w = 2.0 * M_PI * fc / fs, al = sin(w) / (2.0 * (fc / bw)), a0 = 1.0 + al;
    f->b0 = 1.0 / a0; f->b1 = -2.0 * cos(w) / a0; f->b2 = 1.0 / a0; f->a1 = f->b1; f->a2 = (1.0 - al) / a0;
    f->z1 = f->z2 = 0.0;
}

static inline double bd_run(Bd *f, double x) {
    double y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

/* Listening for hum: one-second Hann-windowed Goertzel bins (1 Hz apart) on every harmonic of the mains,
 * each with a bin 3 Hz either side. Hum is a steady, needle-thin line exactly there; a note is never that
 * steady or that exact, and spreads into the bins beside it. The bins 1 Hz either side tell how far the
 * line is off (exact for a Hann window); the bins follow the mains as it drifts. */
#define NB 5                  /* bins per harmonic: -3, -1, on, +1, +3 Hz */
#define HB (2 * NH * NB)      /* [mains 2][harmonic NH][bin NB] */
static const double BIN_OFF[NB] = { -3.0, -1.0, 0.0, 1.0, 3.0 };
typedef struct { double c, s1, s2; } Gz;

/* What the last In learnt, for the next one (a preset change): one per process, the last to learn wins. */
static struct { int hum, found, score[2][NH]; double f0[2]; int floor; float floor_[2]; } mem;
void pso_in_forget(void) { memset(&mem, 0, sizeof mem); }    /* for the tests */

typedef struct In In;
static void tune_bins(In *s, int m);

struct In {
    float *p[I_NPORTS], def[I_NPORTS];
    float fs, g;
    /* hum */
    int mains, nh;            /* notches set for 50 or 60 Hz (0: none), how many fit below fs/2 */
    double f0[2], tuned;      /* the mains as heard (50 and 60 Hz grids); what the notches are tuned to */
    Bd notch[NH];
    float on[NH];             /* each notch faded in and out on its own */
    float det_lp[2], c_det; int det_k;   /* listening runs at a quarter of the rate, after a low-pass */
    Gz gz[HB];
    double wc, ws, wr, wi;    /* the Hann window's cosine, turned one step per sample */
    uint32_t pw_n, pw_len;
    int vote, votes;          /* seconds the same mains won (undecided seconds don't count either way) */
    int found;                /* what Auto settled on */
    int score[2][NH];         /* how sure each harmonic carries hum, per mains: learnt second by second */
    /* noise */
    float lo;                 /* crossover */
    float ms[2], env[2], gn[2], ef, es;
    float seg_min[2], ring[2][SEGS], floor_[2];
    uint32_t seg_n, seg_len; int learnt;
    float c_split, c_ms, c_lvl, c_open, c_fast, c_slow, c_ef, c_es;
    /* the pickup, built in: its engine, how much of it is heard (faded on and off), its fixed mix and level */
    Pickup pk;
    float pu_wet, pu_mix, pu_level, pu_dry[512], pu_out[512];
};

/* The listening bins of one mains, on its harmonics as heard now. */
static void tune_bins(In *s, int m) {
    for (int k = 0; k < NH; k++)
        for (int j = 0; j < NB; j++)
            s->gz[NB * (NH * m + k) + j].c = 2.0 * cos(2.0 * M_PI * (s->f0[m] * (k + 1) + BIN_OFF[j]) / (s->fs / 4.0));
}

static LV2_Handle in_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)path; (void)f;
    In *s = calloc(1, sizeof(In));
    if (!s) return NULL;
    s->fs = (float)fs; s->g = 1.f;
    static const float dv[I_NPORTS] = { [I_THRESH] = -70.f, [I_DEPTH] = 15.f, [I_FLOOR] = -120.f, [I_PU_TONE] = 1.f };
    defaults(s->p, s->def, dv, I_NPORTS);
    s->p[I_IN] = s->p[I_OUT] = NULL;
    s->pw_len = (uint32_t)(fs / 4.0);                    /* one second at a quarter of the rate: 1 Hz bins */
    s->c_det = 1.f - expf(-2.f * (float)M_PI * 1500.f / s->fs);   /* two poles at 1.5 kHz before the quarter rate */
    s->f0[0] = 50.0; s->f0[1] = 60.0;
    s->pk.fs = fs;
    pk_find_init(&s->pk.find, fs, 1);
    s->pk.wet = s->pk.find.sure > 0.3 ? 1 : 0;
    s->pk.key[0] = -1;
    s->pu_mix = 1.f; s->pu_level = 0.f;
    if (mem.hum) {
        s->found = s->vote = mem.found; s->votes = 10;
        memcpy(s->score, mem.score, sizeof s->score);
        s->f0[0] = mem.f0[0]; s->f0[1] = mem.f0[1];
    }
    tune_bins(s, 0); tune_bins(s, 1);
    s->wc = 1.0; s->ws = 0.0; s->wr = cos(2.0 * M_PI / s->pw_len); s->wi = sin(2.0 * M_PI / s->pw_len);
    s->seg_len = (uint32_t)(fs * SEG_S);
    for (int b = 0; b < 2; b++) {
        s->seg_min[b] = 1.f; s->gn[b] = 1.f;
        s->ms[b] = 1e-5f;     /* starts high and falls to the real level, so the first minimum is a real one */
        for (int k = 0; k < SEGS; k++) s->ring[b][k] = 1.f;
        if (mem.floor) {
            s->floor_[b] = mem.floor_[b];
            for (int k = 0; k < SEGS; k++) s->ring[b][k] = mem.floor_[b];
        }
    }
    s->learnt = mem.floor;
    float t = 1.f / s->fs;
    s->c_split = 1.f - expf(-2.f * (float)M_PI * 2000.f * t);
    s->c_ms    = 1.f - expf(-t / 0.050f);   /* noise floor measure: 50 ms */
    s->c_lvl   = 1.f - expf(-t / 0.005f);   /* level: RMS over about 5 ms, same up and down, so noise reads
                                               as its true level, not its peaks */
    s->c_open  = 1.f - expf(-t / 0.001f);   /* gain: opens in 1 ms, so the pick comes through */
    s->c_fast  = 1.f - expf(-t / 0.012f);   /*       closes in 12 ms after a note stopped short */
    s->c_slow  = 1.f - expf(-t / 0.150f);   /*       or in 150 ms when a note dies away slowly */
    s->c_ef    = 1.f - expf(-t / 0.005f);   /* how fast the level is falling: 5 ms ... */
    s->c_es    = 1.f - expf(-t / 0.100f);   /* ... against 100 ms */
    return s;
}

static void in_connect(LV2_Handle h, uint32_t port, void *data) { if (port < I_NPORTS) ((In *)h)->p[port] = data; }

/* The notches on the mains as heard: 3 Hz wide up to the 4th harmonic, then wider in step (15 Hz at the 20th),
 * so a harmonic stays in its notch however exactly the mains is followed. retune keeps the filters' state, so
 * following the mains never clicks. */
static void set_mains(In *s, int hz, int retune) {
    double f = hz == 60 ? s->f0[1] : s->f0[0];
    s->mains = hz; s->nh = 0; s->tuned = f;
    for (int k = 0; k < NH && hz && f * (k + 1) < s->fs * 0.45f; k++, s->nh++) {
        double z1 = s->notch[k].z1, z2 = s->notch[k].z2;
        bd_notch(&s->notch[k], f * (k + 1), 3.0 * fmax(1.0, (k + 1) / 4.0), s->fs);
        if (retune) { s->notch[k].z1 = z1; s->notch[k].z2 = z2; }
    }
}

/* A harmonic both mains share (300, 600 Hz) says nothing about which one it is. */
static int shared(int m, int k) { return ((m ? 60 : 50) * (k + 1)) % 300 == 0; }

/* Auto, a second at a time: which mains hums (at least two of its own harmonics stand 10 dB over the bins
 * beside them and the other mains' don't; four such seconds settle it, ten change it later), which harmonics
 * carry it (each learnt on its own, so a harmonic with no hum on it keeps the guitar's tone), and where the
 * mains is right now. Manual (force 50 or 60) only follows where its mains is. */
static void listen_hum(In *s, float x, int force) {
    s->det_lp[0] += s->c_det * (x - s->det_lp[0]) + 1e-25f;   /* the tiny offset keeps silence from turning */
    s->det_lp[1] += s->c_det * (s->det_lp[0] - s->det_lp[1]); /* into slow denormals */
    if (++s->det_k < 4) return;
    s->det_k = 0;
    double v = (0.5 - 0.5 * s->wc) * s->det_lp[1];
    double c = s->wc * s->wr - s->ws * s->wi;
    s->ws = s->ws * s->wr + s->wc * s->wi; s->wc = c;
    for (int i = 0; i < HB; i++) {
        Gz *g = &s->gz[i];
        double s0 = v + g->c * g->s1 - g->s2;
        g->s2 = g->s1; g->s1 = s0;
    }
    if (++s->pw_n < s->pw_len) return;
    double pw[HB], least = 1e-14 * (double)s->pw_len * s->pw_len;   /* a line louder than about -110 dBFS */
    for (int i = 0; i < HB; i++) {
        Gz *g = &s->gz[i];
        pw[i] = g->s1 * g->s1 + g->s2 * g->s2 - g->c * g->s1 * g->s2;
        g->s1 = g->s2 = 0.0;
    }
    int line[2][NH], lines[2] = { 0, 0 }, all = 0;
    for (int m = 0; m < 2; m++)
        for (int k = 0; k < NH; k++) {
            double *b = &pw[NB * (NH * m + k)];
            line[m][k] = (s->f0[m] * (k + 1) + 4.0) * 8.0 < s->fs && b[2] > least && b[2] > 10.0 * (b[0] + b[4]);
            if (line[m][k] && !shared(m, k)) lines[m]++;
        }
    int win = lines[0] >= 2 && lines[1] < 2 ? 50 : lines[1] >= 2 && lines[0] < 2 ? 60 : 0;
    if (force) {
        int m = force == 60;
        for (int k = 0; k < NH; k++) all += line[m][k];
        win = all ? force : 0;
    } else if (win) {
        int m = win == 60;
        s->votes = win == s->vote ? s->votes + 1 : 1;
        s->vote = win;
        if (win != s->found && s->votes >= (s->found ? 10 : 4)) s->found = win;
        for (int k = 0; k < NH; k++) {                    /* heard clearly this second: learn each harmonic */
            int *sc = &s->score[m][k];
            *sc = line[m][k] ? (*sc < 8 ? *sc + 1 : 8) : (*sc > 0 ? *sc - 1 : 0);
        }
    }
    if (win) {                                            /* where the mains is: each line's offset, by power */
        int m = win == 60;
        double sum = 0.0, wsum = 0.0, nom = m ? 60.0 : 50.0;
        for (int k = 0; k < NH; k++) {
            if (!line[m][k]) continue;
            double *b = &pw[NB * (NH * m + k)], a = sqrt(b[1]), o = sqrt(b[2]), cc = sqrt(b[3]);
            double d = 2.0 * (cc - a) / (a + 2.0 * o + cc);   /* Hz off the bin */
            sum += b[2] * (s->f0[m] + d / (k + 1)); wsum += b[2];
        }
        if (wsum > 0.0) {
            s->f0[m] += 0.5 * (sum / wsum - s->f0[m]);
            s->f0[m] = fmin(nom * 1.01, fmax(nom * 0.99, s->f0[m]));
            tune_bins(s, m);
        }
        if (!force) {
            mem.found = s->found;
            memcpy(mem.score, s->score, sizeof mem.score);
            mem.hum = 1;
        }
        mem.f0[0] = s->f0[0]; mem.f0[1] = s->f0[1];
    }
    s->pw_n = 0; s->wc = 1.0; s->ws = 0.0;
}

/* Noise floor: the quietest 50 ms of each segment; the quietest segment of the last SEGS. Once learnt it
 * rises by at most 1 dB a segment, so a long passage of soft playing isn't taken for noise. */
static void track_floor(In *s) {
    if (++s->seg_n < s->seg_len) return;
    s->seg_n = 0;
    for (int b = 0; b < 2; b++) {
        for (int k = SEGS - 1; k > 0; k--) s->ring[b][k] = s->ring[b][k - 1];
        s->ring[b][0] = s->seg_min[b]; s->seg_min[b] = 1.f;
        float m = s->ring[b][0];
        for (int k = 1; k < SEGS; k++) if (s->ring[b][k] < m) m = s->ring[b][k];
        if (m > 1e-5f) m = 1e-5f;                          /* a floor above -50 dBFS is playing, not noise */
        if (m < 1e-12f) m = 1e-12f;
        s->floor_[b] = !s->learnt || m < s->floor_[b] ? m : fminf(m, s->floor_[b] * 1.2589f);
        mem.floor_[b] = s->floor_[b];
    }
    s->learnt = mem.floor = 1;
}

static void in_run(LV2_Handle h, uint32_t n) {
    In *s = h;
    if (!s->p[I_IN] || !s->p[I_OUT]) return;
    float t = db2g(*s->p[I_GAIN] + *s->p[I_MASTER]), *x = s->p[I_IN], *y = s->p[I_OUT];
    int hum = (int)(*s->p[I_HUM] + 0.5f), noise = (int)(*s->p[I_NOISE] + 0.5f);
    int want = hum == HUM_50 ? 50 : hum == HUM_60 ? 60 : hum == HUM_AUTO ? s->found : 0;
    int swap = want && want != s->mains, lines = 0;
    float on_to[NH];
    for (int k = 0; k < NH; k++) {
        /* Manual: every harmonic. Auto: the ones learnt to carry hum (on from 3, off again at 0). */
        int m = want == 60, keep = hum == HUM_AUTO ? s->score[m][k] >= 3 || (s->score[m][k] > 0 && s->on[k] > 0.5f) : 1;
        on_to[k] = want && !swap && k < s->nh && keep ? 1.f : 0.f;
        lines += on_to[k] > 0.f;
    }
    float most = 0.f;
    for (int k = 0; k < NH; k++) most = fmaxf(most, s->on[k]);
    if (swap && most < 0.001f) set_mains(s, want, 0);      /* fade out, swap, fade back in */
    else if (s->mains && fabs(s->f0[s->mains == 60] - s->tuned) > 0.001) set_mains(s, s->mains, 1);
    int notching = s->nh && (lines || most > 1e-4f);
    /* Noise: twice the floor (+6 dB, RMS) is the threshold. Auto picks the depth from the floor: the more
     * hiss, the deeper (6 to 24 dB). Manual sets the full band's threshold and the depth by hand, and keeps
     * the learnt gap between the full band and the top end. */
    float thr[2] = { 2.f * sqrtf(s->floor_[0]), 2.f * sqrtf(s->floor_[1]) }, depth_db;
    if (noise == NOISE_MANUAL) {
        float m = powf(10.f, clampf(*s->p[I_THRESH], -96.f, -30.f, -70.f) / 20.f);
        thr[1] = s->learnt ? m * sqrtf(s->floor_[1] / s->floor_[0]) : 0.5f * m;
        thr[0] = m;
        depth_db = clampf(*s->p[I_DEPTH], 0.f, 40.f, 15.f);
    } else {
        if (!s->learnt) thr[0] = thr[1] = 0.f;
        depth_db = s->learnt ? fmaxf(6.f, fminf(24.f, 10.f * log10f(s->floor_[0]) + 88.f)) : 0.f;
    }
    float depth = powf(10.f, -depth_db / 20.f);
    for (uint32_t i = 0; i < n; i++) {
        float v = x[i];
        if (hum != HUM_OFF) listen_hum(s, v, hum == HUM_AUTO ? 0 : want);
        if (notching) {
            double z = v + 1e-18, w;
            for (int k = 0; k < s->nh; k++) {
                if (on_to[k] == 0.f && s->on[k] < 1e-6f) {  /* off: skipped, and starts afresh when it fades in */
                    s->on[k] = 0.f; s->notch[k].z1 = s->notch[k].z2 = 0.0;
                    continue;
                }
                s->on[k] += 0.0005f * (on_to[k] - s->on[k]);
                w = bd_run(&s->notch[k], z);
                z += (double)s->on[k] * (w - z);
            }
            v = (float)z;
        }
        if (noise != NOISE_OFF) {
            s->lo += s->c_split * (v - s->lo) + 1e-25f;
            float lo = s->lo, hi = v - lo, sig[2] = { v, hi };
            float pw0 = v * v;
            s->ef += s->c_ef * (pw0 - s->ef) + 1e-30f;
            s->es += s->c_es * (pw0 - s->es) + 1e-30f;
            /* The release follows the playing (as in ISP's Decimator): a note stopped short (the level
             * dropped 10 dB or more within a few ms) closes fast, a note dying away closes slowly. */
            float fall = s->ef / s->es, c_close = fall < 0.1f ? s->c_fast : fall > 0.5f ? s->c_slow
                       : s->c_fast + (s->c_slow - s->c_fast) * (fall - 0.1f) / 0.4f;
            for (int b = 0; b < 2; b++) {
                float pw = sig[b] * sig[b];
                s->ms[b] += s->c_ms * (pw - s->ms[b]) + 1e-30f;
                if (s->ms[b] < s->seg_min[b]) s->seg_min[b] = s->ms[b];
                s->env[b] += s->c_lvl * (pw - s->env[b]) + 1e-30f;
                /* downward expander 1:3 below the threshold, no deeper than the depth */
                float lvl = sqrtf(s->env[b]), g = 1.f;
                if (lvl < thr[b]) { g = lvl / thr[b]; g *= g; if (g < depth) g = depth; }
                s->gn[b] += (g > s->gn[b] ? s->c_open : c_close) * (g - s->gn[b]);
            }
            track_floor(s);
            float gh = s->gn[0] * s->gn[1];
            if (gh < depth) gh = depth;
            v = lo * s->gn[0] + hi * gh;
        }
        s->g += 0.002f * (t - s->g);
        y[i] = v * s->g;
    }
    /* the pickup, after hum and noise: computed only while it is on or fading out */
    int pu_on = *s->p[I_PU] > 0.5f;
    if (pu_on || s->pu_wet > 1e-4f) {
        Pickup *k = &s->pk;
        k->p[PK_SOURCE] = s->p[I_PU_SOURCE]; k->p[PK_TARGET] = s->p[I_PU_TARGET];
        k->p[PK_POSITION] = s->p[I_PU_POSITION]; k->p[PK_TONE] = s->p[I_PU_TONE];
        k->p[PK_MIX] = &s->pu_mix; k->p[PK_LEVEL] = &s->pu_level;
        k->p[PK_FOUND_HZ] = s->p[I_PU_FOUND_HZ]; k->p[PK_FOUND_TYPE] = s->p[I_PU_FOUND_TYPE]; k->p[PK_SURE] = s->p[I_PU_SURE];
        for (uint32_t o = 0; o < n; o += 512) {
            uint32_t m = n - o < 512 ? n - o : 512;
            memcpy(s->pu_dry, y + o, m * sizeof(float));
            k->p[PK_IN] = s->pu_dry; k->p[PK_OUT] = s->pu_out;
            pickup_run(k, m);
            for (uint32_t i = 0; i < m; i++) {
                s->pu_wet += 0.001f * ((pu_on ? 1.f : 0.f) - s->pu_wet);    /* about 20 ms on and off */
                y[o + i] = s->pu_dry[i] + s->pu_wet * (s->pu_out[i] - s->pu_dry[i]);
            }
        }
    } else {
        *s->p[I_PU_SURE] = (float)s->pk.find.sure;
        *s->p[I_PU_FOUND_HZ] = (float)s->pk.find.f0;
    }
    *s->p[I_HUM_FOUND] = (float)(hum == HUM_OFF ? 0 : want);
    *s->p[I_HUM_LINES] = (float)(want ? lines : 0);
    *s->p[I_FLOOR] = s->learnt ? 10.f * log10f(s->floor_[0]) : -120.f;
}

static void in_cleanup(LV2_Handle h) { free(h); }

/* --------------------------------------------------------------- out */
/* Out: in L/R, out L/R, level (dB), balance, mute; then each jack's own level (dB) and the master output (dB). */
enum { O_IN_L, O_IN_R, O_OUT_L, O_OUT_R, O_LEVEL, O_PAN, O_MUTE, O_LEVEL_L, O_LEVEL_R, O_MASTER, O_NPORTS };

typedef struct { float *p[O_NPORTS], def[O_NPORTS]; float g[2]; } Io;

static LV2_Handle io_new(const LV2_Descriptor *d, double fs, const char *path, const LV2_Feature *const *f) {
    (void)d; (void)fs; (void)path; (void)f;
    Io *io = calloc(1, sizeof(Io));
    if (!io) return NULL;
    io->g[0] = io->g[1] = 1.f;
    static const float dv[O_NPORTS] = { 0 };
    defaults(io->p, io->def, dv, O_NPORTS);
    for (int i = 0; i < O_LEVEL; i++) io->p[i] = NULL;
    return io;
}

static void io_connect(LV2_Handle h, uint32_t port, void *data) { if (port < O_NPORTS) ((Io *)h)->p[port] = data; }

static void out_run(LV2_Handle h, uint32_t n) {
    Io *io = h;
    static const int audio[] = { O_IN_L, O_IN_R, O_OUT_L, O_OUT_R };
    if (!audio_ok(io->p, audio, 4)) return;
    float g = *io->p[O_MUTE] > 0.5f ? 0.f : db2g(*io->p[O_LEVEL] + *io->p[O_MASTER]), l, r;
    pan(*io->p[O_PAN], &l, &r);
    float tl = g * l * db2g(*io->p[O_LEVEL_L]), tr = g * r * db2g(*io->p[O_LEVEL_R]);
    for (uint32_t i = 0; i < n; i++) {
        io->g[0] += 0.002f * (tl - io->g[0]);
        io->g[1] += 0.002f * (tr - io->g[1]);
        io->p[O_OUT_L][i] = io->p[O_IN_L][i] * io->g[0];
        io->p[O_OUT_R][i] = io->p[O_IN_R][i] * io->g[1];
    }
}

static void cleanup(LV2_Handle h) { free(h); }

static const LV2_Descriptor split_desc = { SPLIT_URI, split_new, split_connect, NULL, split_run, NULL, cleanup, NULL };
static const LV2_Descriptor merge_desc = { MERGE_URI, merge_new, merge_connect, NULL, merge_run, NULL, cleanup, NULL };
static const LV2_Descriptor in_desc = { IN_URI, in_new, in_connect, NULL, in_run, NULL, in_cleanup, NULL };
static const LV2_Descriptor out_desc = { OUT_URI, io_new, io_connect, NULL, out_run, NULL, cleanup, NULL };
static const LV2_Descriptor pickup_desc = { PICKUP_URI, pickup_new, pickup_connect, NULL, pickup_run, NULL, pickup_cleanup, NULL };

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t i) {
    static const LV2_Descriptor *all[] = { &split_desc, &merge_desc, &in_desc, &out_desc, &pickup_desc };
    return i < 5 ? all[i] : NULL;
}
