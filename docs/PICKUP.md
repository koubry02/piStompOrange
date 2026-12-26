# Pickup: your guitar's pickup, made to sound like another one

It is built into the input: tap a lane's input, switch Pickup on, pick what it should sound like (the In block on
that jack runs it, after hum and noise removal). The same engine is also a block (in our own plugin bundle,
`pso-routing.lv2`, `routing/pickup.h`). It takes the guitar as it comes in and
makes its pickup sound like another: a single coil, a hot single coil, a P90, a humbucker, a hot humbucker, an active
pickup, or an acoustic guitar. It goes first in the chain, before drives and amps, as a pickup would.

The idea is the one behind Blue Cat's Re-Guitar (a paid plugin, no Linux or LV2 version): undo the pickup you have,
put the one you want in its place. What it does better:

- **It finds your pickup by itself.** On Auto (the default) it listens while you play and works out your pickup within
  a few seconds, follows a pickup selector or a different guitar, and starts from what it knew after a preset change.
  Re-Guitar makes you pick your pickup from a list. You still can (Your pickup).
- **The real thing as reference.** The pickups are 338 measured pickups (UIUC Physics 406: inductance, resistance,
  self-capacitance, losses), the acoustic body is measured from 360 recordings of a real acoustic guitar.
- **Level matched**, so switching doesn't jump in volume; **no added delay**; **0.4% of a core**.
- **Free and open**, tested off the pedal (`scripts/pickup-test`).

## How it works

A magnetic pickup with its pots, cable and amp input is a resonant low-pass: a peak somewhere between 1.5 kHz (a hot
humbucker into a long cable) and 6 kHz (a single coil into a short one), then a steep roll-off. Most of what tells
pickups apart is that peak: how high, how sharp. The circuit model (`pickups.py`) fits each measured pickup with one
resonance to within 0.03 dB, so one filter (the ratio of the two resonances, as in circuit-inversion work such as
Giampiccolo, Bernardini and Sarti, "Virtualization of Guitar Pickups through Circuit Inversion") turns one pickup
into another exactly, for the electrical part.

What a filter can't change, it approximates:

- **Two coils or one.** A humbucker's two coils hear a wider stretch of string, so the shortest waves partly cancel:
  a gentle loss of top (-1 dB at 4 kHz, -3 dB at 8 kHz averaged over notes, measured in the string simulation).
  Going from a humbucker to a single coil puts it back, the other way takes it off.
- **Position** (Neck, Bridge): an EQ, rounder or tighter. Where a pickup sits changes which harmonics it hears
  note by note, which no fixed filter can follow.

Measured against the real thing (the same playing through the target pickup, in the simulation): a conversion lands
0.2 to 1.4 dB from it, where leaving the guitar as it is sits 1.5 to 6.4 dB away.

### Finding your pickup (Auto)

Guessing a pickup's peak from playing is hard: the strings' own spectrum is unknown and changes with every note.
Curve fitting failed (17% within a quarter octave). What works:

1. **Listen to the attacks.** In the first 40 ms after a pick attack, a plucked string's spectrum is predictable
   (about -6 dB an octave, whatever the note). The block gathers levels in thirds of an octave (630 Hz to 10 kHz)
   in those moments, and over all the playing.
2. **A small trained network.** Those two shapes go through a network (26 in, 32 hidden, 2 out: the peak and how
   sharp it is) trained on 12,000 simulated guitars: strings with inharmonicity and decay, pick and pickup positions,
   soft and hard picking, palm mutes, chords and single notes, through coils spread around the measured pickups
   (1.8 to 12 H, 120 to 1,300 pF of cable, tone and volume turned down), active pickups too, with hiss
   (`train.py`, writes `pickup_model.h`).
3. **Only when sure.** It estimates every half second of playing, takes the median of the last estimates, and turns
   the effect on only once enough attacks agree. Until then you hear your guitar as it is.

On guitars it never saw: half within 0.1 octave of the true peak, 88% within a quarter octave. On real recordings
(`eval_real.py`): a Stratocaster on all five selector positions (EGFxSet) and a Strat and an Ibanez on single coils
and humbuckers (IDMT-SMT-Guitar) come out in the order a guitarist expects: humbuckers darker than single coils, two
single coils together brighter than one. By sound alone an active pickup can't be told from a bright passive one,
so Auto names it by what it sounds like.

### Real pickups by name

Besides the six types, ten families of real pickups, from the UIUC pickup measurements (`uiuc_named.csv`: each family's
median inductance, resistance and unloaded resonance, and which measured pickups it comes from), through the same
circuit model with the pots and tone capacitor such guitars have (`named.py` writes `pickup_named.h`):

| Target | From | Loaded resonance |
|---|---|---|
| 50s single coil | 9 '57/'62 vintage reissue Strat pickups | 3.8 kHz, Q 1.35 |
| Tele bridge | 4 Tele bridge pickups (vintage, NoCaster, Texas Special); bridge position unless chosen | 3.1 kHz, Q 1.05 |
| Tele neck | 3 Tele neck pickups; neck position unless chosen | 3.6 kHz, Q 1.1 |
| Jazzmaster | 2 Jazzmaster reissue pickups (1 MOhm pots: the sharp peak) | 3.2 kHz, Q 2.5 |
| Noiseless single | 3 stacked noiseless Strat pickups (hum-cancelling) | 3.7 kHz, Q 1.1 |
| Mini humbucker | 4 Les Paul Deluxe minis | 3.4 kHz, Q 1.7 |
| PAF humbucker | 5 (late 50s PAF, a PAF copy, a '59 reissue) | 3.0 kHz, Q 1.55 |
| Firebird | 2 Firebird neck pickups | 4.1 kHz, Q 1.9 |
| Gretsch style | 2 Double Jet pickups | 3.0 kHz, Q 1.45 |
| Vintage P90 | 6 50s and 60s soapbar and dog-ear P90s | 2.4 kHz, Q 1.3 |

Their numbers come after the first seven targets, so saved presets keep their sound.

### A brightness guard

An electric string has little above 5 kHz but hiss and fret noise. However dark the guitar and bright the target, the
top is lifted at most 15 dB over the middle (12 for the acoustics): a high shelf takes off the rest. Measured on real
DI takes, the acoustic from a dark humbucker went from +28 dB at the top octave to +13.

### Acoustic

Turns the pickup into the one GuitarSet recorded with (its resonance, as Auto finds it on 30 of its takes: 5.7 kHz),
then adds an acoustic guitar's body as a microphone hears it against that same pickup. (The first version undid the
pickup to a flat one up to 11 kHz first, which counted the top twice: a harsh fizz.) The body:
GuitarSet recorded every take through a Neumann U-87 and a pickup at once, so the microphone against the pickup, over
360 takes, is the body: the air resonance at 100 Hz and the top at 200 Hz (both about +15 dB), a dip around 640 Hz,
peaks at 1.1, 1.8 and 2.3 kHz, and about +10 dB of top (`guitarset_body.txt`). A high-pass, ten peaking filters and a
shelf follow it to 0.5 dB (`fit_body.py`, writes `pickup_body.h`). Body sizes: a small body's air and top
resonances sit 22 % higher and 4 dB weaker, a jumbo's 12 % lower and 2.5 dB stronger. Piezo: no body (an under-saddle
piezo hears the strings, not the air), a low cut, the midrange bite at 1.4 kHz, thinner low mids. It changes the tone, not how the strings move: it
gets closer than pedals that ignore your pickup, short of a real acoustic.

## Controls

| Control | |
|---|---|
| Your pickup | Auto (finds it), or Single coil, Hot single coil, P90, Humbucker, Hot humbucker, Active |
| Sounds like | Single coil, Hot single coil, P90, Humbucker, Hot humbucker, Active, Acoustic; the ten real families above; Acoustic small body, Acoustic jumbo, Piezo |
| Position | As played, Neck, Bridge |
| Tone | the target pickup's tone pot (Acoustic: its top) |
| Mix | the converted sound against your guitar as it is |
| Level | after the block |

What Auto found goes back to the app (`found_hz`, `found_type`, `sure`): "Your pickup: sounds like a humbucker, its
peak is at 2.9 kHz".

## Files

| File | |
|---|---|
| `userpatches/.../routing/pickup.h` | the block (included by `pso-routing.c`) |
| `pickup_model.h` | the finder's network (`train.py`) |
| `pickup_body.h` | the acoustic body (`fit_body.py`) |
| `scripts/pickup-test/pickups.py` | the pickups as circuits, strings played through them |
| `scripts/pickup-test/test_pickup.py` | the checks (`--quick` in CI, on arm64) |
| `scripts/pickup-test/train.py` | trains the finder (a few minutes on 4 cores) |
| `scripts/pickup-test/eval_real.py` | the finder on real recordings (EGFxSet, IDMT-SMT-Guitar; not shipped) |
| `scripts/pickup-test/gset_body.py`, `fit_body.py` | the acoustic body from GuitarSet |

Sources: UIUC Physics 406 pickup measurements; Planet Z (pickup inductance); EGFxSet (CC BY 4.0); IDMT-SMT-Guitar
(CC BY-NC-ND 4.0, used for evaluation only); GuitarSet (CC BY 4.0, the body curve is derived from it).
