"""The guitar stem out of a song with HT-Demucs 6-stem (ONNX, MIT; the app runs the same model on the phone with
ONNX Runtime). The model takes 7.8 s windows of stereo 44.1 kHz; windows overlap by a quarter and are
cross-faded with a triangle (as Demucs does), so the joins don't show.
separate(x, fs) -> {name: stereo array at fs}"""
import numpy as np

SOURCES = ("drums", "bass", "other", "vocals", "guitar", "piano")
SEG = 343980
RATE = 44100


def _resample(x, a, b):
    if a == b:
        return x
    n = int(round(len(x) * b / a))
    t = np.arange(n) * (a / b)
    i = np.minimum(t.astype(int), len(x) - 2)
    f = (t - i)[:, None]
    return (x[i] * (1 - f) + x[i + 1] * f).astype(np.float32)


def separate(x, fs, model, overlap=0.25, progress=None):
    import onnxruntime as ort
    sess = model if not isinstance(model, str) else ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    y = _resample(np.asarray(x, np.float32), fs, RATE)
    n = len(y)
    step = int(SEG * (1 - overlap))
    w = np.concatenate([np.linspace(0, 1, SEG // 2, endpoint=False), np.linspace(1, 0, SEG - SEG // 2)]).astype(np.float32) + 1e-3
    out = np.zeros((6, n + SEG, 2), np.float32)
    wsum = np.zeros(n + SEG, np.float32)
    starts = list(range(0, max(n - SEG, 0) + step, step))
    for k, s in enumerate(starts):
        seg = np.zeros((SEG, 2), np.float32)
        piece = y[s:s + SEG]
        seg[:len(piece)] = piece
        stems = sess.run(None, {"mix": seg.T[None]})[0][0]          # (6, 2, SEG)
        out[:, s:s + SEG] += stems.transpose(0, 2, 1) * w[None, :, None]
        wsum[s:s + SEG] += w
        if progress:
            progress(k + 1, len(starts))
    out = out[:, :n] / wsum[:n][None, :, None]
    return {name: _resample(out[i], RATE, fs) for i, name in enumerate(SOURCES)}
