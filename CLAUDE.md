# Working on piStompOrange

- Read SPEC.md first; keep it, README.md and TODO.md current with every change.
- Commit as the repo owner. No AI attribution in commits, PRs or files.
- Images are built only in GitHub Actions (`.github/workflows/image.yml`); the Armbian
  commit is pinned in `ARMBIAN_REF`.
- Everything that ends up in the image lives in `userpatches/` (`customize-image.sh`,
  `overlay/rootfs/`, `extensions/`). Shell scripts must pass `bash -n`; Python must compile
  with `python3 -m py_compile`.
- Never change the audio buffer while audio runs; changes apply at the next audio start.
- The Android app is in `android/` (Kotlin, Compose). Pedal traffic goes through the pedal
  `Network`; internet traffic (TONE3000) through the phone's internet network.
