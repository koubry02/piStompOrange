/* Today's band tempo (jam/analysis.h) on a recording, as "start when I play" uses it: armed at 0, the tempo found
 * from the first seconds, then followed note by note. Prints the band's beats as it would play them.
 *   old_eval <fs>  < mono float32 >  "lock <t> <bpm>" then "beat <t>" lines */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/analysis.h"

int main(int argc, char **argv) {
    float fs = argc > 1 ? atof(argv[1]) : 48000;
    static Analysis A;
    an_init(&A, fs);
    float hop[AN_HOP];
    double next = -1;
    while (fread(hop, sizeof(float), AN_HOP, stdin) == AN_HOP) {
        an_hop(&A, hop);
        if (!A.locked && A.t > 2.5) {
            if (an_find_tempo(&A, 0)) printf("lock %.4f %.2f\n", A.t, 60.0 / A.period);
        }
        if (A.locked) {
            /* the band's beats: the next one predicted from the current phase, played when its time comes */
            double nb = A.beat_t; while (nb < A.t) nb += A.period;
            if (next < 0) next = nb;
            while (next <= A.t + AN_HOP / fs) { printf("beat %.4f\n", next); next = nb > next + 0.5 * A.period ? nb : next + A.period; }
        }
    }
    return 0;
}
