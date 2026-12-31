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
    if (F->cycle > 0 && F->nbars >= F->cycle) {
        J->phrase_first = F->last_rec_bar - F->cycle + 1;
        J->phrase_len = F->cycle >= 8 ? F->cycle : 8;
    } else J->phrase_len = 0;
    if (F->cycle > 0 && bar >= 0 && F->nbars >= F->cycle) {
        long first = F->last_rec_bar - F->cycle + 1;
        long off = ((bar + 1 - first) % F->cycle + F->cycle) % F->cycle;
        int c = F->prog[(F->nbars - F->cycle + off) % JF_BARS];
        if (c >= 0) J->next_root = c / 2;
    }
    if (F->soloing && bar >= 0) {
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
        /* steady: a small difference is the player's feel, not a new tempo; chasing it makes the band hard to play to */
        float to = (float)(60.0 / B->period);
        if (fabsf(to / J->bpm_to - 1) > 0.005f) J->bpm_to = to;
        double band = jf_band_beat_at(J, (uint64_t)(next * J->fs));
        double err = band - floor(band + 0.5);
        if (fabs(err) > 0.03 && fabs(err) < 0.45 && J->nudge_left <= 0) {
            J->nudge = -err * 0.25;
            J->nudge_left = 2.0;
        }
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
