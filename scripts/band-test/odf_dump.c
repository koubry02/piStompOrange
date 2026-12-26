/* Note-start features of jam/beat.h for a recording, per 10 ms frame (5 floats): onset strength (all bands, as the
 * tracker uses it), bass rise (40-250 Hz), treble rise (2-8 kHz), chord change (cosine distance of the pitch
 * classes against half a second ago), loudness. */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/beat.h"
int main(int argc, char **argv) {
    static BeatTrack B; bt_init(&B, argc > 1 ? atof(argv[1]) : 48000);
    float hop[BT_HOP], prev[BT_BANDS] = {0};
    static float chist[64][12]; long nfr = 0;
    while (fread(hop, sizeof(float), BT_HOP, stdin) == BT_HOP) {
        memcpy(prev, B.band_prev, sizeof prev);
        bt_hop(&B, hop);
        const float *cur = B.band_prev;
        float lo = 0, hi = 0, ch[12] = {0}, e = 0;
        for (int k = 0; k < BT_BANDS; k++) {
            float f = 40.f * powf(2.f, k / 12.f), d = cur[k] - prev[k];
            if (d > 0 && f < 250) lo += d;
            if (d > 0 && f > 2000 && f < 8000) hi += d;
            if (f > 80 && f < 2000) ch[k % 12] += cur[k];   /* band k is a semitone above 40 Hz: pitch class by k */
        }
        for (int i = 0; i < 12; i++) e += ch[i] * ch[i];
        memcpy(chist[nfr % 64], ch, sizeof ch);
        float dist = 0;
        if (nfr >= 50) {
            float *o = chist[(nfr - 50) % 64]; double a = 0, b2 = 0, c = 0;
            for (int i = 0; i < 12; i++) { a += ch[i] * o[i]; b2 += o[i] * o[i]; c += ch[i] * ch[i]; }
            dist = (float)(1 - a / (sqrt(b2 * c) + 1e-9));
        }
        nfr++;
        double rms = 0; for (int i = 0; i < BT_HOP; i++) rms += hop[i] * hop[i];
        float v[5] = { B.odf[(B.nf - 1) % BT_LEN], lo, hi, dist, (float)sqrt(rms / BT_HOP) };
        fwrite(v, sizeof v, 1, stdout);
    }
    return 0;
}
