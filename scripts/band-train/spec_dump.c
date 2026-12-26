/* The chord network's input as the pedal computes it (jam/analysis.h): mono float32 at <fs> on stdin; for every
 * analysis hop, float32 records of [time, rms, AN_NB spectrum values] on stdout. For chord_train.py.
 *   gcc -O2 -o spec_dump spec_dump.c -lm */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/analysis.h"
int main(int argc, char **argv) {
    float fs = argc > 1 ? atof(argv[1]) : 48000;
    static Analysis A;
    an_init(&A, fs);
    float hop[AN_HOP], rec[2 + AN_NB];
    while (fread(hop, sizeof(float), AN_HOP, stdin) == AN_HOP) {
        an_hop(&A, hop);
        rec[0] = (float)A.t; rec[1] = A.rms;
        for (int i = 0; i < AN_NB; i++) rec[2 + i] = A.spec[0][i];
        fwrite(rec, sizeof(float), 2 + AN_NB, stdout);
    }
    return 0;
}
