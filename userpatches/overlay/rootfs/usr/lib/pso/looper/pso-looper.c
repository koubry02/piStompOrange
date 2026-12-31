/*
 * pso-looper: the looper, a JACK client of its own, so loops keep playing through preset changes.
 *
 * It records what the preset sends to the outputs: whatever feeds system:playback_1/2 from mod-host's plugins (or
 * straight from an input, on the Empty preset). It wires itself to those sources and again whenever the graph
 * changes (a preset change). Its own outputs go to system:playback_1/2, next to the preset. Or, set to record before
 * the effects, it records the inputs and plays into the preset (re-amped live: rewire()).
 *
 * The agent starts it (pso-looper <seconds of memory>) and talks to it one line at a time:
 *   in:  button|record|play|overdub|stop|undo|redo|clear|multiply|reverse|half|fade|shorter|longer <track 0-2>
 *        stopall | playall | clearall
 *        level <track> <0..1>   bpm <tempo, 0 = none>   beats <per bar>   autorec 0|1   countin 0|1   threshold <0..1>
 *        decay <0..1>   save <track or -1 for all> <file.wav>   load <track> <file.wav>
 *        smart 0|1 (the first loop ends where the music does: looper.h)   bars <0 as played, or how many>
 *        clock 0|1 (start and end on the beat of the metronome or the band's drums while they play: beatclock.h)
 *        source dry|wet (before or after the effects: rewire() below; only while every track is empty)
 *   out: a JSON status line every 100 ms (and at once after a command): tracks, memory, the tempo a fresh loop has.
 * The realtime callback takes commands from a lock-free queue; files are read and written on the main thread.
 */
#define _GNU_SOURCE
#include <jack/jack.h>
#include <poll.h>
#include <pthread.h>
#include <stdatomic.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include "looper.h"
#include "../linein.h"
#include "../beatclock.h"

#define QN 64
static jack_client_t *client;
static jack_port_t *in_l, *in_r, *out_l, *out_r;
static Looper L;
static int q[QN][2];
static _Atomic unsigned qw, qr;
static _Atomic int graph_changed = 1;
static int sources = -1;                 /* how many ports feed our left input (-1: not looked yet) */
static _Atomic float tempo_found;
static _Atomic int tempo_beats;
static CkPage *page;
static _Atomic int use_clock = 1;
static int clock_from = -1;             /* whose beat it hears now (beatclock.h), -1 none */
/* a file loaded into free memory, waiting for the realtime side to take it as a track's first layer */
static _Atomic int adopt_track = -1;
static uint64_t adopt_off;
static uint32_t adopt_frames;

static void push(int track, int c) {
    unsigned w = atomic_load(&qw);
    if (w - atomic_load(&qr) >= QN) return;
    q[w % QN][0] = track; q[w % QN][1] = c;
    atomic_store(&qw, w + 1);
}

static int process(jack_nframes_t n, void *arg) {
    (void)arg;
    unsigned r = atomic_load(&qr), w = atomic_load(&qw);
    for (; r != w; r++) looper_command(&L, q[r % QN][0], q[r % QN][1]);
    atomic_store(&qr, r);
    int k = atomic_load(&adopt_track);
    if (k >= 0) {
        atomic_store(&adopt_track, -1);
        /* only if nothing took that memory meanwhile, and the track is empty */
        if (L.used == adopt_off && L.t[k].state == LS_EMPTY && L.nlayers < LOOPER_LAYERS) {
            int id = looper_new_layer(&L, k, adopt_frames);
            if (id >= 0) {
                uint32_t m = looper_snap(&L, k, adopt_frames);
                if (m <= adopt_frames) L.layers[id].len = adopt_frames;   /* a backing track keeps its length */
                L.t[k].len = adopt_frames; L.t[k].pos = 0; L.t[k].shift = 0; L.t[k].state = LS_STOPPED;
            }
        }
    }
    /* the beat the player hears, if any: the band's drums (when they keep their own time), else the metronome */
    uint32_t now = jack_last_frame_time(client);
    Clock ck;
    int from = -1;
    if (atomic_load(&use_clock)) {
        if (ck_get(page, CK_BAND, now, L.fs, &ck) && ck.steady) from = CK_BAND;
        else if (ck_get(page, CK_CLICK, now, L.fs, &ck)) from = CK_CLICK;
    }
    clock_from = from;
    L.ck_period = from >= 0 ? ck.period : 0;
    L.ck_beats = from >= 0 ? ck.beats : 0;
    L.ck_to_one = from >= 0 ? ck_to_one(&ck, now) : 0;
    looper_run(&L, jack_port_get_buffer(in_l, n), jack_port_get_buffer(in_r, n),
               jack_port_get_buffer(out_l, n), jack_port_get_buffer(out_r, n), n);
    int bpb = 4; double in_bar = 0, per = looper_beat(&L, &bpb, &in_bar);
    ck_put(page, CK_LOOP, now, now + n - (uint32_t)lrint(in_bar), per, bpb, 1);
    return 0;
}

static int on_graph(void *arg) { (void)arg; atomic_store(&graph_changed, 1); return 0; }

/* JACK went away (an audio restart, a new buffer size): the loops stay in memory and we join the new server. */
static _Atomic int jack_gone;
static void on_shutdown(void *arg) { (void)arg; atomic_store(&jack_gone, 1); }

static int join_jack(void) {
    client = jack_client_open("pso-looper", JackNoStartServer, NULL);
    if (!client) return -1;
    in_l = jack_port_register(client, "in_l", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    in_r = jack_port_register(client, "in_r", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    out_l = jack_port_register(client, "out_l", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    out_r = jack_port_register(client, "out_r", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    jack_set_process_callback(client, process, NULL);
    jack_set_graph_order_callback(client, on_graph, NULL);
    jack_on_shutdown(client, on_shutdown, NULL);
    if (jack_activate(client)) { jack_client_close(client); client = NULL; return -1; }
    atomic_store(&graph_changed, 1);                    /* rewire() connects both sides, wet or dry */
    return 0;
}

/* Our inputs take what the preset sends to Out 1 and Out 2: everything that feeds them except the pedal's own players
 * (the band, the metronome, Tone match's song, the looper itself: all "pso-") and a phone's audio over Bluetooth (ALSA's
 * JACK plugin, "alsa"). Taking all the rest, not a list of known names, means a monitor client between mod-host and
 * the outputs (MOD's "mod-monitor"), or any other host, is still recorded. */
static int ours(const char *p) {
    return strncmp(p, "pso-", 4) && strncmp(p, "alsa", 4) && strncmp(p, "bluealsa", 8);
}

/* Before the effects ("source dry"): the loops record the guitar as it comes in (system:capture_1/2) and play back
 * into wherever those inputs go (the preset's In blocks, the band's ear), so the preset plays them live: change the
 * preset and the loops change sound with it. Only while every track is empty, so a loop is never recorded twice
 * (once dry, then again through the preset). */
static int dry, want_dry;   /* as wired now; as asked for (taken as soon as every track is empty) */
static const char *cap_prefix = "system:capture_";   /* the inputs (PSO_LOOPER_CAPTURE: the tests' stand-in guitar) */

static int has(const char **list, const char *p) {
    for (int i = 0; list && list[i]; i++) if (!strcmp(list[i], p)) return 1;
    return 0;
}

/* the output connections the looper made itself (others, like the band listening to the loops, are left alone) */
static char made[2][64][128];
static int nmade[2];

static void sync_out(int c, jack_port_t *port, const char **want, int n) {
    const char **have = jack_port_get_all_connections(client, port);
    char mine[128]; snprintf(mine, sizeof mine, "%s", jack_port_name(port));
    for (int i = 0; i < n; i++) if (!has(have, want[i])) jack_connect(client, mine, want[i]);
    for (int j = 0; j < nmade[c]; j++) {
        int keep = 0;
        for (int i = 0; i < n; i++) if (!strcmp(made[c][j], want[i])) keep = 1;
        if (!keep && has(have, made[c][j])) jack_disconnect(client, mine, made[c][j]);
    }
    nmade[c] = 0;
    for (int i = 0; i < n && i < 64; i++) snprintf(made[c][nmade[c]++], sizeof made[c][0], "%s", want[i]);
    if (have) jack_free(have);
}

/* an input's connections become exactly want[0..n) */
static void sync_port(jack_port_t *port, const char **want, int n, int is_input) {
    const char **have = jack_port_get_all_connections(client, port);
    char mine[128]; snprintf(mine, sizeof mine, "%s", jack_port_name(port));
    for (int i = 0; i < n; i++)
        if (!has(have, want[i])) { if (is_input) jack_connect(client, want[i], mine); else jack_connect(client, mine, want[i]); }
    for (int j = 0; have && have[j]; j++) {
        int keep = 0;
        for (int i = 0; i < n; i++) if (!strcmp(have[j], want[i])) keep = 1;
        if (!keep) { if (is_input) jack_disconnect(client, have[j], mine); else jack_disconnect(client, mine, have[j]); }
    }
    if (have) jack_free(have);
}

static void rewire(void) {
    jack_port_t *ins[2] = { in_l, in_r }, *outs[2] = { out_l, out_r };
    for (int c = 0; c < 2; c++) {
        char pb[32], cap[96]; snprintf(pb, sizeof pb, "system:playback_%d", c + 1); snprintf(cap, sizeof cap, "%s%d", cap_prefix, c + 1);
        const char *win[64], *wout[64]; int ni = 0, no = 0;
        const char **lst = NULL;
        if (!dry) {
            jack_port_t *p = jack_port_by_name(client, pb);
            lst = p ? jack_port_get_all_connections(client, p) : NULL;
            for (int i = 0; lst && lst[i] && ni < 64; i++) if (ours(lst[i])) win[ni++] = lst[i];
            if (p) wout[no++] = pb;
            sync_port(ins[c], win, ni, 1);
            sync_out(c, outs[c], wout, no);
        } else {
            jack_port_t *p = jack_port_by_name(client, cap);
            if (p) win[ni++] = cap;
            lst = p ? jack_port_get_all_connections(client, p) : NULL;
            /* where the input goes: the preset, never the pedal's own listeners (the tuner, the meters; the band
             * listens to the looper's outputs by itself) or ourselves */
            for (int i = 0; lst && lst[i] && no < 64; i++) if (ours(lst[i])) wout[no++] = lst[i];
            sync_port(ins[c], win, ni, 1);
            sync_out(c, outs[c], wout, no);
        }
        if (c == 0) sources = ni;
        if (lst) jack_free(lst);
    }
}

static int all_empty(void) {
    for (int k = 0; k < LOOPER_TRACKS; k++) if (L.t[k].state != LS_EMPTY || L.t[k].len) return 0;
    return 1;
}

static const char *state_name(int s) {
    static const char *n[] = { "empty", "armed", "recording", "playing", "overdubbing", "stopped", "counting" };
    return s >= 0 && s <= 6 ? n[s] : "empty";
}

static void status(void) {
    printf("{\"tracks\":[");
    for (int k = 0; k < LOOPER_TRACKS; k++) {
        LoopTrack *t = &L.t[k];
        uint32_t len = t->state == LS_RECORDING ? t->done : t->len;
        printf("%s{\"state\":\"%s\",\"length\":%.3f,\"position\":%.3f,\"layers\":%d,\"undo\":%d,\"redo\":%d,"
               "\"reverse\":%d,\"half\":%d,\"level\":%.2f,\"ending\":%d,\"goal\":%.3f,\"bars\":%.0f}", k ? "," : "", state_name(t->state), len / L.fs,
               t->len ? (double)((t->pos + t->len - t->shift % t->len) % t->len) / L.fs : 0.0, t->active,
               t->active > 1 || (t->writing >= 0 && t->state != LS_RECORDING), t->active < t->n,
               t->reverse, t->half, t->level_to,
               t->state == LS_RECORDING && (t->closing || (t->end_at && t->then != LS_RECORDING)), t->state == LS_RECORDING ? t->end_at / L.fs : 0.0,
               t->beat > 0 && t->bpb > 0 ? floor(len / (t->beat * t->bpb) + 0.5) : 0.0);
    }
    float tp = atomic_load(&tempo_found);
    printf("],\"memory\":%.3f,\"seconds\":%.0f,\"autorec\":%d,\"decay\":%.2f,\"bpm\":%.2f,\"found_tempo\":%.2f,"
           "\"found_beats\":%d,\"sources\":%d,\"dry\":%d,\"want_dry\":%d,\"bars\":%d,\"clock\":\"%s\"}\n", (double)L.used / L.cap, L.cap / 2 / L.fs, L.autorec, L.decay, L.bpm, tp,
           atomic_load(&tempo_beats), sources, dry, want_dry, L.bars,
           clock_from == CK_BAND ? "band" : clock_from == CK_CLICK ? "click" : "");
}

/* WAV out: 32-bit float stereo, the track (or every track) mixed as it plays now, one round of the longest. */
static int save(int track, const char *path) {
    uint32_t len = 0;
    for (int k = 0; k < LOOPER_TRACKS; k++) if ((track < 0 || k == track) && L.t[k].len > len) len = L.t[k].len;
    if (!len) return -1;
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    uint32_t data = len * 8, rate = (uint32_t)L.fs, byterate = rate * 8;
    fwrite("RIFF", 1, 4, f); uint32_t v = 36 + data; fwrite(&v, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f);
    v = 16; fwrite(&v, 4, 1, f); uint16_t s = 3; fwrite(&s, 2, 1, f); s = 2; fwrite(&s, 2, 1, f);
    fwrite(&rate, 4, 1, f); fwrite(&byterate, 4, 1, f); s = 8; fwrite(&s, 2, 1, f); s = 32; fwrite(&s, 2, 1, f);
    fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f);
    for (uint32_t i = 0; i < len; i++) {
        float y[2] = { 0.f, 0.f };
        for (int k = 0; k < LOOPER_TRACKS; k++) {
            LoopTrack *t = &L.t[k];
            if ((track >= 0 && k != track) || !t->len) continue;
            uint32_t ci = i % t->len;
            for (int j = 0; j < t->n; j++) {
                LoopLayer *y0 = &L.layers[t->ids[j]];
                if (!y0->active || t->ids[j] == t->writing) continue;
                float *p = looper_at(&L, y0, ci);
                y[0] += p[0] * y0->gain_to * t->level_to; y[1] += p[1] * y0->gain_to * t->level_to;
            }
        }
        fwrite(y, 4, 2, f);
    }
    fclose(f);
    return 0;
}

/* WAV in (PCM 16/24/32 or float, mono or stereo, any rate: linear resampling) into free memory; the realtime
 * side then takes it as the track's first layer, stopped (play starts it). */
static int load(int track, const char *path) {
    if (track < 0 || track >= LOOPER_TRACKS || L.t[track].state != LS_EMPTY) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    char id[4]; uint32_t sz; uint16_t fmt = 0, ch = 0, bits = 0; uint32_t rate = 0;
    if (fread(id, 1, 4, f) != 4 || memcmp(id, "RIFF", 4) || fread(&sz, 4, 1, f) != 1 || fread(id, 1, 4, f) != 4) { fclose(f); return -1; }
    long data_at = -1; uint32_t data_len = 0;
    while (fread(id, 1, 4, f) == 4 && fread(&sz, 4, 1, f) == 1) {
        if (!memcmp(id, "fmt ", 4)) {
            unsigned char b[40] = {0}; size_t got = fread(b, 1, sz < 40 ? sz : 40, f);
            if (sz > 40) fseek(f, sz - 40, SEEK_CUR);
            if (got < 16) break;
            memcpy(&fmt, b, 2); memcpy(&ch, b + 2, 2); memcpy(&rate, b + 4, 4); memcpy(&bits, b + 14, 2);
            if (fmt == 0xFFFE && got >= 26) memcpy(&fmt, b + 24, 2);
        } else if (!memcmp(id, "data", 4)) { data_at = ftell(f); data_len = sz; break; }
        else fseek(f, sz + (sz & 1), SEEK_CUR);
    }
    if (data_at < 0 || !ch || !rate || (fmt != 1 && fmt != 3) || (bits != 16 && bits != 24 && bits != 32) || (fmt == 3 && bits != 32)) { fclose(f); return -1; }
    uint32_t bpf = ch * bits / 8, frames_in = data_len / bpf;
    double ratio = rate / (double)L.fs;
    uint32_t frames = (uint32_t)(frames_in / ratio);
    uint64_t off = L.used;
    if ((L.cap - off) / 2 < frames || frames < L.fs * 0.1) { fclose(f); return -1; }
    float *dst = L.pool + off;
    unsigned char *raw = malloc((size_t)frames_in * bpf);
    if (!raw || fread(raw, bpf, frames_in, f) != frames_in) { free(raw); fclose(f); return -1; }
    fclose(f);
    for (uint32_t i = 0; i < frames; i++) {
        double x = i * ratio; uint32_t a = (uint32_t)x; double fr = x - a;
        uint32_t b2 = a + 1 < frames_in ? a + 1 : a;
        for (int c = 0; c < 2; c++) {
            int cc = c < ch ? c : 0;
            float va, vb;
            #define SAMP(idx, out) do { unsigned char *p = raw + (size_t)(idx) * bpf + cc * bits / 8; \
                if (fmt == 3) { float t; memcpy(&t, p, 4); out = isfinite(t) ? (t > 4.f ? 4.f : t < -4.f ? -4.f : t) : 0.f; } \
                else if (bits == 16) { int16_t t; memcpy(&t, p, 2); out = t / 32768.f; } \
                else if (bits == 24) { int32_t t = (int32_t)(((uint32_t)p[0] << 8) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 24)); out = t / 2147483648.f; } \
                else { int32_t t; memcpy(&t, p, 4); out = t / 2147483648.f; } } while (0)
            SAMP(a, va); SAMP(b2, vb);
            dst[2ull * i + c] = (float)(va + (vb - va) * fr);
        }
    }
    free(raw);
    adopt_off = off; adopt_frames = frames;
    atomic_store(&adopt_track, track);
    return 0;
}

static int cmd_of(const char *w) {
    static const char *names[] = { "", "button", "record", "play", "overdub", "stop", "undo", "redo", "clear",
                                   "multiply", "reverse", "half", "fade", "stopall", "playall", "clearall", "shorter", "longer" };
    for (int i = 1; i < (int)(sizeof names / sizeof *names); i++) if (!strcmp(w, names[i])) return i;
    return 0;
}

int main(int argc, char **argv) {
    double seconds = argc > 1 ? atof(argv[1]) : 120;
    if (seconds < 10) seconds = 10;
    client = jack_client_open("pso-looper-probe", JackNoStartServer, NULL);
    if (!client) { fprintf(stderr, "pso-looper: no JACK server\n"); return 1; }
    float fs = (float)jack_get_sample_rate(client);
    jack_client_close(client); client = NULL;
    if (looper_init(&L, fs, (uint64_t)(seconds * fs))) { fprintf(stderr, "pso-looper: not enough memory\n"); return 1; }
    /* every page now, and kept in memory: no page fault ever reaches the audio thread */
    memset(L.pool, 0, L.cap * sizeof(float));
    if (getenv("PSO_LOOPER_CAPTURE")) cap_prefix = getenv("PSO_LOOPER_CAPTURE");
    if (le_init(&L.env, seconds + 1)) L.env.cap = 0;
    L.smart = L.env.cap > 0;
    page = ck_open();
    mlockall(MCL_CURRENT | MCL_FUTURE);
    if (join_jack()) { fprintf(stderr, "pso-looper: cannot join JACK\n"); return 1; }
    setvbuf(stdout, NULL, _IOLBF, 0);
    char line[1024];
    LineIn in = { .n = 0 };
    int last_closed = -1;
    double told = 0;
    for (;;) {
        struct pollfd p = { 0, POLLIN, 0 };
        int rec = 0;
        for (int k = 0; k < LOOPER_TRACKS; k++) rec |= L.t[k].state == LS_RECORDING;
        int r = poll(&p, 1, rec ? 10 : 100);           /* recording: the button's answer must come at once */
        looper_hear(&L);
        if (looper_listen(&L) && !L.ask_master) { atomic_store(&tempo_found, L.ans_bpm); atomic_store(&tempo_beats, L.ans_beats); }
        if (atomic_load(&jack_gone)) {                       /* try the new server about twice a second */
            static int wait;
            if (client) { jack_client_close(client); client = NULL; }
            if (++wait >= 5) { wait = 0; if (!join_jack()) { atomic_store(&jack_gone, 0); fprintf(stderr, "pso-looper: back on JACK\n"); } }
        }
        if (want_dry != dry && all_empty()) { dry = want_dry; atomic_store(&graph_changed, 1); }
        if (client && !atomic_load(&jack_gone) && atomic_exchange(&graph_changed, 0)) rewire();
        int ct = L.closed_track;
        if (ct >= 0 && ct != last_closed) {          /* a fresh loop: what tempo is it? */
            L.closed_track = -1;
            int beats = 0;
            if (!L.smart) {
                float t = L.bpm >= 20.f ? 0.f : looper_tempo(&L, ct, &beats);
                atomic_store(&tempo_found, t); atomic_store(&tempo_beats, beats);
            }
        }
        if (r > 0 && !linein_fill(&in)) break;              /* the agent stopped us */
        int got = 0;
        while (linein_next(&in, line, sizeof line)) {
            got = 1;
            char w[16] = {0}, a[512] = {0}, b[512] = {0};
            int nw = sscanf(line, "%15s %511s %511[^\n]", w, a, b);
            int c = cmd_of(w);
            if (c) push(nw > 1 ? atoi(a) : 0, c);
            else if (!strcmp(w, "level") && nw == 3) { int k = atoi(a); if (k >= 0 && k < LOOPER_TRACKS) { float v = strtof(b, NULL); if (isfinite(v)) L.t[k].level_to = v < 0 ? 0 : v > 1.5f ? 1.5f : v; } }
            else if (!strcmp(w, "bpm") && nw >= 2) { float v = strtof(a, NULL); L.bpm = isfinite(v) && v >= 20.f && v <= 400.f ? v : 0.f; }   /* 0: no tempo */
            else if (!strcmp(w, "beats") && nw >= 2) { int x = atoi(a); L.beats_per_bar = x < 1 ? 1 : x > 12 ? 12 : x; }
            else if (!strcmp(w, "autorec") && nw >= 2) L.autorec = atoi(a) != 0;
            else if (!strcmp(w, "countin") && nw >= 2) L.countin = atoi(a) != 0;
            else if (!strcmp(w, "smart") && nw >= 2) L.smart = atoi(a) != 0 && L.env.cap > 0;
            else if (!strcmp(w, "bars") && nw >= 2) { int x = atoi(a); L.bars = x < 0 ? 0 : x > 64 ? 64 : x; }
            else if (!strcmp(w, "clock") && nw >= 2) atomic_store(&use_clock, atoi(a) != 0);
            else if (!strcmp(w, "threshold") && nw >= 2) { float v = strtof(a, NULL); if (isfinite(v)) L.threshold = v < 0.001f ? 0.001f : v > 1.f ? 1.f : v; }
            else if (!strcmp(w, "decay") && nw >= 2) { float d = strtof(a, NULL); if (isfinite(d)) L.decay = d < 0 ? 0 : d > 1 ? 1 : d; }
            else if (!strcmp(w, "source") && nw >= 2) want_dry = !strcmp(a, "dry");   /* dry | wet */
            else if (!strcmp(w, "save") && nw == 3) printf("{\"saved\":%s,\"file\":\"%s\"}\n", save(atoi(a), b) ? "false" : "true", b);
            else if (!strcmp(w, "load") && nw == 3) printf("{\"loaded\":%s,\"file\":\"%s\"}\n", load(atoi(a), b) ? "false" : "true", b);
            status();
        }
        struct timespec tn; clock_gettime(CLOCK_MONOTONIC, &tn);
        double at = tn.tv_sec + tn.tv_nsec * 1e-9;
        if (!got && at - told >= 0.095) { status(); told = at; }
    }
    if (client) jack_client_close(client);
    looper_free(&L);
    return 0;
}
