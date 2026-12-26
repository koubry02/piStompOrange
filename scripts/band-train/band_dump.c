/* What the beat network hears, per 10 ms frame, from jam/beat.h's own analysis (bt_features): 48 log bands and the
 * onset strength, before the network's scaling. 49 float32 per frame on stdout.
 *   band_dump <fs> < mono float32
 * Build: gcc -O2 -I<dir with a beatnet_model.h> band_dump.c -lm */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/beat.h"
int main(int argc, char **argv) {
    static BeatTrack B; bt_init(&B, argc > 1 ? atof(argv[1]) : 48000);
    float hop[BT_HOP];
    while (fread(hop, sizeof(float), BT_HOP, stdin) == BT_HOP) {
        bt_hop(&B, hop);
        fwrite(B.feat, sizeof B.feat, 1, stdout);
    }
    return 0;
}
