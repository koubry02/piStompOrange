# The effect picks

The pedal has about 545 audio effects (pi-Stomp's plugin pack plus a few Debian packages). Many are
duplicates, test tools, studio utilities or just weak. The app's add sheet shows only the picks below,
the best of each kind; "Show all effects" and search still reach every effect, and presets that use
other effects load as before. Nothing is uninstalled.

The list lives in `userpatches/overlay/rootfs/usr/lib/pso/picks.json` (uri, name, kind, reason);
`board.py` marks each effect in `/api/plugins` with `best`. Edit the JSON to change the picks; a pedal
update carries it.

## How they were picked

- MOD forum and reviews: SHIRO (Shiroverb, Modulay, Harmless, Larynx), the infamous fuzzes (Hip2B), paranoia,
  Rakarrack reverb and Guitarix amps (Amp X, Supersonic) come up again and again; x42-eq is the EQ people point to.
- PiPedal's ratings: GxPlugins and DPF 5/5, MDA and Dragonfly 4/5, Guitarix, Invada, Zam and Calf 3/5.
- Circuit models of real pedals and neural captures over generic waveshapers.
- One of each where several do the same thing; mono over stereo copies for a mono guitar chain.
- CPU on the Cortex-A53: heavy effects (Aether, Noise repellent, big synth-style tools) left out;
  Dragonfly Hall is kept but marked heavier.
- Kept whatever TONE3000 placement and the factory presets use (NAM, AIDA-X, IR loader cabsim, C* Eq10,
  DIE Reverb; `scripts/presets/test_factory.py` checks that every effect in a factory preset is a pick).

Left out on purpose: synths and MIDI tools, test tones, recorders, switchboxes, Steve Harris comb and
Glame filters, Airwindows console tools, duplicate mono/stereo variants, effects with no clear guitar use.

Sources: [MOD forum, plugin recommendations](https://forum.mod.audio/t/plug-ins-recomendations-to-buy-150-voucher-budget/12308),
[MOD forum, guitar amps](https://forum.mod.audio/t/guitar-amps-as-layers-of-abstraction-how-to-improve-mod-user-experience-for-guitar-players/7058),
[CDM MOD Dwarf review](https://cdm.link/review-mod-dwarf-is-a-lush-bottomless-portal-to-effects-that-keeps-getting-better/),
[PiPedal: using LV2 plugins](https://rerdavies.github.io/pipedal/UsingLv2Plugins.html).

## Amp capture

| Effect | Why |
|---|---|
| Neural Amp Modeler | Real amp captures; the sound the pedal is built around |
| AIDA-X | Neural amp captures, lighter than NAM |

## Amp

| Effect | Why |
|---|---|
| Ratatouille | Two NAM or AIDA-X captures blended, with an IR |
| GxSupersonic | Guitarix circuit model; praised on the MOD forum as the easiest amp to dial in |
| GxAmplifier-X | Guitarix's full amp with tube and tone stack choice; called amazing on the MOD forum |
| GxPlexi | Plexi circuit model |
| VintageAC30 | AC30 circuit model (brummer) |
| XTinyTerror | Orange Tiny Terror model, crunch |
| XDarkTerror | Orange Dark Terror model, high gain |
| Swanky Amp | Easy tube amp with a good clean to crunch range |
| FatFrog | Fat clean to crunch amp (brummer) |
| GxSVT | Bass amp model |

## Cab / IR

| Effect | Why |
|---|---|
| IR loader cabsim | Cab IR loader, the one TONE3000 IRs go into |
| Convolution Loader | Stereo IR loader for long IRs and rooms |
| x42 - IR Convolver Mono | Low-latency IR loader |

Taken out after rendering every preset through the pedal's own plugins (`scripts/presets/render`), and refused by
the pedal (`board.BROKEN`):
- British 1960A and Cabinet (VeJa): copies share state, so from the second copy on, after a preset change too, they
  put out garbage (+300 to +700 dB): a scream. The IR loader plays a 1960 4x12 instead (five mics, copied from the
  1960A bundle into `Speaker Cabinets IRs/piStompOrange`) or the built-in 2x12.
- Calf Mono Compressor: NaN, then silence, when its first sound is already loud (a preset loaded while playing).
  ZamComp takes its place.
- rkr Vibe and VeJa Bass Cabinets read memory they never set: with mod-host's heap after some preset changes (the
  render's "dirty heap" run fills it with NaN bytes) they put out NaN, then silence. Phaser Crunch uses GxPhaser,
  Bass DI the SVT's own cab.

## Drive

| Effect | Why |
|---|---|
| ChowCentaur | Klon Centaur circuit model |
| Schrammel OJD | OCD-style overdrive |
| TS-M1N3 | Tube Screamer neural capture (GuitarML) |
| GxTubeScreamer | TS9 circuit model |
| CollisionDrive | Versatile drive |
| GxSD1 | Boss SD-1 model |
| GxSD2Lead | Boss SD-2 lead channel model |
| Open Big Muff | Big Muff fuzz (MOD) |
| DS1 | Boss DS-1 (MOD) |
| MetalTone | Boss MT-2 model |
| bluesbreaker | Bluesbreaker pedal model |
| GxFuzzFaceJH-2 | Fuzz Face model |
| GxRangemaster | Treble booster model |
| Rumor | Fuzz-distortion (brummer) |
| paranoia | Fuzz praised on the MOD forum |
| the infamous Hip2B | Square-wave fuzz praised on the MOD forum |
| LittleFly | Light overdrive (brummer) |
| GxBooster | Clean boost |

## Dynamics

| Effect | Why |
|---|---|
| Compressor | Simple compressor, few knobs |
| Compressor Advanced | Compressor with every control |
| Noise Gate | Simple gate |
| Noise Gate Advanced | Gate with a key input |
| ZamComp | Clean, transparent compressor; the one in the factory presets |
| Molot Lite Mono | Colourful glue compressor |
| abGate | Light gate |
| MDA Limiter | Simple limiter |

## EQ and wah

| Effect | Why |
|---|---|
| Pickup | Ours: your pickup made to sound like another one (single coil, P90, humbucker, active) or an acoustic; finds your pickup by itself (docs/PICKUP.md) |
| x42-eq - Parametric Equalizer Mono | Full parametric EQ with cuts; recommended on the MOD forum |
| C* Eq10 - 10-band equalizer | 10-band graphic EQ, used in the factory presets |
| ZamEQ2 | Two-band parametric EQ |
| ZamGEQ31 | 31-band graphic EQ |
| GxGraphicEQ | Graphic EQ (Guitarix) |
| 3 Band EQ | Bass, mid, treble |
| Luftikus | Air and warmth shelves |
| GxTiltTone | One-knob tilt EQ |
| HighPassFilter | Cut the low end |
| LowPassFilter | Cut the fizz |
| GxCrybabyGCB95 | Crybaby wah model |
| GxWah | Wah for an expression pedal |
| GxAutoWah | Auto wah |
| rkr MuTroMojo | Envelope filter (Mu-Tron style) |

## Modulation

| Effect | Why |
|---|---|
| GxChorus-Stereo | Stereo chorus |
| Calf Multi Chorus | Lush multi-voice chorus |
| String machine chorus | String-ensemble chorus |
| Dimension IV | Dimension-D style chorus |
| Harmless | Tremolo and stereo shimmer (SHIRO) |
| Larynx | Vibrato (SHIRO) |
| Calf Phaser | Phaser |
| rkr Analog Phaser | Analog-style phaser (Rakarrack) |
| GxPhaser | Phase 90 style |
| Calf Flanger | Flanger |
| MDA ThruZero | Tape flanger |
| TAP Tremolo | Simple tremolo |
| GxTubeTremelo | Amp-style tube tremolo |
| rkr OpticalTrem | Optical tremolo |
| MDA Leslie | Rotary speaker |
| TAP Rotary Speaker | Rotary speaker |
| setBfree Whirl Speaker | Best rotary speaker of the lot (setBfree) |

## Delay

| Effect | Why |
|---|---|
| Modulay | Modulated delay (SHIRO); a MOD favourite |
| Tape Delay Simulation | Tape echo with wow |
| Echomatica | Tape echo |
| Bollie Delay | Tempo delay |
| Calf Vintage Delay | Analog-style delay |
| avocado | Glitchy reverse buffer |
| floaty | Pitchy ambient delay |
| Tal-Dub-3 | Dub delay |
| Gxdigital_delay | Clean digital delay |
| GxEcho-Stereo | Stereo echo |
| MDA DubDelay | Dub delay |

## Reverb

| Effect | Why |
|---|---|
| Shiroverb | Shimmer reverb; the most liked reverb on the MOD forum |
| DIE Reverb | Ardour's light reverb, used in the factory presets |
| Dragonfly Plate Reverb | Plate (Dragonfly, well rated) |
| Dragonfly Room Reverb | Room (Dragonfly) |
| Dragonfly Hall Reverb | Hall (Dragonfly); heavier on CPU |
| MVerb | Classic studio reverb |
| TAL-Reverb-II | Smooth, light reverb |
| Tal-Reverb-III | Plate-style reverb |
| GxZita_rev1-Stereo | Zita hall |
| Calf Reverb | General reverb |
| C* Plate - Versatile plate reverb | Light plate |
| Freaktail | Big ambient tail |
| Galactic | Huge ambient space (Airwindows) |
| Roomy | Easiest reverb, three knobs |
| Gxshimmizita | Shimmer reverb |
| rkr Reverb | Rakarrack reverb, praised on the MOD forum |

## Pitch

| Effect | Why |
|---|---|
| Super Capo | Pitch up in tune |
| Super Whammy | Whammy for an expression pedal |
| Harmonizer2 | Harmonies in key |
| Drop | Drop tuning |
| GxOC-2 | Boss OC-2 octave |
| Pitchotto | Pitch shift (SHIRO) |
| Mr. Freeze | Freeze a note |

## Utility

| Effect | Why |
|---|---|
| SooperLooper | Looper |
| Loopor | Simple looper |
| Gain | Level |
| Volume | Volume pedal |
| Instrument Tuner | Tuner |
