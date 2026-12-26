/*
 * Jam: the chord's notes as a small network hears them ("deep chroma"): the log-frequency spectrum of this hop and
 * the two before (analysis.h) through two layers of 256, to 12 outputs, one per pitch class. Trained on GuitarSet's
 * played notes (every string, accompaniment and solo takes), each take also as other guitars through the pedal's
 * Pickup block, with every key shift (scripts/band-train/chord_train.py prep --pickups 2, then train with CN_H=256;
 * the weights in chordnet_model.h are generated). About 125 000 multiply-adds a hop (every 43 ms), off the audio
 * thread: about a millisecond on the A53.
 */
#ifndef PSO_JAM_CHORDNET_H
#define PSO_JAM_CHORDNET_H
#include <math.h>
#include "chordnet_model.h"

/* in: CN_IN values (this hop's spectrum, then the hop before, ...); out: 12 values summing to 1 */
static inline void cn_run(const float *in, float *out) {
    float h1[CN_H], h2[CN_H];
    for (int j = 0; j < CN_H; j++) {
        float s = CN_B0[j]; const float *w = CN_W0 + j * CN_IN;
        for (int i = 0; i < CN_IN; i++) s += w[i] * in[i];
        h1[j] = s > 0 ? s : 0;
    }
    for (int j = 0; j < CN_H; j++) {
        float s = CN_B1[j]; const float *w = CN_W1 + j * CN_H;
        for (int i = 0; i < CN_H; i++) s += w[i] * h1[i];
        h2[j] = s > 0 ? s : 0;
    }
    float sum = 0;
    for (int j = 0; j < CN_OUT; j++) {
        float s = CN_B2[j]; const float *w = CN_W2 + j * CN_H;
        for (int i = 0; i < CN_H; i++) s += w[i] * h2[i];
        out[j] = 1.f / (1.f + expf(-s));
        sum += out[j];
    }
    for (int j = 0; j < CN_OUT; j++) out[j] = sum > 0 ? out[j] / sum : 0;
}
#endif
