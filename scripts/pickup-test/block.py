"""The Pickup block (pso-routing.c, built here) through its own LV2 entry points, for the tests and checks."""
import ctypes as C
import os
import subprocess
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/routing/pso-routing.c")
FS = 48000


class Desc(C.Structure):
    pass


Desc._fields_ = [("URI", C.c_char_p),
                 ("instantiate", C.CFUNCTYPE(C.c_void_p, C.POINTER(Desc), C.c_double, C.c_char_p, C.c_void_p)),
                 ("connect_port", C.CFUNCTYPE(None, C.c_void_p, C.c_uint32, C.c_void_p)),
                 ("activate", C.c_void_p),
                 ("run", C.CFUNCTYPE(None, C.c_void_p, C.c_uint32)),
                 ("deactivate", C.c_void_p),
                 ("cleanup", C.CFUNCTYPE(None, C.c_void_p)),
                 ("extension_data", C.c_void_p)]

so = os.path.join(tempfile.mkdtemp(), "pso-routing.so")
subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", "-o", so, SRC, "-lm"], check=True)
lib = C.CDLL(so)
lib.lv2_descriptor.restype = C.POINTER(Desc)
D = lib.lv2_descriptor(4).contents
assert D.URI.endswith(b"#pickup"), D.URI

PORTS = {"source": 2, "target": 3, "position": 4, "tone": 5, "mix": 6, "level": 7, "found_hz": 8, "found_type": 9,
         "sure": 10}
SOURCES = ["auto", "single", "hot single", "p90", "humbucker", "hot humbucker", "active"]
TARGETS = ["single", "hot single", "p90", "humbucker", "hot humbucker", "active", "acoustic", "50s single", "tele bridge",
           "tele neck", "jazzmaster", "noiseless", "mini humbucker", "paf", "firebird", "gretsch", "vintage p90",
           "acoustic small", "acoustic jumbo", "piezo"]


class Block:
    def __init__(self, fresh=True, source="auto", target="single", position=0, tone=1.0, mix=1.0, level=0.0):
        if fresh:
            lib.pso_pickup_forget()
        self.h = D.instantiate(C.pointer(D), FS, b"", None)
        self.c = {k: C.c_float(0.0) for k in PORTS}
        self.set(source=source, target=target, position=position, tone=tone, mix=mix, level=level)
        for k, i in PORTS.items():
            D.connect_port(self.h, i, C.byref(self.c[k]))
        self.inb = (C.c_float * 256)()
        self.outb = (C.c_float * 256)()
        D.connect_port(self.h, 0, self.inb)
        D.connect_port(self.h, 1, self.outb)

    def set(self, **kw):
        for k, v in kw.items():
            if k == "source":
                v = SOURCES.index(v)
            if k == "target":
                v = TARGETS.index(v)
            self.c[k].value = float(v)

    def run(self, x, block=128):
        x = np.asarray(x, dtype=np.float32)
        y = np.zeros_like(x)
        for i in range(0, len(x), block):
            n = min(block, len(x) - i)
            C.memmove(self.inb, x[i:i + n].ctypes.data, n * 4)
            D.run(self.h, n)
            y[i:i + n] = np.frombuffer(self.outb, dtype=np.float32, count=n)
        return y

    def get(self, k):
        return self.c[k].value

    def close(self):
        D.cleanup(self.h)


