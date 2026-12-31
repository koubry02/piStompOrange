/*
 * pso-jam: the band (drums and bass) as a JACK client of its own. It listens to the dry guitar (system:capture_1, or
 * the input named on the command line) and plays into system:playback_1/2, next to the preset.
 *
 * The agent starts it (pso-jam <kits.txt> <drums folder> <styles.txt> [input port]) and talks to it one line at a time:
 *   in:  start | stop | stopnow | fill | verse | chorus | toggle | arm (start when I play) | half | double (the beat
 *        level the band took: half or double time)
 *        style <n> | kit <n> | bass <n> | bpm <tempo> | levels <drums 0..1> <bass 0..1>
 *        follow <tempo 0/1> <chords 0/1> <dynamics 0/1> <stop with me 0/1> | countin 0/1
 *        ending <0 a fill and the style's ending | 1 one hit | 2 fade out>
 *   out: a JSON status line about four times a second (and after each command): state, part, bar, tempo, the chord
 *        heard, the key, intensity, soloing, the progression's length, the bars planned in time (of those played);
 *        once at the start the styles, kits and basses.
 * The audio thread runs the band and hands the guitar to the main thread through a ring buffer; the main thread
 * plans each next bar (the drummer's network, the bass player's grooves: too slow for a block on the A53), listens (analysis.h for chords and level, beat.h for the beat) and follows (follow.h). A new kit is loaded on the main thread and handed over between
 * blocks; the old one is freed after the audio thread has let it go.
 */
#define _GNU_SOURCE
#include <jack/jack.h>
#include <poll.h>
#include <stdatomic.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include "jam_load.h"
#include "follow.h"
#include "../linein.h"
#include "../beatclock.h"

#define RING (1 << 17)
static jack_client_t *client;
static jack_port_t *in_p, *out_l, *out_r;
static Jam J;
static Analysis A;
static JamFollow F;
static JamStyle styles[64];
static char kit_names[8][48];
static int nkits;
static float ring[RING];
static _Atomic unsigned rw, rr;
static _Atomic int cmdq[32]; static _Atomic unsigned cw, cr;
static JamKit *_Atomic pending_kit;            /* a loaded kit, waiting to be put in */
static _Atomic int pending_index = -1;
static JamKit *retired;                        /* the kit taken out, freed once the audio thread is past it */
static _Atomic int retired_ok;
static CkPage *page;
static int lead = -1;                          /* whose beat the band started on (beatclock.h), -1 its own */

static void push_cmd(int c) {
    unsigned w = atomic_load(&cw);
    if (w - atomic_load(&cr) >= 32) return;
    atomic_store(&cmdq[w % 32], c);
    atomic_store(&cw, w + 1);
}

static int process(jack_nframes_t n, void *arg) {
    (void)arg;
    float *in = jack_port_get_buffer(in_p, n);
    unsigned w = atomic_load(&rw);
    for (jack_nframes_t i = 0; i < n; i++) ring[(w + i) % RING] = in[i];
    atomic_store(&rw, w + n);
    /* a loop's beat, or the metronome's: the band starts on it (a loop's first: it is what you play to) and stays with
     * the one it started on */
    uint32_t now = jack_last_frame_time(client);
    Clock ck;
    int have = 0;
    if (J.led && lead >= 0) have = ck_get(page, lead, now, J.fs, &ck);
    else if (ck_get(page, CK_LOOP, now, J.fs, &ck)) { have = 1; lead = CK_LOOP; }
    else if (!J.follow_tempo && ck_get(page, CK_CLICK, now, J.fs, &ck)) { have = 1; lead = CK_CLICK; }
    J.ck_period = have ? ck.period : 0; J.ck_beats = have ? ck.beats : 0; J.ck_now = have ? ck_beat(&ck, now) : 0;
    for (unsigned c = atomic_load(&cr); c != atomic_load(&cw); c++) { jam_command(&J, atomic_load(&cmdq[c % 32])); atomic_store(&cr, c + 1); }
    JamKit *k = atomic_exchange(&pending_kit, NULL);
    if (k && !atomic_load(&retired_ok)) {
        /* the new kit in, the one playing out (only one kit in memory: the board has little to spare) */
        int idx = atomic_load(&pending_index);
        retired = J.kits[J.kit] != k ? J.kits[J.kit] : NULL;
        if (retired) { J.kits[J.kit] = NULL; for (int v = 0; v < JAM_VOICES; v++) J.v[v].active = 0; }
        J.kits[idx] = k;
        J.kit = idx;
        atomic_store(&retired_ok, 1);
    } else if (k) atomic_store(&pending_kit, k);   /* the last one isn't freed yet: next block */
    jam_run(&J, jack_port_get_buffer(out_l, n), jack_port_get_buffer(out_r, n), n);
    /* where the band's one is, for the looper and the metronome */
    int beats = J.nstyles ? styles[J.style % J.nstyles].beats : 4, on = J.state == JS_PLAYING || J.state == JS_INTRO;
    double spb = 60.0 / J.bpm * J.fs, since = fmod(J.beat, beats);
    ck_put(page, CK_BAND, now, now + n - (uint32_t)(int32_t)lrint(since * spb), on ? spb : 0, beats, J.led || !J.follow_tempo);
    return 0;
}

/* JACK went away (an audio restart): the kit stays loaded and we join the new server, wired as before. */
static _Atomic int jack_gone, graph_changed;
static const char *input_port = "system:capture_1";
static void on_shutdown(void *arg) { (void)arg; atomic_store(&jack_gone, 1); }
static int on_graph(void *arg) { (void)arg; atomic_store(&graph_changed, 1); return 0; }

static int join_jack(void) {
    client = jack_client_open("pso-jam", JackNoStartServer, NULL);
    if (!client) return -1;
    in_p = jack_port_register(client, "in", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    out_l = jack_port_register(client, "out_l", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    out_r = jack_port_register(client, "out_r", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    jack_set_process_callback(client, process, NULL);
    jack_set_graph_order_callback(client, on_graph, NULL);
    jack_on_shutdown(client, on_shutdown, NULL);
    if (jack_activate(client)) { jack_client_close(client); client = NULL; return -1; }
    jack_connect(client, input_port, "pso-jam:in");
    jack_connect(client, "pso-jam:out_l", "system:playback_1");
    jack_connect(client, "pso-jam:out_r", "system:playback_2");
    atomic_store(&graph_changed, 1);
    return 0;
}

/* The band also hears the looper: a loop playing on its own is still the song (it doesn't end when you stop
 * to listen). The looper comes and goes; this keeps the wire there. */
static void rewire(void) {
    jack_port_t *lp = jack_port_by_name(client, "pso-looper:out_l");
    if (lp && !jack_port_connected_to(in_p, "pso-looper:out_l")) jack_connect(client, "pso-looper:out_l", "pso-jam:in");
    jack_port_t *ip = jack_port_by_name(client, input_port);
    if (ip && !jack_port_connected_to(in_p, input_port)) jack_connect(client, input_port, "pso-jam:in");
}

static const char *state_name(int s) {
    static const char *n[] = { "stopped", "waiting", "intro", "playing", "ending" };
    return s >= 0 && s <= 4 ? n[s] : "stopped";
}

static void catalog(void) {
    printf("{\"styles\":[");
    for (int i = 0; i < J.nstyles; i++)
        printf("%s{\"name\":\"%s\",\"bpm\":%.0f,\"kit\":%d,\"bass\":%d,\"beats\":%d,\"fills\":%d}", i ? "," : "", styles[i].name,
               styles[i].bpm, styles[i].kit, styles[i].bass_voice, styles[i].beats, styles[i].nfill);
    printf("],\"kits\":[");
    for (int i = 0; i < nkits; i++) printf("%s\"%s\"", i ? "," : "", kit_names[i]);
    printf("],\"basses\":[");
    for (int i = 0; i < BV_N; i++) printf("%s\"%s\"", i ? "," : "", BASS_NAMES[i]);
    printf("]}\n");
}

static void status(void) {
    char ch[16];
    an_chord_name(J.chord_root, J.chord_qual, ch);
    int beats = J.nstyles ? styles[J.style % J.nstyles].beats : 4;
    double b = J.pub_beat < 0 ? 0 : J.pub_beat;
    printf("{\"state\":\"%s\",\"part\":\"%s\",\"bar\":%ld,\"beat\":%d,\"bpm\":%.1f,\"chord\":\"%s\",\"key\":\"%s%s\","
           "\"intensity\":%.2f,\"soloing\":%d,\"cycle\":%d,\"style\":%d,\"kit\":%d,\"bass\":%d,\"follow\":[%d,%d,%d,%d],"
           "\"countin\":%d,\"ending\":%d,\"levels\":[%.2f,%.2f],\"locked\":%d,\"heard\":%d,\"drummer\":%d,\"has_drummer\":%d,\"planned\":[%ld,%ld]}\n",
           state_name(J.state), J.part ? "chorus" : "verse", J.bar, (int)b % beats + 1, J.pub_bpm, ch,
           A.key_root >= 0 ? NOTE_NAMES[A.key_root] : "", A.key_root >= 0 ? (A.key_minor ? " minor" : " major") : "",
           J.intensity, F.soloing, F.cycle, J.style, J.kit, J.bass_voice, J.follow_tempo, J.follow_chords,
           J.follow_dynamics, J.stop_with_me, J.count_in, J.end_kind, J.drums_level, J.bass_level, A.locked, A.rms > 3e-3f,
           J.use_drummer, J.drummer != NULL, J.plan_used, J.plan_bars);
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: pso-jam kits.txt drums-folder styles.txt [input port]\n"); return 2; }
    const char *kits_txt = argv[1], *root = argv[2], *styles_txt = argv[3];
    if (argc > 4) input_port = argv[4];
    client = jack_client_open("pso-jam-probe", JackNoStartServer, NULL);
    if (!client) { fprintf(stderr, "pso-jam: no JACK server\n"); return 1; }
    float fs = (float)jack_get_sample_rate(client);
    jack_client_close(client); client = NULL;
    jam_init(&J, fs); an_init(&A, fs); memset(&F, 0, sizeof F); F.cur_bar = -1;
    nkits = jl_kit_names(kits_txt, kit_names, 8);
    J.nkits = nkits;
    J.nstyles = jl_styles(styles_txt, styles, 64, kit_names, nkits);
    J.styles = styles;
    if (!J.nstyles || !nkits) { fprintf(stderr, "pso-jam: no styles or kits\n"); return 1; }
    /* the trained drummer, next to styles.txt (drummer.bin); without it the styles play as written */
    {
        static JamDrummer drummer;
        char dp[1024]; const char *sl = strrchr(styles_txt, '/');
        snprintf(dp, sizeof dp, "%.*sdrummer.bin", sl ? (int)(sl - styles_txt + 1) : 0, styles_txt);
        if (!getenv("PSO_JAM_NO_DRUMMER") && drummer_load(&drummer, dp) == 0) { J.drummer = &drummer; J.use_drummer = 1; }
        else fprintf(stderr, "pso-jam: no trained drummer (%s): the styles play as written\n", dp);
    }
    /* the recorded bass (fetch_bass.sh), next to the kits; without it the basses are modelled */
    {
        char bp[1024]; snprintf(bp, sizeof bp, "%s/Fashionbass", root);
        J.bass_kit = getenv("PSO_JAM_MODELLED_BASS") ? NULL : jl_bass_kit(bp, fs);
        if (!J.bass_kit) fprintf(stderr, "pso-jam: no recorded bass (%s): the basses are modelled\n", bp);
    }
    /* the first style's kit, loaded now; the others when asked for */
    J.style = 0; J.kit = styles[0].kit; J.bass_voice = styles[0].bass_voice; J.bpm = J.bpm_to = styles[0].bpm;
    J.kits[J.kit] = jl_kit(kits_txt, J.kit, root, fs);
    if (!J.kits[J.kit]) { fprintf(stderr, "pso-jam: the kit %s didn't load\n", kit_names[J.kit]); return 1; }
    page = ck_open();
    mlockall(MCL_CURRENT | MCL_FUTURE);
    if (join_jack()) { fprintf(stderr, "pso-jam: cannot join JACK\n"); return 1; }
    F.lag = AN_HOP;                                   /* the analysis hears a hop after the audio thread */
    /* the beat network follows the beat (PSO_JAM_OLD_TEMPO=1: the analysis's own tempo, as before) */
    static BeatTrack bt;
    if (!getenv("PSO_JAM_OLD_TEMPO")) { bt_init(&bt, fs); F.bt = &bt; }
    setvbuf(stdout, NULL, _IOLBF, 0);
    catalog();
    char line[512];
    LineIn in = { .n = 0 };
    float hop[BT_HOP];
    struct timespec last = { 0, 0 };
    for (;;) {
        struct pollfd p = { 0, POLLIN, 0 };
        int r = poll(&p, 1, 20);
        if (atomic_load(&jack_gone)) {                       /* try the new server a few times a second */
            static int wait;
            if (client) { jack_client_close(client); client = NULL; }
            if (++wait >= 15) { wait = 0; if (!join_jack()) { atomic_store(&jack_gone, 0); fprintf(stderr, "pso-jam: back on JACK\n"); } }
        }
        if (client && !atomic_load(&jack_gone) && atomic_exchange(&graph_changed, 0)) rewire();
        jam_plan_service(&J);                                  /* the next bar, asked for at the last bar line */
        /* listen: the guitar heard since, a beat hop at a time (the analysis gathers its own longer hops) */
        while (atomic_load(&rw) - atomic_load(&rr) >= BT_HOP) {
            unsigned s0 = atomic_load(&rr);
            for (int i = 0; i < BT_HOP; i++) hop[i] = ring[(s0 + i) % RING];
            atomic_store(&rr, s0 + BT_HOP);
            jf_hear(&J, &A, &F, hop, BT_HOP);
        }
        if (atomic_exchange(&retired_ok, 0)) { jl_free_kit(retired); retired = NULL; }
        if (r > 0 && !linein_fill(&in)) break;                  /* the agent stopped us */
        while (linein_next(&in, line, sizeof line)) {
            char w[16] = {0}; float a1 = 0, a2 = 0, a3 = 0, a4 = 0;
            int nw = sscanf(line, "%15s %f %f %f %f", w, &a1, &a2, &a3, &a4);
            if (!isfinite(a1) || !isfinite(a2) || !isfinite(a3) || !isfinite(a4) || fabsf(a1) > 1e6f) continue;   /* garbage */
            if (!strcmp(w, "start")) {
                if (J.state == JS_STOPPED || J.state == JS_ENDING) jam_plan_first(&J);   /* the first bar, planned here */
                push_cmd(JC_START); if (J.follow_tempo) jf_listen(&J, &F); }
            else if (!strcmp(w, "stop")) push_cmd(JC_STOP);
            else if (!strcmp(w, "stopnow")) push_cmd(JC_STOP_NOW);
            else if (!strcmp(w, "half")) jf_scale(&J, &F, 2.0);
            else if (!strcmp(w, "double")) jf_scale(&J, &F, 0.5);
            else if (!strcmp(w, "fill")) push_cmd(JC_FILL);
            else if (!strcmp(w, "verse")) push_cmd(JC_PART_A);
            else if (!strcmp(w, "chorus")) push_cmd(JC_PART_B);
            else if (!strcmp(w, "toggle")) push_cmd(JC_TOGGLE);
            else if (!strcmp(w, "arm")) { J.follow_tempo = 1; jam_arm(&J, &A, &F); }
            else if (!strcmp(w, "style") && nw >= 2) {
                int s = (int)a1;
                if (s < 0 || s >= J.nstyles) continue;           /* no such style: nothing changes (not even the kit) */
                J.style = s; J.bass_voice = styles[s].bass_voice; if (!J.follow_tempo || J.state != JS_PLAYING) J.bpm_to = styles[s].bpm;
                int want = styles[J.style].kit;
                if (want != J.kit && !J.kits[want]) {          /* its kit, loaded here, put in between blocks */
                    JamKit *k = jl_kit(kits_txt, want, root, fs);
                    if (k) { atomic_store(&pending_index, want); atomic_store(&pending_kit, k); }
                } else if (J.kits[want]) J.kit = want;
            }
            else if (!strcmp(w, "kit") && nw >= 2) {
                int k = (int)a1;
                if (k >= 0 && k < nkits) {
                    if (J.kits[k]) J.kit = k;
                    else { JamKit *kk = jl_kit(kits_txt, k, root, fs); if (kk) { atomic_store(&pending_index, k); atomic_store(&pending_kit, kk); } }
                }
            }
            else if (!strcmp(w, "bass") && nw >= 2) { int b = (int)a1; if (b >= 0 && b < BV_N) J.bass_voice = b; }
            else if (!strcmp(w, "bpm") && nw >= 2) { if (a1 >= 40 && a1 <= 240) { J.bpm_to = a1; if (J.state == JS_STOPPED) J.bpm = a1; } }
            else if (!strcmp(w, "levels") && nw >= 3) { J.drums_level = a1 < 0 ? 0 : a1 > 1.5f ? 1.5f : a1; J.bass_level = a2 < 0 ? 0 : a2 > 1.5f ? 1.5f : a2; }
            else if (!strcmp(w, "follow") && nw >= 5) { J.follow_tempo = a1 != 0; J.follow_chords = a2 != 0; J.follow_dynamics = a3 != 0; J.stop_with_me = a4 != 0; }
            else if (!strcmp(w, "countin") && nw >= 2) J.count_in = a1 != 0;
            else if (!strcmp(w, "ending") && nw >= 2) { int e = (int)a1; if (e >= 0 && e <= 2) J.end_kind = e; }
            else if (!strcmp(w, "drummer") && nw >= 2) J.use_drummer = a1 != 0;
            else if (!strcmp(w, "catalog")) catalog();
            status();
        }
        struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
        if ((now.tv_sec - last.tv_sec) * 1000 + (now.tv_nsec - last.tv_nsec) / 1000000 > 250) { status(); last = now; }
    }
    if (client) jack_client_close(client);
    return 0;
}
