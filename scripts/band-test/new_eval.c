/* The new band tempo (jam/beat.h with the beat network) on a recording, as "listen, then come in" uses it: armed at 0.
 *   new_eval <fs> [style bpm]  < mono float32 >  "lock <t> <bpm>", "beat <t>", "tempo <bpm>" lines
 * style bpm: the tempo of the style the player picked (the tracker's preference); none: no style
 * Build with -I pointing at a beatnet_model.h (the repository's, or a freshly trained one). */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/beat.h"

int main(int argc, char **argv) {
    float fs = argc > 1 ? atof(argv[1]) : 48000;
    static BeatTrack B;
    bt_init(&B, fs);
    if (argc > 2) B.prior_bpm = atof(argv[2]);
    float hop[BT_HOP];
    int was = 0;
    while (fread(hop, sizeof(float), BT_HOP, stdin) == BT_HOP) {
        bt_hop(&B, hop);
        double t;
        while (bt_step(&B, 0.05, &t, 2.0, 10.0)) printf("beat %.4f\n", t);
        if (B.locked && !was) { printf("lock %.4f %.2f\n", B.lock_t, B.bpm0); was = 1; }
    }
    if (B.locked) printf("tempo %.2f\n", 60.0 / B.period);
    return 0;
}
