/* The band's chord (jam/follow.h's chord vote) on a recording: the analysis reads a chord every hop (analysis.h); the
 * band decides each half beat from what it heard (jam/chordvote.h). Every hop: "c <t> <root> <qual> <solo>".
 *   chord_new <fs> [switch cost] [low notes weight] [early switch margin]   (build with -I to a beatnet_model.h) */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/analysis.h"
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/beat.h"
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/chordvote.h"
int main(int argc, char **argv) {
    float fs = argc > 1 ? atof(argv[1]) : 48000;
    static Analysis A; static BeatTrack B; ChordVote V;
    an_init(&A, fs); bt_init(&B, fs); cv_init(&V);
    if (argc > 2) V.cost = atof(argv[2]);
    if (argc > 3) V.w_bass = atof(argv[3]);
    if (argc > 4) V.margin = atof(argv[4]);
    double next = 0.25;
    float buf[AN_HOP], hop[BT_HOP]; int n = 0, solo = 0;
    while (fread(hop, sizeof(float), BT_HOP, stdin) == BT_HOP) {
        bt_hop(&B, hop); double bt;
        while (bt_step(&B, 0.0, &bt, 2.0, 10.0)) {}
        for (int i = 0; i < BT_HOP; i++) {
            buf[n++] = hop[i];
            if (n < AN_HOP) continue;
            n = 0; an_hop(&A, buf);
            if (!solo && A.solo_for > 1.0f) solo = 1; else if (solo && A.chords_for > 0.6f) solo = 0;
            cv_hear(&V, &A, solo);
            double step = B.locked ? B.period / 2 : 0.25;
            if (A.t >= next) { cv_beat(&V, &A); next += step; if (next < A.t) next = A.t + step; }
            int r, q;                                   /* what the band plays: decided, or clearly changing (cv_peek) */
            cv_peek(&V, &A, (float)(1.0 - (next - A.t) / step), &r, &q);
            printf("c %.3f %d %d %d\n", A.t, r, q, solo);
        }
    }
    return 0;
}
