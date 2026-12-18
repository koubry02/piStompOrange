# TODO

## Now
- [ ] First CI build of both images (stable v0.1, rt v0.2)
- [ ] First CI build of the Android app
- [ ] Flash both boards; check boot, hotspot, Bluetooth, Scarlett detection, sound
- [ ] 3-hour soak test on each image at its settled buffer: zero dropouts
- [ ] Measure real round-trip latency (loopback cable, `jack_iodelay`) for each rung

## Next (from REVIEW.md)
- [ ] Looper; setlists per gig; spillover between presets; per-preset output level
- [ ] MIDI footswitch learn from the app; Bluetooth MIDI footswitches
- [ ] Drag to reorder blocks; parallel path editing
- [ ] Amp-head visual for NAM blocks; motion pass; first-connection onboarding
- [ ] Store-quality screenshots and a demo video
- [ ] Phone landscape: knobs fall below the fold on the Board; consider a navigation rail instead of the bottom bar

- [ ] Optimized NAM LV2 build for Cortex-A53 (gcc 14, `-mcpu=cortex-a53`, `WAVENET_FRAMES=128`, multiframe convolution); compare with ModelTest
- [ ] Factory "Orange" boards built around A2-Lite + cab IR + light effects
- [ ] Snapshot buttons in Live
- [ ] Expression pedal / MIDI footswitch mapping from the app
- [ ] OTA updates: pull new agent/app files and pi-Stomp packages from the app
- [ ] Read-only root with a separate data partition (safe power pulls)

## Ideas
- [ ] 5 GHz hotspot by default once tested with Bluetooth coexistence
- [ ] Bluetooth MIDI for wireless footswitches
- [ ] Custom I2S audio board (PCM1808 + PCM5102A) instead of USB

## Done
- [x] Native board editor (chain, blocks, knobs, files, add/move/remove), scenes, gig view, presets
- [x] Tuner (pso-tuner, YIN), tap tempo, undo, unsaved-changes guard, one-tap bypass
- [x] Bluetooth audio in (A2DP sink) with volume, pan and latency modes
- [x] Demo mode; phone, landscape and tablet layouts; real-device screenshots in CI
- [x] Logo, adaptive and themed icons, DESIGN.md
- [x] Image build: Armbian + pi-Stomp MOD stack, stable and RT variants
- [x] Self-tuning buffer with dropout guard (never mid-song)
- [x] CPU isolation, IRQ pinning, performance governor
- [x] Hotspot / client Wi-Fi with fallback, unique board names
- [x] Agent API + Bluetooth LE service
- [x] NAM forced to A2-Lite; heavy A1 captures set aside
- [x] TONE3000 integration design (device flow) in the app
