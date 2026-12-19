# Store listing

Screenshots come from the screen tests (`android/app/src/test/snapshots/images/`), so they always show the
current app with the demo pedal. Re-record (`./gradlew :app:recordPaparazziDebug`) and copy these:

| Shot | File (device: `phone`, `tablet`, `tabletLand`) |
|---|---|
| Board with an amp open | `ScreensTest_boardAmp[<device>]_board-amp.png` |
| Lanes and mixer | `ScreensTest_mixerFourLanes[<device>]_*.png` |
| Gig mode | `ScreensTest_gig[<device>]_gig.png` |
| Presets with tags | `ScreensTest_presets[<device>]_presets.png` |
| A setlist | `ScreensTest_presetsSetlist[<device>]_presets-setlist.png` |
| Tuner | `ScreensTest_tuner[<device>]_tuner.png` |
| Tones (TONE3000) | `ScreensTest_toneDetail[<device>]_tone-detail.png` |
| Quick tour | `ScreensTest_tour[<device>]_tour.png` |

Google Play wants phone shots (16:9 or 9:16, at least 1080 px on the short side: the `phone` shots are
rendered at 2x, so scale them up 1.5x) and, for tablets, 7 and 10 inch shots (`tablet`, `tabletLand`).

A demo video is not made yet: record the tablet in landscape with the screen recorder, demo mode, about
30 s (board, open an amp, Gig, switch presets, tuner).

## Text

**Name:** piStompOrange

**Short description:** Run your piStompOrange guitar pedal from your phone or tablet.

**Full description:**
piStompOrange turns an Orange Pi Zero 3 and a USB audio interface into a guitar multi-effects pedal.
This app is its screen and its knobs.

- Build your sound: amp captures (NAM), cabinets, drives, delays, reverbs, in a chain you drag around,
  with lanes for parallel effects.
- Play live: big Gig buttons for scenes, stomps and presets, a tuner, tap tempo and a metronome.
- Keep it organized: tags, setlists for a gig, export and import presets as a zip.
- Get tones from TONE3000: try a capture while you play, keep the ones you like.
- Play along: stream music from your phone to the pedal over Bluetooth.
- Updates for the app and the pedal without reflashing.

Try it without a pedal: the demo pedal on the first screen shows every part of the app.
