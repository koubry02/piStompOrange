/*
 * pso-tonematch: the pedal's side of tone match, three commands.
 *
 *   pso-tonematch rec along <seconds> <song.wav> <dry.wav>
 *       The song and the player's dry guitar together, sample for sample (the player plays along), from when the
 *       song is heard. The dry file says {"dry_peak":..} so the caller knows whether anyone played.
 *
 *   pso-tonematch rec song|me|dry <seconds> <out.wav>
 *       Records from JACK into a stereo 32-bit float WAV. "song": whatever the Bluetooth player plays (the ports of
 *       pso-bt / bluealsa-aplay / the ALSA jack plugin); "me": what the preset sends to the outputs (the sources of
 *       system:playback_1/2 from mod-host, as the looper takes them); "dry": the guitar as it comes in (system:capture_1, on
 *       both sides), for building a tone from the player's own playing. It waits up to 10 s for sound, then records the
 *       seconds asked; prints {"ok":1,"seconds":..,"peak":..} or {"error":".."}.
 *
 *   pso-tonematch analyze <song.wav> <fingerprints.txt> [<guitar stem.wav>]
 *       The guitars in the song (tonematch.h, tm_parts: by place and section), each with the presets that sound
 *       closest (the factory presets' fingerprints) and why. With a guitar stem (separated by the neural model), the
 *       parts are found in it; without, in the mix. JSON on stdout.
 *
 *   pso-tonematch eq <song.wav> <part where> <from> <to> <me.wav> [amount]
 *       The match EQ: what the Eq10 block's ten bands (31 Hz..16 kHz) should be for the player's sound (me.wav,
 *       recorded through the preset) to sound like that part of the song, and how the drive compares. JSON.
 *
 *   pso-tonematch fingerprint <render.wav> <name>
 *       One preset's fingerprint line (for making fingerprints.txt from the preset renders).
 *
 *   pso-tonematch target <song or stem.wav> <where> <from> <to> <target.txt>
 *       The tone to build: one guitar part of the song, as a fingerprint line.
 *
 *   pso-tonematch score <target.txt> <seconds> <renders.f32> [...]
 *       Each render (raw stereo float32 at 48 kHz from the render host; one file can hold several renders of
 *       <seconds> each, one after another) against the target: one JSON line each, {"d": distance, tone...}.
 *
 *   pso-tonematch tones <seconds> <renders.f32> [...]
 *       Each render's tone as a fingerprint line (for the tone map: scripts/tonematch-test/make_tonemap.py).
 *
 *   pso-tonematch nearest <target.txt> <tonemap.txt> <k>
 *       The k points of the tone map closest to the target (each line of the map: a chain as JSON, " | ", its tone),
 *       closest first: {"d": distance, "chain": ...} per line.
 *
 *   pso-tonematch cut <dry.wav> <from> <to> <seconds> <out.f32>
 *       The player's dry guitar for the builder: the loudest <seconds> between from and to (mono float32 at 48 kHz),
 *       and its level: {"rms": dBFS, "from": s}.
 *
 *   pso-tonematch residual <mix.wav> <stems folder> <out.wav>
 *       The guitars, from the neural model's stems: the mix less the drums, bass, vocals and piano stems (what the
 *       model calls guitar and other together). Better than its guitar stem alone, which hands the low end of
 *       drop-tuned guitars to the bass and gates between notes (tested on MUSDB18 songs against their own stems).
 *
 *   pso-tonematch fix <target.txt> <render.f32> [amount]
 *       The match EQ (Eq10 bands) that brings a render to the target.
 */
#define _GNU_SOURCE
#include <jack/jack.h>
#include <regex.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "tonematch.h"

/* ------------------------------------------------------------------ WAV */
static int wav_write(const char *path, const float *l, const float *r, long n, int fs) {
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    uint32_t data = (uint32_t)n * 8, rate = (uint32_t)fs, br = rate * 8, v;
    uint16_t s;
    fwrite("RIFF", 1, 4, f); v = 36 + data; fwrite(&v, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f);
    v = 16; fwrite(&v, 4, 1, f); s = 3; fwrite(&s, 2, 1, f); s = 2; fwrite(&s, 2, 1, f);
    fwrite(&rate, 4, 1, f); fwrite(&br, 4, 1, f); s = 8; fwrite(&s, 2, 1, f); s = 32; fwrite(&s, 2, 1, f);
    fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f);
    for (long i = 0; i < n; i++) { float y[2] = { l[i], r[i] }; fwrite(y, 4, 2, f); }
    return fclose(f);
}

/* PCM 16/24/32 or float, mono or stereo. Returns frames, *l and *r malloc'ed (r = copy of l for mono). */
static long wav_read(const char *path, float **lo, float **ro, int *fs_out) {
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
    uint32_t bpf = ch * bits / 8;
    long n = data_len / bpf;
    unsigned char *raw = malloc((size_t)n * bpf);
    float *l = malloc(sizeof(float) * (n > 0 ? n : 1)), *r = malloc(sizeof(float) * (n > 0 ? n : 1));
    if (!raw || !l || !r || fread(raw, bpf, n, f) != (size_t)n) { free(raw); free(l); free(r); fclose(f); return -1; }
    fclose(f);
    for (long i = 0; i < n; i++) for (int c = 0; c < 2; c++) {
        int cc = c < ch ? c : 0;
        unsigned char *p = raw + (size_t)i * bpf + cc * bits / 8;
        float v;
        if (fmt == 3) { memcpy(&v, p, 4); if (!isfinite(v)) v = 0.f; }
        else if (bits == 16) { int16_t t; memcpy(&t, p, 2); v = t / 32768.f; }
        else if (bits == 24) { int32_t t = (int32_t)(((uint32_t)p[0] << 8) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 24)); v = t / 2147483648.f; }
        else { int32_t t; memcpy(&t, p, 4); v = t / 2147483648.f; }
        (c ? r : l)[i] = v;
    }
    free(raw);
    *lo = l; *ro = r; *fs_out = (int)rate;
    return n;
}

/* ------------------------------------------------------------------ rec */
static jack_port_t *in_l, *in_r, *in_d;
static float *buf_l, *buf_r, *buf_d;
static float peak_d;
static long cap, pos;
static _Atomic int recording, heard;
static float peak;

static int process(jack_nframes_t n, void *arg) {
    (void)arg;
    float *a = jack_port_get_buffer(in_l, n), *b = jack_port_get_buffer(in_r, n);
    if (!atomic_load(&heard)) {
        for (jack_nframes_t i = 0; i < n; i++) if (fabsf(a[i]) > 3e-3f || fabsf(b[i]) > 3e-3f) { atomic_store(&heard, 1); break; }
    }
    if (atomic_load(&recording) && atomic_load(&heard)) {
        float *d = in_d ? jack_port_get_buffer(in_d, n) : NULL;
        for (jack_nframes_t i = 0; i < n && pos < cap; i++, pos++) {
            buf_l[pos] = a[i]; buf_r[pos] = b[i];
            if (d) { buf_d[pos] = d[i]; if (fabsf(d[i]) > peak_d) peak_d = fabsf(d[i]); }
            float m = fabsf(a[i]) > fabsf(b[i]) ? fabsf(a[i]) : fabsf(b[i]);
            if (m > peak) peak = m;
        }
    }
    return 0;
}

static int ours(const char *p, int song) {
    if (song) {
        regex_t re; regcomp(&re, "^(pso-bt|bluealsa-aplay|alsa-jack)[^:]*:", REG_EXTENDED | REG_NOSUB);
        int m = regexec(&re, p, 0, NULL, 0) == 0; regfree(&re);
        return m;
    }
    return !strncmp(p, "effect_", 7) || !strncmp(p, "mod-host", 8) || !strncmp(p, "system:capture_", 15);
}

static int rec(int song, double seconds, const char *out, int dry, const char *dry_out) {
    jack_client_t *c = jack_client_open("pso-tonematch", JackNoStartServer, NULL);
    if (!c) { printf("{\"error\":\"the audio isn't running\"}\n"); return 1; }
    int fs = (int)jack_get_sample_rate(c);
    cap = (long)(seconds * fs);
    buf_l = calloc(cap, sizeof(float)); buf_r = calloc(cap, sizeof(float));
    in_l = jack_port_register(c, "in_l", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    in_r = jack_port_register(c, "in_r", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    if (dry_out) {
        in_d = jack_port_register(c, "in_d", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
        buf_d = calloc(cap, sizeof(float));
    }
    jack_set_process_callback(c, process, NULL);
    if (jack_activate(c)) { printf("{\"error\":\"can't record\"}\n"); return 1; }
    int wired = 0;
    if (dry) {
        if (!jack_connect(c, "system:capture_1", "pso-tonematch:in_l")) wired++;
        jack_connect(c, "system:capture_1", "pso-tonematch:in_r");
    } else if (song) {
        /* the player's ports: its two outputs, left and right */
        const char **ports = jack_get_ports(c, NULL, JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput);
        int k = 0;
        for (int i = 0; ports && ports[i]; i++) if (ours(ports[i], 1)) {
            jack_connect(c, ports[i], k % 2 ? "pso-tonematch:in_r" : "pso-tonematch:in_l"); k++; wired++;
        }
        if (k == 1) {   /* a mono player: both sides */
            for (int i = 0; ports && ports[i]; i++) if (ours(ports[i], 1)) jack_connect(c, ports[i], "pso-tonematch:in_r");
        }
        if (ports) jack_free(ports);
        if (dry_out) jack_connect(c, "system:capture_1", "pso-tonematch:in_d");
    } else {
        const char *outs[2] = { "system:playback_1", "system:playback_2" };
        const char *ins[2] = { "pso-tonematch:in_l", "pso-tonematch:in_r" };
        for (int ch = 0; ch < 2; ch++) {
            jack_port_t *pb = jack_port_by_name(c, outs[ch]);
            const char **src = pb ? jack_port_get_all_connections(c, pb) : NULL;
            for (int i = 0; src && src[i]; i++) if (ours(src[i], 0)) { jack_connect(c, src[i], ins[ch]); wired++; }
            if (src) jack_free(src);
        }
    }
    if (!wired) {
        printf(dry ? "{\"error\":\"no guitar input\"}\n" : song ? "{\"error\":\"nothing is playing over Bluetooth\"}\n" : "{\"error\":\"the preset isn't playing\"}\n");
        jack_client_close(c); return 1;
    }
    atomic_store(&recording, 1);
    for (int i = 0; i < 100 && !atomic_load(&heard); i++) usleep(100000);
    if (!atomic_load(&heard)) {
        printf(song ? "{\"error\":\"no sound from the phone: start the song\"}\n" : "{\"error\":\"no sound: play your guitar\"}\n");
        jack_client_close(c); return 1;
    }
    while (pos < cap) usleep(50000);
    atomic_store(&recording, 0);
    jack_client_close(c);
    if (wav_write(out, buf_l, buf_r, pos, fs)) { printf("{\"error\":\"can't write the recording\"}\n"); return 1; }
    if (dry_out && wav_write(dry_out, buf_d, buf_d, pos, fs)) { printf("{\"error\":\"can't write the recording\"}\n"); return 1; }
    printf("{\"ok\":1,\"seconds\":%.2f,\"peak\":%.3f,\"dry_peak\":%.3f,\"rate\":%d}\n", pos / (double)fs, peak, peak_d, fs);
    return 0;
}

/* ------------------------------------------------------------------ fingerprints */
static void tail_extras(const char *s, TMTone *t);
typedef struct { char name[64]; TMTone t; } Print;

static void print_tone(FILE *o, const TMTone *t) {
    fprintf(o, "%.4f %.2f %.3f %.0f %.1f %.3f %.2f %.2f", t->flatness, t->bright, t->echo, t->echo_ms, t->room, t->move,
            t->fill, t->level);
    for (int b = 0; b < TM_BANDS; b++) fprintf(o, " %.2f", t->ltas[b]);
    fprintf(o, " %.2f", t->move_hz);                     /* after the bands, so older lines (without these) still read */
    if (t->has_ac) for (int i = 0; i < TM_AC; i++) fprintf(o, " %.3f", t->ac[i]);
}

static int read_prints(const char *path, Print *p, int maxp) {
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    char line[2048]; int n = 0;
    while (n < maxp && fgets(line, sizeof line, f)) {
        if (line[0] == '#' || line[0] == '\n') continue;
        char *bar = strchr(line, '|');
        if (!bar) continue;
        *bar = 0;
        snprintf(p[n].name, sizeof p[n].name, "%.63s", line);
        for (char *e = p[n].name + strlen(p[n].name) - 1; e >= p[n].name && *e == ' '; e--) *e = 0;
        TMTone *t = &p[n].t; memset(t, 0, sizeof *t);
        char *s = bar + 1, *end;
        float v[8 + TM_BANDS]; int k = 0;
        while (k < 8 + TM_BANDS) { v[k] = strtof(s, &end); if (end == s) break; s = end; k++; }
        if (k < 8 + TM_BANDS) continue;
        t->flatness = v[0]; t->bright = v[1]; t->echo = v[2]; t->echo_ms = v[3]; t->room = v[4]; t->move = v[5];
        t->fill = v[6]; t->level = v[7];
        for (int b = 0; b < TM_BANDS; b++) t->ltas[b] = v[8 + b];
        tail_extras(s, t);
        n++;
    }
    fclose(f);
    return n;
}

static const char *where_name(int w) {
    return w == TM_SIDES ? "both sides" : w == TM_LEFT ? "left" : w == TM_RIGHT ? "right" : w == TM_MIDDLE ? "middle" : "all";
}

/* Plain words for a tone: how driven, how bright, the effects heard. */
static void describe(const TMTone *t, char *out, size_t cap) {
    const char *gain = t->flatness < 0.42f ? "clean" : t->flatness < 0.48f ? "a little dirt" : t->flatness < 0.56f ? "crunch" :
                       t->flatness < 0.645f ? "high gain" : "fuzz or very high gain";
    const char *tone = t->bright > -9.f ? ", bright" : t->bright < -20.f ? ", dark" : "";
    char fx[96] = "";
    if (t->echo > 0.6f) snprintf(fx, sizeof fx, ", echo about %.0f ms", t->echo_ms);
    if (t->fill > -4.0f) strncat(fx, ", lots of room or sustain", sizeof fx - strlen(fx) - 1);
    if (t->move > 12.5f) strncat(fx, ", tremolo or a fast vibe", sizeof fx - strlen(fx) - 1);
    snprintf(out, cap, "%s%s%s", gain, tone, fx);
}

static void json_tone(const TMTone *t) {
    printf("{\"drive\":%.3f,\"bright\":%.1f,\"echo\":%.2f,\"echo_ms\":%.0f,\"fill\":%.1f,\"move\":%.2f,\"bands\":[",
           t->flatness, t->bright, t->echo, t->echo_ms, t->fill, t->move);
    for (int b = 0; b < TM_BANDS; b++) printf("%s%.1f", b ? "," : "", t->ltas[b]);
    printf("]}");
}

static int analyze(const char *song, const char *prints, const char *stem) {
    float *l, *r; int fs;
    long n = wav_read(stem ? stem : song, &l, &r, &fs);
    if (n <= 0) { printf("{\"error\":\"can't read the recording\"}\n"); return 1; }
    static Print P[128];
    int np = read_prints(prints, P, 128);
    TMPart parts[TM_MAXPARTS];
    int k = tm_parts(l, r, n, (float)fs, parts, TM_MAXPARTS);
    if (k <= 0) { printf("{\"error\":\"no guitar heard: pick a part where the guitar plays\"}\n"); return 1; }
    printf("{\"stem\":%d,\"parts\":[", stem != NULL);
    for (int i = 0; i < k; i++) {
        TMPart *p = &parts[i];
        char words[256]; describe(&p->tone, words, sizeof words);
        printf("%s{\"where\":\"%s\",\"where_id\":%d,\"from\":%.1f,\"to\":%.1f,\"share\":%.2f,\"level\":%.1f,\"sounds\":\"%s\",\"tone\":",
               i ? "," : "", where_name(p->where), p->where, p->from, p->to, p->share, p->tone.level, words);
        json_tone(&p->tone);
        /* presets, closest first */
        int order[128]; float d[128];
        for (int j = 0; j < np; j++) { order[j] = j; d[j] = tm_distance(&p->tone, &P[j].t); }
        for (int a = 0; a < np; a++) for (int b = a + 1; b < np; b++) if (d[order[b]] < d[order[a]]) { int t = order[a]; order[a] = order[b]; order[b] = t; }
        printf(",\"presets\":[");
        for (int j = 0; j < np && j < 5; j++) {
            Print *q = &P[order[j]];
            char why[256]; describe(&q->t, why, sizeof why);
            /* closeness for people: 100 at the same, about 0 at 20 apart */
            float score = 100.f * (1.f - d[order[j]] / 20.f);
            printf("%s{\"name\":\"%s\",\"match\":%.0f,\"sounds\":\"%s\"}", j ? "," : "", q->name, score < 0 ? 0 : score, why);
        }
        printf("]}");
    }
    printf("]}\n");
    free(l); free(r);
    return 0;
}

static int eq(const char *song, int where, double from, double to, const char *me, float amount) {
    float *l, *r, *ml, *mr; int fs, mfs;
    long n = wav_read(song, &l, &r, &fs), m = wav_read(me, &ml, &mr, &mfs);
    if (n <= 0 || m <= 0) { printf("{\"error\":\"can't read the recordings\"}\n"); return 1; }
    long a = (long)(from * fs), b = (long)(to * fs);
    if (a < 0) a = 0;
    if (b > n || b <= a) b = n;
    TMTone want, mine;
    if (tm_tone(l + a, r + a, b - a, (float)fs, where, &want)) { printf("{\"error\":\"the song's part is too short\"}\n"); return 1; }
    if (tm_tone(ml, mr, m, (float)mfs, TM_ALL, &mine)) { printf("{\"error\":\"play a little longer\"}\n"); return 1; }
    float bands[10];
    tm_match_eq(&want, &mine, amount, 12.f, bands);
    printf("{\"eq\":[");
    for (int j = 0; j < 10; j++) printf("%s%.1f", j ? "," : "", bands[j]);
    /* drive: flatness apart; a hint, the player turns the knob */
    float dd = want.flatness - mine.flatness;
    const char *gain = dd > 0.04f ? "more" : dd < -0.04f ? "less" : "same";
    printf("],\"gain\":\"%s\",\"echo\":%s,\"distance\":%.1f,\"song\":", gain,
           want.echo > 0.6f && mine.echo < 0.45f ? "\"add\"" : (want.echo < 0.4f && mine.echo > 0.65f ? "\"less\"" : "\"same\""),
           tm_distance(&want, &mine));
    json_tone(&want);
    printf(",\"me\":");
    json_tone(&mine);
    printf("}\n");
    return 0;
}

static int read_target(const char *path, TMTone *t) {
    static Print P[2];
    if (read_prints(path, P, 2) < 1) return -1;
    *t = P[0].t;
    return 0;
}

static float *read_f32(const char *path, long *frames) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    float *b = malloc(sz > 0 ? sz : 1);
    if (!b || fread(b, 1, sz, f) != (size_t)sz) { fclose(f); free(b); return NULL; }
    fclose(f);
    *frames = sz / 8;
    return b;
}

/* After the bands: move_hz, then the echo profile, when the line has them. */
static void tail_extras(const char *s, TMTone *t) {
    char *end; float v[1 + TM_AC]; int k = 0;
    while (k < 1 + TM_AC) { v[k] = strtof(s, &end); if (end == s) break; s = end; k++; }
    if (k >= 1) t->move_hz = v[0];
    if (k == 1 + TM_AC) { for (int i = 0; i < TM_AC; i++) t->ac[i] = v[1 + i]; t->has_ac = 1; }
}

static int parse_tone(const char *s, TMTone *t) {
    float v[8 + TM_BANDS]; int k = 0; char *end;
    while (k < 8 + TM_BANDS) { v[k] = strtof(s, &end); if (end == s) break; s = end; k++; }
    if (k < 8 + TM_BANDS) return -1;
    memset(t, 0, sizeof *t);
    t->flatness = v[0]; t->bright = v[1]; t->echo = v[2]; t->echo_ms = v[3]; t->room = v[4]; t->move = v[5];
    t->fill = v[6]; t->level = v[7];
    for (int b = 0; b < TM_BANDS; b++) t->ltas[b] = v[8 + b];
    tail_extras(s, t);
    return 0;
}

static int nearest(const char *target, const char *map, int k) {
    TMTone want;
    if (read_target(target, &want)) { printf("{\"error\":\"no target\"}\n"); return 1; }
    FILE *f = fopen(map, "r");
    if (!f) { printf("{\"error\":\"no tone map\"}\n"); return 1; }
    typedef struct { float d; long at; } Hit;
    Hit *hits = NULL; int nh = 0, cap = 0;
    static char line[8192];
    long at = ftell(f);
    while (fgets(line, sizeof line, f)) {
        char *bar = strstr(line, " | ");
        TMTone t;
        if (line[0] != '#' && bar && !parse_tone(bar + 3, &t)) {
            if (nh == cap) { cap = cap ? cap * 2 : 1024; hits = realloc(hits, sizeof(Hit) * cap); }
            hits[nh].d = tm_distance(&want, &t); hits[nh].at = at; nh++;
        }
        at = ftell(f);
    }
    for (int i = 0; i < nh && i < k; i++) {           /* k smallest, in order */
        int m = i;
        for (int j = i + 1; j < nh; j++) if (hits[j].d < hits[m].d) m = j;
        Hit t = hits[i]; hits[i] = hits[m]; hits[m] = t;
        fseek(f, hits[i].at, SEEK_SET);
        if (!fgets(line, sizeof line, f)) break;
        *strstr(line, " | ") = 0;
        printf("{\"d\":%.2f,\"chain\":%s}\n", hits[i].d, line);
    }
    fclose(f); free(hits);
    return 0;
}

static int tones(double seconds, int nf, char **files) {
    long seg = (long)(seconds * 48000);
    float *l = malloc(sizeof(float) * seg), *r = malloc(sizeof(float) * seg);
    for (int k = 0; k < nf; k++) {
        long n; float *b = read_f32(files[k], &n);
        if (!b) continue;
        for (long o = 0; o + seg <= n; o += seg) {
            int bad = 0;
            for (long i = 0; i < seg; i++) {
                l[i] = b[2 * (o + i)]; r[i] = b[2 * (o + i) + 1];
                if (!isfinite(l[i]) || !isfinite(r[i]) || fabsf(l[i]) > 8.f) bad = 1;
            }
            TMTone t;
            if (bad || tm_tone(l, r, seg, 48000.f, TM_ALL, &t)) { printf("bad\n"); continue; }
            printf("x | "); print_tone(stdout, &t); printf("\n");
        }
        free(b);
    }
    free(l); free(r);
    return 0;
}

static int score(const char *target, double seconds, int nf, char **files) {
    TMTone want;
    if (read_target(target, &want)) { printf("{\"error\":\"no target\"}\n"); return 1; }
    long seg = (long)(seconds * 48000);
    float *l = malloc(sizeof(float) * seg), *r = malloc(sizeof(float) * seg);
    for (int k = 0; k < nf; k++) {
        long n; float *b = read_f32(files[k], &n);
        if (!b) { printf("{\"error\":\"can't read %s\"}\n", files[k]); continue; }
        for (long o = 0; o + seg <= n; o += seg) {
            int bad = 0;
            for (long i = 0; i < seg; i++) {
                l[i] = b[2 * (o + i)]; r[i] = b[2 * (o + i) + 1];
                if (!isfinite(l[i]) || !isfinite(r[i]) || fabsf(l[i]) > 8.f) { bad = 1; l[i] = r[i] = 0; }
            }
            TMTone t;
            if (bad || tm_tone(l, r, seg, 48000.f, TM_ALL, &t)) { printf("{\"d\":999,\"bad\":1}\n"); continue; }
            printf("{\"d\":%.2f,\"tone\":", tm_distance(&want, &t));
            json_tone(&t);
            double e = 0; for (long i = 0; i < seg; i++) e += 0.5 * (l[i] * l[i] + r[i] * r[i]);
            printf(",\"level\":%.1f,\"rms\":%.1f}\n", t.level, 10.0 * log10(e / seg + 1e-20));
        }
        free(b);
    }
    free(l); free(r);
    return 0;
}

static int residual(const char *mixp, const char *dir, const char *out) {
    float *ml, *mr; int mfs;
    long nm = wav_read(mixp, &ml, &mr, &mfs);
    if (nm <= 0) { printf("{\"error\":\"can't read the mix\"}\n"); return 1; }
    static const char *names[] = { "target_0_drums.wav", "target_1_bass.wav", "target_3_vocals.wav", "target_5_piano.wav" };
    float *ol = NULL, *orr = NULL; long n = 0; int fs = 0;
    for (int k = 0; k < 4; k++) {
        char p[2048]; snprintf(p, sizeof p, "%s/%s", dir, names[k]);
        float *l, *r; int sfs;
        long ns = wav_read(p, &l, &r, &sfs);
        if (ns <= 0) { printf("{\"error\":\"no %s\"}\n", names[k]); return 1; }
        if (!ol) {
            /* the mix at the stems' rate (the model works at 44.1 kHz) */
            fs = sfs; n = ns;
            ol = malloc(sizeof(float) * n); orr = malloc(sizeof(float) * n);
            double ratio = mfs / (double)fs;
            for (long i = 0; i < n; i++) {
                double t = i * ratio; long j = (long)t; double f = t - j;
                if (j + 1 < nm) { ol[i] = (float)(ml[j] * (1 - f) + ml[j + 1] * f); orr[i] = (float)(mr[j] * (1 - f) + mr[j + 1] * f); }
                else ol[i] = orr[i] = 0;
            }
        }
        long m = ns < n ? ns : n;
        for (long i = 0; i < m; i++) { ol[i] -= l[i]; orr[i] -= r[i]; }
        free(l); free(r);
    }
    if (wav_write(out, ol, orr, n, fs)) { printf("{\"error\":\"can't write\"}\n"); return 1; }
    printf("{\"ok\":1}\n");
    return 0;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc >= 6 && !strcmp(argv[1], "rec") && !strcmp(argv[2], "along")) return rec(1, atof(argv[3]), argv[4], 0, argv[5]);
    if (argc >= 5 && !strcmp(argv[1], "rec")) return rec(!strcmp(argv[2], "song"), atof(argv[3]), argv[4], !strcmp(argv[2], "dry"), NULL);
    if (argc >= 4 && !strcmp(argv[1], "analyze")) return analyze(argv[2], argv[3], argc > 4 ? argv[4] : NULL);
    if (argc >= 7 && !strcmp(argv[1], "eq")) return eq(argv[2], atoi(argv[3]), atof(argv[4]), atof(argv[5]), argv[6], argc > 7 ? (float)atof(argv[7]) : 1.f);
    if (argc >= 7 && !strcmp(argv[1], "target")) {
        float *l, *r; int fs;
        long n = wav_read(argv[2], &l, &r, &fs);
        if (n <= 0) { printf("{\"error\":\"can't read the song\"}\n"); return 1; }
        long a = (long)(atof(argv[4]) * fs), b = (long)(atof(argv[5]) * fs);
        if (a < 0) a = 0;
        if (b > n || b <= a) b = n;
        TMTone t;
        if (tm_tone(l + a, r + a, b - a, (float)fs, atoi(argv[3]), &t)) { printf("{\"error\":\"no guitar in that part\"}\n"); return 1; }
        FILE *o = fopen(argv[6], "w");
        if (!o) return 1;
        fprintf(o, "target | "); print_tone(o, &t); fprintf(o, "\n"); fclose(o);
        printf("{\"ok\":1,\"tone\":"); json_tone(&t); printf("}\n");
        return 0;
    }
    if (argc >= 5 && !strcmp(argv[1], "score")) return score(argv[2], atof(argv[3]), argc - 4, argv + 4);
    if (argc >= 4 && !strcmp(argv[1], "tones")) return tones(atof(argv[2]), argc - 3, argv + 3);
    if (argc >= 5 && !strcmp(argv[1], "nearest")) return nearest(argv[2], argv[3], atoi(argv[4]));
    if (argc >= 4 && !strcmp(argv[1], "drytone")) {    /* a mono float32 take's tone, as a target line */
        long n; float *b = read_f32(argv[2], &n);
        if (!b) { printf("{\"error\":\"can't read\"}\n"); return 1; }
        n *= 2;                                         /* read_f32 counted stereo frames */
        TMTone t;
        if (tm_tone(b, b, n, 48000.f, TM_ALL, &t)) { printf("{\"error\":\"no guitar\"}\n"); return 1; }
        FILE *o = fopen(argv[3], "w");
        if (!o) return 1;
        fprintf(o, "dry | "); print_tone(o, &t); fprintf(o, "\n"); fclose(o);
        printf("{\"ok\":1}\n");
        return 0;
    }
    if (argc >= 7 && !strcmp(argv[1], "cut")) {
        float *l, *r; int fs;
        long n = wav_read(argv[2], &l, &r, &fs);
        if (n <= 0) { printf("{\"error\":\"can't read the guitar\"}\n"); return 1; }
        long a = (long)(atof(argv[3]) * fs), b = (long)(atof(argv[4]) * fs), len = (long)(atof(argv[5]) * fs);
        if (a < 0) a = 0;
        if (b > n || b <= a) b = n;
        if (b - a < len) { a = b - len; if (a < 0) a = 0; }
        /* the loudest window, in steps of a tenth of a second */
        long best = a; double be = -1, step = fs / 10;
        for (long o = a; o + len <= b; o += (long)step) {
            double e = 0; for (long i = o; i < o + len; i += 4) e += (double)l[i] * l[i];
            if (e > be) { be = e; best = o; }
        }
        if (best + len > n) len = n - best;
        FILE *o = fopen(argv[6], "wb");
        if (!o) return 1;
        /* to 48 kHz (the render host's rate), linear */
        double ratio = fs / 48000.0; long m = (long)(len / ratio); double e = 0;
        for (long i = 0; i < m; i++) {
            double x = best + i * ratio; long k = (long)x; double f = x - k;
            float v = (float)(l[k] * (1 - f) + (k + 1 < n ? l[k + 1] : l[k]) * f);
            fwrite(&v, 4, 1, o); e += v * v;
        }
        fclose(o);
        printf("{\"ok\":1,\"rms\":%.1f,\"from\":%.2f}\n", 10 * log10(e / (m ? m : 1) + 1e-20), best / (double)fs);
        return 0;
    }
    if (argc >= 5 && !strcmp(argv[1], "residual")) return residual(argv[2], argv[3], argv[4]);
    if (argc >= 4 && !strcmp(argv[1], "fix")) {
        TMTone want, got; long n;
        float *b = read_f32(argv[3], &n);
        if (read_target(argv[2], &want) || !b) { printf("{\"error\":\"can't read\"}\n"); return 1; }
        float *l = malloc(sizeof(float) * n), *r = malloc(sizeof(float) * n);
        for (long i = 0; i < n; i++) { l[i] = b[2 * i]; r[i] = b[2 * i + 1]; }
        if (tm_tone(l, r, n, 48000.f, TM_ALL, &got)) { printf("{\"error\":\"silent render\"}\n"); return 1; }
        float eq[10]; tm_match_eq(&want, &got, argc > 4 ? (float)atof(argv[4]) : 1.f, 12.f, eq);
        printf("{\"eq\":[");
        for (int j = 0; j < 10; j++) printf("%s%.1f", j ? "," : "", eq[j]);
        printf("],\"d\":%.2f}\n", tm_distance(&want, &got));
        return 0;
    }
    if (argc >= 4 && !strcmp(argv[1], "fingerprint")) {
        float *l, *r; int fs;
        long n = wav_read(argv[2], &l, &r, &fs);
        TMTone t;
        if (n <= 0 || tm_tone(l, r, n, (float)fs, TM_ALL, &t)) { fprintf(stderr, "can't read %s\n", argv[2]); return 1; }
        printf("%s | ", argv[3]); print_tone(stdout, &t); printf("\n");
        return 0;
    }
    fprintf(stderr, "usage: pso-tonematch rec song|me <s> <out.wav> | analyze <song.wav> <prints> [stem.wav] |\n"
                    "       eq <song.wav> <where> <from> <to> <me.wav> [amount] | fingerprint <render.wav> <name>\n");
    return 2;
}
