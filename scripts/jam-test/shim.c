#define _GNU_SOURCE
#include <time.h>
/* The jam core as a library, for test_jam.py: the band, the listening side and the following, as pso-jam runs them. */
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/jam_load.h"
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/follow.h"
static Jam J; static Analysis A; static JamFollow F;
static JamStyle styles[64]; static char kit_names[8][48];
static BeatTrack BT;
/* old_tempo: 1 for the analysis's own tempo (PSO_JAM_OLD_TEMPO), 0 for the beat network */
int js_init2(float fs, int old_tempo) {
    jam_init(&J, fs); J.plan_sync = 1; an_init(&A, fs); memset(&F, 0, sizeof F); F.cur_bar = -1;
    if (!old_tempo) { bt_init(&BT, fs); F.bt = &BT; }
    return 0;
}
int js_init(float fs) { return js_init2(fs, getenv("PSO_JAM_OLD_TEMPO") != NULL); }
int js_load(const char *kits, const char *root, const char *sty) {
    int nk = jl_kit_names(kits, kit_names, 8);
    for (int i = 0; i < nk; i++) J.kits[i] = jl_kit(kits, i, root, J.fs);
    J.nkits = nk;
    J.nstyles = jl_styles(sty, styles, 64, kit_names, nk);
    J.styles = styles;
    return J.nstyles;
}
const char *js_style_name(int i) { return styles[i].name; }
const char *js_kit_name(int i) { return kit_names[i]; }
int js_kit_layers(int k, int d) { return J.kits[k] ? J.kits[k]->nlayer[d] : 0; }
int js_style_kit(int i) { return styles[i].kit; }
int js_style_bass(int i) { return styles[i].bass_voice; }
float js_style_bpm(int i) { return styles[i].bpm; }
int js_style_fills(int i) { return styles[i].nfill; }
int js_style_has(int i, int what) { JamStyle *s = &styles[i]; JamPart *p = what == 0 ? &s->a : what == 1 ? &s->b : what == 2 ? &s->intro : &s->ending; return p->steps > 0 && (what >= 2 || p->has_bass); }
void js_style(int i) { J.style = i; }
void js_kit(int i) { J.kit = i; }
void js_bass(int i) { J.bass_voice = i; }
void js_bpm(float b) { J.bpm = J.bpm_to = b; }
void js_levels(float d, float b) { J.drums_level = d; J.bass_level = b; }
void js_follow(int t, int c, int d, int s) { J.follow_tempo = t; J.follow_chords = c; J.follow_dynamics = d; J.stop_with_me = s; }
void js_count_in(int c) { J.count_in = c; }
void js_end_kind(int e) { J.end_kind = e; }
void js_cmd(int c) { J.cmd = c; if (c == JC_START && J.follow_tempo) jf_listen(&J, &F); }
void js_arm(void) { jam_arm(&J, &A, &F); }
void js_run(const float *in, float *l, float *r, unsigned n) {
    static float zero[8192];
    for (unsigned i = 0; i < n; i += 8192) {
        unsigned k = n - i < 8192 ? n - i : 8192;
        jf_hear(&J, &A, &F, in ? in + i : zero, (int)k);
    }
    jam_run(&J, l, r, n);
}
int js_state(void) { return J.state; }
/* the recorded bass: path of a Fashionbass folder (NULL: modelled basses); 1 when it loaded */
void js_bass_note(int note, float vel, int dead) { bass_note(&J, note, vel, dead, 0); }
void js_bass_render(float *out, int n) { for (int i = 0; i < n; i++) out[i] = bass_run(&J); }
void js_bass_off(void) { bass_off(&J.bass); }
int js_bass_kit(const char *folder) { J.bass_kit = folder ? jl_bass_kit(folder, J.fs) : NULL; return J.bass_kit != NULL; }
int js_nbars(void) { return (int)F.nbars; }
int js_prog(int i) { return F.prog[i % JF_BARS]; }
int js_bt_locked(void) { return F.bt ? F.bt->locked : A.locked; }
double js_bt_bpm(void) { return F.bt && F.bt->locked ? 60.0 / F.bt->period : 0; }
int js_bt_bar_pos(void) { return F.bt ? F.bt->bar_pos : -1; }
/* the trained drummer */
static JamDrummer D;
int js_drummer_load(const char *path) { int r = drummer_load(&D, path); J.drummer = r == 0 ? &D : NULL; J.use_drummer = r == 0; return r; }
void js_drummer(int on) { J.use_drummer = on; }
#define LOGN 200000
static int lg_d[LOGN], lg_delay[LOGN], lg_step[LOGN]; static float lg_v[LOGN]; static long lg_bar[LOGN]; static int lg_n;
static void logger(int d, float v, int delay, long bar, int step) { if (lg_n < LOGN) { lg_d[lg_n] = d; lg_v[lg_n] = v; lg_delay[lg_n] = delay; lg_bar[lg_n] = bar; lg_step[lg_n] = step; lg_n++; } }
static int bl_note[LOGN], bl_root[LOGN], bl_next[LOGN], bl_step[LOGN]; static long bl_bar[LOGN]; static int bl_n;
static void blogger(int note, int root, int next, long bar, int step) { if (bl_n < LOGN) { bl_note[bl_n] = note; bl_root[bl_n] = root; bl_next[bl_n] = next; bl_bar[bl_n] = bar; bl_step[bl_n] = step; bl_n++; } }
void js_bass_log(int on) { J.bass_log = on ? blogger : NULL; bl_n = 0; }
int js_bass_log_n(void) { return bl_n; }
void js_bass_log_get(int i, int *note, int *root, int *next, long *bar, int *step) { *note = bl_note[i]; *root = bl_root[i]; *next = bl_next[i]; *bar = bl_bar[i]; *step = bl_step[i]; }
void js_log(int on) { J.hit_log = on ? logger : NULL; lg_n = 0; }
int js_log_n(void) { return lg_n; }
void js_log_get(int i, int *d, float *v, int *delay, long *bar, int *step) { *d = lg_d[i]; *v = lg_v[i]; *delay = lg_delay[i]; *bar = lg_bar[i]; *step = lg_step[i]; }
double js_drummer_us(int n) {
    float sc[DRM_C][DRM_S] = {{0}}, p[DRM_C][DRM_S], v[DRM_C][DRM_S], o[DRM_C][DRM_S];
    for (int s = 0; s < DRM_S; s += 2) sc[2][s] = 1;
    sc[0][0] = sc[0][8] = sc[1][4] = sc[1][12] = 1;
    struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < n; i++) drummer_play(&D, sc, 0.6f, 0, p, v, o);
    clock_gettime(CLOCK_MONOTONIC, &b);
    return ((b.tv_sec - a.tv_sec) * 1e9 + (b.tv_nsec - a.tv_nsec)) / 1e3 / n;
}
int js_part(void) { return J.part; }
long js_bar(void) { return J.bar; }
float js_bpm_now(void) { return J.bpm; }
double js_beat(void) { return J.beat; }
int js_chord_root(void) { return A.root; }
int js_chord_qual(void) { return A.qual; }
int js_key(void) { return A.key_root * 2 + A.key_minor; }
int js_locked(void) { return A.locked; }
double js_period(void) { return A.period; }
float js_intensity(void) { return J.intensity; }
float js_silence(void) { return J.silence; }
float js_db_short(void) { return A.db_short; }
float js_db_long(void) { return A.db_long; }
int js_fill(void) { return J.fill_now; }
int js_ending(void) { return J.ending_bar; }
int js_soloing(void) { return F.soloing; }
int js_cycle(void) { return F.cycle; }
int js_band_root(void) { return J.chord_root; }
float js_chroma(int i) { return A.chroma_s[i]; }
float js_drive(void) { return A.drive; }
