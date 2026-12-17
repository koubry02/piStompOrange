# TODO

## Now
- [ ] First CI build of both images (stable v0.1, rt v0.2)
- [ ] First CI build of the Android app
- [ ] Flash both boards; check boot, hotspot, Bluetooth, Scarlett detection, sound
- [ ] 3-hour soak test on each image at its settled buffer: zero dropouts
- [ ] Measure real round-trip latency (loopback cable, `jack_iodelay`) for each rung

## Next
- [ ] Optimized NAM LV2 build for Cortex-A53 (gcc 14, `-mcpu=cortex-a53`, `WAVENET_FRAMES=128`, multiframe convolution); compare with ModelTest
- [ ] Factory "Orange" boards built around A2-Lite + cab IR + light effects
- [ ] Tuner in the app (mod-ui tuner over websocket)
- [ ] Snapshot buttons in Live
- [ ] Expression pedal / MIDI footswitch mapping from the app
- [ ] OTA updates: pull new agent/app files and pi-Stomp packages from the app
- [ ] Read-only root with a separate data partition (safe power pulls)

## Ideas
- [ ] 5 GHz hotspot by default once tested with Bluetooth coexistence
- [ ] Bluetooth MIDI for wireless footswitches
- [ ] Custom I2S audio board (PCM1808 + PCM5102A) instead of USB

## Done
- [x] Image build: Armbian + pi-Stomp MOD stack, stable and RT variants
- [x] Self-tuning buffer with dropout guard (never mid-song)
- [x] CPU isolation, IRQ pinning, performance governor
- [x] Hotspot / client Wi-Fi with fallback, unique board names
- [x] Agent API + Bluetooth LE service
- [x] NAM forced to A2-Lite; heavy A1 captures set aside
- [x] TONE3000 integration design (device flow) in the app
