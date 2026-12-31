/*
 * Jam: following the player. The control side calls jam_follow() after each analysis hop: it hands the band what
 * the guitar does (chord, intensity, silence), starts it when the player starts (once the tempo is clear), keeps
 * its tempo and the phase of its beat on the player's, and leaves it alone when following is off.
 */
#ifndef PSO_JAM_FOLLOW_H
#define PSO_JAM_FOLLOW_H
#include "analysis.h"
#include "beat.h"
#include "chordvote.h"
#include "jam.h"

#define JF_BARS 64
#define JF_HALVES 128          /* a progression to learn: up to 64 bars, in half bars */
#define JF_WAIT 400
#define JF_LATE 0.09            /* what the analysis hears is this old (the middle of its window) */
#ifndef JF_TWO
#define JF_TWO 0.10             /* two chords in a bar: how much better they must fit than one */
#endif
typedef struct {
    /* the progression: the chord most heard in each bar, and how long its cycle is */
    float bar_votes[24];        /* this bar: time per chord (root * 2 + minor) */
    long cur_bar, last_rec_bar;
    int prog[JF_BARS];          /* chord per bar (root * 2 + minor), -1 unknown */
    long nbars;
    int cycle;                  /* bars, 0 = none found */
    int soloing;
    int bar_solo;               /* this bar had single-note playing in it: not a bar of the progression */
    /* finding "one": where in the band's bar the player's chord changes land */
    double last_change; int change_at[12], changes, bar_found;
    int armed;                  /* "start when I play": waiting for a clear tempo */
    double armed_at;            /* analysis time when armed: the tempo is found from what is played after it */
    float intensity;
    uint64_t lag;               /* samples between the audio thread hearing a sample and the analysis having it */
    /* the beat: the beat network and its tracker (beat.h); without it, the analysis's own tempo (analysis.h) */
    BeatTrack *bt;
    ChordVote cv;               /* the band's chord: decided each half beat (chordvote.h) */
    double cv_next, cv_step;
    int bt_on;                  /* the tracker is listening or following (armed, or the band started) */
    float st_err[16]; int st_n;  /* how far the band is past the player's last beats (jf_steady) */
    double st_beat;
    /* the progression the player teaches before the band comes in (jf_learn): notes heard in each half bar */
    int learn;                  /* 0 no, 1 listening to it, 2 known: the band plays it */
    double l_t0;                /* the first note: the first bar's one (-1: not yet) */
    float l_ch[JF_HALVES][12], l_bs[JF_HALVES][12], l_e[JF_HALVES];
    struct { double t; float ch[12], bs[12], e; } l_wait[JF_WAIT]; int l_nw;   /* heard before the tempo was known */
    int l_chord[JF_HALVES];     /* each half bar's chord (root * 4 + quality; -1 nothing played) */
    int l_bars, l_heard;        /* how many bars it has once known; bars heard so far */
    long l_base, l_done;        /* the band's bar its first one is; half bars read */
    int l_saw, l_hit;           /* this bar: hops with a chord heard, and with the learned one */
    int l_miss;                 /* bars in a row where the player plays something else */
    float an_buf[AN_HOP], bt_buf[BT_HOP]; int an_n, bt_n;
} JamFollow;

/* The band's beat (realtime clock) at a given input sample, from what the audio thread published last. */
static inline double jf_band_beat_at(Jam *J, uint64_t sample) {
    double spb = 60.0 / J->pub_bpm * J->fs;
    return J->pub_beat - ((double)J->pub_sample - (double)sample) / spb;
}

/* The progression's cycle: the shortest of 1, 2, 4, 8 bars that the last bars repeat (most of them). A cycle
 * counts once at least half of it has come round again (at least two bars), so a 4-bar progression is known after
 * six bars. */
static inline int jf_cycle(JamFollow *F) {
    static const int L[] = { 1, 2, 4, 8 };
    for (int i = 0; i < 4; i++) {
        int l = L[i], same = 0, n = 0;
        int need = l < 4 ? l : l / 2;
        if (need < 2) need = 2;
        if (F->nbars < l + need) continue;
        for (long b = F->nbars - 1; b >= F->nbars - 2 * l && b - l >= 0; b--) {
            int x = F->prog[b % JF_BARS], y = F->prog[(b - l) % JF_BARS];
            if (x < 0 || y < 0) continue;
            n++; same += x == y;
        }
        if (n >= need && same >= 0.8 * n) return l;
    }
    return 0;
}

static inline void jam_arm(Jam *J, Analysis *A, JamFollow *F);

/* ---- teaching the band a progression ----
 * The player plays it alone. The band keeps their time without a sound (jam.h: hush) and writes down each half bar's
 * chord, from the first note on: that is the first bar's one. It knows the progression once it has come round again
 * (half of it at least), when the player stops after playing it once, or when they say so (jf_taught). Then a bar on
 * the sticks, and it comes in on the one, plays the chords it learned (a solo over them changes nothing) and keeps to
 * them; a player who goes on to something else for as long as the progression is followed by ear again. */

/* the chord of the notes in half bars a and b (b -1: one of them) */
static inline int jf_chord(const JamFollow *F, float drive, int a, int b, float *score) {
    float C[12], B[12], cs = 0, bs = 0, sc[48];
    for (int i = 0; i < 12; i++) {
        C[i] = F->l_ch[a][i] + (b >= 0 ? F->l_ch[b][i] : 0); B[i] = F->l_bs[a][i] + (b >= 0 ? F->l_bs[b][i] : 0);
        cs += C[i]; bs += B[i];
    }
    for (int i = 0; i < 12; i++) { C[i] /= cs + 1e-9f; B[i] /= bs + 1e-9f; }
    an_scores(C, drive, sc);
    int best = 0;
    for (int i = 0; i < 48; i++) { sc[i] += 0.3f * B[i / 4]; if (sc[i] > sc[best]) best = i; }
    if (score) memcpy(score, sc, sizeof sc);
    return best;
}

/* the two halves of a bar: one chord, or two when that explains the notes clearly better */
static inline void jf_bar_chords(JamFollow *F, float drive, int bar) {
    int a = 2 * bar, b = a + 1;
    float floor_e = 0; for (int i = 0; i < JF_HALVES; i++) if (F->l_e[i] > floor_e) floor_e = F->l_e[i];
    floor_e *= 0.03f;
    int ha = F->l_e[a] > floor_e, hb = F->l_e[b] > floor_e;
    if (!ha && !hb) { F->l_chord[a] = F->l_chord[b] = -1; return; }
    if (!ha || !hb) { F->l_chord[a] = F->l_chord[b] = jf_chord(F, drive, ha ? a : b, -1, NULL); return; }
    float sa[48], sb[48];
    int one = jf_chord(F, drive, a, b, NULL), x = jf_chord(F, drive, a, -1, sa), y = jf_chord(F, drive, b, -1, sb);
    int two = x / 4 != y / 4 && sa[x] - sa[one] + sb[y] - sb[one] > JF_TWO;
    F->l_chord[a] = two ? x : one; F->l_chord[b] = two ? y : one;
}

static inline int jf_same(int a, int b) { return a >= 0 && b >= 0 && a / 4 == b / 4; }

/* does the progression heard (n bars) repeat every l bars? */
static inline int jf_repeats(const JamFollow *F, int n, int l) {
    int same = 0, all = 0;
    for (int h = 2 * l; h < 2 * n; h++) {
        if (F->l_chord[h] < 0 || F->l_chord[h - 2 * l] < 0) continue;
        all++; same += jf_same(F->l_chord[h], F->l_chord[h - 2 * l]);
    }
    return all >= 2 && same >= 0.8 * all;
}

/* The progression is `bars` long: the rounds heard are put together, and the band comes in: at its top when `top` (the
 * player is still playing it), else from its first bar, whenever that is. */
static inline void jf_come_in(Jam *J, Analysis *A, JamFollow *F, int bars, int heard, int top, int beats) {
    for (int h = 2 * bars; h < 2 * heard && h < JF_HALVES; h++) {
        int k = h % (2 * bars);
        for (int i = 0; i < 12; i++) { F->l_ch[k][i] += F->l_ch[h][i]; F->l_bs[k][i] += F->l_bs[h][i]; }
        F->l_e[k] += F->l_e[h];
    }
    for (int b = 0; b < bars; b++) jf_bar_chords(F, A->drive, b);
    /* a bar left empty holds the chord before it */
    for (int r = 0; r < 2; r++)
        for (int h = 0; h < 2 * bars; h++) if (F->l_chord[h] < 0) F->l_chord[h] = F->l_chord[(h + 2 * bars - 1) % (2 * bars)];
    double bb = J->pub_beat / beats;
    long next = (long)floor(bb) + 1;                          /* the bar that starts next */
    if (next - bb < 0.3) next++;                               /* too close to count in */
    if (top) while ((next - F->l_base) % bars) next++;
    else F->l_base = next + 1;
    /* a bar on the sticks first, unless its top is this close: then without */
    J->enter_bar = top ? next : next + 1;
    F->l_bars = bars; F->learn = 2; F->l_miss = 0;
}

/* The player says: that was it. 0: nothing was heard yet. */
static inline int jf_taught(Jam *J, Analysis *A, JamFollow *F) {
    int beats = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
    if (F->learn != 1 || J->state != JS_PLAYING || F->l_t0 < 0) return 0;
    double at = J->pub_beat / beats - F->l_base;
    int playing = A->silence < 0.75f * 60.f / J->bpm, n = (int)(playing ? floor(at + 0.3) : ceil(at));
    if (n > JF_HALVES / 2) n = JF_HALVES / 2;
    for (int b = 0; b < n; b++) jf_bar_chords(F, A->drive, b);
    if (!playing) while (n > 0 && F->l_chord[2 * n - 1] < 0 && F->l_chord[2 * n - 2] < 0) n--;
    if (n < 1) return 0;
    static const int usual[] = { 16, 12, 8, 4, 2, 1 };
    int bars = n;
    for (int i = 0; i < 6; i++) if (usual[i] == n) { bars = n; break; } else if (usual[i] < n && jf_repeats(F, n, usual[i])) { bars = usual[i]; break; }
    jf_come_in(J, A, F, bars, n, playing, beats);
    return 1;
}

static inline void jf_learn(Jam *J, Analysis *A, JamFollow *F, int beats) {
    if (F->l_t0 < 0) {
        if (A->onset_new && A->last_onset > F->armed_at + 0.05) { F->l_t0 = A->last_onset; F->l_nw = 0; }
        else if (F->l_t0 < 0) return;
    }
    int solo = A->solo_for > 1.5f && F->learn == 2;
    if (A->rms > 3e-3f && !solo && F->l_nw < JF_WAIT) {
        F->l_wait[F->l_nw].t = A->t - JF_LATE; F->l_wait[F->l_nw].e = A->rms;
        for (int i = 0; i < 12; i++) { F->l_wait[F->l_nw].ch[i] = A->chord_ch[i] * A->rms; F->l_wait[F->l_nw].bs[i] = A->bass_ch[i] * A->rms; }
        F->l_nw++;
    }
    if (J->state != JS_PLAYING || J->pub_beat < 0 || !J->pub_sample) return;
    if (F->learn == 1 && F->l_base < 0) {                      /* the first note's bar, on the band's clock */
        F->l_base = (long)floor(jf_band_beat_at(J, (uint64_t)(F->l_t0 * J->fs) + F->lag) / beats + 0.5);
        if (F->l_base < 0) F->l_base = 0;
    }
    /* what was heard, into its half bar */
    int wide = F->learn == 2 ? 2 * F->l_bars : JF_HALVES;
    if (F->learn == 1)
        for (int w = 0; w < F->l_nw; w++) {
            double b = jf_band_beat_at(J, (uint64_t)(F->l_wait[w].t * J->fs) + F->lag) - F->l_base * beats;
            int h = (int)floor(b / (beats * 0.5));
            if (h < 0 || h >= wide) continue;
            for (int i = 0; i < 12; i++) { F->l_ch[h][i] += F->l_wait[w].ch[i]; F->l_bs[h][i] += F->l_wait[w].bs[i]; }
            F->l_e[h] += F->l_wait[w].e;
        }
    F->l_nw = 0;
    long bar = (long)floor(J->pub_beat / beats) - F->l_base;   /* bars finished */
    if (F->learn != 1) return;
    if (bar > F->l_heard && bar <= JF_HALVES / 2) {
        for (int b = F->l_heard; b < bar; b++) jf_bar_chords(F, A->drive, b);
        F->l_heard = (int)bar;
        /* round again? A whole progression is heard once and at least half of it again (six bars at the least) */
        static const int len[] = { 1, 2, 4, 8, 12, 16 };
        int n = F->l_heard;
        for (int i = 0; i < 6; i++) {
            int need = len[i] + (len[i] + 1) / 2;
            if (need < 6) need = 6;
            if (n >= need && jf_repeats(F, n, len[i])) { jf_come_in(J, A, F, len[i], n, 1, beats); return; }
        }
    }
    /* played once, then stopped (a bar and a half of quiet): that was it */
    float bar_s = 60.f / J->bpm * beats;
    if (A->silence > 1.5f * bar_s) {
        if (F->l_heard >= 2 && jf_taught(J, A, F)) return;
        if (A->silence > 6.f && !J->led) { jam_arm(J, A, F); F->learn = 1; F->l_t0 = -1; }     /* only a few notes: listen afresh */
    }
}

/* "Learn it from me": listening starts. With a beat to hear (J->led is set by JC_START) the band is on it already;
 * else it waits for the player's tempo (jam_arm). */
static inline void jf_teach(Jam *J, Analysis *A, JamFollow *F, int on_clock) {
    J->hush = 1; J->enter_bar = -1;
    if (!on_clock) { J->follow_tempo = 1; jam_arm(J, A, F); }
    F->armed_at = A->t;
    F->learn = 1; F->l_t0 = -1; F->l_nw = 0; F->l_bars = F->l_heard = 0; F->l_base = -1; F->l_miss = 0;
    memset(F->l_ch, 0, sizeof F->l_ch); memset(F->l_bs, 0, sizeof F->l_bs); memset(F->l_e, 0, sizeof F->l_e);
    for (int i = 0; i < JF_HALVES; i++) F->l_chord[i] = -1;
    F->bar_found = 1;                                          /* the first note is the one */
}

/* The learned progression, played: the chord now and the next bar's. 0 when the band goes back to its ears. */
static inline int jf_play_learned(Jam *J, Analysis *A, JamFollow *F, int beats, int heard_root) {
    if (F->learn != 2 || F->l_bars < 1 || J->pub_beat < 0) return 0;
    double b = J->pub_beat + 0.06 * J->bpm / 60.0;             /* a little ahead: the next chord is there in time */
    long h = (long)floor(b / (beats * 0.5)) - 2 * F->l_base, n = 2 * F->l_bars;
    int c = F->l_chord[((h % n) + n) % n];
    long bar = (long)floor(J->pub_beat / beats) - F->l_base;
    int nx = F->l_chord[(((2 * (bar + 1)) % n) + n) % n];
    J->next_root = nx >= 0 ? nx / 4 : -1;
    J->phrase_first = F->l_base; J->phrase_len = F->l_bars >= 8 ? F->l_bars : 8;
    if (c >= 0) { J->chord_root = c / 4; J->chord_qual = c % 4; }
    /* once a bar: does the player still play it? */
    if (bar != F->l_done) {
        F->l_done = bar;
        if (F->l_saw) { if (F->l_hit * 3 < F->l_saw) F->l_miss++; else F->l_miss = 0; }
        F->l_saw = F->l_hit = 0;
        if (F->l_miss >= (F->l_bars > 4 ? F->l_bars : 4)) { F->learn = 0; return 0; }
    }
    if (heard_root >= 0 && A->rms > 3e-3f && A->solo_for < 0.2f && !F->soloing) { F->l_saw++; F->l_hit += c >= 0 && heard_root == c / 4; }
    return 1;
}

/* Keeping time with the player, as a drummer does: the band holds its tempo. A player leans on the beat, rushes a strum,
 * rests; chasing that makes the band impossible to play to (and the player, following the band, chases it back). Only a
 * difference that stays, the same way for JF_SEE beats and more than a listener lets pass (JF_FELT of a beat), moves
 * it: once, over two beats, the tempo by what the drift shows. Then it holds again. */
#ifndef JF_SEE
#define JF_SEE 8
#endif
#ifndef JF_FELT
#define JF_FELT 0.07
#endif
static inline void jf_steady(Jam *J, JamFollow *F, const BeatTrack *B, double next) {
    if (fabs(next - F->st_beat) < 0.5 * B->period) return;     /* each of the player's beats once */
    F->st_beat = next;
    if (J->beat < 1 || J->nudge_left > 0) { F->st_n = 0; return; }
    double band = jf_band_beat_at(J, (uint64_t)(next * J->fs));
    double e = band - floor(band + 0.5);                        /* the band is this far past the player's beat */
    if (F->st_n) {                                              /* near the last one, across half a beat too */
        double was = F->st_err[(F->st_n - 1) % JF_SEE];
        e += floor(was - e + 0.5);
    }
    F->st_err[F->st_n++ % JF_SEE] = (float)e;
    if (F->st_n < JF_SEE) return;
    double mean = 0, sl = 0, sq = 0; int same = 0;
    for (int i = 0; i < JF_SEE; i++) mean += F->st_err[(F->st_n + i) % JF_SEE] / JF_SEE;
    for (int i = 0; i < JF_SEE; i++) {
        double v = F->st_err[(F->st_n + i) % JF_SEE], k = i - (JF_SEE - 1) * 0.5;
        sl += k * (v - mean); sq += k * k;
        same += v * mean > 0 && fabs(v) > 0.4 * JF_FELT;
    }
    if (fabs(mean) < JF_FELT || same < JF_SEE - 1) return;
    double drift = sl / sq, now = mean + drift * (JF_SEE - 1) * 0.5;       /* beats per beat; where it is by now */
    if (now * mean < 0) now = 0;
    now -= floor(now + 0.5);
    if (drift > 0.03) drift = 0.03;
    if (drift < -0.03) drift = -0.03;
    if (fabs(drift) > 0.002) J->bpm_to = (float)(J->bpm_to * (1 - drift));
    J->nudge = -now / 2; J->nudge_left = 2.0;
    F->st_n = 0;
}

static inline void jam_follow(Jam *J, Analysis *A, JamFollow *F) {
    /* the band's bar now: each bar's chord goes into the progression */
    long bar = J->state == JS_PLAYING && J->pub_beat >= 0 ? (long)(J->pub_beat / (J->nstyles ? J->styles[J->style % J->nstyles].beats : 4)) : -1;
    if (bar >= 0 && bar != F->cur_bar) {
        if (F->cur_bar >= 0 && F->cur_bar == bar - 1 && !F->soloing && !F->bar_solo) {
            int best = -1; float bv = 0;
            for (int i = 0; i < 24; i++) if (F->bar_votes[i] > bv) { bv = F->bar_votes[i]; best = i; }
            F->prog[F->nbars % JF_BARS] = best;
            F->nbars++;
            F->last_rec_bar = F->cur_bar;
            F->cycle = jf_cycle(F);
        }
        memset(F->bar_votes, 0, sizeof F->bar_votes);
        F->cur_bar = bar;
        F->bar_solo = 0;
    }
    if (A->solo_for > 0.2f) F->bar_solo = 1;
    /* the band's chord: decided each half beat from what was heard in it (before a tempo: every quarter second) */
    if (F->cv_next == 0) cv_init(&F->cv);
    cv_hear(&F->cv, A, F->soloing || A->solo_for > 0.2f);
    if (A->t >= F->cv_next) {
        /* the band just played the chord the progression expects: taking it costs less than another change */
        float c0 = F->cv.cost;
        if (J->expect_steps > 0 && J->expect_root >= 0) F->cv.cost = 1.0f;
        cv_beat(&F->cv, A);
        F->cv.cost = c0;
        double step = F->bt && F->bt->locked ? F->bt->period / 2 : 0.25;
        F->cv_next = F->cv_next > 0 && F->cv_next + step > A->t ? F->cv_next + step : A->t + step;
        F->cv_step = step;
    }
    int play_root, play_qual;                                   /* the chord to play: decided, or clearly changing */
    cv_peek(&F->cv, A, F->cv_step > 0 ? (float)(1.0 - (F->cv_next - A->t) / F->cv_step) : 0.f, &play_root, &play_qual);
    if (F->cv.root >= 0 && A->rms > 3e-3f && A->solo_for < 0.4f) F->bar_votes[F->cv.root * 2 + (F->cv.qual == CQ_MIN)] += 1;
    /* chord changes mark the player's bar lines: when they keep landing on the same beat of the band's bar
     * (not its one), the band moves its bar line there, once (a drummer finding "one") */
    if (J->state == JS_PLAYING && !F->bar_found && A->chord_since > F->last_change && A->chord_since > 0) {
        F->last_change = A->chord_since;
        int beats = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
        double bb = jf_band_beat_at(J, (uint64_t)((A->chord_since - 3.0 * AN_HOP / A->fs) * J->fs) + F->lag);
        if (bb > 0) {
            int pos = ((int)floor(bb + 0.5)) % beats;
            F->change_at[pos]++; F->changes++;
            int best = 0;
            for (int i = 1; i < beats; i++) if (F->change_at[i] > F->change_at[best]) best = i;
            if (F->changes >= 3 && F->change_at[best] >= 0.7 * F->changes) {
                if (best != 0) J->bar_shift = best;
                F->bar_found = 1;
                F->cur_bar = -1;                                 /* bars counted afresh from the new one */
                F->nbars = 0;
            }
        }
    }
    /* soloing: single notes for a while, and a progression to play under them: the bass keeps the changes */
    /* in: a second of single notes; out: chords again for over half a second (a bend or a double stop isn't) */
    if (!F->soloing && A->solo_for > 1.0f && F->cycle > 0) F->soloing = 1;
    else if (F->soloing && A->chords_for > 0.6f) F->soloing = 0;
    /* the progression known: where the player's phrases start, and the next bar's chord (the bass leads into it) */
    J->next_root = -1;
    int nb = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
    if (F->learn) jf_learn(J, A, F, nb);
    if (J->state == JS_STOPPED || J->state == JS_ENDING) F->learn = 0;
    int learned = jf_play_learned(J, A, F, nb, F->cv.root);
    if (learned) {
        F->cycle = F->l_bars;
    } else if (F->cycle > 0 && F->nbars >= F->cycle) {
        J->phrase_first = F->last_rec_bar - F->cycle + 1;
        J->phrase_len = F->cycle >= 8 ? F->cycle : 8;
    } else J->phrase_len = 0;
    if (!learned && F->cycle > 0 && bar >= 0 && F->nbars >= F->cycle) {
        long first = F->last_rec_bar - F->cycle + 1;
        long off = ((bar + 1 - first) % F->cycle + F->cycle) % F->cycle;
        int c = F->prog[(F->nbars - F->cycle + off) % JF_BARS];
        if (c >= 0) J->next_root = c / 2;
    }
    if (learned) { /* its chords are set */ }
    else if (F->soloing && bar >= 0) {
        long first = F->last_rec_bar - F->cycle + 1;            /* the band bar the cycle's first recorded bar was */
        long off = ((bar - first) % F->cycle + F->cycle) % F->cycle;
        int c = F->prog[(F->nbars - F->cycle + off) % JF_BARS];
        if (c >= 0) { J->chord_root = c / 2; J->chord_qual = c % 2 ? CQ_MIN : CQ_MAJ; }
    } else if (play_root >= 0) { J->chord_root = play_root; J->chord_qual = play_qual; }
    J->key_root = A->key_root; J->key_minor = A->key_minor;
    /* intensity: the last two seconds against the last twenty; 5 dB harder than usual is all the way up */
    /* (not before about eight seconds of playing: a drummer learns how you play before reading anything into it) */
    float x = A->db_n > 8.f * A->fs / AN_HOP ? 0.5f + (A->db_short - A->db_long) / 10.f : 0.5f;
    x = x < 0 ? 0 : x > 1 ? 1 : x;
    F->intensity += 0.2f * (x - F->intensity);
    J->intensity = F->intensity;
    J->silence = A->silence;
    J->note_gap = A->last_onset > 0 ? (float)(A->t - A->last_onset) : 0.f;
    /* where the last note fell in the band's bar (to tell a last chord on the one from a rest) */
    if (A->onset_new && J->state == JS_PLAYING && J->pub_beat >= 0) {
        int beats = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
        double bb = jf_band_beat_at(J, (uint64_t)(A->last_onset * J->fs) + F->lag);
        if (bb >= 0) J->last_note_pos = (float)fmod(bb, beats);
    }
    if (!J->follow_tempo || J->led) return;                     /* (led: the metronome's or a loop's beat) */
    if (F->bt) {
        BeatTrack *B = F->bt;
        if (!B->locked) return;
        /* the next beat the player will play (the tracker's beats lead by BT_SHIFT) */
        double next = B->next_beat + BT_SHIFT;
        while (next < A->t) next += B->period;
        if (F->armed && J->state == JS_WAITING) {
            /* listen, then come in: on the coming one when the bar's one was heard clearly, else the coming beat */
            int beats = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
            if (B->bar_pos >= 0) {
                int pos = B->bar_pos;                            /* the place in the bar of B->next_beat */
                double nb = B->next_beat + BT_SHIFT;
                while (nb < next - 0.5 * B->period) { nb += B->period; pos = (pos + 1) % beats; }
                next = nb + ((beats - pos) % beats) * B->period;
                /* (the chord changes can still move the bar line: F->bar_found stays as it is) */
            }
            J->bpm = J->bpm_to = (float)(60.0 / B->period);
            if (F->learn == 1 && F->l_t0 >= 0) {
                /* it has been keeping time since the first note: that was beat 0 */
                double k = floor((next - F->l_t0) / B->period + 0.5);
                if (k < 1) k = 1;
                J->beat = k - (next - A->t) / B->period;
                J->last_step_abs = (long)floor(J->beat * (J->nstyles ? J->styles[J->style % J->nstyles].per_beat : 4));
                J->bar = (long)(J->beat / beats); J->part = J->next_part = 0; J->bar_in_phrase = 0; J->fill_now = 0; J->ending_bar = 0;
                J->pub_beat = J->beat; J->pub_bpm = J->bpm; J->pub_sample = J->sample;
                F->l_base = 0; F->st_n = 0;
                J->state = JS_PLAYING; F->armed = 0;
                return;
            }
            double wait = next - A->t;
            J->beat = -wait / B->period;
            J->last_step_abs = -2;
            J->bar = 0; J->part = J->next_part = 0; J->bar_in_phrase = 0; J->fill_now = 0; J->ending_bar = 0;
            jam_plan_first(J);                                   /* the first bar, ready before its first step */
            J->state = JS_PLAYING;
            F->armed = 0;
            return;
        }
        if (J->state != JS_PLAYING) return;
        jf_steady(J, F, B, next);
        return;
    }
    /* start when the player plays: as soon as the tempo is clear, on the next beat */
    if (F->armed && J->state == JS_WAITING) {
        if (!A->locked && A->t - F->armed_at > 2.5) an_find_tempo(A, F->armed_at);
        if (A->locked) {
            J->bpm = J->bpm_to = (float)(60.0 / A->period);
            /* the band's clock starts at the coming beat */
            double next = A->beat_t;
            while (next < A->t) next += A->period;
            double wait = next - A->t;                       /* seconds from now */
            J->beat = -wait / A->period;                      /* reaches 0 at that beat */
            J->last_step_abs = -2;
            J->bar = 0; J->part = J->next_part = 0; J->bar_in_phrase = 0; J->fill_now = 0; J->ending_bar = 0;
            jam_plan_first(J);                                   /* the first bar, ready before its first step */
            J->state = JS_PLAYING;
            F->armed = 0;
        }
        return;
    }
    if (J->state != JS_PLAYING || !A->locked) return;
    /* stay with the player: the tempo, and the beat's phase (spread over a beat) */
    J->bpm_to = (float)(60.0 / A->period);
    uint64_t at = (uint64_t)(A->beat_t * J->fs);
    double band = jf_band_beat_at(J, at + F->lag);
    double err = band - floor(band + 0.5);                     /* the band is this far past the player's beat */
    if (fabs(err) > 0.02 && fabs(err) < 0.45 && J->nudge_left <= 0) {
        J->nudge = -err * 0.5;                                 /* half of it each beat: no lurch */
        J->nudge_left = 1.0;
    }
}

/* "Start when I play": the band waits for the player. */
static inline void jam_arm(Jam *J, Analysis *A, JamFollow *F) {
    J->state = JS_WAITING; F->armed = 1; F->armed_at = A->t; A->locked = 0;
    if (F->bt) { bt_listen(F->bt); F->bt_on = 1; F->bt->prior_bpm = J->nstyles ? J->styles[J->style % J->nstyles].bpm : 0; }
    F->cur_bar = -1; F->nbars = 0; F->cycle = 0; F->soloing = 0;
    memset(F->change_at, 0, sizeof F->change_at); F->changes = 0; F->bar_found = 0; F->last_change = A->t;
}

/* "Start now" with following on: the band plays at its own tempo and the tracker listens; once it is sure of the
 * player's tempo, the band moves to it. */
static inline void jf_listen(Jam *J, JamFollow *F) {
    if (F->bt) { bt_listen(F->bt); F->bt_on = 1; F->bt->prior_bpm = J->nstyles ? J->styles[J->style % J->nstyles].bpm : 0; }
}

/* "Half time" / "Double time": the player says the band took the wrong beat level. f: 2 (half: beats twice as long)
 * or 0.5 (double). The tracker keeps following at the new level; the band moves to it at once. */
static inline void jf_scale(Jam *J, JamFollow *F, double f) {
    float bpm = (float)(J->bpm / f);
    if (bpm < 40 || bpm > 240) return;
    if (F->bt && F->bt->locked) {
        BeatTrack *B = F->bt;
        B->period *= f; B->bpm0 = 60.0 / B->period;
        B->check_t = B->next_beat;
        if (f < 1) B->played_t = B->next_beat - B->period;   /* the beat in between is not skipped */
        bpm = (float)B->bpm0;
    }
    J->bpm = J->bpm_to = bpm;
}

/* Guitar for the listening side, any number of samples: the analysis (chords, level) every AN_HOP, the beat every
 * BT_HOP, and following after each. */
static inline void jf_hear(Jam *J, Analysis *A, JamFollow *F, const float *x, int n) {
    int beats = J->nstyles ? J->styles[J->style % J->nstyles].beats : 4;
    for (int i = 0; i < n; i++) {
        if (F->bt) {
            F->bt_buf[F->bt_n++] = x[i];
            if (F->bt_n == BT_HOP) {
                F->bt_n = 0;
                bt_hop(F->bt, F->bt_buf);
                if (F->bt_on) {
                    double t;
                    while (bt_step_bar(F->bt, 0.0, &t, 2.0, 10.0, beats)) {}
                }
                if (J->state == JS_STOPPED && !F->armed) F->bt_on = 0;
            }
        }
        F->an_buf[F->an_n++] = x[i];
        if (F->an_n == AN_HOP) { F->an_n = 0; an_hop(A, F->an_buf); jam_follow(J, A, F); }
    }
}
#endif
