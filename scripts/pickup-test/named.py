#!/usr/bin/env python3
"""The Pickup block's named targets: families of real pickups measured at UIUC (Physics 406, Guitar_Bass_Pickup_Data.xls:
inductance at 1 kHz, DC resistance, the unloaded resonance and its Q; uiuc_named.csv holds each family's medians and
which pickups they come from), with the pots and tone capacitor such guitars have, through the circuit model
(pickups.py: a few metres of cable, a high-impedance input, volume and tone up), fitted with one resonance.
Writes pickup_named.h for routing/pickup.h; never edit that by hand.
   python3 scripts/pickup-test/named.py"""
import csv
import os

import pickups

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/routing/pickup_named.h")


def main():
    rows = list(csv.DictReader(open(os.path.join(HERE, "uiuc_named.csv"))))
    fits = []
    for r in rows:
        p = dict(L=float(r["L"]), R=float(r["R"]), f_unl=float(r["f_unl"]), q_unl=float(r["q_unl"]),
                 pot=float(r["pot"]), cap=float(r["cap"]))
        pickups.TYPES["_x"] = p
        f0, q, rms = pickups.fit2("_x")
        fits.append((r["name"], f0, q, int(r["hb"]), rms, r["n"]))
        print("%-18s loaded f0 %5.0f Hz  Q %.2f  (%s pickups; fit within %.2f dB)" % (r["name"], f0, q, r["n"], rms))
    with open(OUT, "w") as f:
        f.write("/* The Pickup block's named targets, from UIUC's pickup measurements (scripts/pickup-test/named.py,\n"
                " * uiuc_named.csv): each family's loaded resonance and whether it hums-cancels with two coils.\n"
                " * Never edit by hand. */\n")
        f.write("#define PK_NAMED %d\n" % len(fits))
        f.write("static const float PK_NAMED_F0[PK_NAMED] = { %s };\n" % ", ".join("%.0f" % x[1] for x in fits))
        f.write("static const float PK_NAMED_Q[PK_NAMED] = { %s };\n" % ", ".join("%.2ff" % x[2] for x in fits))
        f.write("static const int PK_NAMED_HB[PK_NAMED] = { %s };\n" % ", ".join(str(x[3]) for x in fits))
        f.write("/* %s */\n" % ", ".join(x[0] for x in fits))


if __name__ == "__main__":
    main()
