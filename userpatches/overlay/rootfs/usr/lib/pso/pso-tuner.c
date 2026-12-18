/* pso-tuner: chromatic tuner input for piStompOrange.
 * JACK client on system:capture_1. The realtime callback only copies samples into a
 * ring buffer; pitch detection (YIN on a 2x decimated signal) runs in the normal thread,
 * so the audio graph never waits on analysis. Prints one JSON line per hop:
 *   {"hz":110.02,"db":-23.4,"conf":0.91}
 */
#include <jack/jack.h>
#include <jack/ringbuffer.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define DECIM 2
#define WIN 2048          /* decimated samples per analysis window (~85 ms) */
#define HOP 1024
static jack_port_t *in_port;
static jack_ringbuffer_t *rb;
static volatile int running = 1;

static int process(jack_nframes_t n, void *arg) {
	(void)arg;
	float *buf = jack_port_get_buffer(in_port, n);
	size_t bytes = n * sizeof(float);
	if (jack_ringbuffer_write_space(rb) >= bytes) jack_ringbuffer_write(rb, (const char *)buf, bytes);
	return 0;
}

static void stop(int s) { (void)s; running = 0; }
static void shutdown_cb(void *arg) { (void)arg; running = 0; }

/* YIN pitch: returns Hz or 0, and confidence (1 - d') */
static float yin(const float *x, int n, float sr, float *conf) {
	int tmin = (int)(sr / 1400.0f), tmax = (int)(sr / 28.0f);
	if (tmax > n / 2) tmax = n / 2;
	static float d[WIN];
	float run = 0.0f;
	d[0] = 1.0f;
	int best = -1;
	for (int tau = 1; tau < tmax; tau++) {
		float s = 0.0f;
		for (int i = 0; i < n / 2; i++) { float df = x[i] - x[i + tau]; s += df * df; }
		run += s;
		d[tau] = run > 0 ? s * tau / run : 1.0f;
		if (tau >= tmin && best < 0 && tau > 2 && d[tau] < 0.15f) {
			while (tau + 1 < tmax) {  /* walk to the local minimum */
				float s2 = 0.0f;
				for (int i = 0; i < n / 2; i++) { float df = x[i] - x[i + tau + 1]; s2 += df * df; }
				float r2 = run + s2;
				float d2 = r2 > 0 ? s2 * (tau + 1) / r2 : 1.0f;
				if (d2 >= d[tau]) break;
				tau++; run = r2; d[tau] = d2;
			}
			best = tau;
			break;
		}
	}
	if (best < 0) { *conf = 0.0f; return 0.0f; }
	float t = (float)best;
	if (best > 1 && best + 1 < tmax) {
		float s0 = d[best - 1], s1 = d[best], s2;
		float acc = 0.0f;  /* d[best+1] was not computed in all paths: recompute */
		for (int i = 0; i < n / 2; i++) { float df = x[i] - x[i + best + 1]; acc += df * df; }
		s2 = acc * (best + 1) / (run + acc);
		float den = 2.0f * (2.0f * s1 - s2 - s0);
		if (fabsf(den) > 1e-9f) t += (s2 - s0) / den;
	}
	*conf = 1.0f - d[best];
	return sr / t;
}

int main(void) {
	signal(SIGTERM, stop); signal(SIGINT, stop); signal(SIGPIPE, stop);
	jack_client_t *c = jack_client_open("pso-tuner", JackNoStartServer, NULL);
	if (!c) { fprintf(stderr, "pso-tuner: no JACK\n"); return 1; }
	in_port = jack_port_register(c, "in", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
	rb = jack_ringbuffer_create(1 << 18);
	jack_set_process_callback(c, process, NULL);
	jack_on_shutdown(c, shutdown_cb, NULL);
	if (jack_activate(c)) return 1;
	jack_connect(c, "system:capture_1", "pso-tuner:in");
	float sr = (float)jack_get_sample_rate(c) / DECIM;
	static float win[WIN];
	int filled = 0;
	float chunk[DECIM];
	while (running) {
		while (running && jack_ringbuffer_read_space(rb) >= sizeof(chunk)) {
			jack_ringbuffer_read(rb, (char *)chunk, sizeof(chunk));
			win[filled++] = (chunk[0] + chunk[1]) * 0.5f;
			if (filled == WIN) {
				double e = 0; for (int i = 0; i < WIN; i++) e += win[i] * win[i];
				float db = 10.0f * log10f((float)(e / WIN) + 1e-12f);
				float conf = 0.0f, hz = db > -60.0f ? yin(win, WIN, sr, &conf) : 0.0f;
				printf("{\"hz\":%.3f,\"db\":%.1f,\"conf\":%.2f}\n", hz, db, conf);
				fflush(stdout);
				memmove(win, win + HOP, (WIN - HOP) * sizeof(float));
				filled = WIN - HOP;
			}
		}
		usleep(5000);
	}
	jack_client_close(c);
	return 0;
}
