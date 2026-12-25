/* The jam core as a library, for test_jam.py: the band, the listening side and the following, as pso-jam runs them. */
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/jam_load.h"
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/follow.h"
static Jam J; static Analysis A; static JamFollow F;
static JamStyle styles[64]; static char kit_names[8][48];
static float hopbuf[AN_HOP]; static int hopn;
int js_init(float fs) { jam_init(&J, fs); an_init(&A, fs); memset(&F, 0, sizeof F); F.cur_bar = -1; hopn = 0; return 0; }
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
void js_cmd(int c) { J.cmd = c; }
void js_arm(void) { jam_arm(&J, &A, &F); }
void js_run(const float *in, float *l, float *r, unsigned n) {
    for (unsigned i = 0; i < n; i++) {
        hopbuf[hopn++] = in ? in[i] : 0.f;
        if (hopn == AN_HOP) { an_hop(&A, hopbuf); hopn = 0; jam_follow(&J, &A, &F); }
    }
    jam_run(&J, l, r, n);
}
int js_state(void) { return J.state; }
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
