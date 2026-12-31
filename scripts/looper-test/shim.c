/* The looper core as a library, for test_looper.py. */
#include "../../userpatches/overlay/rootfs/usr/lib/pso/looper/looper.h"
static Looper L;
int lp_init(float fs, double frames) { return looper_init(&L, fs, (uint64_t)frames); }
void lp_free(void) { looper_free(&L); }
void lp_cmd(int k, int c) { L.cmd_track = k; L.cmd = c; }
void lp_level(int k, float v) { L.t[k].level_to = v; L.t[k].level = v; }
void lp_bpm(float b) { L.bpm = b; }
void lp_autorec(int on) { L.autorec = on; }
void lp_countin(int on) { L.countin = on; }
void lp_decay(float d) { L.decay = d; }
void lp_run(const float *il, const float *ir, float *ol, float *orr, unsigned n) { looper_run(&L, il, ir, ol, orr, n); }
int lp_state(int k) { return L.t[k].state; }
unsigned lp_len(int k) { return L.t[k].len; }
unsigned lp_pos(int k) { return L.t[k].pos; }
int lp_layers(int k) { return L.t[k].active; }
int lp_made(int k) { return L.t[k].n; }
double lp_used(void) { return (double)L.used / 2; }
float lp_tempo(int k) { int b = 0; return looper_tempo(&L, k, &b); }
/* where a loop ends (loopend.h), on its own: x interleaved stereo, n frames; out: start, length (frames), tempo, beats */
int lp_end(float *x, unsigned n, float fs, double beat, int at_one, int bars, double hint, double *out) {
    LoopEnv e;
    if (le_init(&e, n / fs + 1)) return -1;
    le_feed(&e, x, n, fs);
    LoopEnd r = le_find(&e, n, fs, beat, at_one, bars, 4, hint);
    out[0] = r.start; out[1] = r.len; out[2] = r.bpm; out[3] = r.beats;
    free(e.lev[0]); free(e.lev[1]);
    return r.len != 0;
}
void lp_smart(int on, int bars) { L.smart = L.smart_now = on; L.bars = bars; }
void lp_clock(double period, double to_one, int beats) { L.ck_period = period; L.ck_to_one = to_one; L.ck_beats = beats; }
unsigned lp_done(int k) { return L.t[k].done; }
unsigned lp_end_at(int k) { return L.t[k].end_at; }
