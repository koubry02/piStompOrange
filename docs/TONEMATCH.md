# Tone match: a preset built to sound like the guitar in a song

Play a song on the phone over Bluetooth. Press Listen at a part where the guitar plays and play along for eight
seconds. The pedal then works out each guitar in the song and builds a preset for it from its own amps, pedals,
cabs and effects. Choose a guitar, and its preset is saved, named after the song, and loaded.

## The steps on the pedal

1. **Listen** (`pso-tonematch rec along`): the song from the Bluetooth player and the dry guitar from In 1 are
   recorded together, sample for sample. If nobody played along, a reference guitar (pi-Stomp's DI recording)
   stands in.
2. **Audio off.** The audio engine stops (`systemctl stop mod-ui mod-host jack`), so the build gets the whole board.
   The looper and the band rejoin JACK by themselves afterwards.
3. **Separation** (`pso-demucs`, HT-Demucs 6 stems via demucs.cpp, when it is on the pedal):
   - The guitars are the mix less the model's drums, bass, vocals and piano (`pso-tonematch residual`). Not its
     guitar stem alone, which gives drop-tuned low end to the bass and gates between notes.
   - Measured on MUSDB18 songs against their own stems, average distance to the real guitars:

     | Source | Distance |
     |---|---|
     | Residual | 6.9 |
     | Guitar stem | 10.1 |
     | Mix by place, no model | 9.9 |

   - Without the model, the guitar is found in the mix by place.
   - demucs.cpp runs with our patch (`tonematch/demucs-cpp-blocks.patch`): im2col and GEMM in blocks. Peak memory
     goes from 1.9 GB to 0.87 GB for a 7.8 s window, with the same output.
4. **The guitars** (`pso-tonematch analyze`, `tonematch.h`):
   - A song can hold several guitars. Each place is tried (both sides, left, right, middle), then sections in 6 s
     windows.
   - Parts that sound alike are one guitar.
   - They are ranked by how much of the song each plays, how loud it is, and whether it is in the middle (a lead).
     The main one comes first.
5. **Build each guitar** (`tonebuild.py`, up to three):
   - **Seeds:**
     - when the song's artist (from the phone, over AVRCP) is in `rigs.json` (222 players across the genres), that
       player's amp and drive families, mapped to the pedal's plugins;
     - the tone map's nearest points;
     - for a clean part, no amp at all (an acoustic or a DI'd clean comes closer as the guitar straight, shaped by
       the compressor and the match EQ).
   - **Refining on your own take,** each candidate rendered offline (`pso-lv2render`) through the pedal's real
     plugins and scored (`pso-tonematch score`):
     - gain;
     - a pedal in front, and a Muff or fuzz into a nearly clean amp;
     - the cab IR, the amp's own cab, or none (a bright clean can be brighter than any IR);
     - the tone knobs, one at a time, out to the ends first;
     - a compressor;
     - effects (rooms, a big plate, slow chorus or phaser, delays at the measured time and at 380, 480 and 600 ms),
       each kept only when the render comes closer, or when the player's rig has it and it sounds as close;
     - a final match EQ (Eq10), kept only if it helps, then refined in up to three passes (the bands overlap, so one
       pass falls short of a big tilt);
     - the level set to -20 dBFS like the factory presets.
   - Knobs are found by their names in the plugins' TTL (gain, drive, bass, mid, treble, presence, tone, level), so
     any mono amp or drive plugin takes part.
6. **Audio on.** The app lists each guitar with what it sounds like, the chain built, how close it is, and the
   presets the pedal has that come closest (fingerprints).
7. **Use one** (`/api/tonematch {action: use}`): `presetgen.write_bundle` writes it as a new preset, named after the
   song, never over another one. It is tagged Tone match and the player's name, then loaded.
8. **The real rig on TONE3000** (when the player is known and the phone is signed in to TONE3000): the app looks up
   the player's amps and full rigs by itself and lists a few. "Get it" puts the best capture of one on the pedal (A2,
   standard size first), and "Build again with it" (`/api/tonematch {action: again}`) builds from the same recording
   and the guitars already picked out, with the capture tried as the amp: no listening or separating again.
9. **Try it, the last listens:** Try it plays a built tone at once without saving it (a preset outside the list,
   "<song> (trying)", in `/var/lib/pso/tonematch/trial`; saving that one makes a real preset); Use this saves it. The
   last 10 listens are kept in `/var/lib/pso/tonematch/listens/<date-time>` (the recordings, the guitars picked out
   and the result): the newest is on show after a restart or a trip to another screen, any of them opens again under
   Earlier listens (`action: open`) and builds again from its own recording. Listening again keeps the one before.
10. **Fine-tune** (optional): play the part again for a matching EQ before the Out block, with an amount, gain hints,
   and Save as new.

## The tone

`tonematch.h` reads a guitar recording as:
- **Spectrum:** third octaves, 80 Hz to 8 kHz, level taken out, on the harmonic part (harmonic-percussive median
  filtering).
- **Drive:** spectral flatness, 500 Hz to 5 kHz.
- **Brightness.**
- **Echo** (attacks in the raw 1 to 6 kHz flux), and an echo profile (attack self-similarity at 16 lags from 100 to
  900 ms) compared between song and render.
- **Gap fill:** how far the level dips 0.3 s after a note.
- **Fast LFO:** a sharp line in the level's spectrum, 2 to 12 Hz. Tremolo is heard; a slow phaser can't be read
  from a few seconds.

`tm_distance` weighs these into one number: 0 is the same, under about 3 is close.

## The tone map

`tonematch/tonemap.txt` holds the pedal's amps, drives and cabs at thousands of settings, each with its tone. For
each amp and cab pair:
- a Latin hypercube over all its knobs at once;
- each drive in front of each amp, also into an amp nearly clean;
- for each reference guitar.

It is built natively in CI by its own workflow (`.github/workflows/tonemap.yml`: arm64, Debian trixie, the
pedal's plugin set), about an hour. It runs only when a file that shapes the map changes, and publishes to the
"tonemap" release with a key (`scripts/tonematch-test/tonemap_key.sh`, a hash of the files that make a map fit the
code) and a version (the map's SHA-256; a change to which points the map holds, `make_tonemap.py` or
`ci_tonemap.sh`, makes a new version for the same key, which pedals take from the app). Images and updates
take the published map when its key matches their code (`fetch_tonemap.sh`), and never wait for it (the key hashes
`ast.dump` of parts of tonebuild.py, whose text differs between Python versions: the script uses python3.12
wherever it exists, as on CI's runners, so the key is the same everywhere); otherwise they
keep the copy in the repository. Locally:

```
python3 scripts/tonematch-test/make_tonemap.py <render work dir> <dry guitars, by commas> <user-files with IRs>
```

The lookup (`pso-tonematch nearest`) is a linear scan in C: milliseconds.

## Famous players

`scripts/tonematch-test/make_rigs.py` writes `tonematch/rigs.json`:
- each player, with the artist and band names that find them, amp and drive families, effects, the sound in words,
  and TONE3000 search words;
- `families`, which maps each kind of amp or pedal to the pedal's plugins.

The app offers the TONE3000 searches for the player's rig, and a capture added there is tried the next time.

## Tests (scripts/tonematch-test)

- `test_tonematch.py <renders> <kits>`: the reading, on the factory preset renders.
  - drive, echo, tremolo;
  - songs mixed from a render with the band and a voice: the right preset in the top three;
  - the match EQ recovers a known EQ.
- `test_ctl.py`: the agent's side with stand-ins.
  - audio off and on;
  - separation or the mix;
  - several guitars to choose from;
  - presets named after the song;
  - errors said plainly;
  - fine-tune.
- `test_build.py <render work dir> <renders> <user-files>`: the builder under qemu with the pedal's arm64 plugins.
  - a factory preset as the song: Plexi Crunch rebuilt as GxPlexi with the 1960 SM57 cab;
  - a Gilmour-style lead: rebuilt as Big Muff, GxSupersonic and the 2x12.
- `test_songs.py <musdb7> <demucs.cpp.main> <model> ...`: real songs (MUSDB18 7 s excerpts, CC BY 4.0) against their
  own stems.
  - how well the guitars are read;
  - built presets against the closest factory preset.
- `make_fingerprints.sh`, `make_tonemap.py`, `make_rigs.py`, `ci_tonemap.sh`: the data the pedal ships.

### Measured on real songs (December 2026)

`test_songs.py` on the 8 MUSDB18 excerpts with guitar, the guitars picked out by the separator, the builder without
the tone map, the reference guitar (Metal Guitar DI) standing in for the player. Distances to the song's real guitar
stem (lower is closer); "factory picked" is the factory preset the pedal itself would offer (closest to the picked-out
guitars), the fair comparison.

| Song | Guitars picked out vs real | Factory picked | Built | Renders |
|---|---|---|---|---|
| Hollow Ground - Left Blind | 12.5 | 18.9 (Doom Fuzz) | **15.4** | 100 |
| Dark Ride - Burning Bridges | 4.2 | 13.3 (NAM Amp and IR) | **8.1** | 128 |
| Johnny Lokke - Promises & Lies | 1.8 | 12.7 (Doom Fuzz) | **5.6** | 130 |
| ANiMAL - Rockshow | 14.7 | 21.2 (NAM Amp and IR) | **13.1** | 100 |
| Music Delta - 80s Rock | 6.4 | **13.6** (Orange Crunch) | 19.1 | 66 |
| Music Delta - Grunge | 3.4 | **7.4** (Modern Metal) | 7.9 | 122 |
| Music Delta - Britpop | 3.5 | **9.8** (Phaser Crunch) | 10.9 | 122 |
| Music Delta - Country1 | 8.1 | **22.5** (Clean Sparkle) | 25.6 | 62 |
| Average | 6.8 | 14.9 | **13.2** | 104 |

The built preset wins every band recording, by a lot, and loses the four Music Delta pieces: bright, clean production
guitars (Country1 may be acoustic) that are brighter than any cab IR on the pedal, so the match EQ asks for +10 dB at
4 to 8 kHz the chain doesn't pass. Separation takes 50 to 60 s for 7.8 s here (x86, one thread), the build 40 to 140 s
under qemu. Next: a brighter open-back cab IR.


With the full map from CI (23,306 points, two reference guitars; the table above used a 562-point map) the same
songs come out at 13.3 on average, the same 4 of 8 ahead of the factory preset, with 86 renders a song instead of
104: the nearest points start the search closer, so it finishes sooner.
## The map on the pedal

Images and software updates take the published map when it was made from their tone code. If it is still being
made when they are built, they carry the small map from the repository; once the full one is published, Settings,
Updates offers "Get the newer map" (2.6 MB, only on a tap). An improved map for the same tone code (a new version)
reaches pedals the same way, with no image build and no software update.
