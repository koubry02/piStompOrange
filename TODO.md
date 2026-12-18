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
- [ ] Drag a block down onto another lane (now from its menu); lane tags (A to D) drawn on the chain
- [ ] Renumber lanes after removing one in the middle (now A and C stay A and C)
- [ ] Real-screen renders here (Paparazzi) once Google Maven and Maven Central are reachable from the work machine
- [ ] Test lanes on the board: Split/Mixer plugin load in mod-ui, CPU of four lanes with NAM on two
- [ ] Amp-head visual for NAM blocks; motion pass; first-connection onboarding
- [ ] Store-quality screenshots and a demo video
- [ ] Test on the board: pso-click timing under load, parallel insert with stereo plugins, drag moves of 3+ places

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
- [x] Redesign after research (docs/UX-AUDIT.md): true black, Barlow, cell editor, footswitch gig view, AI tells removed
- [x] Every lane has its own "+" and Out label; "+ New lane" tile; pinch zoom with Fit; lane layout checked off the phone (scripts/chain-test)
- [x] Tones grouped by TONE3000 gear; cab IRs; full screen option
- [x] Lanes: four-lane Split (Y, A/B, crossover) and Mixer (level, pan, polarity per lane) plugins; lanes from any interface input to any output
- [x] One Back rule; closable block editor; drag and drop; parallel paths; tempo sheet and metronome; Play along page; settings as pages; cancellable TONE3000 sign-in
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
