/* pso-meter: signal levels for piStompOrange.
 * JACK client with one input per interface input (fed by system:capture_N) and one per interface
 * output (fed by whatever feeds system:playback_N, so it reads exactly what reaches that jack).
 * The realtime callback only keeps the peak and counts clipped samples; every 50 ms the normal
 * thread prints one JSON line and every second it follows changed connections:
 *   {"in":[-12.3,-90.0],"out":[-8.1,-8.0],"inclip":[0,0],"outclip":[0,0]}
 * Levels are peak dBFS (floor -90). clip counts samples at or above -0.1 dBFS since the last line.
 */
#include <jack/jack.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAXP 8
#define CLIP 0.9886f  /* -0.1 dBFS */

typedef struct { jack_port_t *port; volatile float peak; volatile int clip; } meter_t;
static meter_t ins[MAXP], outs[MAXP];
static int n_in, n_out;
static volatile int running = 1;

static void measure(meter_t *m, jack_nframes_t n) {
	const float *b = jack_port_get_buffer(m->port, n);
	float pk = m->peak;
	int clip = 0;
	for (jack_nframes_t i = 0; i < n; i++) {
		float a = fabsf(b[i]);
		if (a > pk) pk = a;
		if (a >= CLIP) clip++;
	}
	m->peak = pk;
	m->clip += clip;
}

static int process(jack_nframes_t n, void *arg) {
	(void)arg;
	for (int i = 0; i < n_in; i++) measure(&ins[i], n);
	for (int i = 0; i < n_out; i++) measure(&outs[i], n);
	return 0;
}

static void stop(int s) { (void)s; running = 0; }
static void shutdown_cb(void *arg) { (void)arg; running = 0; }

static float take_db(meter_t *m, int *clip) {
	float pk = m->peak;
	m->peak = 0.0f;  /* a peak that lands between these two lines shows in the next one */
	*clip = m->clip;
	m->clip = 0;
	float db = pk > 0.0f ? 20.0f * log10f(pk) : -90.0f;
	return db < -90.0f ? -90.0f : db;
}

static int listed(const char **list, const char *name) {
	for (int i = 0; list && list[i]; i++) if (!strcmp(list[i], name)) return 1;
	return 0;
}

/* Output meter k listens to every port that feeds system:playback_k (except itself). */
static void follow(jack_client_t *c, const char **playback) {
	for (int k = 0; k < n_out; k++) {
		jack_port_t *pb = jack_port_by_name(c, playback[k]);
		const char **src = pb ? jack_port_get_all_connections(c, pb) : NULL;
		const char **mine = jack_port_get_all_connections(c, outs[k].port);
		const char *me = jack_port_name(outs[k].port);
		for (int i = 0; src && src[i]; i++)
			if (!listed(mine, src[i])) jack_connect(c, src[i], me);
		for (int i = 0; mine && mine[i]; i++)
			if (!listed(src, mine[i])) jack_disconnect(c, mine[i], me);
		if (src) jack_free(src);
		if (mine) jack_free(mine);
	}
}

static void print_list(const char *key, meter_t *m, int n, int first) {
	int clips[MAXP];
	printf("%s\"%s\":[", first ? "" : ",", key);
	for (int i = 0; i < n; i++) printf("%s%.1f", i ? "," : "", take_db(&m[i], &clips[i]));
	printf("],\"%sclip\":[", key);
	for (int i = 0; i < n; i++) printf("%s%d", i ? "," : "", clips[i]);
	printf("]");
}

int main(void) {
	signal(SIGTERM, stop); signal(SIGINT, stop); signal(SIGPIPE, stop);
	jack_client_t *c = jack_client_open("pso-meter", JackNoStartServer, NULL);
	if (!c) { fprintf(stderr, "pso-meter: no JACK\n"); return 1; }
	const char **capture = jack_get_ports(c, "^system:capture_", JACK_DEFAULT_AUDIO_TYPE, JackPortIsPhysical | JackPortIsOutput);
	const char **playback = jack_get_ports(c, "^system:playback_", JACK_DEFAULT_AUDIO_TYPE, JackPortIsPhysical | JackPortIsInput);
	char name[32];
	for (n_in = 0; capture && capture[n_in] && n_in < MAXP; n_in++) {
		snprintf(name, sizeof name, "in_%d", n_in + 1);
		ins[n_in].port = jack_port_register(c, name, JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
	}
	for (n_out = 0; playback && playback[n_out] && n_out < MAXP; n_out++) {
		snprintf(name, sizeof name, "out_%d", n_out + 1);
		outs[n_out].port = jack_port_register(c, name, JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
	}
	jack_set_process_callback(c, process, NULL);
	jack_on_shutdown(c, shutdown_cb, NULL);
	if (jack_activate(c)) return 1;
	for (int i = 0; i < n_in; i++) jack_connect(c, capture[i], jack_port_name(ins[i].port));
	follow(c, playback);
	for (int tick = 1; running; tick++) {
		usleep(50000);
		printf("{");
		print_list("in", ins, n_in, 1);
		print_list("out", outs, n_out, 0);
		printf("}\n");
		fflush(stdout);
		if (tick % 20 == 0) follow(c, playback);
	}
	jack_client_close(c);
	if (capture) jack_free(capture);
	if (playback) jack_free(playback);
	return 0;
}
