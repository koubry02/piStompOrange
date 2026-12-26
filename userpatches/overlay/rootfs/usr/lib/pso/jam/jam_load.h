/*
 * Jam: loading styles (styles.txt) and drum kits (WAV files), on the control side (never in the audio thread).
 *
 * Kits: a kit is a folder and a map from our drum names to its files, softest to hardest (kits.txt). Every file is
 * read (PCM 16/24/32 or float, mono or stereo, any rate: linear resampling to the JACK rate), at most JAM_LAYERS
 * layers per drum (taken evenly from what the kit has), cymbal and tom tails cut at 2.5 s with a fade, so a kit
 * with many big samples still fits the board's memory.
 */
#ifndef PSO_JAM_LOAD_H
#define PSO_JAM_LOAD_H
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "jam.h"

static int jl_drum(const char *name) {
    for (int d = 0; d < DR_N; d++) if (!strcmp(name, DRUM_NAMES[d])) return d;
    return -1;
}

static float jl_vel(char c) {
    switch (c) {
    case 'X': return 1.0f; case 'x': return 0.78f; case 'o': return 0.55f; case 'g': return 0.32f;
    case '?': return -0.5f;
    }
    return 0.f;
}

static int jl_bass_voice(const char *s) {
    for (int i = 0; i < BV_N; i++) if (!strcasecmp(s, BASS_NAMES[i])) return i;
    return BV_FINGER;
}

/* styles.txt into styles[] (up to max); kit names resolved against kit_names. Returns how many. */
static int jl_styles(const char *path, JamStyle *styles, int max, char kit_names[][48], int nkits) {
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    char line[1024];
    int n = -1;
    JamPart *P = NULL;
    while (fgets(line, sizeof line, f)) {
        char *s = line;
        while (*s == ' ' || *s == '\t') s++;
        s[strcspn(s, "\r\n")] = 0;
        if (!*s || *s == '#') continue;
        if (!strncmp(s, "style ", 6)) {
            if (n + 1 >= max) break;
            n++;
            memset(&styles[n], 0, sizeof styles[n]);
            snprintf(styles[n].name, sizeof styles[n].name, "%s", s + 6);
            styles[n].per_beat = 4; styles[n].beats = 4; styles[n].bpm = 100; styles[n].bass_len = 0.8f; styles[n].groove = -1;
            P = NULL;
            continue;
        }
        if (n < 0) continue;
        JamStyle *S = &styles[n];
        if (!strncmp(s, "bpm ", 4)) {
            char *t = strtok(s, " ");
            while (t) {
                char *v = strtok(NULL, " ");
                if (!v) break;
                if (!strcmp(t, "bpm")) S->bpm = strtof(v, NULL);
                else if (!strcmp(t, "beats")) S->beats = atoi(v);
                else if (!strcmp(t, "steps")) S->per_beat = atoi(v);
                else if (!strcmp(t, "swing")) S->swing = strtof(v, NULL);
                t = strtok(NULL, " ");
            }
            continue;
        }
        if (!strncmp(s, "groove ", 7)) { S->groove = drummer_group(s + 7); continue; }
        if (!strncmp(s, "bass ", 5) && strstr(s, " kit ")) {
            char voice[32] = {0}, kit[48] = {0}; float hold = 0.8f;
            char *k = strstr(s, " kit "), *h = strstr(s, " hold ");
            sscanf(s + 5, "%31s", voice);
            if (k) { const char *e = h ? h : s + strlen(s); size_t len = e - (k + 5); if (len > 47) len = 47; memcpy(kit, k + 5, len); kit[len] = 0; }
            if (h) hold = strtof(h + 6, NULL);
            S->bass_voice = jl_bass_voice(voice);
            S->bass_len = hold;
            S->kit = 0;
            for (int i = 0; i < nkits; i++) if (!strcasecmp(kit, kit_names[i])) S->kit = i;
            continue;
        }
        if (!strncmp(s, "part ", 5)) {
            const char *p = s + 5;
            if (!strcmp(p, "A")) P = &S->a;
            else if (!strcmp(p, "B")) P = &S->b;
            else if (!strcmp(p, "intro")) P = &S->intro;
            else if (!strcmp(p, "ending")) P = &S->ending;
            else if (!strncmp(p, "fill", 4) && S->nfill < JAM_FILLS) {
                S->fill_b[S->nfill] = strstr(p, "up") != NULL;
                P = &S->fill[S->nfill++];
            } else P = NULL;
            if (P) memset(P, 0, sizeof *P);
            continue;
        }
        if (!P) continue;
        char name[16] = {0}, grid[512] = {0};
        if (sscanf(s, "%15s %511[^\n]", name, grid) != 2) continue;
        int step = 0;
        int d = jl_drum(name);
        for (char *g = grid; *g && step < JAM_MAX_STEPS; g++) {
            if (*g == '|' || *g == ' ') continue;
            if (!strcmp(name, "bass")) { P->bass[step] = *g; P->has_bass = 1; }
            else if (d >= 0) P->hit[d][step] = jl_vel(*g);
            step++;
        }
        if (step > P->steps) P->steps = step;
    }
    fclose(f);
    return n + 1;
}

/* A WAV file, resampled to fs; tails past max_sec faded out and cut. */
static int jl_wav(const char *path, float fs, float max_sec, JamSample *out) {
    memset(out, 0, sizeof *out);
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    char id[4]; uint32_t sz;
    uint16_t fmt = 0, ch = 0, bits = 0; uint32_t rate = 0;
    if (fread(id, 1, 4, f) != 4 || memcmp(id, "RIFF", 4) || fread(&sz, 4, 1, f) != 1 || fread(id, 1, 4, f) != 4) { fclose(f); return -1; }
    long data_at = -1; uint32_t data_len = 0;
    while (fread(id, 1, 4, f) == 4 && fread(&sz, 4, 1, f) == 1) {
        if (!memcmp(id, "fmt ", 4)) {
            unsigned char b[40] = {0}; size_t got = fread(b, 1, sz < 40 ? sz : 40, f);
            if (sz > 40) fseek(f, sz - 40, SEEK_CUR);
            if (got < 16) break;
            memcpy(&fmt, b, 2); memcpy(&ch, b + 2, 2); memcpy(&rate, b + 4, 4); memcpy(&bits, b + 14, 2);
            if (fmt == 0xFFFE && got >= 26) memcpy(&fmt, b + 24, 2);
            if (sz & 1) fseek(f, 1, SEEK_CUR);
        } else if (!memcmp(id, "data", 4)) { data_at = ftell(f); data_len = sz; break; }
        else fseek(f, sz + (sz & 1), SEEK_CUR);
    }
    if (data_at < 0 || !ch || !rate || (fmt != 1 && fmt != 3) || (bits != 8 && bits != 16 && bits != 24 && bits != 32) || (fmt == 3 && bits != 32)) { fclose(f); return -1; }
    uint32_t bpf = ch * bits / 8, frames_in = data_len / bpf;
    unsigned char *raw = malloc((size_t)frames_in * bpf + 4);
    if (!raw) { fclose(f); return -1; }
    frames_in = (uint32_t)fread(raw, bpf, frames_in, f);
    fclose(f);
    double ratio = rate / (double)fs;
    uint32_t frames = (uint32_t)(frames_in / ratio);
    uint32_t cap = (uint32_t)(max_sec * fs);
    if (frames > cap) frames = cap;
    int st = ch >= 2;
    float *d = malloc((size_t)frames * (st ? 2 : 1) * sizeof(float));
    if (!d) { free(raw); return -1; }
    for (uint32_t i = 0; i < frames; i++) {
        double x = i * ratio; uint32_t a = (uint32_t)x; double fr = x - a;
        uint32_t b2 = a + 1 < frames_in ? a + 1 : a;
        for (int c = 0; c < (st ? 2 : 1); c++) {
            float va = 0, vb = 0;
            for (int pass = 0; pass < 2; pass++) {
                unsigned char *p = raw + (size_t)(pass ? b2 : a) * bpf + c * bits / 8;
                float v;
                if (fmt == 3) { float t; memcpy(&t, p, 4); v = isfinite(t) ? (t > 4.f ? 4.f : t < -4.f ? -4.f : t) : 0.f; }
                else if (bits == 8) v = (p[0] - 128) / 128.f;
                else if (bits == 16) { int16_t t; memcpy(&t, p, 2); v = t / 32768.f; }
                else if (bits == 24) { int32_t t = (int32_t)(((uint32_t)p[0] << 8) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 24)); v = t / 2147483648.f; }
                else { int32_t t; memcpy(&t, p, 4); v = t / 2147483648.f; }
                if (pass) vb = v; else va = v;
            }
            d[(size_t)i * (st ? 2 : 1) + c] = (float)(va + (vb - va) * fr);
        }
    }
    free(raw);
    /* a cut tail fades out over its last 100 ms */
    if (frames == cap) {
        uint32_t fl = (uint32_t)(0.1f * fs);
        for (uint32_t i = 0; i < fl && i < frames; i++) {
            float g = (float)i / fl;
            uint32_t k = frames - 1 - i;
            if (st) { d[2 * k] *= g; d[2 * k + 1] *= g; } else d[k] *= g;
        }
    }
    /* kept as 16-bit: half the memory (the kits are 16-bit files), the same sound */
    size_t ns = (size_t)frames * (st ? 2 : 1);
    int16_t *q = malloc(ns * sizeof(int16_t));
    if (!q) { free(d); return -1; }
    for (size_t i = 0; i < ns; i++) { float v = d[i] * 32767.f; q[i] = (int16_t)(v > 32767.f ? 32767 : v < -32768.f ? -32768 : lrintf(v)); }
    free(d);
    out->data = q; out->len = frames; out->stereo = st;
    return 0;
}

/* kits.txt: "kit <name> | <folder> [| mixed]" then "<drum> <file>, <file>, ..." (softest first). Lists the kits' names. */
static int jl_kit_names(const char *path, char names[][48], int max) {
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    char line[2048]; int n = 0;
    while (fgets(line, sizeof line, f) && n < max) {
        if (strncmp(line, "kit ", 4)) continue;
        char *s = line + 4, *bar = strchr(s, '|');
        if (!bar) continue;
        *bar = 0;
        while (*s == ' ') s++;
        char *e = bar - 1; while (e > s && *e == ' ') *e-- = 0;
        snprintf(names[n++], 48, "%.47s", s);
    }
    fclose(f);
    return n;
}

static void jl_free_kit(JamKit *k) {
    if (!k) return;
    for (int d = 0; d < DR_N; d++) for (int l = 0; l < JAM_LAYERS; l++) free(k->layer[d][l].data);
    free(k);
}

/* Load one kit by index (kits.txt line "kit <name> | <folder>"); root: where kit folders live. */
static JamKit *jl_kit(const char *path, int index, const char *root, float fs) {
    FILE *f = fopen(path, "r");
    if (!f) return NULL;
    char line[4096], folder[512] = {0};
    int k = -1;
    JamKit *kit = NULL;
    while (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "kit ", 4)) {
            k++;
            if (kit) break;
            if (k != index) continue;
            kit = calloc(1, sizeof *kit);
            if (!kit) break;
            char *bar = strchr(line, '|');
            if (!bar) { free(kit); kit = NULL; break; }
            *bar = 0;
            char *nm = line + 4; while (*nm == ' ') nm++;
            char *e = bar - 1; while (e > nm && *e == ' ') *e-- = 0;
            snprintf(kit->name, sizeof kit->name, "%.47s", nm);
            char *fo = bar + 1; while (*fo == ' ') fo++;
            /* "| mixed": the hits are stereo, placed and balanced already (no pan or level of the band's own) */
            char *bar2 = strchr(fo, '|');
            if (bar2) {
                *bar2 = 0;
                if (strstr(bar2 + 1, "mixed")) kit->mixed = 1;
                char *e2 = bar2 - 1; while (e2 > fo && *e2 == ' ') *e2-- = 0;
            }
            snprintf(folder, sizeof folder, "%s/%s", root, fo);
            continue;
        }
        if (!kit || line[0] == '#' || !line[0]) continue;
        char name[16]; int off = 0;
        if (sscanf(line, "%15s %n", name, &off) != 1) continue;
        int d = jl_drum(name);
        if (d < 0) continue;
        /* the files, softest first; at most JAM_LAYERS, taken evenly */
        char *files[64]; int nf = 0;
        for (char *t = strtok(line + off, ","); t && nf < 64; t = strtok(NULL, ",")) {
            while (*t == ' ') t++;
            char *e = t + strlen(t) - 1; while (e > t && *e == ' ') *e-- = 0;
            if (*t) files[nf++] = t;
        }
        int take = nf < JAM_LAYERS ? nf : JAM_LAYERS;
        float max_sec = (d == DR_CRASH || d == DR_CRASH2 || d == DR_RIDE || d == DR_BELL || d == DR_HHO) ? 2.5f : 1.5f;
        for (int i = 0; i < take; i++) {
            int src = take == 1 ? nf - 1 : (int)((double)i * (nf - 1) / (take - 1) + 0.5);
            char p[1024]; snprintf(p, sizeof p, "%s/%s", folder, files[src]);
            if (jl_wav(p, fs, max_sec, &kit->layer[d][kit->nlayer[d]]) == 0) kit->nlayer[d]++;
        }
    }
    fclose(f);
    return kit;
}

/* The recorded bass: <folder>/bass.txt (install_bass.py) and its samples, resampled to fs. NULL when not there. */
static JamBassKit *jl_bass_kit(const char *folder, float fs) {
    char path[1024];
    snprintf(path, sizeof path, "%s/bass.txt", folder);
    FILE *f = fopen(path, "r");
    if (!f) return NULL;
    JamBassKit *K = calloc(1, sizeof *K);
    if (!K) { fclose(f); return NULL; }
    char line[512];
    while (fgets(line, sizeof line, f)) {
        int key, lo, hi, dyn, take; char file[256]; float cents = 0;
        if (sscanf(line, "key %d %d %d", &key, &lo, &hi) == 3 && K->nzone < BK_ZONES) {
            K->key[K->nzone] = key; K->lo[K->nzone] = lo; K->hi[K->nzone] = hi; K->nzone++;
        } else if (sscanf(line, "note %d %d %d %255s %f", &key, &dyn, &take, file, &cents) >= 4 && dyn >= 0 && dyn < 3) {
            int z = -1;
            for (int i = 0; i < K->nzone; i++) if (K->key[i] == key) z = i;
            if (z < 0 || K->ntake[z][dyn] >= 3) continue;
            snprintf(path, sizeof path, "%s/%s", folder, file);
            if (jl_wav(path, fs, 3.0f, &K->note[z][dyn][K->ntake[z][dyn]]) == 0 && !K->note[z][dyn][K->ntake[z][dyn]].stereo) {
                K->cents[z][dyn][K->ntake[z][dyn]] = cents;
                K->ntake[z][dyn]++;
            }
        } else if (sscanf(line, "mute %255s", file) == 1 && K->nmute < 4) {
            snprintf(path, sizeof path, "%s/%s", folder, file);
            if (jl_wav(path, fs, 1.0f, &K->mute[K->nmute]) == 0 && !K->mute[K->nmute].stereo) K->nmute++;
        }
    }
    fclose(f);
    int notes = 0;
    for (int i = 0; i < K->nzone; i++) for (int d = 0; d < 3; d++) notes += K->ntake[i][d];
    if (!notes) { free(K); return NULL; }
    return K;
}
#endif
