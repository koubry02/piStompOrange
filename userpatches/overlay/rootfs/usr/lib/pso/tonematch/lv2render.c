/* pso-lv2render, the offline LV2 host: runs a pedalboard plan (presetgen.plan; render.py for the preset renders,
 * tonebuild.py on the pedal for tone match) over a mono float32 input, writes stereo float32.
 * Usage: pso-lv2render in.f32 out.f32 plan [plan ...] */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <lv2/core/lv2.h>
#include <lv2/urid/urid.h>
#include <lv2/options/options.h>
#include <lv2/buf-size/buf-size.h>
#include <lv2/atom/atom.h>
#include <lv2/atom/util.h>
#include <lv2/atom/forge.h>
#include <lv2/worker/worker.h>
#include <lv2/state/state.h>
#include <lv2/log/log.h>
#include <lv2/time/time.h>
#include <lv2/parameters/parameters.h>

#define FS 48000.0
#define BLOCK 128
#define MAXP 64
#define MAXPORT 96
#define ATOMCAP 16384

static char *uris[4096]; static int nuris;
static LV2_URID map_uri(LV2_URID_Map_Handle h, const char *u) {
    (void)h;
    for (int i = 0; i < nuris; i++) if (!strcmp(uris[i], u)) return i + 1;
    uris[nuris] = strdup(u); return ++nuris;
}
static const char *unmap_uri(LV2_URID_Unmap_Handle h, LV2_URID u) { (void)h; return u && u <= (LV2_URID)nuris ? uris[u - 1] : NULL; }
static LV2_URID_Map mapf = { NULL, map_uri };
static LV2_URID_Unmap unmapf = { NULL, unmap_uri };

static int logv(LV2_Log_Handle h, LV2_URID t, const char *fmt, va_list ap) { (void)h; (void)t; vfprintf(stderr, fmt, ap); return 0; }
static int logp(LV2_Log_Handle h, LV2_URID t, const char *fmt, ...) { va_list ap; va_start(ap, fmt); int r = logv(h, t, fmt, ap); va_end(ap); return r; }
static LV2_Log_Log logf_ = { NULL, logp, logv };

static char *abs_path(LV2_State_Map_Path_Handle h, const char *p) { (void)h; return strdup(p); }
static char *make_path(LV2_State_Make_Path_Handle h, const char *p) { (void)h; char *s; if (asprintf(&s, "/tmp/%s", p) < 0) return NULL; return s; }
static void free_path(LV2_State_Free_Path_Handle h, char *p) { (void)h; free(p); }
static LV2_State_Map_Path mappath = { NULL, abs_path, abs_path };
static LV2_State_Make_Path makepath = { NULL, make_path };
static LV2_State_Free_Path freepath = { NULL, free_path };

typedef struct {
    char id[64]; void *lib; const LV2_Descriptor *d; LV2_Handle h;
    int ptype[MAXPORT];        /* 0 none, 1 ai, 2 ao, 3 ci, 4 co, 5 atom in, 6 atom out */
    float ctl[MAXPORT];
    float *audio[MAXPORT];
    uint8_t *atom[MAXPORT];
    const LV2_Worker_Interface *wi;
    char skey[256], sval[1024]; int has_state;
    /* pending worker responses */
    int nresp; uint32_t rsize[16]; uint8_t rdata[16][4096];
} Plug;

static Plug P[MAXP]; static int np;
static float zero[BLOCK], inbuf[BLOCK];
static float *play[2];

static Plug *find(const char *id) { for (int i = 0; i < np; i++) if (!strcmp(P[i].id, id)) return &P[i]; return NULL; }

static LV2_Worker_Status respond(LV2_Worker_Respond_Handle h, uint32_t size, const void *data) {
    Plug *p = h;
    if (p->nresp >= 16 || size > 4096) return LV2_WORKER_ERR_NO_SPACE;
    memcpy(p->rdata[p->nresp], data, size); p->rsize[p->nresp++] = size; return LV2_WORKER_SUCCESS;
}
static LV2_Worker_Status schedule(LV2_Worker_Schedule_Handle h, uint32_t size, const void *data) {
    Plug *p = h;
    if (!p->wi) return LV2_WORKER_ERR_UNKNOWN;
    return p->wi->work(p->h, respond, p, size, data);   /* synchronous: offline */
}
static void deliver(Plug *p) {
    for (int i = 0; i < p->nresp; i++) if (p->wi && p->wi->work_response) p->wi->work_response(p->h, p->rsize[i], p->rdata[i]);
    p->nresp = 0;
    if (p->wi && p->wi->end_run) p->wi->end_run(p->h);
}

static const void *retrieve(LV2_State_Handle h, uint32_t key, size_t *size, uint32_t *type, uint32_t *flags) {
    Plug *p = h;
    if (key != map_uri(NULL, p->skey)) return NULL;
    *size = strlen(p->sval) + 1; *type = map_uri(NULL, LV2_ATOM__Path); *flags = LV2_STATE_IS_POD | LV2_STATE_IS_PORTABLE;
    return p->sval;
}

static int run_plan(const char *plan, const char *inpath, FILE *fo);
int main(int argc, char **argv) {
    /* host in.f32 out.f32 plan [plan ...]: each plan in turn in one process, as presets change on the pedal */
    if (argc < 4) { fprintf(stderr, "usage: host in.f32 out.f32 plan [plan ...]\n"); return 2; }
    FILE *fo = fopen(argv[2], "wb");
    for (int k = 3; k < argc; k++) if (run_plan(argv[k], argv[1], fo)) return 1;
    fclose(fo);
    return 0;
}

/* PSO_DIRTY=1: the heap is left full of NaN bytes before each plan, so a plugin that reads memory it never set
 * shows it every time (in mod-host, after a few preset changes, the heap is like that by chance). */
static void dirty(void) {
    static size_t sizes[] = { 24, 64, 200, 1000, 4096, 20000, 70000, 300000, 1500000 };
    void *keep[4096]; int n = 0;
    for (int r = 0; r < 40; r++)
        for (unsigned i = 0; i < sizeof sizes / sizeof *sizes && n < 4096; i++) {
            void *b = malloc(sizes[i]);
            if (b) { memset(b, 0xFF, sizes[i]); keep[n++] = b; }
        }
    for (int i = 0; i < n; i++) free(keep[i]);
}

static int run_plan(const char *plan, const char *inpath, FILE *fo) {
    if (getenv("PSO_DIRTY")) dirty();
    np = 0;
    float fsr = FS; int32_t blk = BLOCK, seq = ATOMCAP;
    LV2_Options_Option opts[] = {
        { LV2_OPTIONS_INSTANCE, 0, map_uri(NULL, LV2_PARAMETERS__sampleRate), sizeof(float), map_uri(NULL, LV2_ATOM__Float), &fsr },
        { LV2_OPTIONS_INSTANCE, 0, map_uri(NULL, LV2_BUF_SIZE__minBlockLength), sizeof(int32_t), map_uri(NULL, LV2_ATOM__Int), &blk },
        { LV2_OPTIONS_INSTANCE, 0, map_uri(NULL, LV2_BUF_SIZE__maxBlockLength), sizeof(int32_t), map_uri(NULL, LV2_ATOM__Int), &blk },
        { LV2_OPTIONS_INSTANCE, 0, map_uri(NULL, LV2_BUF_SIZE__nominalBlockLength), sizeof(int32_t), map_uri(NULL, LV2_ATOM__Int), &blk },
        { LV2_OPTIONS_INSTANCE, 0, map_uri(NULL, LV2_BUF_SIZE__sequenceSize), sizeof(int32_t), map_uri(NULL, LV2_ATOM__Int), &seq },
        { LV2_OPTIONS_INSTANCE, 0, 0, 0, 0, NULL } };
    LV2_Feature f_map = { LV2_URID__map, &mapf }, f_unmap = { LV2_URID__unmap, &unmapf }, f_opt = { LV2_OPTIONS__options, opts },
        f_bnd = { LV2_BUF_SIZE__boundedBlockLength, NULL }, f_fix = { LV2_BUF_SIZE__fixedBlockLength, NULL },
        f_pow = { LV2_BUF_SIZE__powerOf2BlockLength, NULL }, f_log = { LV2_LOG__log, &logf_ },
        f_mp = { LV2_STATE__mapPath, &mappath }, f_mk = { LV2_STATE__makePath, &makepath }, f_fp = { LV2_STATE__freePath, &freepath };

    FILE *pf = fopen(plan, "r"); char line[4096];
    play[0] = zero; play[1] = zero;
    while (fgets(line, sizeof line, pf)) {
        line[strcspn(line, "\n")] = 0;
        char *t[8]; int nt = 0; for (char *s = strtok(line, "\t"); s && nt < 8; s = strtok(NULL, "\t")) t[nt++] = s;
        if (!nt) continue;
        if (!strcmp(t[0], "P")) {          /* P id bundle so uri */
            Plug *p = &P[np++]; memset(p, 0, sizeof *p); strncpy(p->id, t[1], 63);
            p->lib = dlopen(t[3], RTLD_NOW | RTLD_LOCAL);
            if (!p->lib) { fprintf(stderr, "dlopen %s: %s\n", t[3], dlerror()); return 1; }
            LV2_Descriptor_Function df = (LV2_Descriptor_Function)dlsym(p->lib, "lv2_descriptor");
            for (uint32_t i = 0; df && (p->d = df(i)); i++) if (!strcmp(p->d->URI, t[4])) break;
            if (!p->d) { fprintf(stderr, "no %s in %s\n", t[4], t[3]); return 1; }
            p->wi = NULL;
            static LV2_Worker_Schedule sch[MAXP]; sch[np - 1].handle = p; sch[np - 1].schedule_work = schedule;
            static LV2_Feature f_w[MAXP]; f_w[np - 1].URI = LV2_WORKER__schedule; f_w[np - 1].data = &sch[np - 1];
            static const LV2_Feature *feats[MAXP][16];
            const LV2_Feature *fl[] = { &f_map, &f_unmap, &f_opt, &f_bnd, &f_fix, &f_pow, &f_log, &f_w[np - 1], &f_mp, &f_mk, &f_fp, NULL };
            memcpy(feats[np - 1], fl, sizeof fl);
            char bundle[1024]; snprintf(bundle, sizeof bundle, "%s/", t[2]);
            p->h = p->d->instantiate(p->d, FS, bundle, feats[np - 1]);
            if (!p->h) { fprintf(stderr, "instantiate failed: %s\n", t[4]); return 1; }
            if (p->d->extension_data) p->wi = p->d->extension_data(LV2_WORKER__interface);
        } else if (!strcmp(t[0], "T")) {   /* T id index type */
            Plug *p = find(t[1]); int i = atoi(t[2]);
            p->ptype[i] = !strcmp(t[3], "ai") ? 1 : !strcmp(t[3], "ao") ? 2 : !strcmp(t[3], "ci") ? 3 : !strcmp(t[3], "co") ? 4
                        : !strcmp(t[3], "atomi") ? 5 : !strcmp(t[3], "atomo") ? 6 : 0;
            if (p->ptype[i] == 2) p->audio[i] = calloc(BLOCK, sizeof(float));
            if (p->ptype[i] >= 5) p->atom[i] = calloc(1, ATOMCAP);
        } else if (!strcmp(t[0], "V")) {   /* V id index value */
            find(t[1])->ctl[atoi(t[2])] = (float)atof(t[3]);
        } else if (!strcmp(t[0], "S")) {   /* S id key path */
            Plug *p = find(t[1]); strncpy(p->skey, t[2], 255); strncpy(p->sval, t[3], 1023); p->has_state = 1;
        } else if (!strcmp(t[0], "C")) {   /* C src srcport dst dstport */
            float *src = !strcmp(t[1], "capture_1") ? inbuf : find(t[1])->audio[atoi(t[2])];
            if (!strcmp(t[3], "playback")) play[atoi(t[4])] = src;
            else find(t[3])->audio[atoi(t[4])] = src;
        }
    }
    fclose(pf);
    LV2_URID a_seq = map_uri(NULL, LV2_ATOM__Sequence), a_chunk = map_uri(NULL, LV2_ATOM__Chunk);
    for (int k = 0; k < np; k++) {
        Plug *p = &P[k];
        for (int i = 0; i < MAXPORT; i++) {
            if (!p->ptype[i]) continue;
            if (p->ptype[i] == 1) { if (!p->audio[i]) p->audio[i] = zero; p->d->connect_port(p->h, i, p->audio[i]); }
            else if (p->ptype[i] == 2) p->d->connect_port(p->h, i, p->audio[i]);
            else if (p->ptype[i] <= 4) p->d->connect_port(p->h, i, &p->ctl[i]);
            else p->d->connect_port(p->h, i, p->atom[i]);
        }
        if (p->d->activate) p->d->activate(p->h);
        if (p->has_state) {
            const LV2_State_Interface *si = p->d->extension_data ? p->d->extension_data(LV2_STATE__interface) : NULL;
            if (!si) { fprintf(stderr, "%s: no state interface\n", p->id); return 1; }
            static LV2_Worker_Schedule sch2; sch2.handle = p; sch2.schedule_work = schedule;
            LV2_Feature fw = { LV2_WORKER__schedule, &sch2 };
            const LV2_Feature *sf[] = { &f_map, &f_mp, &f_mk, &f_fp, &fw, &f_log, NULL };
            LV2_State_Status st = si->restore(p->h, retrieve, p, 0, sf);
            fprintf(stderr, "%s: restore %s = %d\n", p->id, p->sval, st);
            deliver(p);
        }
    }
    FILE *fi = fopen(inpath, "rb");
    float out[BLOCK * 2]; size_t n; long blocks = 0;
    while ((n = fread(inbuf, sizeof(float), BLOCK, fi)) > 0) {
        if (n < BLOCK) memset(inbuf + n, 0, (BLOCK - n) * sizeof(float));
        for (int k = 0; k < np; k++) {
            Plug *p = &P[k];
            for (int i = 0; i < MAXPORT; i++) {
                if (p->ptype[i] == 5) {
                    LV2_Atom_Sequence *s = (LV2_Atom_Sequence *)p->atom[i];
                    s->atom.type = a_seq; s->atom.size = sizeof(LV2_Atom_Sequence_Body); s->body.unit = 0; s->body.pad = 0;
                } else if (p->ptype[i] == 6) {
                    LV2_Atom *a = (LV2_Atom *)p->atom[i]; a->type = a_chunk; a->size = ATOMCAP - sizeof(LV2_Atom);
                }
            }
            p->d->run(p->h, BLOCK);
            if (p->nresp || p->wi) deliver(p);
        }
        for (int i = 0; i < BLOCK; i++) { out[2 * i] = play[0][i]; out[2 * i + 1] = play[1][i]; }
        fwrite(out, sizeof(float), BLOCK * 2, fo); blocks++;
    }
    fclose(fi);
    for (int k = 0; k < np; k++) {           /* the preset goes, as mod-host removes it */
        if (P[k].d->deactivate) P[k].d->deactivate(P[k].h);
        P[k].d->cleanup(P[k].h);
        for (int i = 0; i < MAXPORT; i++) {
            if (P[k].ptype[i] == 2) free(P[k].audio[i]);
            if (P[k].ptype[i] >= 5) free(P[k].atom[i]);
        }
    }
    fprintf(stderr, "ran %ld blocks through %d plugins\n", blocks, np);
    np = 0;
    return 0;
}
