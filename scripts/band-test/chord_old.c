/* Today's chord reading (jam/analysis.h) on a recording: every hop, "c <t> <root> <qual> <solo>" (root -1: none;
 * qual 0 major, 1 minor, 2 power, 3 seventh; solo 1 when it hears single notes, as follow.h takes it).
 *   chord_old <fs> < mono float32 */
#include <stdio.h>
#include <stdlib.h>
#include "../../userpatches/overlay/rootfs/usr/lib/pso/jam/analysis.h"
int main(int argc, char **argv) {
    static Analysis A;
    an_init(&A, argc > 1 ? atof(argv[1]) : 48000);
    float hop[AN_HOP];
    int solo = 0;
    while (fread(hop, sizeof(float), AN_HOP, stdin) == AN_HOP) {
        an_hop(&A, hop);
        if (!solo && A.solo_for > 1.0f) solo = 1; else if (solo && A.chords_for > 0.6f) solo = 0;
        printf("c %.3f %d %d %d\n", A.t, A.root, A.qual, solo);
    }
    return 0;
}
