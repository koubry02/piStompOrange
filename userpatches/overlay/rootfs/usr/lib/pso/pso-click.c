/*
 * pso-click: metronome for piStompOrange.
 *
 * A JACK client that plays a click on system:playback_1/2, mixed with the guitar.
 * The agent starts it when the metronome is switched on and sends one command per line on stdin:
 *   bpm 120        tempo (20..300); the beat phase is kept, so tap tempo doesn't restart the bar
 *   vol 0.5        level, 0..1
 *   beats 4        beats per bar (1..12); the first beat is accented
 *   accent 1       accent the first beat (0/1)
 *   sound click    click | beep | stick
 * The realtime callback only reads values set by the reader thread and copies precomputed samples.
 */
#include <jack/jack.h>
#include <math.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAXLEN 9600 /* 200 ms at 48 kHz */

static jack_client_t *client;
static jack_port_t *out_l, *out_r;
static float snd[3][2][MAXLEN]; /* sound x (normal, accent) */
static int snd_len[3];
static _Atomic float bpm = 120.0f, vol = 0.5f;
static _Atomic int beats = 4, accent = 1, sound = 0;
static double phase = 0.0; /* samples since the last beat */
static long beat = 0;
static int play_pos = -1, play_acc = 0, play_snd = 0;

static void build(float rate) {
    for (int s = 0; s < 3; s++) {
        int len = (int)(rate * (s == 1 ? 0.07f : 0.035f));
        if (len > MAXLEN) len = MAXLEN;
        snd_len[s] = len;
        for (int a = 0; a < 2; a++) {
            unsigned seed = 12345u;
            float f = s == 0 ? (a ? 2400.f : 1500.f) : s == 1 ? (a ? 1760.f : 880.f) : (a ? 1.0f : 0.7f);
            for (int i = 0; i < len; i++) {
                float t = i / rate, env, v;
                if (s == 0) { env = expf(-t * 140.f); v = sinf(2.f * (float)M_PI * f * t); }
                else if (s == 1) { env = (i < len - 48) ? 1.f : (len - i) / 48.f; v = sinf(2.f * (float)M_PI * f * t) > 0 ? 0.5f : -0.5f; }
                else { seed = seed * 1664525u + 1013904223u; env = expf(-t * 220.f) * f; v = ((seed >> 9) / 4194304.f) - 1.f; }
                snd[s][a][i] = (a ? 0.6f : 0.4f) * env * v; /* the bar's first beat stands out */
            }
        }
    }
}

static int process(jack_nframes_t n, void *arg) {
    (void)arg;
    float *l = jack_port_get_buffer(out_l, n), *r = jack_port_get_buffer(out_r, n);
    float rate = (float)jack_get_sample_rate(client);
    double period = rate * 60.0 / atomic_load(&bpm);
    float v = atomic_load(&vol);
    for (jack_nframes_t i = 0; i < n; i++) {
        if (phase >= period) {
            phase -= period;
            if (phase >= period) phase = 0.0; /* first beat, or a big tempo drop */
            int b = atomic_load(&beats);
            play_acc = atomic_load(&accent) && (beat % (b < 1 ? 1 : b)) == 0;
            play_snd = atomic_load(&sound);
            play_pos = 0;
            beat++;
        }
        float x = 0.f;
        if (play_pos >= 0) {
            x = snd[play_snd][play_acc][play_pos] * v;
            if (++play_pos >= snd_len[play_snd]) play_pos = -1;
        }
        l[i] = x; r[i] = x;
        phase += 1.0;
    }
    return 0;
}

int main(void) {
    client = jack_client_open("pso-click", JackNoStartServer, NULL);
    if (!client) { fprintf(stderr, "pso-click: no JACK server\n"); return 1; }
    out_l = jack_port_register(client, "out_1", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    out_r = jack_port_register(client, "out_2", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    build((float)jack_get_sample_rate(client));
    phase = 1e12; /* first beat right away */
    jack_set_process_callback(client, process, NULL);
    if (jack_activate(client)) { fprintf(stderr, "pso-click: cannot activate\n"); return 1; }
    jack_connect(client, "pso-click:out_1", "system:playback_1");
    jack_connect(client, "pso-click:out_2", "system:playback_2");
    setvbuf(stdout, NULL, _IOLBF, 0);
    char line[128];
    while (fgets(line, sizeof line, stdin)) {
        char key[16] = {0}, val[32] = {0};
        if (sscanf(line, "%15s %31s", key, val) != 2) continue;
        if (!strcmp(key, "bpm")) { float b = strtof(val, NULL); if (b >= 20 && b <= 300) atomic_store(&bpm, b); }
        else if (!strcmp(key, "vol")) { float x = strtof(val, NULL); atomic_store(&vol, x < 0 ? 0 : x > 1 ? 1 : x); }
        else if (!strcmp(key, "beats")) { int b = atoi(val); atomic_store(&beats, b < 1 ? 1 : b > 12 ? 12 : b); }
        else if (!strcmp(key, "accent")) atomic_store(&accent, atoi(val) != 0);
        else if (!strcmp(key, "sound")) atomic_store(&sound, !strcmp(val, "beep") ? 1 : !strcmp(val, "stick") ? 2 : 0);
    }
    jack_client_close(client); /* stdin closed: the agent stopped us */
    return 0;
}
