# Jam: drums and bass that follow you

The pedal plays a drummer and a bass player next to your preset. They can play at the pedal's tempo, or wait for
you and take yours; they follow your chords, go to the chorus groove when you dig in, keep the changes going when
you take a solo, and end the song with a fill when you stop.

## How it works

`pso-jam` (C, `userpatches/overlay/rootfs/usr/lib/pso/jam/`) is a JACK client of its own, like the looper. It
listens to the dry guitar (`system:capture_1`) and the looper's output, and plays into `system:playback_1/2`.

- `analysis.h` listens: 8192-point FFT every 2048 samples. Chroma from spectral peaks, with the harmonics of lower
  peaks (up to the 10th) taken out. Chords are matched against major, minor, power chord and dominant 7th templates.
  A triad needs a real third, or it is heard as a power chord. A chord counts after three hops in a row. The key
  comes from a Krumhansl profile on the long-term chroma. Note starts come from spectral flux. The tempo is
  autocorrelation of the flux with a prior around 100 bpm, then a phase-locked loop on the onsets. Loudness is kept
  over 2 s and 20 s, both a plain mean until there is enough to average. The player stops when the level falls
  24 dB under how they have been playing. Single-note playing (fewer than about 2.2 pitch classes at once, for a
  second) is soloing.
- `follow.h` follows:
  - It starts on the next beat once the tempo locks, and nudges the band's phase toward the player's beat.
  - Intensity is the 2 s level against the 20 s level, never in the first 8 s.
  - It learns the progression: the chord heard most in each bar, and the shortest cycle of 1, 2, 4 or 8 bars that
    the last bars repeat.
  - When chord changes keep landing on another beat of the band's bar, it moves its bar line there, once ("finding
    one").
  - While you solo, the band plays the learned progression in order.
- `jam.h` plays:
  - Drums: a sampler with up to 8 velocity layers per drum, never the same layer twice running. Each drum has its
    own feel (the kick on the beat, the snare a touch late, hats a touch early) and a few ms of human timing. Choke
    groups (open hat), pan as heard from the audience, a small room, glue compression and a soft limiter (peaks
    under -1 dBFS).
  - Bass: five voices (fingered, picked, slap, upright, synth). The plucked ones are a digital waveguide per string,
    two strings taking turns (the hand mutes the last note in a few ms): pluck position, pickup position (the string
    less its mirror image), an all-pass for a stiff string, a low-pass loop brighter when played harder, an amp
    (low end, gentle compression, a top that opens with the playing). In tune to a cent (the loop filters' phase
    delay is taken off the string). Played with accents (the one, the beats, the notes between), louder when the
    guitar digs in, with the drummer's kick or a touch behind the beat.
  - The sequencer:
    - verse and chorus, an intro, an ending, and fills before every change;
    - a crash after a fill, and a fill going up into a chorus;
    - ghost notes left out now and then;
    - choruses that push the tempo a little (when not following you).
  - Bass lines come from grid letters: root, fifth, octave, third, seventh, a chord tone, an approach from below, a
    walk, a dead note.
- `styles.txt`: 22 styles (Rock, Hard Rock, Pop, Funk, Disco, Hip Hop, R&B, Motown, Blues Shuffle, Texas Shuffle,
  Slow Blues, Country, Reggae, Punk, Metal, Grunge, Indie, Ballad, Jazz Swing, Bossa Nova, Waltz, 80s Pop), each
  with verse, chorus, intro, ending and several fills, its kit, bass voice and swing.
- `kits.txt`: 6 kits, below. Only the kit in use is in memory; another kit loads off the audio thread and goes in
  between blocks.
- `jam_load.h` reads the kits:
  - any WAV format, resampled to the JACK rate;
  - at most 8 layers per drum, taken evenly;
  - cymbals cut at 2.5 s, the other drums at 1.5 s.
- `jam_ctl.py` (agent) starts it, passes commands and settings, keeps one tempo with the board and saves settings
  in `/var/lib/pso/jam.json`. When following is off, the board's tempo drives the band. When following is on, the
  band takes your tempo and the board follows it, so delays and the looper follow too.
- When JACK restarts (an audio restart), `pso-jam` and `pso-looper` join the new server with their kit and loops
  still in memory.

## The drum kits and their licences

Fetched at image build (and for updates, in CI) by `jam/fetch_kits.sh` at fixed commits. Only the samples
`kits.txt` names are kept, as 16-bit WAVs cut to what the player uses (about 29 MB in `/usr/share/pso/drums`). Each
kit folder keeps its own licence and notes.

| Kit in the app | Folder | Source | Licence |
|---|---|---|---|
| Live Room | DRS | DrumGizmo's DRSKit: the DrumGizmo team (Lars Muldjord, Bent Bisballe Nyeng) with Jes Eiler of DRSDrums; SFZ port by kinwie (github.com/sfzinstruments/DrumGizmo.DRSKit). Each hit's 13 mics mixed to stereo by `scripts/band-train/mix_drs.py`, 12 hits per drum, kept in the repository as FLAC (15 MB, `usr/share/pso/drums-src/DRS`) and decoded by `fetch_kits.sh` | CC BY 4.0 |
| Studio Rock | GMRockKit | Hydrogen's bundled kits (github.com/hydrogen-music/hydrogen, `data/drumkits`) | GPL-2.0-or-later |
| 808 | TR808EmulationKit | Hydrogen's bundled kits | GPL-2.0-or-later |
| Sixties Rock | Sixties Rock | drum_sklad by Peter Semiletov (github.com/psemiletov/drum_sklad) | Public domain |
| Sixties Basic | Sixties Basic | drum_sklad | Public domain |
| Jazz | Jazzkit | drum_sklad | Public domain |
| Drumulator | Drumulator | drum_sklad | Public domain |

The recorded bass: Karoryfer Lecolds' Fashionbass (github.com/sfzinstruments/karoryfer.fashionbass, CC0 1.0), a Killer
KB-Simmony played with the fingers by D. Smolken, recorded direct from the neck pickup. `jam/fetch_bass.sh` takes it
at a fixed commit; `install_bass.py` keeps the notes the band plays (every minor third from low D to A, soft, medium
and hard, two takes each) and the palm-muted noise, 16-bit mono, cut to 3 s: about 17 MB in
`/usr/share/pso/drums/Fashionbass`. `bass_tune.txt` holds how sharp or flat each recording is (up to 13 cents);
pso-jam plays it that much the other way. Fingered and Picked play it (Picked a little brighter); Slap, Upright and
Synth stay modelled, and all of them are when the folder isn't there (`PSO_JAM_MODELLED_BASS=1` forces that).

The bass player's library (`jam/bass_library.h`) comes from the Lakh MIDI Dataset's clean subset (Colin Raffel,
CC BY 4.0, colinraffel.com/projects/lmd): only patterns at least eight songs share, as degrees over the bar's root
with their median strength and timing; no song's line is in it.

The styles, the modelled bass voices and the code are ours.

## API

- `GET /api/jam`: state (`stopped|waiting|intro|playing|ending`), part, bar, beat, bpm, chord, key, intensity,
  soloing, the progression's length, settings, and the styles, kits and basses.
- `POST /api/jam {action}`: one of `start`, `stop` (an ending at the next bar), `stopnow`, `fill`, `verse`,
  `chorus`, `toggle`, `arm` (wait for the player), `startstop` (one footswitch).
- `POST /api/jam {settings}`: `style` (brings its tempo, kit and bass), `kit`, `bass`, `drums`, `bass_level`,
  `follow_tempo`, `follow_chords`, `follow_dynamics`, `stop_with_me`, `count_in`.
- MIDI action `jam` with `startstop|start|stop|fill|toggle|verse|chorus|arm`.

## Tests

- `scripts/jam-test/test_jam.py <kits>` runs the core as a library. `FAST=1` skips the style renders; `OUT=dir`
  writes MP3s; `LEAD=s` puts silence before the guitar. It checks:
  - every style renders clean, peaks under -1 dBFS;
  - on a strummed G D Em C song at 96 bpm: the band waits, starts on the beat, plays at 96 bpm and within 30 ms of
    the guitar, follows the chords, the bass plays the roots, playing harder brings the chorus, and the song ends
    within four bars of the guitar stopping;
  - a solo over a learned 4-bar progression keeps the changes in order;
  - palm-muted power chords at 132 bpm are heard as power chords;
  - on a real metal DI, when it is there: a steady tempo, and the bass doesn't chase every note.
- `scripts/jam-test/test_ctl.py`: the agent's side with a stand-in, covering:
  - one footswitch;
  - tempo both ways, once;
  - a style's tempo, kit and bass;
  - settings kept;
  - started again after a crash;
  - no kits.
- `scripts/jam-test/test_jack.py <kits>` in a real JACK server (dummy driver) checks:
  - start, chorus, style and kit changes while playing, the ending;
  - waiting for a guitar, then its tempo and chords;
  - a JACK restart;
  - listening to the looper.

## The trained drummer

`jam/drummer.h`, weights in `jam/drummer.bin` (370 KB), trained by `scripts/jam-test/train_drummer.py` on the
**Groove MIDI Dataset** (Jon Gillick, Adam Roberts, Jesse Engel, Douglas Eck, David Bamman; Magenta, Google;
CC BY 4.0; magenta.tensorflow.org/datasets/groove): 1,150 performances, 13.6 hours, by ten drummers.

- What it learned: how a drummer plays a written bar. In: the bar as the style writes it (nine drum classes on sixteen
  sixteenths: kick, snare, closed and open hat, three toms, crash, ride), how hard the guitarist plays, the kind of
  music (`groove` in styles.txt: rock, funk, jazz, latin, hiphop, soul, punk, country, pop, reggae). Out: for each drum
  and sixteenth, whether a hit is there, its strength, and how far ahead or behind the grid it lands.
- Training pairs: each of 16,600 real bars (4/4 beats) against a reduced copy of it as a score (each drum's louder
  hits, some left out), so it learns to put back what a drummer adds. Two hidden layers of 128 (92,000 weights), numpy,
  30 epochs, about 5 minutes on a laptop.
- On drummers it never heard (the dataset's test split): hits F1 0.80 (as written 0.77), strength off by 0.14 (as
  written 0.24), timing off by 0.14 of a sixteenth (on the grid 0.15).
- In the band, once a bar at the bar line (verse and chorus bars of four sixteenth beats; fills, intros, endings,
  triplet and 3/4 styles play as written): a written kick or snare always stays, other written hits stay unless the
  drummer would rarely play them, added hits (ghost notes, an extra hat, a likely extra kick) only on drums the bar
  already uses, never an extra crash; written ghost notes stay ghosts; each hit gets a drummer's spread (strength about
  7 %, timing 1.5 ms). About 90,000 multiply-adds a bar, a few microseconds here, well under a millisecond on the A53.
- The Band page's "Plays like a real drummer" turns it off (the groove as written). Without drummer.bin, as written.
- Tests (`test_jam.py`): the backbeat stays every bar, the hi-hat leans on the beat and varies bar to bar, hits within
  a drummer's few ms, each bar a little different with the same groove, no crash mid-bar, funk ghost notes kept, a
  waltz as written, and the time a bar takes.

## Next

- The bass trained the same way (needs bass lines with chords: Lakh MIDI or Guitar Pro files' bass tracks).
