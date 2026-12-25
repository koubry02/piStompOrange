// NAM speed and output check, for comparing builds: runs a model over a fixed 20 s guitar-like signal in
// 128-sample blocks (the pedal's JACK period), best of 5 passes, and writes the output so two builds can be
// compared sample for sample.  Usage: bench <model.nam> <quality scale> <out.f32>
#include <NeuralAudio/NeuralModel.h>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace NeuralAudio;

int main(int argc, char **argv) {
    if (argc < 4) { std::fprintf(stderr, "usage: bench model.nam quality out.f32\n"); return 2; }
    const int fs = 48000, block = 128, n = 20 * fs;
    std::vector<float> in(n), out(n);
    unsigned s = 12345;
    for (int i = 0; i < n; i++) {                 // plucked notes every 0.5 s, with a little noise
        double t = (i % (fs / 2)) / (double)fs, f = 82.41 * (1 + (i / (fs / 2)) % 5);
        double v = 0;
        for (int k = 1; k < 12; k++) v += std::sin(2 * M_PI * f * k * t + k) / k * std::exp(-t * 3 * (1 + k / 4.0));
        s = s * 1664525u + 1013904223u;
        in[i] = (float)(0.25 * v + 1e-4 * ((s >> 8) / 16777216.0 - 0.5));
    }
    NeuralModelLoader loader;
    loader.SetDefaultMaxAudioBufferSize(block);
    loader.SetDefaultQualityScaleFactor((float)std::atof(argv[2]));
    NeuralModel *m = loader.CreateFromFile(argv[1]);
    if (!m) { std::fprintf(stderr, "cannot load %s\n", argv[1]); return 1; }
    m->Prewarm();
    double best = 1e9;
    for (int pass = 0; pass < 5; pass++) {
        auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < n; i += block) m->Process(&in[i], &out[i], block);
        double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        if (sec < best) best = sec;
        if (pass == 0) { FILE *f = std::fopen(argv[3], "wb"); std::fwrite(out.data(), 4, n, f); std::fclose(f); }
    }
    std::printf("%.4f s for 20 s of audio: %.1fx real time, %.1f%% of a core (static %d, mode %d)\n", best, 20.0 / best,
                best / 20.0 * 100, (int)m->IsStatic(), (int)m->GetLoadMode());
    return 0;
}
