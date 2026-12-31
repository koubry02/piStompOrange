# Working on piStompOrange

- Read HANDOVER.md and SPEC.md first; keep SPEC.md, README.md, TODO.md (and HANDOVER.md, DESIGN.md,
  docs/UX-AUDIT.md when they are affected) current with every change.
- Commit as the repo owner. No AI attribution in commits, PRs or files.
- Images are built only in GitHub Actions (`.github/workflows/image.yml`); the Armbian
  commit is pinned in `ARMBIAN_REF`.
- Everything that ends up in the image lives in `userpatches/` (`customize-image.sh`,
  `overlay/rootfs/`, `extensions/`). Shell scripts must pass `bash -n`; Python must compile
  with `python3 -m py_compile`.
- Never change the audio buffer while audio runs; changes apply at the next audio start.
- The Android app is in `android/` (Kotlin, Compose). Pedal traffic goes through the pedal
  `Network`; internet traffic (TONE3000) through the phone's internet network.
- Test locally before pushing (in `android/`): `./gradlew :app:assembleDebug` (and `:app:assembleRelease` after a dependency change: CI's release lint fails where debug passes), `../scripts/chain-test/run.sh`,
  `./gradlew :app:verifyPaparazziDebug` (re-record with `recordPaparazziDebug` when a screen changes on purpose,
  and look at the PNGs), `python3 scripts/board-test/test_board.py`, `python3 scripts/preset-test/test_presets.py`, `python3 scripts/led-test/test_leds.py`, `python3 scripts/log-test/test_logs.py` and `test_xrun.py`, `python3 scripts/midi-test/test_midi.py`, `bash scripts/hotplug-test/test_hotplug.sh`, `python3 scripts/looper-test/test_looper.py`, `test_ctl.py`, `test_jack.py`, `test_dry.py` and `test_clock.py <kits>` (needs jackd), `python3 scripts/tonematch-test/test_ctl.py`, `test_jack.py` (needs jackd), `test_tonemap_update.py`, `test_tonemap.py` (with `TONEMAP=<file>` for a published map) and `test_cabs.py` (and, with the render harness, its test_build.py and test_songs.py), `FAST=1 python3 scripts/jam-test/test_jam.py <kits>`, its `test_ctl.py` and `test_jack.py <kits>` (kits: `userpatches/overlay/rootfs/usr/lib/pso/jam/fetch_kits.sh <dir>`), `bash scripts/bt-test/test_bt_alsa.sh` (needs jackd, aplay, libasound2-plugins), `sudo python3 scripts/ab-test/test_sysupdate.py`, `test_quick.py`, `test_layout.py` and (with `eval "$(scripts/ab-test/setup.sh)"`) `test_boot.py` and `sudo -E python3 scripts/ab-test/test_e2e.py` (after a change to updates, the boot scripts, the card layout or `scripts/ab/`; stage 0 is never changed once a card is out), `python3 scripts/presets/test_factory.py` (after a change to a factory preset: edit `scripts/presets/make_presets.py`, run it, never edit the presets by hand) and (after a change to the
  In/Out/Split/Mixer plugin) `python3 scripts/clean-test/test_clean.py`, (after a change to the Pickup block) `python3 scripts/pickup-test/test_pickup.py` (retrain with its `train.py`, refit the acoustic body with `fit_body.py`; never edit `pickup_model.h` or `pickup_body.h` by hand). The band's chord network: retrain with `scripts/band-train/chord_train.py` (`CN_H=256`), never edit `jam/chordnet_model.h` by hand. No emulator needed. A built image: `scripts/image-check/check_image.sh`.
- Never copy into the image root with a plain `cp -a`/`rsync -a` (keeps the runner's uid; breaks Bluetooth and Wi-Fi).
- Lane edits exist twice: `board.py` (pedal) and `DemoGraph.kt` (demo). Change both, and add a step to
  both checks.
- UI copy: plain words a guitarist uses, no AI tells (see docs/UX-AUDIT.md): no status dots, no middle
  dots, no eyebrow labels, no fake telemetry, no instructions leaking into labels.
