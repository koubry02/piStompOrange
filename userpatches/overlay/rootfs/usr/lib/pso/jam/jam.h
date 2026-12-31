/*
 * Jam: a drummer and a bass player for piStompOrange (pso-jam.c runs it in JACK; scripts/jam-test tests it offline).
 *
 * Drums: sampled kits (several velocity layers per drum, round-robin between equal layers, choke groups so an open
 * hi-hat stops when it closes), each drum panned as from the audience, a small room on them, and gentle bus
 * compression. Bass: a plucked string (Karplus-Strong with a two-pole loss filter and a pick or finger excitation)
 * or a synth voice; five voices: fingered, picked, slap, upright, synth.
 * Styles: drum-grid patterns (one character per step: X accent, x normal, o soft, g ghost, ? maybe, . rest) for an
 * intro, a verse groove (A), a chorus groove (B), several fills and an ending; bass lines in the same grid (R root,
 * 5 fifth, 8 octave, 3 third of the chord, 7 its seventh, c a chord tone, a approach from below, w walking, x dead
 * note, - hold, . rest), played over the chord that is sounding. Humanized: small timing pushes and drags per drum,
 * velocity spread, hi-hat accents, swing.
 * Following (the control side computes it from the guitar, analysis.h; this side acts on it at the beat or bar):
 * the tempo and the beat's phase, the chord (the bass changes with you, at once if you change mid-note), the
 * intensity (play harder: the chorus groove after a fill; softer: back to the verse), and silence (stop playing:
 * a fill and the ending).
 * Realtime: constant work per sample, no allocation, no locks. Kits and styles are loaded by the control side
 * before they are handed over.
 */
#ifndef PSO_JAM_H
#define PSO_JAM_H
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "drummer.h"
#include "bassplayer.h"

/* ---------------------------------------------------------------- drums */
enum { DR_KICK, DR_SNARE, DR_RIM, DR_STICK, DR_HHC, DR_HHP, DR_HHO, DR_HHS, DR_RIDE, DR_BELL, DR_CRASH, DR_CRASH2,
       DR_TOM1, DR_TOM2, DR_TOM3, DR_CLAP, DR_COWBELL, DR_SHAKER, DR_N };
static const char *DRUM_NAMES[DR_N] = { "kick", "snare", "rim", "stick", "hhc", "hhp", "hho", "hhs", "ride", "bell",
    "crash", "crash2", "tom1", "tom2", "tom3", "clap", "cowbell", "shaker" };
/* pan from the audience: -1 left .. 1 right (a right-handed drummer's kit) */
static const float DRUM_PAN[DR_N] = { 0, 0.05f, 0.05f, 0.05f, 0.35f, 0.35f, 0.35f, 0.35f, -0.45f, -0.45f, 0.5f, -0.5f,
    0.25f, -0.05f, -0.4f, 0, 0.2f, 0.3f };
static const float DRUM_GAIN[DR_N] = { 1.0f, 0.9f, 0.85f, 0.7f, 0.5f, 0.45f, 0.55f, 0.5f, 0.55f, 0.55f, 0.6f, 0.6f,
    0.8f, 0.8f, 0.85f, 0.7f, 0.5f, 0.4f };
/* time feel per drum, in ms (+ late): the kick a hair ahead, the snare a hair behind, as drummers play */
static const float DRUM_FEEL[DR_N] = { -2, 3, 3, 2, 0, 0, 0, 0, 1, 1, 0, 0, 2, 2, 2, 3, 0, 0 };
/* each drum's class for the trained drummer (drummer.h), -1 for the ones it doesn't know (they play as written) */
static const int DRUM_CLASS[DR_N] = { 0, 1, 1, 1, 2, 2, 3, 2, 8, 8, 7, 7, 6, 5, 4, 1, -1, -1 };
static const int CLASS_DRUM[DRM_C] = { DR_KICK, DR_SNARE, DR_HHC, DR_HHO, DR_TOM3, DR_TOM2, DR_TOM1, DR_CRASH, DR_RIDE };

#define JAM_LAYERS 12
#define JAM_VOICES 24

typedef struct { int16_t *data; uint32_t len; int stereo; } JamSample;     /* 16-bit, mono or interleaved stereo */
#define JS(x) ((x) * (1.f / 32768.f))
typedef struct {
    JamSample layer[DR_N][JAM_LAYERS];   /* softest to hardest */
    int nlayer[DR_N];
    char name[48];
    int mixed;                           /* stereo hits, placed and balanced in the kit (no pan or level added) */
    int last[DR_N];                      /* the layer each drum played last (never the same hit twice running) */
} JamKit;

typedef struct { const JamSample *s; uint32_t pos; float gl, gr; int drum; int active; float fade; int wait; } JamVoice;

/* ---------------------------------------------------------------- styles */
#define JAM_MAX_STEPS 96               /* steps per section: up to 2 bars of 48 */
#define JAM_FILLS 6
typedef struct {
    int steps;                           /* steps in it */
    float hit[DR_N][JAM_MAX_STEPS];      /* velocity 0..1 (negative: maybe, with that chance) */
    char bass[JAM_MAX_STEPS];            /* bass grid */
    int has_bass;
} JamPart;

typedef struct {
    char name[32];
    int per_beat;                        /* steps per beat: 4 (sixteenths) or 3 (triplets) */
    int beats;                           /* per bar */
    float swing;                         /* 0..0.33 of a step: how late the off-step comes */
    float bpm;                           /* its usual tempo */
    int bass_voice;                      /* the bass that suits it */
    float bass_len;                      /* how much of a step a note is held when the next step rests (0..1) */
    int kit;                             /* the kit that suits it (index in the loaded kits) */
    int groove;                          /* the trained drummer's kind of music for it, -1: as written */
    JamPart intro, a, b, ending;
    JamPart fill[JAM_FILLS]; int nfill;
    int fill_b[JAM_FILLS];               /* a fill for going up (into B) */
} JamStyle;

/* ---------------------------------------------------------------- bass */
enum { BV_FINGER, BV_PICK, BV_SLAP, BV_UPRIGHT, BV_SYNTH, BV_N };
static const char *BASS_NAMES[BV_N] = { "Fingered", "Picked", "Slap", "Upright", "Synth" };

#define BASS_MAXDL 4096
/* One string of the modelled bass (a digital waveguide): the plucked shape travels round a delay line one period
 * long; a low-pass in the loop makes the highs die first, an all-pass makes them a little sharp (a stiff, round-wound
 * string's growl); the pickup hears the string at its place along it. Two strings take turns, so a new note never
 * cuts the last one dead (it is muted in a few milliseconds, as a player's hand does). */
typedef struct {
    float dl[BASS_MAXDL]; int dlen, w;
    double frac;
    float lp, ap_x, ap_y;                /* loop filters' state */
    float loss, bright, disp;            /* how fast it dies, how dark the loop is, how stiff the string */
    float amp, damp_to, mute;            /* note on/off; mute: a newer note took over (fading in ms) */
    int pick;                            /* where the pickup is: samples along the delay line */
    int wait;                            /* samples before it sounds (where the player puts the note) */
    int active;
} BassString;
/* The recorded bass (jam_load.h, bass.txt): a zone of keys around each sampled note, three dynamics, two takes. */
#define BK_ZONES 16
typedef struct {
    int nzone; int key[BK_ZONES], lo[BK_ZONES], hi[BK_ZONES];
    JamSample note[BK_ZONES][3][3]; int ntake[BK_ZONES][3];
    float cents[BK_ZONES][3][3];         /* how sharp each recording is: played that much flatter */
    JamSample mute[4]; int nmute;
} JamBassKit;
/* One sounding note of the recorded bass: the sample read at the note's speed, a level, a release */
typedef struct { const JamSample *s; double pos, inc; float gain, env, rel; int wait, active, releasing; } BassVoice;
typedef struct {
    BassString s[2]; int cur;
    BassVoice sv[3]; int sv_next, take, mute_next;
    float shelf;                         /* Picked: the highs a pick gives, from the fingered recording */
    float body, tone, env;               /* the amp: low end, top roll-off, a slow level for the compressor */
    float bright_now;                    /* how hard the last note was played: the amp opens up with it */
    int note; int on; float damp_to;
    /* synth voice */
    double ph; float flt, flt2, cutoff, senv, gate, amp; int swait;
    uint32_t rnd;
} JamBass;

/* ---------------------------------------------------------------- the jam */
enum { JS_STOPPED, JS_WAITING, JS_INTRO, JS_PLAYING, JS_ENDING };
enum { JC_NONE, JC_START, JC_STOP, JC_FILL, JC_PART_A, JC_PART_B, JC_TOGGLE, JC_STOP_NOW };

/* The next bar as the drummer and the bass player would play it, for the verse [0] and the chorus [1]. */
typedef struct {
    int style, k0[2], ps[2];
    int drum[2];                         /* 1: v/ms hold the drummer's bar */
    float v[2][DR_N][DRM_S], ms[2][DR_N][DRM_S];
    int bp[2][3];                        /* the bass player's grooves: closest, busier, a little busier (-1: none) */
} JamPlan;

typedef struct {
    float fs;
    JamKit *kits[8]; int nkits;
    JamStyle *styles; int nstyles;
    int style, kit, bass_voice;          /* chosen */
    int state;
    double beat;                         /* beats since the start (realtime clock of the band) */
    double nudge, nudge_left;            /* phase correction spread over a beat */
    float bpm, bpm_to;
    int part;                            /* 0 = A, 1 = B */
    int next_part, fill_now, fill_id, ending_bar, bar_in_phrase;
    long bar;                            /* bars since start */
    int last_step;                       /* the last step played (absolute, to fire each once) */
    long last_step_abs;
    JamVoice v[JAM_VOICES];
    JamBass bass;
    float drums_level, bass_level;
    int follow_tempo, follow_chords, follow_dynamics, stop_with_me, count_in;
    int end_kind;                        /* how the band ends: 0 a fill and the style's ending, 1 one hit, 2 fade out */
    float fade, fade_step;               /* fading out: the gain now, and its fall per sample (0: not fading) */
    long hold_left;                      /* one hit: samples the bass rings before it is let go */
    /* what the listening side found */
    volatile int chord_root, chord_qual, key_root, key_minor;
    volatile float intensity;            /* 0..1 */
    volatile float silence;              /* seconds */
    volatile float last_note_pos;        /* where in the band's bar the player's last note started (beats; -1 unknown) */
    volatile float note_gap;             /* seconds since the player's last note started */
    int hi_bars, lo_bars;
    int cur_root;                        /* the bass's current chord root */
    volatile int next_root;              /* the next bar's chord root, when the progression is known (-1: not known) */
    int expect_root;                     /* at a bar line, the chord the progression says comes now (-1: none) */
    long expect_steps;                   /* steps left before what is heard decides again */
    volatile int phrase_len;             /* the player's phrase in bars, once the progression is known (0: not known) */
    volatile long phrase_first;          /* a bar (the band's count, from its beat) where one of those phrases starts */
    int walk;                            /* walking bass: last note */
    /* room */
    float cb[4][2400]; int cbl[4], cbw[4]; float cbz[4];
    float ap[2][600]; int apl[2], apw[2];
    float comp;
    uint32_t rnd;
    volatile int cmd;
    volatile int bar_shift;              /* move the bar line this many beats later (finding the player's "one") */
    /* published for the control side: where the band is */
    volatile double pub_beat; volatile uint64_t pub_sample; volatile float pub_bpm;
    uint64_t sample;
    float rand_t[DR_N];                  /* this step's timing push per drum (samples) */
    /* the trained drummer: this bar as played (strength 0 = no hit; timing in ms from the grid) */
    const JamDrummer *drummer;
    int use_drummer;                     /* the player's choice (on by default when the drummer is there) */
    void (*hit_log)(int drum, float vel, int delay, long bar, int step);   /* tests only: every hit as it is played */
    const JamBassKit *bass_kit;          /* the recorded bass, when it is on the pedal: Fingered and Picked play it */
    void (*bass_log)(int note, int root, int next_root, long bar, int step);   /* tests only: every bass note */
    int perf_on;
    float perf_v[DR_N][DRM_S], perf_ms[DR_N][DRM_S];
    /* the bass player (bassplayer.h): the groove chosen for each part's bar (-1: none yet), this bar's, and whether
     * this bar ends a phrase */
    int bp_main[4], bp_cur, bp_style, bar_ends_phrase;
    /* the next bar, planned off the audio thread (the drummer's network and the bass player's search take a few
     * milliseconds on the A53: more than a block). At each bar line the audio thread asks for the bar after (plan_req,
     * plan_step, plan_style); pso-jam's main thread plans it, for the verse and the chorus, and says so (plan_done).
     * A bar whose plan isn't there plays as written. plan_sync: plan at once on the asking thread (tests, demos). */
    JamPlan plan;
    long plan_req, plan_done, plan_step;
    int plan_style, plan_sync;
    uint32_t plan_rnd;
    /* another player's beat (the metronome's or a loop's, beatclock.h), set before each block: samples per beat (0:
     * none), where in its bar this block starts, beats in its bar. led: the band started on it and stays with it */
    double ck_period, ck_now; int ck_beats, led;
    int drums_only; float bass_g;        /* no bass: its gain now (it fades, no click) */
    /* learning the progression (follow.h): the band keeps time without a sound (hush) until the bar it comes in on
     * (enter_bar, counted from beat 0; -1: not decided); the bar before that is counted in on the sticks */
    volatile int hush; volatile long enter_bar;
    volatile long plan_used, plan_bars;  /* the verse and chorus bars played, and how many of them were planned in time */
} Jam;

static inline float jam_frand(uint32_t *s) { *s = *s * 1664525u + 1013904223u; return (*s >> 8) / 16777216.f; }

static inline void jam_init(Jam *J, float fs) {
    memset(J, 0, sizeof *J);
    J->fs = fs; J->bpm = J->bpm_to = 100.f;
    J->drums_level = 0.65f; J->bass_level = 0.6f;
    J->follow_chords = 1; J->stop_with_me = 1;
    J->chord_root = -1; J->cur_root = 4;  /* E */
    J->last_note_pos = -1;
    J->next_root = -1;
    J->fade = 1.f;
    J->rnd = 0x1234567u;
    J->plan_rnd = 0x9e3779b9u;
    J->bass_g = 1.f; J->enter_bar = -1;
    J->plan.style = -1;
    static const int cl[4] = { 1557, 1617, 1491, 1422 }, al[2] = { 225, 341 };
    for (int i = 0; i < 4; i++) J->cbl[i] = (int)(cl[i] * fs / 44100.f);
    for (int i = 0; i < 2; i++) J->apl[i] = (int)(al[i] * fs / 44100.f);
    J->last_step_abs = -1;
}

/* ---------------------------------------------------------------- drum voices */
static inline void jam_hit(Jam *J, int d, float vel, int delay) {
    if (J->hush && d != DR_STICK) return;
    if (J->hit_log) J->hit_log(d, vel, delay, J->bar, (int)(J->last_step_abs < 0 ? 0 : J->last_step_abs % 16));
    JamKit *k = J->kits[J->kit < J->nkits ? J->kit : 0];
    if (!k || vel <= 0) return;
    int n = k->nlayer[d];
    /* a drum the kit lacks: a near one */
    if (!n) {
        static const int sub[DR_N] = { -1, -1, DR_SNARE, DR_RIM, -1, DR_HHC, DR_HHS, DR_HHO, DR_HHC, DR_RIDE, DR_CRASH2,
                                       DR_CRASH, DR_TOM2, DR_TOM3, DR_TOM2, DR_SNARE, DR_BELL, DR_HHC };
        int s = sub[d];
        if (s < 0 || !k->nlayer[s]) return;
        d = s; n = k->nlayer[d];
    }
    /* velocity -> layer, with some randomness between neighbours, and never the same hit twice running on a kit with
     * many (no machine gun: a drummer never hits the same spot the same way twice) */
    float spread = n >= 8 ? 2.0f : 0.6f;
    float lf = vel * n - 0.5f + (jam_frand(&J->rnd) - 0.5f) * spread;
    int li = (int)floorf(lf + 0.5f); if (li < 0) li = 0; if (li >= n) li = n - 1;
    if (n >= 4 && li == k->last[d]) li = li + (li + 1 < n && (jam_frand(&J->rnd) < 0.5f || li == 0) ? 1 : -1);
    k->last[d] = li;
    const JamSample *s = &k->layer[d][li];
    if (!s->data) return;
    /* choke: a closed or pedal hat stops an open one; a new crash on the same cymbal replaces it */
    for (int i = 0; i < JAM_VOICES; i++) {
        JamVoice *v = &J->v[i];
        if (!v->active) continue;
        if ((d == DR_HHC || d == DR_HHP) && (v->drum == DR_HHO || v->drum == DR_HHS)) v->fade = 0.995f;
        if (v->drum == d && (d == DR_HHC || d == DR_HHP || d == DR_HHO || d == DR_HHS)) v->fade = 0.99f;
    }
    int slot = -1; uint32_t oldest = 0;
    for (int i = 0; i < JAM_VOICES; i++) {
        if (!J->v[i].active) { slot = i; break; }
        if (J->v[i].pos > oldest) { oldest = J->v[i].pos; slot = i; }
    }
    JamVoice *v = &J->v[slot];
    float layer_vel = (li + 0.5f) / n;
    float g = DRUM_GAIN[d] * (0.35f + 0.65f * vel / (layer_vel > 0.05f ? layer_vel : 0.05f) * layer_vel);
    float p = DRUM_PAN[d];
    if (k->mixed) {                     /* the hits carry their own dynamics, place and balance */
        float r = vel / (layer_vel > 0.05f ? layer_vel : 0.05f);
        g = 1.25f * (0.8f + 0.2f * (r > 1.5f ? 1.5f : r));
        p = 0;
    }
    v->s = s; v->pos = 0; v->drum = d; v->active = 1; v->fade = 1.f;
    v->gl = g * sqrtf(0.5f * (1 - p)); v->gr = g * sqrtf(0.5f * (1 + p));
    v->wait = delay > 0 ? delay : 0;
}

/* ---------------------------------------------------------------- bass voices */
static inline float bass_hz(int note) { return 440.f * powf(2.f, (note - 69) / 12.f); }

/* A note: a string plucked `delay` samples from now. vel: 0..1, how hard (louder and brighter); dead: a muted
 * ghost note (a thud). */
static inline void bass_note(Jam *J, int note, float vel, int dead, int delay) {
    if (J->hush) return;
    JamBass *b = &J->bass;
    int voice = J->bass_voice;
    b->note = note; b->on = 1; b->damp_to = 1.f;
    if (delay < 0) delay = 0;
    float f = bass_hz(note);
    if (voice == BV_SYNTH) {
        b->cutoff = 0.08f + 0.25f * vel; b->senv = 1.f; b->gate = 1.f; b->swait = delay;
        return;
    }
    /* the recorded bass: the zone the note is in, the dynamic its strength asks for, the next take */
    const JamBassKit *K = J->bass_kit;
    if (K && K->nzone && (voice == BV_FINGER || voice == BV_PICK)) {
        for (int i = 0; i < 3; i++) if (b->sv[i].active && !b->sv[i].releasing) { b->sv[i].releasing = 1; b->sv[i].rel = 0.9965f; }
        BassVoice *v = &b->sv[b->sv_next]; b->sv_next = (b->sv_next + 1) % 3;
        memset(v, 0, sizeof *v);
        if (dead) {
            if (!K->nmute) return;
            v->s = &K->mute[b->mute_next++ % K->nmute]; v->inc = 1.0; v->gain = 0.55f + 0.5f * vel;
        } else {
            int z = 0, bd = 1000;
            for (int i = 0; i < K->nzone; i++) {
                int d = note < K->lo[i] ? K->lo[i] - note : note > K->hi[i] ? note - K->hi[i] : 0;
                if (d < bd || (d == bd && abs(note - K->key[i]) < abs(note - K->key[z]))) { bd = d; z = i; }
            }
            int dyn = vel < 0.45f ? 0 : vel < 0.78f ? 1 : 2;
            while (dyn > 0 && !K->ntake[z][dyn]) dyn--;
            while (dyn < 2 && !K->ntake[z][dyn]) dyn++;
            if (!K->ntake[z][dyn]) return;
            static const float nominal[3] = { 0.35f, 0.62f, 0.9f };
            float g = vel / nominal[dyn]; g = g < 0.7f ? 0.7f : g > 1.25f ? 1.25f : g;
            int tk = b->take++ % K->ntake[z][dyn];
            v->s = &K->note[z][dyn][tk];
            v->inc = pow(2.0, (note - K->key[z]) / 12.0 - K->cents[z][dyn][tk] / 1200.0);
            v->gain = g;
        }
        v->env = 1.f; v->rel = 1.f; v->wait = delay; v->active = 1;
        b->bright_now = vel;
        return;
    }
    /* the string playing now is muted by the hand; the other one is plucked */
    BassString *o = &b->s[b->cur];
    if (o->active) o->mute = 1.f;
    b->cur ^= 1;
    BassString *st = &b->s[b->cur];
    /* the loop's own delay (its filters lag a little) comes off the string's length, so it stays in tune */
    float bright = voice == BV_PICK ? 0.62f : voice == BV_SLAP ? 0.7f : voice == BV_UPRIGHT ? 0.35f : 0.48f;
    bright *= 0.85f + 0.3f * vel;                          /* harder: the string rings brighter */
    if (bright > 0.9f) bright = 0.9f;
    float disp = voice == BV_UPRIGHT ? -0.05f : voice == BV_SYNTH ? 0.f : -0.18f;
    /* the loop filters' phase delay at the note's pitch: the one-pole low-pass, and the all-pass */
    double w0 = 2 * M_PI * f / J->fs, cb = 1.0 - bright;
    double lag = atan2(cb * sin(w0), 1 - cb * cos(w0)) / w0
               - (atan2(-sin(w0), disp + cos(w0)) - atan2(-disp * sin(w0), 1 + disp * cos(w0))) / w0;
    double len = J->fs / f - lag;
    if (len > BASS_MAXDL - 2) len = BASS_MAXDL - 2;
    if (len < 8) len = 8;
    /* reading between the newest-but-one and oldest samples gives a delay of dlen - frac */
    st->dlen = (int)ceil(len); st->frac = st->dlen - len;
    /* the pluck: the string pulled at a point (a finger near the neck end of the pickups, a pick nearer the bridge),
     * with a little noise; the harder, the more highs in it */
    float at = voice == BV_PICK ? 0.10f : voice == BV_SLAP ? 0.12f : voice == BV_UPRIGHT ? 0.25f : 0.17f;
    float lp = (voice == BV_PICK ? 0.7f : voice == BV_SLAP ? 0.9f : voice == BV_UPRIGHT ? 0.25f : 0.4f) * (0.6f + 0.6f * vel);
    if (lp > 0.95f) lp = 0.95f;
    float sm = 0, peak = 1e-6f;
    for (int i = 0; i < st->dlen; i++) {
        float pos = (float)i / st->dlen;
        float shape = pos < at ? pos / at : (1 - pos) / (1 - at);
        float n = jam_frand(&b->rnd) * 2 - 1;
        sm = lp * n + (1 - lp) * sm;
        float x = shape - 0.5f + 0.25f * sm;
        if (voice == BV_SLAP && i < st->dlen / 5) x += 0.9f * n * (1 - (float)i / (st->dlen / 5));   /* the thumb's snap */
        st->dl[i] = x;
        if (fabsf(x) > peak) peak = fabsf(x);
    }
    float g = vel * (dead ? 0.45f : 1.f) / peak;
    for (int i = 0; i < st->dlen; i++) st->dl[i] *= g;
    st->w = 0; st->lp = 0; st->ap_x = st->ap_y = 0;
    st->bright = dead ? 0.3f : bright; st->disp = disp;
    st->loss = dead ? 0.93f : voice == BV_UPRIGHT ? 0.9955f : voice == BV_PICK ? 0.9985f : voice == BV_SLAP ? 0.998f : 0.998f;
    float pu = voice == BV_UPRIGHT ? 0.05f : voice == BV_PICK ? 0.14f : 0.11f;     /* the pickup's place along the string */
    st->pick = (int)(pu * 2 * st->dlen);
    st->amp = 1.f; st->damp_to = 1.f; st->mute = 0.f; st->wait = delay; st->active = 1;
    b->bright_now = vel;
}

static inline void bass_off(JamBass *b) {
    b->damp_to = 0.f; b->gate = 0.f;
    for (int i = 0; i < 2; i++) b->s[i].damp_to = 0.f;
    for (int i = 0; i < 3; i++) if (b->sv[i].active && !b->sv[i].releasing) { b->sv[i].releasing = 1; b->sv[i].rel = 0.9993f; }
}

static inline int bass_ringing(const JamBass *b) {
    for (int i = 0; i < 3; i++) if (b->sv[i].active && !b->sv[i].releasing) return 1;
    return b->on && b->damp_to > 0.5f && (b->s[b->cur].active || b->amp > 1e-3f);
}

/* the recorded bass, one sample of output: each sounding note read between its samples (cubic) */
static inline float bass_samples(JamBass *b) {
    float y = 0;
    for (int i = 0; i < 3; i++) {
        BassVoice *v = &b->sv[i];
        if (!v->active) continue;
        if (v->wait > 0) { v->wait--; continue; }
        uint32_t k = (uint32_t)v->pos;
        if (k + 3 >= v->s->len) { v->active = 0; continue; }
        float t = (float)(v->pos - k);
        const int16_t *d = v->s->data;
        float xm = JS(k ? d[k - 1] : d[k]), x0 = JS(d[k]), x1 = JS(d[k + 1]), x2 = JS(d[k + 2]);
        float c1 = 0.5f * (x1 - xm), c2 = xm - 2.5f * x0 + 2.f * x1 - 0.5f * x2, c3 = 0.5f * (x2 - xm) + 1.5f * (x0 - x1);
        y += (((c3 * t + c2) * t + c1) * t + x0) * v->gain * v->env;
        v->pos += v->inc;
        if (v->releasing) { v->env *= v->rel; if (v->env < 1e-4f) v->active = 0; }
    }
    return y;
}

static inline float bass_string(BassString *st) {
    if (!st->active) return 0.f;
    if (st->wait > 0) { st->wait--; return 0.f; }
    int r0 = st->w, r1 = (st->w + 1) % st->dlen;
    float y = st->dl[r0] * (float)(1 - st->frac) + st->dl[r1] * (float)st->frac;
    st->lp += st->bright * (y - st->lp);                              /* the highs die first */
    float ap = st->disp * st->lp + st->ap_x - st->disp * st->ap_y;    /* stiffness: highs a little sharp */
    st->ap_x = st->lp; st->ap_y = ap;
    float damp = st->damp_to > 0.5f ? 1.f : 0.93f;                   /* note off: the hand on the string */
    if (st->mute > 0) damp = 0.9f;
    st->dl[st->w] = ap * st->loss * damp;
    /* the pickup: the string where it sits, less its mirror image (that is what makes a neck pickup round and a
     * bridge pickup nasal) */
    int pk = st->w - st->pick; while (pk < 0) pk += st->dlen;
    float out = y - 0.55f * st->dl[pk % st->dlen];
    st->w = (st->w + 1) % st->dlen;
    if (st->mute > 0) { st->amp *= 0.995f; if (st->amp < 1e-3f) st->active = 0; }
    else { st->amp += (st->damp_to - st->amp) * 0.0004f; if (st->amp < 1e-4f && st->damp_to <= 0) st->active = 0; }
    return out * st->amp;
}

static inline float bass_run(Jam *J) {
    JamBass *b = &J->bass;
    if (J->bass_voice == BV_SYNTH) {
        if (b->swait > 0) { b->swait--; return 0.f; }
        if (!b->on && b->amp < 1e-4f) return 0.f;
        float f = bass_hz(b->note);
        b->ph += f / J->fs; if (b->ph >= 1) b->ph -= 1;
        float saw = (float)(2 * b->ph - 1), sq = b->ph < 0.5 ? 1.f : -1.f;
        float x = 0.6f * saw + 0.4f * sq;
        b->senv *= 0.9997f;
        float c = b->cutoff * (0.3f + 0.7f * b->senv) + 0.01f;
        b->flt += c * (x - b->flt); b->flt2 += c * (b->flt - b->flt2);
        float a = b->gate > 0 ? 1.f : 0.f;
        b->amp += (a * 0.9f - b->amp) * (a > 0 ? 0.01f : 0.004f);
        if (b->amp < 1e-4f && b->gate <= 0) b->on = 0;
        return tanhf(2.2f * b->flt2 * b->amp) * 0.85f;
    }
    if (J->bass_kit && J->bass_kit->nzone && (J->bass_voice == BV_FINGER || J->bass_voice == BV_PICK)) {
        float y = bass_samples(b) * 0.75f;
        if (J->bass_voice == BV_PICK) {                     /* a pick: more of the string's top, a firmer attack */
            b->shelf += 0.12f * (y - b->shelf);
            y = y + 0.8f * (y - b->shelf);
        }
        b->body += 0.015f * (y - b->body);                  /* the amp: a little low end, a gentle compressor */
        float out = y + 0.25f * b->body;
        float lvl = fabsf(out);
        b->env += (lvl > b->env ? 0.002f : 0.00005f) * (lvl - b->env);
        float comp = b->env > 0.6f ? 0.6f / b->env : 1.f;
        out *= 0.8f + 0.2f * comp;
        return tanhf(0.9f * out) * 0.95f;
    }
    float y = bass_string(&b->s[0]) + bass_string(&b->s[1]);
    if (!b->s[0].active && !b->s[1].active) { b->on = 0; return 0.f; }
    /* the amp: some low end, a gentle compressor, the top rolled off (more open when played hard), a touch of drive */
    b->body += 0.015f * (y - b->body);
    float out = y + 0.7f * b->body;
    float lvl = fabsf(out);
    b->env += (lvl > b->env ? 0.002f : 0.00005f) * (lvl - b->env);
    float comp = b->env > 0.35f ? 0.35f / b->env : 1.f;
    out *= 0.7f + 0.3f * comp;
    float top = (J->bass_voice == BV_UPRIGHT ? 0.16f : J->bass_voice == BV_PICK ? 0.45f : J->bass_voice == BV_SLAP ? 0.55f : 0.28f)
                * (0.8f + 0.4f * b->bright_now);
    b->tone += top * (out - b->tone);
    return tanhf(1.5f * b->tone) * 0.8f;
}

/* Into the next chord: the bar's last note leads to the next bar's root, as a bass player does: a half step below or
 * above (jazz, blues and soul most of all), its fifth below (rock, pop, punk), or a step below (country, latin).
 * -1: play the written note. */
static inline int bass_approach(Jam *J, const JamStyle *S) {
    int nr = J->next_root;
    if (nr < 0 || nr == J->cur_root || jam_frand(&J->rnd) > 0.6f) return -1;
    int base = 28 + ((nr - 4 + 12) % 12);
    float r = jam_frand(&J->rnd);
    int g = S->groove;
    int chromatic = g == 2 || g == 5 || S->swing > 0.1f;      /* jazz, soul, the shuffles */
    int step = g == 7 || g == 3;                              /* country, latin */
    int n;
    if (chromatic) n = r < 0.6f ? base - 1 : base + 1;
    else if (step) n = r < 0.7f ? base - 2 : base - 1;
    else n = r < 0.5f ? base - 5 : base - 1;
    if (n < 28) n += 12;
    return n;
}

/* The note a bass grid character asks for, over the chord sounding now. */
static inline int bass_pick(Jam *J, char c) {
    int root = J->cur_root;
    int qual = J->chord_qual;
    int third = qual == 1 ? 3 : (qual == 2 ? 7 : 4);
    int seventh = qual == 3 || qual == 1 ? 10 : 11;
    int base = 28 + ((root - 4 + 12) % 12);           /* the root between E1 and D#2 */
    switch (c) {
    case 'R': return base;
    case '5': return base + 7;
    case '8': return base + 12;
    case '3': return base + third;
    case '7': return base + seventh;
    case 'c': return base + ((jam_frand(&J->rnd) < 0.5f) ? third : 7);
    case 'a': return base - 1;
    case 'x': return base;
    case 'w': {                                        /* walking: chord tones and passing notes towards the root */
        static const int steps[] = { 0, 2, 4, 5, 7, 9, 10, 12 };
        int n = base + steps[(int)(jam_frand(&J->rnd) * 8) % 8];
        if (qual == 1 && (n - base) % 12 == 4) n--;
        if (abs(n - J->walk) > 7) n = J->walk + (n > J->walk ? 2 : -2);
        J->walk = n; return n;
    }
    }
    return base;
}

/* ---------------------------------------------------------------- the sequencer */
static inline JamPart *jam_part_now(Jam *J, JamStyle *S, int *fill) {
    *fill = 0;
    if (J->state == JS_INTRO) return &S->intro;
    if (J->state == JS_ENDING) return &S->ending;
    if (J->fill_now && S->nfill) { *fill = 1; return &S->fill[J->fill_id % S->nfill]; }
    return J->part ? &S->b : &S->a;
}

/* Following the player at a bar line: two bars harder than usual bring the chorus groove, three softer the verse;
 * a bar of silence ends the song (a fill, then the ending). */
static inline void jam_listen(Jam *J, JamStyle *S) {
    if (J->follow_dynamics) {
        if (J->intensity > 0.68f) { J->hi_bars++; J->lo_bars = 0; }
        else if (J->intensity < 0.32f) { J->lo_bars++; J->hi_bars = 0; }
        else { J->hi_bars = J->lo_bars = 0; }
        if (J->part == 0 && J->hi_bars >= 2) J->next_part = 1;
        if (J->part == 1 && J->lo_bars >= 3) J->next_part = 0;
    }
}

/* A fill for the bar starting now: going up, a bigger one; never the same one twice running. */
static inline void jam_pick_fill(Jam *J, JamStyle *S) {
    if (!S->nfill) return;
    J->fill_now = 1;
    int pick = (int)(jam_frand(&J->rnd) * S->nfill);
    if (J->next_part == 1 && J->part == 0)
        for (int i = 0; i < S->nfill; i++) if (S->fill_b[(pick + i) % S->nfill]) { pick = (pick + i) % S->nfill; break; }
    if (pick == J->fill_id && S->nfill > 1) pick = (pick + 1) % S->nfill;
    J->fill_id = pick;
}

/* Everything that happens at a bar line. */
static inline void jam_bar(Jam *J, JamStyle *S) {
    int was_fill = J->fill_now;
    J->fill_now = 0;
    J->bar++;
    if (J->state == JS_INTRO) { J->state = JS_PLAYING; J->bar_in_phrase = 0; return; }
    if (J->state == JS_ENDING) { J->state = JS_STOPPED; bass_off(&J->bass); return; }
    if (J->state != JS_PLAYING) return;
    if (J->ending_bar) {
        J->ending_bar = 0;
        if (J->end_kind == 1) {                                 /* one hit on the one, left to ring */
            jam_hit(J, DR_CRASH, 1.0f, 0); jam_hit(J, DR_KICK, 1.0f, 0);
            bass_note(J, bass_pick(J, 'R'), 0.9f, 0, 0);
            J->hold_left = (long)(60.0 / J->bpm * S->beats * J->fs);     /* the bass rings a bar */
            J->state = JS_STOPPED;
            return;
        }
        if (J->end_kind == 2) {                                 /* the groove fades away over two bars */
            J->fade = 1.f; J->fade_step = (float)(1.0 / (2.0 * 60.0 / J->bpm * S->beats * J->fs));
            return;
        }
        J->state = JS_ENDING;
        return;
    }
    if (J->fade_step > 0) return;                               /* fading: no fills or part changes */
    J->bar_in_phrase++;
    jam_listen(J, S);
    if (J->next_part != J->part && (was_fill || !S->nfill)) { J->part = J->next_part; J->bar_in_phrase = 0; }
    if (was_fill && J->part == 0) jam_hit(J, DR_CRASH, 0.85f, 0);  /* after a fill: a crash on one */
    /* this bar is a fill when something changes after it, or a phrase of eight ends */
    /* a fill at the end of the player's phrase: once the progression is known, its last bar (eight bars or the
     * progression's length, whichever is longer); not knowing the player's phrase while following them, none (a fill
     * in the middle of their phrase is worse than no fill); leading on its own, every eight bars */
    int phrase_end = 0;
    if (J->phrase_len > 0) {
        long cb = (long)floor(J->beat / S->beats + 0.5);
        long off = ((cb - J->phrase_first) % J->phrase_len + J->phrase_len) % J->phrase_len;
        phrase_end = off == J->phrase_len - 1 && J->bar_in_phrase >= 4;
    } else if (!J->follow_tempo && !J->follow_chords) phrase_end = (J->bar_in_phrase % 8) == 7;
    J->bar_ends_phrase = phrase_end;
    if (J->next_part != J->part || (J->ending_bar && J->end_kind != 2) || phrase_end) jam_pick_fill(J, S);
}

/* The trained drummer plays the bar starting at step k0 of part P: what the style writes goes in, the bar as a drummer
 * plays it comes out (perf_v, perf_ms). A written kick or snare always stays; other written hits stay unless the
 * drummer would rarely play them; added hits (ghost notes, an extra hat or kick) only on drums the bar already uses. */
static inline void jam_drummer_plan(const Jam *J, const JamStyle *S, const JamPart *P, int k0, int ps, uint32_t *rnd,
                                    float out_v[DR_N][DRM_S], float out_ms[DR_N][DRM_S]) {
    float score[DRM_C][DRM_S], p[DRM_C][DRM_S], vel[DRM_C][DRM_S], off[DRM_C][DRM_S], wr[DR_N][DRM_S];
    int use[DRM_C][DR_N];
    memset(score, 0, sizeof score); memset(use, 0, sizeof use);
    for (int d = 0; d < DR_N; d++)
        for (int s = 0; s < DRM_S; s++) {
            float v = P->hit[d][(k0 + s) % ps];
            if (v < 0) v = jam_frand(rnd) < -v ? 0.55f : 0.f;   /* a maybe: decided now, for the whole bar */
            wr[d][s] = v;
            int c = DRUM_CLASS[d];
            /* the network reads a score of the main hits (it learned with the ghost notes taken out): written ghosts
             * stay out of it and are played as written ghosts below */
            if (v >= 0.4f && c >= 0) { score[c][s] = 1.f; use[c][d]++; }
            else if (v > 0 && c >= 0) use[c][d]++;
        }
    float inten = J->follow_dynamics ? J->intensity : 0.6f;
    drummer_play(J->drummer, score, inten < 0.05f ? 0.05f : inten, S->groove, p, vel, off);
    float step_ms = 60000.f / (J->bpm > 20 ? J->bpm : 100) / S->per_beat;
    memset(out_v, 0, sizeof(float) * DR_N * DRM_S); memset(out_ms, 0, sizeof(float) * DR_N * DRM_S);
    for (int d = 0; d < DR_N; d++)                    /* the drums it doesn't know: as written */
        if (DRUM_CLASS[d] < 0) for (int s = 0; s < DRM_S; s++) out_v[d][s] = wr[d][s];
    for (int c = 0; c < DRM_C; c++) {
        int present = 0, drum = CLASS_DRUM[c], most = 0;
        for (int d = 0; d < DR_N; d++) if (use[c][d] > most) { most = use[c][d]; drum = d; }   /* the bar's own hat, ride.. */
        for (int s = 0; s < DRM_S; s++) present |= score[c][s] > 0;
        for (int s = 0; s < DRM_S; s++) {
            float w = 0; int wd = drum;
            for (int d = 0; d < DR_N; d++) if (DRUM_CLASS[d] == c && wr[d][s] > w) { w = wr[d][s]; wd = d; }
            int hit;
            if (w > 0 && w < 0.4f) {                  /* a written ghost note: still a ghost, now and then left out */
                if (jam_frand(rnd) < 0.18f) continue;
                out_v[wd][s] = w * (0.75f + 0.5f * vel[c][s]);
                out_ms[wd][s] = off[c][s] * step_ms;
                continue;
            }
            if (w > 0) hit = c <= 1 || p[c][s] > 0.15f || jam_frand(rnd) < 0.5f;
            else if (c == 0) hit = p[c][s] > 0.35f && jam_frand(rnd) < p[c][s] * 0.6f;   /* an extra kick: only a likely one */
            else hit = present && c != 7 && jam_frand(rnd) < p[c][s] * 0.8f;   /* never an extra crash */
            if (!hit) continue;
            float v = w > 0 ? 0.55f * vel[c][s] + 0.45f * w : vel[c][s];             /* the style's accents kept */
            /* the network gives what a drummer plays on average; no drummer plays a bar twice the same */
            v *= 1.f + 0.14f * (jam_frand(rnd) + jam_frand(rnd) - 1.f);
            float ms = off[c][s] * step_ms + 1.5f * (jam_frand(rnd) + jam_frand(rnd) - 1.f);
            if (ms < -8.f) ms = -8.f;
            if (ms > 30.f) ms = 30.f;
            out_v[wd][s] = v > 1 ? 1 : v;
            out_ms[wd][s] = ms;
        }
    }
}


/* Plans the bar starting at absolute step `step` of style `style`, for both parts (any thread). */
static inline void jam_plan_make(Jam *J, long step, int style) {
    JamPlan *pl = &J->plan;
    pl->style = style;
    if (!J->nstyles) { pl->style = -1; return; }
    const JamStyle *S = &J->styles[style % J->nstyles];
    int steps_bar = S->per_beat * S->beats, four = S->per_beat == 4 && S->beats == 4;
    float inten = J->intensity;
    for (int p = 0; p < 2; p++) {
        const JamPart *P = p ? &S->b : &S->a;
        int ps = P->steps ? P->steps : steps_bar;
        if (ps <= 0) ps = 1;
        int k = (int)(step % ps);
        pl->k0[p] = k; pl->ps[p] = ps;
        pl->drum[p] = J->drummer && S->groove >= 0 && four;
        if (pl->drum[p]) jam_drummer_plan(J, S, P, k, ps, &J->plan_rnd, pl->v[p], pl->ms[p]);
        pl->bp[p][0] = pl->bp[p][1] = pl->bp[p][2] = -1;
        if (P->has_bass && four && ps % 16 == 0) {
            char W[17]; for (int q = 0; q < 16; q++) W[q] = P->bass[(k + q) % ps]; W[16] = 0;
            pl->bp[p][0] = bp_pick(W, 0.f, &J->plan_rnd);
            pl->bp[p][1] = bp_pick(W, 1.f, &J->plan_rnd);
            pl->bp[p][2] = bp_pick(W, 0.3f * inten, &J->plan_rnd);
        }
    }
}

/* The audio thread, at a bar line: plan the bar starting at `step`. */
static inline void jam_plan_request(Jam *J, long step) {
    J->plan_step = step; J->plan_style = J->style;
    long r = J->plan_req + 1;
    __atomic_store_n(&J->plan_req, r, __ATOMIC_RELEASE);
    if (J->plan_sync) { jam_plan_make(J, step, J->style); __atomic_store_n(&J->plan_done, r, __ATOMIC_RELEASE); }
}

/* pso-jam's main thread: plans what was asked for; 1 when it did. */
static inline int jam_plan_service(Jam *J) {
    long r = __atomic_load_n(&J->plan_req, __ATOMIC_ACQUIRE);
    if (r == __atomic_load_n(&J->plan_done, __ATOMIC_RELAXED)) return 0;
    long step = J->plan_step; int style = J->plan_style;
    jam_plan_make(J, step, style);
    __atomic_store_n(&J->plan_done, r, __ATOMIC_RELEASE);
    return 1;
}

/* Before the band starts (not from the audio thread): the first bar planned now, ready for its first step. Only while
 * the audio thread isn't at a bar line of a playing band (stopped, waiting, or ending). */
static inline void jam_plan_first(Jam *J) {
    long r = __atomic_load_n(&J->plan_req, __ATOMIC_ACQUIRE) + 1;
    jam_plan_make(J, 0, J->style);
    __atomic_store_n(&J->plan_req, r, __ATOMIC_RELEASE);
    __atomic_store_n(&J->plan_done, r, __ATOMIC_RELEASE);
}

static inline int jam_plan_ready(const Jam *J) {
    return __atomic_load_n(&J->plan_done, __ATOMIC_ACQUIRE) == J->plan_req;
}

/* The band's clock from another's beat: it starts on that one's next one (this block's, when it is right there). */
static inline void jam_join(Jam *J) {
    J->bpm = J->bpm_to = (float)(60.0 * J->fs / J->ck_period);
    J->beat = J->ck_now < 0.02 ? J->ck_now : J->ck_now - J->ck_beats;
    J->last_step_abs = J->beat < 0 ? -2 : -1;
    J->state = JS_PLAYING; J->led = 1; J->nudge_left = 0;
}

/* Staying with it: its tempo at once, and the little that is left of a difference made up unheard. Returns how much
 * faster to go (1: as it is). */
static inline double jam_keep(Jam *J, const JamStyle *S) {
    if (J->ck_period <= 0) { J->led = 0; return 1; }         /* it stopped: the band goes on at the same tempo */
    J->bpm = J->bpm_to = (float)(60.0 * J->fs / J->ck_period);
    int same = S->beats == J->ck_beats, m = same ? S->beats : 1;
    double e = fmod(J->beat - J->ck_now, m);
    if (e > m * 0.5) e -= m;
    if (e < -m * 0.5) e += m;
    if (same && fabs(e) >= 0.5 && J->beat > 0 && !J->bar_shift) J->bar_shift = ((int)floor(e + 0.5) + m) % m;   /* its one moved */
    e -= floor(e + 0.5);
    return 1 - (e > 0.04 ? 0.04 : e < -0.04 ? -0.04 : e);
}

static inline void jam_command(Jam *J, int c) {
    switch (c) {
    case JC_START:
        if (J->state == JS_STOPPED || J->state == JS_ENDING) {
            J->beat = 0; J->bar = 0; J->last_step_abs = -1; J->part = J->next_part = 0; J->bar_in_phrase = 0;
            J->ending_bar = 0; J->fill_now = 0; J->fade_step = 0; J->fade = 1.f; J->hold_left = 0;
            J->bp_style = 0;                     /* a new song: the bass player finds its grooves again */
            if (J->plan_sync) jam_plan_first(J); /* (pso-jam plans the first bar before it sends start) */
            J->state = J->count_in ? JS_INTRO : JS_PLAYING;
            J->led = 0;
            if (J->ck_period > 0) jam_join(J);   /* something is playing: come in on its next one, no count-in */
        }
        break;
    case JC_STOP: if (J->state == JS_PLAYING || J->state == JS_INTRO) J->ending_bar = 1; else if (J->state == JS_WAITING) J->state = JS_STOPPED; break;
    case JC_STOP_NOW: J->state = JS_STOPPED; J->hush = 0; J->fade_step = 0; J->fade = 1.f; bass_off(&J->bass); break;
    case JC_FILL: if (J->state == JS_PLAYING) J->fill_now = 2; break;      /* 2: right now, to the end of the bar */
    case JC_PART_A: J->next_part = 0; break;
    case JC_PART_B: J->next_part = 1; break;
    case JC_TOGGLE: J->next_part = !J->part; break;
    }
}

/* One block of output (the band only), stereo. */
static inline void jam_run(Jam *J, float *ol, float *orr, uint32_t n) {
    int c = J->cmd;
    if (c) { J->cmd = JC_NONE; jam_command(J, c); }
    JamStyle *S = J->nstyles ? &J->styles[J->style % J->nstyles] : NULL;
    double keep = J->led && S && (J->state == JS_PLAYING || J->state == JS_ENDING) ? jam_keep(J, S) : 1;
    if (J->bar_shift && S && J->beat > 0) {
        /* the player's bar starts this many beats into ours: from here, that beat is one */
        J->beat -= J->bar_shift;
        if (J->beat < 0) J->beat += S->beats;
        J->last_step_abs = (long)floor(J->beat * S->per_beat);
        J->bar_shift = 0;
    }
    for (uint32_t i = 0; i < n; i++) {
        float l = 0.f, r = 0.f;
        if (S && (J->state == JS_PLAYING || J->state == JS_INTRO || J->state == JS_ENDING)) {
            float target = J->bpm_to;
            J->bpm += 0.00002f * (target - J->bpm);
            double spb = 60.0 / J->bpm * J->fs;       /* samples per beat */
            double step_beats = 1.0 / S->per_beat;
            /* where we are: steps, with swing moving every second step later */
            double b = J->beat;
            if (b < 0) { J->beat += keep / spb; goto out; }          /* waiting for the first beat */
            long step_abs = (long)floor(b / step_beats);
            int steps_bar = S->per_beat * S->beats;
            double in_step = b / step_beats - step_abs;
            int odd = step_abs % 2;
            double swing_at = odd ? S->swing : 0.0;
            if (step_abs != J->last_step_abs && in_step >= swing_at) {
                long prev = J->last_step_abs;
                J->last_step_abs = step_abs;
                int s_in_bar = (int)(step_abs % steps_bar), come_in = 0;
                if (J->hush && J->enter_bar >= 0) {
                    long at = step_abs / steps_bar;
                    if (at >= J->enter_bar) { come_in = 1; J->hush = 0; J->enter_bar = -1; }
                    else if (at == J->enter_bar - 1 && s_in_bar % S->per_beat == 0) jam_hit(J, DR_STICK, s_in_bar ? 0.7f : 0.9f, 0);
                }
                if (s_in_bar == 0 && prev >= 0) {
                    jam_bar(J, S);
                    if (J->state == JS_STOPPED) goto out;
                }
                if (J->hush || come_in) { J->part = J->next_part = 0; J->fill_now = 0; J->ending_bar = 0; }
                if (come_in) { J->bar_in_phrase = 0; J->hi_bars = J->lo_bars = 0; jam_hit(J, DR_CRASH, 0.8f, (int)(0.008f * J->fs)); }
                /* the player stopped: the rest of this bar is a fill, the next one the ending. A rest is not a stop:
                 * a last chord struck on the one and left to ring (nothing new on the next one) ends the song; else
                 * it takes a bar and three quarters of quiet (a bar's break, and the band plays on) */
                float lp = J->last_note_pos, bar_s = 60.f / J->bpm * S->beats, beat_s = 60.f / J->bpm;
                int on_one = lp >= 0 && (lp < 0.25f || lp > S->beats - 0.25f);
                if (J->stop_with_me && J->state == JS_PLAYING && !J->ending_bar && !J->hush && !come_in &&
                    ((on_one && J->note_gap > bar_s + 0.4f * beat_s) || J->silence > 1.75f * bar_s)) {
                    J->ending_bar = 1;
                    if (!J->fill_now && J->end_kind != 2 && s_in_bar <= steps_bar - S->per_beat) jam_pick_fill(J, S);   /* a beat or more left */
                }
                int isfill;
                JamPart *P = jam_part_now(J, S, &isfill);
                int ps = P->steps ? P->steps : steps_bar;
                int k = (int)(isfill || J->state != JS_PLAYING ? s_in_bar % ps : (step_abs % ps));
                /* the trained drummer plays the verse and chorus bars of four sixteenth beats (fills, intros and endings,
                 * triplets and 3/4 as written) */
                int pp = J->part ? 1 : 0;
                int planned = 0;
                if (s_in_bar == 0) {
                    J->perf_on = 0;
                    const JamPlan *pl = &J->plan;
                    planned = !isfill && J->state == JS_PLAYING && jam_plan_ready(J) && pl->style == J->style &&
                              pl->k0[pp] == k && pl->ps[pp] == ps;
                    if (!isfill && J->state == JS_PLAYING) { J->plan_bars++; J->plan_used += planned; }
                    if (planned && J->drummer && J->use_drummer && pl->drum[pp]) {
                        memcpy(J->perf_v, pl->v[pp], sizeof J->perf_v); memcpy(J->perf_ms, pl->ms[pp], sizeof J->perf_ms);
                        J->perf_on = 1;
                    }
                }
                int played = J->perf_on && !isfill && J->state == JS_PLAYING && s_in_bar < DRM_S;
                /* after a fill, or at the top of a chorus: a crash on one */
                for (int d = 0; d < DR_N && played; d++) {
                    float v = J->perf_v[d][s_in_bar];
                    if (v <= 0) continue;
                    float vel = v;
                    if (J->part) vel *= 1.04f;
                    if (vel > 1) vel = 1;
                    int delay = (int)((8.f + J->perf_ms[d][s_in_bar]) * J->fs / 1000.f);
                    jam_hit(J, d, vel, delay < 0 ? 0 : delay);
                }
                for (int d = 0; d < DR_N && !played; d++) {
                    float v = P->hit[d][k];
                    if (v < 0) v = jam_frand(&J->rnd) < -v ? 0.55f : 0.f;   /* maybe */
                    if (v > 0 && v < 0.4f && jam_frand(&J->rnd) < 0.18f) v = 0;   /* a ghost note left out now and then */
                    if (v > 0) {
                        float vel = v * (0.9f + 0.2f * jam_frand(&J->rnd));
                        if (J->part && J->state == JS_PLAYING) vel *= 1.06f;
                        if (vel > 1) vel = 1;
                        /* where a drummer puts it: each drum's own feel, plus a few ms either way (never the same) */
                        float jitter = (jam_frand(&J->rnd) + jam_frand(&J->rnd) - 1.f) * 3.f;
                        int delay = (int)((5.f + DRUM_FEEL[d] + jitter) * J->fs / 1000.f);
                        jam_hit(J, d, vel, delay);
                    }
                }
                /* the progression known, the bass plays the next chord on the bar line, as a player who knows the song;
                 * for a beat that holds, then what is heard decides again (a different chord: the band follows) */
                if (s_in_bar == 0 && J->follow_chords && J->next_root >= 0 && J->state == JS_PLAYING) {
                    J->expect_root = J->next_root; J->expect_steps = S->per_beat;   /* a beat */
                }
                if (J->expect_steps > 0) { J->cur_root = J->expect_root; J->expect_steps--; }
                else if (J->follow_chords && J->chord_root >= 0) J->cur_root = J->chord_root;
                /* the bass player: at the top of each bar, a real player's version of the written bar (bassplayer.h) */
                int bpok = J->use_drummer && P->has_bass && !isfill && J->state == JS_PLAYING && S->per_beat == 4 &&
                           S->beats == 4 && ps % 16 == 0;
                if (s_in_bar == 0) {
                    J->bp_cur = -1;
                    if (bpok && planned) {
                        if (J->bp_style != J->style + 1) { for (int q = 0; q < 4; q++) J->bp_main[q] = -1; J->bp_style = J->style + 1; }
                        const int *g = J->plan.bp[pp];
                        int slot = (J->part ? 2 : 0) + ((k / 16) & 1);
                        if (J->bp_main[slot] < 0) J->bp_main[slot] = g[0];
                        J->bp_cur = J->bp_main[slot];
                        float roll = jam_frand(&J->rnd);
                        if (J->bar_ends_phrase && roll < 0.7f) J->bp_cur = g[1];
                        else if (roll < 0.2f) J->bp_cur = g[2];
                        if (J->bp_cur < 0) J->bp_cur = J->bp_main[slot];
                    }
                    /* the bar after this one, planned while this one plays */
                    if (J->state == JS_PLAYING || J->state == JS_INTRO) jam_plan_request(J, step_abs + steps_bar);
                }
                int bp = bpok && J->bp_cur >= 0 && s_in_bar < 16 ? J->bp_cur : -1;
                char bc = bp >= 0 ? BL_PAT[bp][s_in_bar] : P->has_bass ? P->bass[k] : '.';
                if (J->state != JS_INTRO) {
                    if (bc == '.') {
                        /* a rest: usually the note stops (each one a little different), now and then it rings on; and
                         * in sixteenth grooves, a ghost note may lead into a beat, more when the guitar digs in */
                        int next_beat = (s_in_bar + 1) % S->per_beat == 0;
                        char nc = k + 1 < ps ? P->bass[k + 1] : '.';
                        /* (the bass player's bars carry the players' own ghost notes: none added to them) */
                        float pg = bp < 0 && S->per_beat == 4 && S->groove != 2 && S->swing < 0.1f && J->state == JS_PLAYING && !isfill
                                   ? 0.08f + 0.17f * J->intensity : 0.f;
                        if (next_beat && nc != '.' && nc != '-' && jam_frand(&J->rnd) < pg) {
                            float ms = 6.f + (jam_frand(&J->rnd) + jam_frand(&J->rnd) - 1.f) * 2.5f;
                            bass_note(J, bass_pick(J, 'R'), 0.35f + 0.1f * jam_frand(&J->rnd), 1, (int)(ms * J->fs / 1000.f));
                        } else if (S->bass_len < 0.99f && jam_frand(&J->rnd) > 0.15f) bass_off(&J->bass);
                    }
                    else if (bc != '-') {
                        /* how a bass player plays it: the one strongest, the other beats a little less, the notes in
                         * between lighter; harder when the guitar digs in (and in the chorus); never twice the same */
                        int on_beat = s_in_bar % S->per_beat == 0;
                        float accent = s_in_bar == 0 ? 1.f : on_beat ? 0.9f : 0.78f;
                        if (bp >= 0 && BL_VEL[bp][s_in_bar]) {               /* how hard the players play this step */
                            accent = BL_VEL[bp][s_in_bar] / 105.f;
                            if (accent > 1.05f) accent = 1.05f;
                            if (accent < 0.45f) accent = 0.45f;
                        }
                        float dyn = J->follow_dynamics ? 0.82f + 0.36f * J->intensity : 0.95f;
                        float vel = (bc == 'x' ? 0.5f : 0.9f) * accent * dyn * (J->part ? 1.f : 0.93f) * (0.92f + 0.16f * jam_frand(&J->rnd));
                        if (vel > 1) vel = 1;
                        /* when: with the drummer's kick when it plays on this step, else a touch behind the beat */
                        float ms;
                        if (played && J->perf_v[DR_KICK][s_in_bar] > 0) ms = 8.f + J->perf_ms[DR_KICK][s_in_bar];
                        else ms = 6.f + (on_beat ? 0.f : 2.f) + (jam_frand(&J->rnd) + jam_frand(&J->rnd) - 1.f) * 2.5f;
                        if (bp >= 0 && !(played && J->perf_v[DR_KICK][s_in_bar] > 0)) {
                            float d = BL_MS[bp][s_in_bar];                  /* where the players put it */
                            ms += d < -15 ? -15 : d > 20 ? 20 : d;
                        }
                        int note = bass_pick(J, bc);
                        /* the bar's last note (nothing more to play in it): lead into the next chord, or at the end of
                         * a four-bar phrase, an octave pop */
                        if (bc != 'x' && J->state == JS_PLAYING && !isfill && s_in_bar >= steps_bar - 2 * S->per_beat) {
                            int last = 1;
                            for (int q = k + 1; q < ps && q < k + steps_bar - s_in_bar; q++) {
                                char c2 = bp >= 0 ? BL_PAT[bp][s_in_bar + (q - k) < 16 ? s_in_bar + (q - k) : 15] : P->bass[q];
                                if (c2 != '.' && c2 != '-') { last = 0; break; }
                            }
                            if (last) {
                                int ap = bass_approach(J, S);
                                if (ap >= 0) note = ap;
                                else if (J->bar_in_phrase % 4 == 3 && !on_beat && jam_frand(&J->rnd) < 0.5f) note = 28 + ((J->cur_root - 4 + 12) % 12) + 12;
                            }
                        }
                        if (J->bass_log) J->bass_log(note, J->cur_root, J->next_root, J->bar, s_in_bar);
                        bass_note(J, note, vel, bc == 'x', (int)(ms * J->fs / 1000.f));
                    }
                }
            }
            /* the chord changed under a held note: the bass follows at once (as a player would) */
            if (J->follow_chords && J->chord_root >= 0 && J->chord_root != J->cur_root && J->expect_steps <= 0 && bass_ringing(&J->bass)) {
                J->cur_root = J->chord_root;
                bass_note(J, bass_pick(J, 'R'), 0.75f, 0, 0);
            }
            double adv = keep / spb;
            if (J->nudge_left > 0) {                 /* phase correction, spread over a beat */
                double d = J->nudge / spb;
                adv += d; J->nudge_left -= 1.0 / spb;
            }
            J->beat += adv;
        }
out:
        /* drum voices */
        for (int k = 0; k < JAM_VOICES; k++) {
            JamVoice *v = &J->v[k];
            if (!v->active) continue;
            if (v->wait > 0) { v->wait--; continue; }
            const JamSample *s = v->s;
            float x0, x1;
            if (s->stereo) { x0 = JS(s->data[2 * v->pos]); x1 = JS(s->data[2 * v->pos + 1]); }
            else x0 = x1 = JS(s->data[v->pos]);
            if (v->fade < 1.f) { v->gl *= v->fade; v->gr *= v->fade; if (v->gl < 1e-5f && v->gr < 1e-5f) { v->active = 0; continue; } }
            l += x0 * v->gl; r += x1 * v->gr;
            if (++v->pos >= s->len) v->active = 0;
        }
        /* a small room on the drums */
        float in = (l + r) * 0.5f, rev = 0;
        for (int k = 0; k < 4; k++) {
            float y = J->cb[k][J->cbw[k]];
            J->cbz[k] += 0.35f * (y - J->cbz[k]);
            J->cb[k][J->cbw[k]] = in + J->cbz[k] * 0.72f;
            if (++J->cbw[k] >= J->cbl[k]) J->cbw[k] = 0;
            rev += y;
        }
        for (int k = 0; k < 2; k++) {
            float y = J->ap[k][J->apw[k]];
            J->ap[k][J->apw[k]] = rev + y * 0.5f;
            rev = y - rev * 0.5f;
            if (++J->apw[k] >= J->apl[k]) J->apw[k] = 0;
        }
        {   /* the kit's own room mics are in a mixed kit: no added room */
            JamKit *kk = J->kits[J->kit < J->nkits ? J->kit : 0];
            float rv = kk && kk->mixed ? 0.f : 0.06f;
            l += rev * rv; r += rev * rv;
        }
        /* gentle glue on the drum bus */
        float pk = fabsf(l) > fabsf(r) ? fabsf(l) : fabsf(r);
        J->comp += (pk > J->comp ? 0.01f : 0.0002f) * (pk - J->comp);
        float g = J->comp > 0.5f ? 0.5f / J->comp : 1.f;
        g = 0.6f + 0.4f * g;
        l *= g * J->drums_level; r *= g * J->drums_level;
        J->bass_g += 0.0005f * ((J->drums_only ? 0.f : 1.f) - J->bass_g);
        float bs = bass_run(J) * J->bass_level * J->bass_g;
        if (J->hold_left > 0 && --J->hold_left == 0) bass_off(&J->bass);
        if (J->fade_step > 0) {
            J->fade -= J->fade_step;
            if (J->fade <= 0) { J->fade = 0; J->fade_step = 0; J->state = JS_STOPPED; bass_off(&J->bass); J->fade = 1.f; }
            else { float fg = J->fade * J->fade; l *= fg; r *= fg; bs *= fg; }
        }
        float yl = l + bs, yr = r + bs;
        /* a soft limiter: nothing past -1 dBFS reaches the outputs, and below -2 dBFS nothing changes */
        const float knee = 0.79f, top = 0.89f;
        #define SOFT(v) (fabsf(v) <= knee ? (v) : copysignf(knee + (top - knee) * tanhf((fabsf(v) - knee) / (top - knee)), (v)))
        ol[i] = SOFT(yl); orr[i] = SOFT(yr);
        J->sample++;
    }
    J->pub_beat = J->beat; J->pub_sample = J->sample; J->pub_bpm = J->bpm;
}
#endif
