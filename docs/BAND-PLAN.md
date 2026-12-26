# The band, next version: plan

Status: step 1 (the beat, listen then come in, half and double time, a rest is not a stop) built on 26 Dec 2026;
results below. Step 3's chords (steadier) and step 5's bass (a modelled bass that plays with dynamics and with the
kick) built the same day. Steps 2 and 4 not started. The current band is described in docs/JAM.md.

## Step 1 results (26 Dec 2026)

Tempo on real takes never trained on, deciding live (the band comes in after about 5 s), scored by
`scripts/band-test/eval_tempo.py` running the pedal's own C code (`band-test/new_eval.c`):

| Takes | Old band | New band, style picked | New band, no style |
|---|---|---|---|
| IDMT-SMT-Guitar, 2 electric guitars DI, 8 genres (250) | 68.8 % | **76.0 %** | 68.0 % |
| GuitarSet, 6 players, acoustic pickup, comp and solo (360) | 44.7 % | **66.7 %** | |
| All (610) | 54.6 % | **70.5 %** | |

Acc1 (within 4 % of the marked tempo). Counting half or double time as right (Acc2): IDMT 89.2 % (old 89.2 %).
Beat F-measure: IDMT 0.527 (old 0.553), GuitarSet 0.448 (old 0.386). Weakest: reggae and ska (the guitar's off-beat
chops: 50 %, though 97 % at half or double), GuitarSet jazz (51 %) and solos (59 %). For scale, Beat This!
(ISMIR 2024, the strongest offline tracker, the whole recording at once) gets 70.7 % on the same 610 takes.

Following, measured again the same day (the tempo the band plays at the end of each take, not only as it comes in):
the first version picked the right tempo as it came in (78.5 %) and then drifted away from it while playing (70.5 %),
pushed by every strum off the beat. Now the tempo moves only slowly (2 % of each beat's error, within 3 %), the beat's
place is pulled gently (20 %), and every two seconds the band looks again at the last few seconds for where the beat
is, moving when two looks in a row say it is a beat-fraction off (a drummer who notices). Chosen on GuitarSet players
0 to 2; on all 610 takes: tempo right 78.9 % (IDMT 83.2 %, 97.2 % counting half or double time; GuitarSet 75.8 %),
beat F 0.488. Letting the re-check change the tempo too was worse (65.4 %): it is off.
Fills: once the progression is known, only on the last bar of the player's phrase (eight bars, or the progression
if longer); not knowing it while following, none.

How it was kept honest: training used real playing only (867 Free Music Archive songs with the guitar split out by
Demucs and their beats marked by Beat This! on the full mix, and GuitarSet players 3 to 5); the decoder's settings
were chosen on GuitarSet players 0 to 2, never trained on; IDMT was used for nothing but this final score. The 95 %
asked for is not reached: the misses are mostly the tempo chosen in the first seconds from guitar alone. Half time
and Double time on the Band page fix a wrong beat level in one press; picking the style tells the band roughly how
fast to expect (that is the 8-point gain on IDMT).

Chords (step 3, first part), scored by `scripts/band-test/eval_chords.py` (the band's chord against the marked one,
every 43 ms, from a quarter second after each change; GuitarSet chosen for tuning, IDMT unseen):

| Takes | Root right, old | new | Changes a minute, old | new | marked |
|---|---|---|---|---|---|
| GuitarSet comp (180) | 73.7 % | 73.9 % | 98 | 46 | 22 |
| IDMT (250) | 77.8 % | 69.7 % | 70 | 42 | 40 |

The new chord is decided each half beat (all the notes heard in it, low notes towards the root) and changing costs
something (a causal HMM): half the jumping, as steady as the music on IDMT; the price is IDMT's quick changes
(every 1.5 s), which the band now takes up to half a beat later. Tried and dropped: waiting a fixed time before
taking a chord, or voting once a beat (both lost 10 to 20 points); chord shapes learned from GuitarSet (no better
than the written ones on players it hadn't heard).

Genre detection (step 2) was tried and not shipped: a linear model over what the band hears while it listens (the
tempo, where notes fall in the beat, notes per beat, distortion, chord colours, notes at once), trained on GuitarSet
and 867 Free Music Archive guitar parts with their genre tags, was right on 19 % of IDMT's takes (seven kinds: about
chance) and 28 % on GuitarSet players left out. The guitar alone, this way, doesn't tell the genres apart, and the
guitars split out of songs don't sound like DI playing. The style stays the player's choice (it also tells the band
roughly how fast to expect).

What did not help, measured: a learned tempo ranker over comb candidates (overfits: 50.8 % leaving a dataset out);
the network's own beat output in the comb (worse than plain onsets when deciding early); a stronger tempo-head
weight in training (70 % against 74 % on the held-out players).

## What players found on the board (v0.2.72)

- Tempo from your playing: flaky, or doesn't work.
- Chords: too sensitive and flaky; during a solo the band takes the notes as chords.
- The band can't start by itself (only when you play).
- Solo detection: poor.
- Bass: robotic (sounds like the soundfont it is), no dynamics.
- Drums: good for now.

The goal: a mostly automatic band that listens first, then comes in, holds the song, and sounds like players.

## Why tempo fails today

Beat trackers are trained on full songs with drums. On solo instruments they guess the tempo right far less
often: a 2025 study found a standard model right on 61% of solo-guitar takes, and a model trained on solo instruments
improved guitar tempo accuracy by 38.6%. The typical mistake on guitar is the right beats at the
wrong level (half or double time, when you strum eighths). So: a tracker trained on solo guitar, several tempo guesses
kept alive, and genre priors to pick the level.

## The plan, in order

1. **Listen, then come in; tempo; auto stop.**
   - You just play; the band listens 2 to 4 bars, counts in on hi-hat, enters on the next 1. Start now also works
     (button or footswitch). It starts only once it is sure.
   - Tempo locks after about two bars of agreement, then follows you gently (a few percent), so it never wobbles.
   - Auto stop (an option): tells a rest from a stop (a bar or more of silence, or a last chord left ringing). Ending:
     a fill into a final hit, a tight cut on the next 1, a fade, or off (keeps going until End).
2. **Genre detection.** In the same listening window: tempo and swing, chord types (power chords, sevenths, open
   chords, upbeat chops), strumming density, palm mutes, distortion, and the preset's amp and gain. Picks the style
   before the band comes in; one tap changes it. No style jumps mid-song.
3. **Chords and solos.**
   - Chords read once per beat, changing only on a beat (preferably the bar line), with a minimum length and a key.
     The low notes count most.
   - The progression is learned (its 2, 4 or 8-bar cycle) and becomes the band's chart. A new chord is taken only
     when it repeats or is clear.
   - A solo (one clear pitch at a time, bends, higher, faster) freezes the harmony: the band plays the chart under you
     and lifts a little, then comes back down.
4. **More patterns.** Per style: intro, verse A and B, pre-chorus, chorus, bridge, breakdown, half time, double time,
   fills of 1, 2 and 4 beats, endings. More feels and meters (shuffle amounts, 6/8, 3/4, 5/4 and 7/8 as options) and
   more styles. Bass parts to match.
5. **The bass sound (MODO BASS direction).** A modelled string instead of the soundfont: finger, pick, slap and
   muted plucks, finger and fret noise, fret buzz, slides; P and J pickups from the Pickup block's models; a DI and a
   NAM bass amp.

Drums stay as they are for now.

## How it works

### One listener network

One small causal network (a dilated TCN, about 150k to 300k parameters, 8-bit, hand-written NEON C on its own core)
listens at about 100 frames a second (log spectrum, onset strength, chroma with the bass band apart) and gives, from
one body: beat and downbeat; chord root and quality (major, minor, 7, maj7, m7, sus, power chord, dim, no chord); key;
chords against single notes; an embedding for the genre classifier. One cost, and tempo, chords and solo state never
disagree. It is trained to predict beats about 40 ms ahead (shifted labels, as in Beat This! Live), so the band lands
on your beat despite the pedal's delay.

### Around it

- **Tempo**: a bar-pointer particle filter (the BeatNet approach). Particles are guesses of tempo, beat position and
  meter; half and double time survive together until the evidence, the genre's tempo range and your strum subdivision
  decide.
- **Chords**: an HMM over beats with key-weighted transitions, changes only on beats, a minimum length, and "no
  chord" while single notes play.
- **Progression**: a self-similarity matrix of beat-synchronous chroma finds the cycle.
- **Solo state**: the network's output plus measured cues (one clear pitch, bends, register, note rate), with a bar
  of hysteresis each way.
- **Genre**: a small classifier on the listening window (the embedding, tempo, swing ratio, syncopation, chord-type
  mix, attack, palm-mute rate, distortion, the preset's amp and gain).

### The band plays one bar ahead

It plans the next bar during the current one, so nothing it generates adds delay.

- **Drums**: the drummer model, later retrained on E-GMD (444 hours of real drummers), told the style, the song part,
  the energy, the phrase position and fill requests; feel from learned timing and velocity (the GrooVAE idea).
- **Bass**: a small transformer trained on real basslines with velocities and articulations (Slakh, Lakh MIDI,
  Guitar Pro bass tabs). Told the current and next chord (from the chart), the bar's kick pattern, the style, the
  part and the energy. Outputs notes, velocity, articulation (ghost, slide, muted, slap) and timing. Guard rails:
  chord tones on strong beats, approach notes into the next chord, a bass register.
- **Song form**: energy (loudness, note density) and phrase position choose verse, chorus, breakdown, fills. Your hard
  hits get a crash with you.

### The bass sound

A digital waveguide string (delay loop, loss filter, stiffness, nonlinear fret buzz), a pluck shape per technique,
finger and fret noises. Its settings are fitted automatically to IDMT-SMT-Bass recordings (gradient descent on the
model until each string's decay and spectrum match, the DDSP approach).

## Training data

- **Real, labelled guitar**:
  - GuitarSet: beats, chords and style for 360 takes, CC BY 4.0.
  - IDMT-SMT-Guitar dataset 4: electric and acoustic in 8 genres with chords and tempo, CC BY-NC-ND 4.0, for
    evaluation only.
  - IDMT-SMT-Chords.
- **Synthetic, unlimited, exactly labelled**: guitar parts from Guitar Pro tabs and Lakh MIDI. They're rendered through
  the string simulator from the Pickup work (scripts/pickup-test/pickups.py), then NAM amp captures, cabs and effects.
  Millions of bars with exact beats, chords and genre: swing, palm mutes, bends, tempo drift, clean to metal.
- **Teacher to student**: a large offline model labels unlabelled real guitar (guitar stems from multitrack sets), and
  the small causal model learns to copy it.
- **Augmentation**:
  - pitch shift, with the chords transposed;
  - time stretch;
  - amps and gain;
  - room, DI or mic, noise;
  - delay jitter.
- **Bass**: Slakh2100, Lakh MIDI and Guitar Pro bass tracks for playing; IDMT-SMT-Bass for the sound.
- **Drums**: Groove MIDI (today), E-GMD (later).

## Independent of the outside world

Nothing outside our repository can break a build.

- **Builds never download data or models.** Trained weights are small (8-bit, well under a few MB) and are committed
  to the repository, generated by a script, never edited by hand (as `pickup_model.h` is). If a model is ever too big
  to commit, it lives in our own GitHub release and the build falls back to a committed copy when the release can't
  be reached (as the tone map does). That step is marked continue-on-error.
- **Training is separate.** It runs from scripts in `scripts/band-train/`, on a computer or in a workflow of its own
  that nothing else waits for. Datasets are fetched by a script with pinned URLs and SHA-256 sums. A copy of what we
  may redistribute goes to our own release, so a dataset site going offline doesn't stop a retrain. Nothing under the
  NC-ND licence is redistributed.
- **CI tests need no network.** The "virtual jam" tests run on:
  - synthetic takes generated in the test from a fixed seed (no download);
  - short GuitarSet excerpts (CC BY, credited) kept in our own release, with the synthetic takes alone if they can't
    be fetched.

  The real-recording score is reported but never fails a build when its files are missing.

## Proving it

- **A "virtual jam"** feeds recorded guitar into the whole band engine and scores:
  - band beats against hand-marked beats (F1);
  - right tempo, Acc1;
  - time to lock;
  - chords right per beat;
  - chart held through solos;
  - false stops;
  - genre accuracy.
- **Targets**:
  - right tempo on at least 90% of takes;
  - beat F1 above 0.9;
  - locked within two bars;
  - chords right on at least 85% of beats;
  - solo false triggers near zero;
  - no false stops during rests.
- **The test set here** (12 DI takes, kept outside the repository):
  - IDMT electric: pop, metal, rock, reggae and country, 95 to 160 bpm, with chords.
  - GuitarSet (hexaphonic pickup, DI): bossa, funk, jazz, rock and singer-songwriter rhythm parts, and jazz and rock
    solos, with beats and chords.
- **On the pedal**: CPU per core, measured delay, and ears.

## More

- Fixes you make in the app (tempo, a chord in the chord strip, the genre) are kept with the preset.
- Band memory per preset: comes in on bar 1 next time.
- A chord strip: the learned chart, the current chord lit, tap to correct.
- Trading fours; practice mode (speed trainer, drums only, bass only); record the jam to the looper.

## Sources

- [Music tempo estimation on solo instrumental performance (2025)](https://arxiv.org/abs/2504.18502v1)
- [Octave errors on non-percussive audio](https://arxiv.org/html/2605.12287)
- [Genre priors for tempo octave errors (ISMIR 2017)](https://archives.ismir.net/ismir2017/paper/000137.pdf)
- [BeatNet](https://github.com/mjhydri/BeatNet)
- [BeatNet+](https://github.com/mjhydri/BeatNet-Plus)
- [Beat This! Live](https://arxiv.org/pdf/2611.34277)
- [LC-Beating](https://arxiv.org/pdf/2612.07074)
- [Real-time PLP (TISMIR 2024)](https://www.audiolabs-erlangen.com/content/05_fau/professor/00_mueller/03_publications/2024_MeierCM_RealTimePLP_TISMIR_ePrint.pdf)
- [chordstream](https://github.com/helloparthshah/chordstream)
- [MuSTream](https://github.com/8b-is/MuSTream)
- [Chord-conditioned bass generation (2025)](https://arxiv.org/abs/2511.08755v1)
- [ReaLJam](https://arxiv.org/pdf/2502.21267)
- [Magenta RealTime](https://magenta.tensorflow.org/magenta-realtime)
- [OneTrick CHONK](https://punklabs.com/ot-chonk)
- [IDMT bass synthesis](https://www.idmt.fraunhofer.de/en/publications/datasets/bass_synthesis.html)
- [GuitarSet](https://zenodo.org/records/3371780)
- [IDMT-SMT-Guitar](https://zenodo.org/records/7544110)

## Chords on fast changes (December 2026)

The band decided its chord once each half beat, so a change on the beat came half a beat late at slow tempos. Two
fixes were measured (`scripts/band-test/eval_chords.py`, IDMT root right and changes a minute, against 69.9 % and
42.1, marked 39.9; GuitarSet comp 73.9 % and 46.3):

| Change | IDMT | GuitarSet comp |
|---|---|---|
| Decide at each strum as well | 67.8 to 69.3 %, more changes | 73.1 to 73.4 % |
| Early switch, no margin | 73.0 %, 56.9 changes | 75.3 %, 64.0 |
| Early switch, margin 1 | 72.1 %, 48.1 | 75.1 %, 54.0 |
| Early switch, margin 2 (shipped) | 71.6 %, 45.3 | 74.9 %, 51.4 |
| Early switch, margin 4 | 70.4 %, 43.6 | 74.3 %, 48.5 |

Margin 2: most of the gain for under a tenth more changes (the band was called flaky; jumping was the complaint).

## Chord recognition: a network that hears the notes (December 2026)

In place of picking spectrum peaks, a small causal network ("deep chroma", Korzeniowski and Widmer, ISMIR 2016) reads
a log-frequency spectrum (72 semitones, C2 to B7, this hop and the two before) and says which of the 12 pitch classes
sound. The chord templates and the vote after it are unchanged. `scripts/band-train/chord_train.py` (prep, train,
export); GuitarSet only (CC BY 4.0), player 5 held out for checking; IDMT never trained on.

| What it hears from | IDMT root | IDMT maj/min | GuitarSet player 5 root | maj/min | changes a minute |
|---|---|---|---|---|---|
| Spectrum peaks (before) | 71.6 % | 68.5 % | 69.5 % | 65.6 % | 56 |
| Network, trained on chord names | 71.6 % | 64.6 % | 72.0 % | 65.5 % | 50 |
| Network, trained on the played notes (128 wide) | 73.2 % | 71.7 % | 67.2 % | 64.9 % | 64 |
| Network, played notes, 256 wide | 74.1 % | 72.5 % | 67.6 % | 64.7 % | 64 |
| Half network (256), half peaks | 73.6 % | 71.4 % | 70.0 % | 67.3 % | 55 |
| Network trained also on other guitars (Pickup block), half | 73.8 % | 72.5 % | 69.0 % | 66.2 % | 57 |
| The same, 35 % network (shipped; weight chosen on player 5) | 72.8 % | 71.6 % | 70.3 % | 67.4 % | 54 |

Training on the notes actually played (GuitarSet's string-by-string annotations) beat training on the chord names:
a third that wasn't played stays out, so power chords and the major/minor check still work, and the solo takes
teach it too. Alone, the network hears the passing notes of jazz and bossa comping as changes; the blend keeps the
gain on IDMT and is better than the peaks on GuitarSet too. The blend weight was chosen on GuitarSet player 5 alone.
The last two rows are within noise of the half blend; the network trained on other guitars was kept because the
pedal will hear guitars GuitarSet doesn't have (humbuckers, P90s), and its weight was not chosen on IDMT.
Next: more varied guitars to train on (GOAT, once access is granted), distorted DI, a bass-note output for the root.
