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
