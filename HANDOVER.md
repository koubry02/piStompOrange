# Handover

Everything the next person (or Claude Code session) needs to carry on with piStompOrange without the
chat history. Read this, then SPEC.md, then CLAUDE.md.

## 1. The owner and how he works

- Yassine Koubry (GitHub `koubry02`), guitarist. Commits go out as him:
  `Yassine Koubry <66688891+koubry02@users.noreply.github.com>`. No AI attribution anywhere (commits,
  PRs, files, comments).
- Hardware on his desk: two **Orange Pi Zero 3 (2 GB)**, a **Focusrite Scarlett Solo 4th Gen**, a
  **Samsung Galaxy S25 Ultra** phone and a **Galaxy Tab S6 Lite** tablet (the main device on stage).
- He tests the APK on his phone and sends screenshots. Expect short, blunt messages, often several in a
  row while you work. Typos are normal; read for intent.
- What he wants, in his words over the project: "ready to flash", "max performance, no audio cutting",
  "think neuraldsp", "no ai slop", "professional", "rival the big guys", "keep it flexible", "do your
  homework, no bs". Docs early and always current ("Do the md! Do not forget about them").
- Design reviews: he asked for four personas to criticise every design change and said "I need these 4
  happy": a working guitarist, a UI designer, a UX designer and a visual designer. REVIEW.md holds the
  last full round; use the same four for any new screen.
- He dislikes: AI-looking UI (status dots, pills everywhere, eyebrow labels, middle dots, fake
  telemetry, instruction text in labels), dialogs that can't be closed, things that open the browser
  without asking, hidden gestures with no alternative, waiting 10 minutes for CI screenshots.
- Prefers targeted fixes over rewrites, and plain words a guitarist would use.

## 2. What the project is

A ready-to-flash image for the Orange Pi Zero 3 running the MOD stack (jack2, mod-host, mod-ui and
plugins from pi-Stomp's arm64 packages, plus NAM), and an Android app that controls it like a Quad
Cortex / Helix editor. Repo: https://github.com/koubry02/piStompOrange (public, branch `main`).

Two image variants, built side by side:

| | Kernel | Default buffer |
|---|---|---|
| v0.1 stable | Armbian 6.18 low-latency | 128 x 3 |
| v0.2 rt | same kernel rebuilt PREEMPT_RT (extension `pso-rt`) | 128 x 2, self-tunes |

The pedal makes its own Wi-Fi hotspot `piStomp-XXXX` on 5 GHz (falls back to 2.4 GHz; factory password `pistompwifi`, which the first
phone that connects replaces with a strong one; paired phones read it over BLE; the pedal is headless), advertises over BLE, and
runs an HTTP agent on port 8090 that the app talks to. mod-ui stays available as the "Classic editor".

## 3. Where things are

```
.github/workflows/image.yml     Images: matrix stable/rt, Armbian pinned at ARMBIAN_REF, release "latest";
                                job plugins builds NAM (NAM_REF) for the A53, job update packs overlay/rootfs as pso-update.tar.gz,
                                job abtest runs the A/B tests, build turns Armbian's image into the A/B card and the full update
.github/workflows/android.yml   App: lane check + Paparazzi verify, then APK to release "latest" (~3 min)
userpatches/customize-image.sh  runs inside the image: packages, users, overlay, builds C tools and plugins
userpatches/extensions/pso-rt.sh  PREEMPT_RT kernel config
userpatches/update-key.sh       CI only: Ed25519 key pair from the PSO_UPDATE_SECRET secret (signed updates)
scripts/ab/                     CI: Armbian image -> A/B card (make_card_image.py), system -> full update (make_update.py)
scripts/ab-test/                A/B tests: boot scripts in U-Boot under qemu, updaters, card layout, end to end
usr/lib/pso/boot/               the card's boot scripts: stage0.cmd (never updated), boot.cmd (stage 1)
usr/local/sbin/pso-sysupdate    full updates and the pedal's side of the boot scripts (docs/UPDATES.md)
userpatches/overlay/rootfs/     files copied into the image
  usr/lib/pso/agent.py          HTTP API (port 8090), BLE, metronome, Bluetooth audio, TONE3000 uploads,
                                preset library (tags, setlists, plays, own order, zips with models and name clashes,
                                ~/data/pso-presets.json), Wi-Fi scan, home networks (three, join result)
  usr/lib/pso/midi.py           MIDI foot controllers: aseqdump on every input, learn, mappings (~/data/pso-midi.json),
                                Katana (Roland DT1) messages by address, Bluetooth MIDI search/connect via bluetoothctl
  etc/avahi/services/pso.service  mDNS `_pso._tcp` so the app finds the pedal on home Wi-Fi
  usr/lib/pso/board.py          live model of the current board from mod-ui's websocket; all lane edits
                                (also effect groups `category_of`, and capture/restore of unsaved edits across an audio restart)
  usr/lib/pso/tune.py           self-tuning buffer (never changes while audio runs)
  usr/lib/pso/looper/           pso-looper: looper.h (the realtime core) and pso-looper.c (its JACK client)
  usr/lib/pso/looper_ctl.py     the agent's side of the looper (start, commands, tempo, saved loops)
  usr/lib/pso/jam/              pso-jam: analysis.h (listening), follow.h (following), jam.h (drums, bass, sequencer),
                                jam_load.h, styles.txt, kits.txt, fetch_kits.sh + install_kits.py (the kits); docs/JAM.md
                                chordvote.h (the chord vote), chordnet.h (the network hearing the notes; its weights
                                chordnet_model.h are generated by scripts/band-train/chord_train.py: docs/BAND-PLAN.md)
  usr/lib/pso/tonematch/        pso-tonematch (tonematch.h), lv2render.c (pso-lv2render), demucs patch, rigs.json,
                                tonemap.txt, fingerprints.txt; docs/TONEMATCH.md
  usr/lib/pso/tonebuild.py      the tone builder; presetgen.py the preset writer (shared with make_presets.py)
  usr/lib/pso/tonematch_ctl.py  tone match, the agent's side
  usr/lib/pso/jam_ctl.py        the agent's side of Jam (start, commands, one tempo with the board)
  usr/lib/pso/linein.h          stdin lines for the JACK programs (no stdio buffering behind poll)
  usr/local/sbin/pso-bt-alsa    the ALSA device Bluetooth audio plays into (volume control on a card that is there)
  usr/lib/pso/prepare_content.py  factory presets in (all other boards out), NAM model prep
  usr/lib/pso/presets/          the 20 factory presets, written by scripts/presets/make_presets.py (do not edit by hand)
  usr/lib/pso/cabir.py          the built-in cab IR (piStompOrange 2x12.wav), made at build time
  usr/lib/pso/emptyboard.py       the Empty preset (written by the image and again by the agent when needed)
  usr/lib/pso/pso-tuner.c       JACK tuner (YIN)
  usr/lib/pso/pso-click.c       JACK metronome
  usr/lib/pso/routing/          pso-routing.lv2: Split (4 lanes, Y / A-B / crossover), Mixer, In (with the pickup
                                built in, the input menu's Pickup switch), Out, and Pickup (pickup.h; its network pickup_model.h and acoustic body pickup_body.h are
                                generated by scripts/pickup-test/train.py and fit_body.py: docs/PICKUP.md)
  usr/local/sbin/pso-*          network, Bluetooth sink, audio config, first boot, tuning scripts
  etc/systemd/...               services and overrides (CPU isolation, priorities)
android/app/src/main/java/com/koubry/pistomporange/
  PedalViewModel.kt   all app state and actions (one ViewModel)
  PedalLink.kt        HTTP to the pedal over the pedal Network
  PedalBle.kt         BLE scan and fallback control; writes a home network to the Wi-Fi characteristic
  HomeWifi.kt         Wi-Fi code parser, the phone's Wi-Fi name, PedalFinder (NsdManager for `_pso._tcp`)
  Midi.kt             MIDI models (state, mapping, setup defaults) and the words for each action
  Models.kt           Block, Lane, Jack, Control, BlockDetail... (plain Kotlin)
  ChainPlan.kt        where every block, cable, "+" and label goes on the Board, and ChainMath (pan/zoom/reveal arithmetic); plain Kotlin, tested
  DemoGraph.kt        Kotlin port of board.py's graph rules, for demo mode and tests
  DemoPedal.kt        pretend pedal answering the same API (demo mode, tests, screenshots)
  Tone3000.kt         TONE3000 API client (device-flow sign-in, browse by gear and format, models, download)
  TonePlan.kt         where a TONE3000 capture plays on the preset (amp, full rig, pedal, outboard, IR), checked in chain-test
  Prefs.kt            SharedPreferences
  Share.kt            files to the share sheet (terminal .txt, preset zips) through the FileProvider
  ui/App.kt           navigation, Back rule, overlays, TONE3000 sign-in dialog, quick tour, Sheet (inline in tests)
  ui/BoardScreen.kt   preset header, scenes, chain host, block editor (Inspector), effect browser
  ui/Chain.kt         the chain view (draws ChainPlan), BoardCamera (pan, fling, pinch, reveal), drag and drop, block menu, jack sheet
  ui/GigScreen.kt     stage view; ui/Tempo.kt tempo sheet; ui/Tuner.kt (Mute while tuning); ui/BtAudio.kt Play along
  ui/PlayScreen.kt    Play tab: Band, Looper, Play along, Tone match tiles, the band and looper pads; LibraryTitle
                      ("Presets  Tones", the shared tab's title)
  ui/ToneMatch.kt     Tone match: listen, the guitars, Try it, Use this, Earlier listens, TONE3000 rig lookup
  ui/Jam.kt, ui/Looper.kt   Band and Looper pages and their strips
  ui/Screens.kt       Pedals, Tones, Settings pages, pedal status sheet, classic editor
  ui/Library.kt       Presets: sort, style filter, setlists and their editor, preset menu (tags, volume, export),
                      Arrange presets, import preview dialog
  ui/Controllers.kt   Foot controllers page, learn dialog, action picker, setup for any controller
  ui/PedalFiles.kt    Amps and cabinets on the pedal: list, which presets use each, default amp, rename, delete
  ui/Controls.kt      knobs, cells, buttons, rows; ui/Theme.kt tokens, category colours, Barlow font
android/chaintest/    off-phone check of lanes and the board camera (JVM module compiling the app's plain files); scripts/chain-test/run.sh runs it
android/app/src/test/ ScreensTest.kt (Paparazzi): every screen x 4 devices; PNGs in android/app/src/test/snapshots/images
scripts/board-test/   board.py against a fake mod-ui
scripts/preset-test/  agent.py's preset library (tags, setlists, zips with models, plays, order), Wi-Fi scan, home networks
scripts/midi-test/    midi.py: ports, messages, Katana messages, learn, mappings, tap tempo, Bluetooth search
scripts/led-test/     test_leds.py: board LED patterns (leds.py) against a fake /sys/class/leds
scripts/hotplug-test/ test_hotplug.sh: interface plugged in and out (pso-audio-restart hotplug), fake /proc/asound
scripts/presets/render/  renders the presets through the pedal's arm64 plugins under qemu (setup.sh, then render.py);
                      torture.py puts every picked effect through a loud start, a dirty heap and a second copy
scripts/looper-test/  the looper: core (test_looper.py), agent side (test_ctl.py), real JACK (test_jack.py)
scripts/tonematch-test/ tone match: reading (test_tonematch.py), agent side (test_ctl.py), builder under qemu
                      (test_build.py), real songs against their stems (test_songs.py); the data it ships (make_*)
scripts/jam-test/     Jam: core and styles (test_jam.py <kits>), agent side (test_ctl.py), real JACK (test_jack.py <kits>)
scripts/bench/nam/    NAM speed and output, build against build (CI: .github/workflows/bench.yml, on arm64)
scripts/presets/      make_presets.py writes the 20 factory presets from plugins.json (the plugins' ports, made by lv2db.py
                      from the plugin bundle's TTL); test_factory.py checks them (CI runs it)
scripts/image-check/  check_image.sh: a built .img.xz read with debugfs (ownership, Wi-Fi and Bluetooth pieces, services); CI runs it before release
docs/UX-AUDIT.md      research on the big modelers, AI tells, Back rules, every control and what it does
docs/STORE.md         which snapshots are the store screenshots, and the store text
docs/app-design.pdf   older design PDF made from real screens (predates lanes; regenerate when needed)
DESIGN.md REVIEW.md SPEC.md README.md TODO.md CLAUDE.md
```

Gradle wrapper 8.11.1 is in `android/`. Local builds need an Android SDK with platform 35 and build-tools 35
(`sdk.dir` in `android/local.properties`, which is git-ignored). In the Claude Code cloud container: install
the command-line tools to `/opt/android-sdk` (`sdkmanager "platforms;android-35" "build-tools;35.0.0"`).
Maven Central answers 429 to that container's Gradle; a local init script (`~/.gradle/init.d/mirror.gradle`,
not in the repo) puts Google's mirror `https://maven-central.storage-download.googleapis.com/maven2/` first.

## 4. How the Board works (lanes)

This was the last big piece of work and the part he pushed on hardest ("multiple lanes, keep it
flexible", "multiple in and outs, depends on the audio interface").

- The pedal side is a port-level graph in `board.py`. Interface jacks are nodes of their own
  (`/graph/capture_N`, `/graph/playback_N`, from mod-ui's `add_hw_port`, so a bigger interface shows
  more jacks). Edits keep stereo as stereo and dual-mono Split lanes don't double up.
- A **Split** (our LV2, up to 4 stereo lanes A to D) and its **Mixer** (level, pan, polarity per lane,
  output level) make a parallel section. "Split into lanes here" wraps a block; lanes B to D start empty.
  Moving the Split left or the Mixer right takes a neighbour into lane A.
- A **lane** is a row: In label, blocks, a "+" right after the last block, Out label at the right edge.
  Tap In/Out to choose jacks.
- An **empty lane** is an input wired straight to outputs (snapshot `ins[].direct`). It plays the input
  dry until the first effect; that effect goes in through `newlane`, which removes the dry connection.
  Removing the last block of a lane also leaves an empty lane (same rule, it falls out of `detach`).
- The text-less "+" under everything opens the New lane sheet (input, outputs, Add lane).
- The app never computes geometry ad hoc: `planChain()` turns the snapshot into cells and cables,
  `ChainGeo` turns cells into pixels, `Chain.kt` draws it. Pan and zoom: `BoardCamera` in `Chain.kt`, its
  arithmetic in `ChainMath` (checked by chaintest). Fits the screen (70 to 100 %) by default; one finger pans
  both ways and flings; pinch 50 to 160 % around the fingers; double-tap the empty board for 100 % or fit;
  "Fit" to go back; scroll bars when the board overflows; a selected or new block scrolls into view.
- Every lane edit exists twice, in `board.py` and `DemoGraph.kt`. Change both; add a step to
  `scripts/board-test` and the chain test (`android/chaintest/src/test/kotlin/ChainTest.kt`).

Known gaps: lane letters don't renumber after removing a middle lane (A and C stay A and C); moving a
block between lanes is only in its menu (no drag down); the Split/Mixer plugins and lane edits have not
yet run on a real board.

## 5. Testing

Fast, local, no phone or emulator (in `android/` unless noted):

```sh
./gradlew :app:assembleDebug                 # the app
../scripts/chain-test/run.sh                 # lanes: demo pedal through 21 edits, checks, PNG per step in chaintest/build/chain
./gradlew :app:verifyPaparazziDebug          # every screen vs the recorded snapshots (about 20 s)
./gradlew :app:recordPaparazziDebug          # re-record after a deliberate change, then look at the PNGs
python3 ../scripts/board-test/test_board.py  # board.py against a fake mod-ui
python3 ../scripts/preset-test/test_presets.py  # preset library and Wi-Fi scan
python3 ../scripts/led-test/test_leds.py      # board LED patterns
python3 ../scripts/midi-test/test_midi.py     # MIDI foot controllers
bash ../scripts/hotplug-test/test_hotplug.sh  # interface plugged in and out
python3 ../scripts/presets/test_factory.py    # factory presets
# image scripts (repo root)
bash -n userpatches/customize-image.sh; python3 -m py_compile userpatches/overlay/rootfs/usr/lib/pso/*.py
scripts/image-check/check_image.sh piStompOrange-v0.1.N-stable-orangepizero3.img.xz  # a built image, no boot
```

Snapshots (`app/src/test/java/.../ScreensTest.kt`): Paparazzi starts `PedalViewModel` on a small
`Application` over its own context (no Bluetooth or Wi-Fi services there), with `Dispatchers.Main` set to
`Unconfined`, runs `startDemo(poll = false)` and renders `App(vm)` on four devices: phone 1080 x 2340 at
420 dpi in portrait and landscape (the S25 Ultra's default resolution) and Tab S6 Lite 1200 x 2000 at 240 dpi
both ways. Board, Board with the amp / delay / mixer / four-lane mixer editor, Board zoomed, Gig, Presets (and with
a setlist), Tones, Settings and its pages, Wi-Fi with networks found, Tuner, Connect, the effect browser, tempo and
pedal status sheets, the quick tour. Bottom sheets are separate windows Paparazzi doesn't draw, so `Sheet` in
App.kt draws them in place when `LocalInlineSheets` is true (the tests' Host sets it, and gives a do-nothing
ActivityResultRegistry for the file picker). Limits: one frame only (animations such as the reveal scroll don't
play). The PNGs are
scaled to 1000 px high.

CI: Images build only on changes under `userpatches/` (about an hour, and a new push cancels the running
one); App builds on changes under `android/`. Both publish to the rolling `latest` prerelease. Without
the secrets `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD` and `ANDROID_KEY_ALIAS` the APK is
debug-signed, so he has to uninstall before installing a new build. Setting those secrets is for him.

## 6. State on 18 Dec 2026 (evening)

Released (`latest`): images v0.1.10 stable and v0.2.10 rt (with the lanes work) and APK 18. Flashed on both
boards: no Bluetooth and no hotspot. Cause: `customize-image.sh` copied the overlay with `cp -a`, which kept the
build runner's uid 1001 on `/`, `/etc`, `/usr` and all our files (every image so far had this). systemd won't
create service folders under a folder that isn't root's ("unsafe path transition"), so bluetoothd
(`StateDirectory`, `ConfigurationDirectory`) and tmpfiles fail at boot. Fixed on main: the copy no longer keeps
owners, the build fails if anything is not root's, and `scripts/image-check/check_image.sh` checks each image in
CI before release (on v0.1.10 it reports the 1001 owners). Also on main: `aw859a-bluetooth` and `pso-network`
keep retrying (the network one reloads the Wi-Fi driver if `wlan0` is missing), and the agent starts
Bluetooth LE as soon as an adapter appears or bluetoothd comes back. The next Images build must be flashed and
tried on the boards.

Done and in the app: redesigned UI (true black, Barlow Semi Condensed, cell editor, category colours,
no AI tells), one Back rule, closable block editor, drag to move, long-press menus, scenes, Gig view,
tuner, tap tempo and metronome, Play along (Bluetooth audio in, volume, pan, delay mode), Settings as
pages, TONE3000 sign-in that can be cancelled and never opens the browser by itself, Tones grouped by
gear (Amps, Amp + cab, Pedals, Cab IRs, Outboard; Trending, Newest, Favorites), cab IR uploads, lanes
with Split and Mixer, empty lanes, multiple inputs and outputs, board pan and zoom, full screen and keep the
screen on (Settings, This phone), demo mode. Touch pass (docs/UX-AUDIT.md, last section): one-finger pan both
ways with fling, pinch around the fingers, double-tap, scroll bars, reveal of selected and new blocks, bigger
block targets, editor scroll bar, value in the editor header while dragging, switch-style on/off cells, tap
tempo on touch-down. Not yet tried on a real phone.

Never run on hardware yet (needs his boards): the images since v0.1.4, pso-click timing under load,
pso-routing.lv2 loading in mod-ui from `~/.lv2/pso-routing.lv2`, lane edits with real stereo plugins,
CPU with four lanes and NAM, IR "Play it now", Bluetooth sink latency modes, the RT kernel with the
UWE5622 Wi-Fi driver.

### 19 Dec 2026: on the claude branch, not yet on main or built

All of it is on main since 3c3c1e9 (the owner asked for no builds until everything was done; that push started
them): kernel locked to v6.18.68 (`pso-base`, the LED build failed on
6.18.69's patches), Startup time page, level meters and Input level, Direct Monitor off, In/Out trim and levels,
developer terminal, the security work (SPEC "Security"). v0.1.11 / v0.2.11 (ownership fix) were flashed with
EtchDroid straight from the `.img.xz`: the board didn't start at all, not even an address over Ethernet. The image
itself checked out (bootloader at 8 KiB, root filesystem fine); EtchDroid doesn't unpack `.xz`. Next flash: unpacked.

### 19 Dec 2026, dev round (one commit, one Images and one App build)

The owner listed the open dev items and said work on all of them except dropout trace, MIDI and AIRSTEP, the
looper, and spreading the chain across cores. Done: terminal (native command line, Export .txt), Update available
on start, signed updates (opt-in: needs the `PSO_UPDATE_SECRET` repository secret, which can't be set from the
Claude container; the Actions secrets API answers 403 there), new units in an update enabled, lane polish (drop on
another lane, letters, renumber, hold to remove an empty lane), full-screen value panel, amp-head NAM face, presets
(tags, sort, filter, setlists, Preset volume, zip export/import), TONE3000 load more and size filter, networks the
pedal hears for home Wi-Fi, quick tour, screen fade, sheet snapshots, power-pull safety (commit=5, fsck, sync).
Not done, with reasons in TODO.md: spillover (mod-ui removes all plugins when loading a board), read-only root and
A/B updates (a new partition layout that needs a board to test on; a mistake leaves a headless pedal that won't
start), preset zips with models and IRs, a demo video.

## 7. What he asked for most recently (keep these working)

1. "Parallel? I meant whole lines in parallel, merge and split (mix and pan them)": lanes, Split, Mixer.
2. "We can have multiple lanes, keep it flexible. Multiple ins and outs, depends on the interface."
3. Lanes didn't reach their outputs and new lanes had no "+": fixed by per-lane ends in ChainPlan.
4. "Instead of writing new lane from another input, just a plus block", then "put the new lane button a
   bit more down and remove its text": a text-less "+" 24 dp under the last row.
5. "The add block button on the second and additional lanes should be next to the block, not at the
   end": "+" right after each lane's last block.
6. "We can add a lane without blocks at first, it shows an add block button": empty lanes.
7. Zoom in/out and auto scale, "if it's proper": fit by default, pinch, Fit.
8. Full screen option to hide the status bar.
9. TONE3000 has amps, whole setups and other types; group them using the metadata. Later: "be smart about
   the NAM and TONE3000 integration": the list keeps its place, AIDA-X filter, and Play it now proposes
   adding or swapping in a NAM block (NAM amp, NAM amp+cab, NAM pedal, NAM outboard) and turning a cab off.
10. "Screenshots on GitHub Actions are shitty, find a way to test here quickly; don't generate the PDF
    and shots there": local checks; Paparazzi snapshots now; the emulator job is gone.
11. "Set up the local build and Paparazzi, then a UX and QoL pass: interactions, touch, pinch, scrolls;
    research best practices and books on touch UX": done (docs/UX-AUDIT.md, REVIEW.md section 5).
12. "I flashed both images, the app shows nothing, no Bluetooth no Wi-Fi": root ownership fix, retries, image
    check (section 6). "The Wi-Fi and Bluetooth need to work." Work directly on main.
13. "Can we control the LED to show ready to pair, paired, error": green/red patterns from the agent
    (SPEC "Board LEDs"). Not yet seen on the board.
14. "Do all": boot time shown in Settings (target 5 s, 10 s at most, trimming still to do), Settings reachable from
    the main app, keep awake that works, signal levels and a way to find the right interface level, gain and pan for
    each input and output, root SSH from the app. "Cancel the LED build, we build when we're done and test all."
15. "Keys only, and the possibility to change the Wi-Fi password in the app; it needs to be secure (Bluetooth and
    Wi-Fi)": SPEC "Security".
17. v0.2.11 rt flashed unpacked: no Wi-Fi, Bluetooth or Ethernet. The board's LED showed the kernel heartbeat at
    zero load (two blinks every 1.27 s), so Linux runs but the system never got busy. Seen in the image: `/home`
    missing (above). The LED the owner sees as green follows the `red:status` heartbeat, so `leds.py` now maps green to `red:status`
    driven inverted (SPEC "Board LEDs"); the red LED's wiring is a guess until seen.
    Over Ethernet (`end0`) the board was fine except the hotspot: NetworkManager's AP (wpa_supplicant) first timed
    out ("Failed to initialize AP interface"), came up with PMF set to optional, and still no phone could join; nothing
    reached wpa_supplicant. hostapd on the same chip works: the phone joined, finished the WPA2 handshake and got
    10.42.0.225. The hotspot is now `pso-hotspot.service` (hostapd plus dnsmasq). Found by running Claude Code on the
    board through Remote Control (`claude remote-control` in tmux, folder `/root/work`).
16. "Do the API login token too": a key per pedal for the API off the hotspot, the editor and file manager behind
    a firewall, "Sign out other phones" (SPEC "Security").
- "Curate the best of the best. No shitty stuff": `picks.json` (116 of 545) marks `best` in `/api/plugins`; the add
  sheet shows those, "Show all effects" the rest. Reasons and sources in docs/EFFECTS.md. Visual EQ dropped for now.

Christmas 2026 round (all in SPEC, docs/TONEMATCH.md, docs/JAM.md, docs/UX-AUDIT.md):
- Bottom bar Board, Gig, Play, Presets, Settings; Tones shares the Presets tab ("Presets  Tones").
- Tone match: per-listen folders, the last 10 kept (`/var/lib/pso/tonematch/listens`), Try it from a trial folder
  outside the presets, Build again, TONE3000 rig lookup; the tone map has its own workflow and release (images never
  wait for it; the key in `tonemap_key.sh`).
- Band: the drummer trained on the Groove MIDI Dataset (`jam/drummer.h`, `drummer.bin`, `train_drummer.py`).
- Looper count-in; tuner mute; pedal curves and page turners (rest of MIDI deferred); QoL (redo, Back to <preset>,
  saved block settings, last tab).

## 8. Suggested next steps, in order

From the board session on v0.2.21 (19 Dec, evening; the owner flashed it with app 24): the CPU sat at 480 MHz
(`MAX_SPEED=0` in our `/etc/default/cpufrequtils`) and NAM dropped out tens of thousands of times; the agent filled
the HDMI screen with tracebacks from phones dropping connections. Fixed for the next image (CPU ceiling, USB IRQs
above JACK, quiet agent, status screen, `/api/diag`, retrying mod-host and pso-btsink). On the next flash check:
`cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq` (1416000), `journalctl -b -u jack | grep -c XRun` near 0
after playing through NAM, `systemctl --failed` empty, and why pso-btsink failed if it still does.
Later the owner reported: Play along pairs but no sound, Audio engine slow to start and restart, the app always shows
no preset. Fixed for the next image: pso-btsink comes back with JACK, BlueALSA gets only codecs it has, the preset
name (bare-path answer from mod-ui), no 8 s wait for a missing interface on restarts. Startup time to be measured
again at full CPU speed.
On 20 Dec the owner reported Add effect never fills and Play along connects with no sound. Add effect: mod-ui's
`/effect/list` (TreeFallSound and upstream) sends `iotype`, never `ports`; board.py filtered on ports, so every effect
was dropped and nothing was ever cached (fixed, board-test has the real format). Play along: cause not known from
here; the status now says why (`problem`), and "Playing now" lists only a device with an A2DP link (before, any
connected device, a phone on BLE for the app too, showed as playing).

0. Read Startup time on the board after the first boot trims and go after the slowest step (likely mod-ui).
1. Flash the next Images build unpacked (v0.1.13 / v0.2.13 or later: the hostapd hotspot) (it passed `check_image.sh`) and check hotspot and Bluetooth on both boards. If
   either is still missing, get `systemctl --failed`, `journalctl -b -u aw859a-wifi -u aw859a-bluetooth -u
   bluetooth -u pso-network -u pso-agent` and `dmesg | grep -iE 'uwe|sprd|wcn|wlan|blue'` (Ethernet, then the app's
   Terminal; SSH from a computer takes keys only now).
2. Get feedback on the touch pass from the phone and tablet (fling speed, pinch feel, double-tap).
3. On the board: the dev round above (preset zips, setlists in Gig, Preset volume, Wi-Fi scan with the hotspot on,
   the terminal's command line, an update with and without a signature once the secret is set).
4. Regenerate docs/app-design.pdf from the Paparazzi images when the screens settle.
5. The rest of TODO.md (read-only root, spillover). A/B updates are built and tested in emulation
   (docs/UPDATES.md); the first A/B card on a real board is the next big check (TODO.md, Updates).

## 9. Gotchas

- Armbian leaves `/home/*` out of the image unless `INCLUDE_HOME_DIR=yes` (set in `pso-base`). Every image up to
  v0.1.11 / v0.2.11 shipped without `/home/pistomp`: no plugins in `~/.lv2`, no pedalboards, no user files.
  `check_image.sh` checks for them now.
- Booting the image's root file system on a desktop: `qemu-system-aarch64 -M virt` with a Debian cloud arm64 kernel
  and an initramfs made in a chroot of the image (the sunxi kernel has no virtio). That's how the missing `/home` and
  browsepy's missing Flask showed up; Ethernet came up fine there.

- mod-ui's `/pedalboard/current` answers with the bare bundle path, not JSON. `modui_get` (json.loads) failed on it
  without a word, so until the image after v0.2.21 the agent never knew which preset played: the app showed no preset,
  the chain snapshot and "Sound (preset playing)" stayed empty. Use `modui_text` for such calls.
- Bluetooth audio in (`pso-btsink`) is `BindsTo=jack.service`: every audio restart stopped it for good until
  `jack.service` got `Wants=pso-btsink.service`. Debian's BlueALSA has no AAC; an unknown `--codec` stops the daemon.
- Pedal updates (`pso-update`) replace only files from `overlay/rootfs` and keep `pso.conf`, the pedal identity,
  the variant and `/etc/pso/update-key.pem`. An image with that key takes signed updates only: if the secret is
  ever changed, those pedals need a reflash (or the old secret back). The trial verify (`pso-update-verify`, 3 minutes after apply) rolls back if the agent doesn't answer.
- Full updates (A/B, docs/UPDATES.md): stage 0 (`usr/lib/pso/boot/stage0.cmd`, /boot.scr on the card) is never
  updated once a card is out: change stage 1 (`boot.cmd`, bump `pso_boot_version`) instead, and run
  `scripts/ab-test/test_boot.py`. The manifest must always name the updater (`{"updater": {"name", "sha256"}}`):
  older pedals use it to fetch the updater that knows the newer format. Keep `pso-sysupdate` one self-contained file.
  The boot state format is shared by U-Boot and pso-sysupdate; `PSO_` names only.
  Anything outside the overlay (packages, kernel, plugins built in `customize-image.sh`) needs a new image, except
  our own `pso-routing.lv2`: CI builds it for aarch64 into the update and `pso-update` installs it (next audio start).
- The NAM plugin is built in CI (`plugins` job, cached by `NAM_REF`); if that job fails the image keeps pi-Stomp's
  older build (no A2) and the Images run shows a warning.
- mod-ui answers `/effect/disconnect` before it drops the connection from its list, and factory pi-Stomp boards
  often wire stereo effects to one side only (`stereo_fixes` in `board.py` repairs that after each load and saves the
  board once, only while that same load is the current one: see "One load at a time" in SPEC.md). Load presets
  through `load_preset`/`load_bundle` in `agent.py`, never with a bare `/pedalboard/load_bundle/` post.
  `set_output`/`set_input` change only the connections that differ and check them afterwards.
- Never change the JACK buffer while audio runs; buffer changes apply at the next audio start (`tune.py`).
- Pedal requests must go through the pedal `Network` (`PedalLink`); TONE3000 through the phone's
  internet network. Mixing them breaks one or the other.
- `board.py` is fed by mod-ui's websocket; edit through mod-ui's HTTP API (`/effect/add|connect|...`),
  never straight to mod-host, or the classic editor and the app drift apart.
- `list_plugins` hides the Split, Mixer, In and Out; Split/Mixer come from the lane actions, In/Out from the jack levels.
- `board.py` has two graphs: `raw` (what mod-ui has) and `conns` (In/Out folded away). Read `conns`, connect and
  disconnect through `_connect`/`_disconnect` (they map jacks onto In/Out); only `_ensure_io` touches raw ports.
- `pso.conf` is loaded by root's shell scripts: write it only through `write_conf` (single quotes), never with
  string formatting.
- Bluetooth commands need a paired phone, and the pedal pairs only for 3 minutes after power-on. A phone that
  forgot the pairing needs the pedal switched off and on.
- Demo mode is also the test fixture: keep `DemoPedal` answering every endpoint the app calls.
- MIDI is read from ALSA's sequencer, not JACK: a Bluetooth controller is a sequencer port only if Debian's bluetoothd
  has BlueZ's MIDI support (the image check warns). What the AIRSTEP Kat sends over Bluetooth with no Katana attached
  is not known yet; learn takes anything (CC, PC, notes, Roland SysEx), so the controller setup works with whatever it sends.
  Checked online (Dec 2026): Debian builds bluez with `--enable-midi` (bookworm 5.66 and sid 5.85 debian/rules), so
  BLE MIDI devices become sequencer ports. XSONIC lists Bluetooth MIDI as missing on the Kat Edition: its Bluetooth
  bridges the BTS app to the amp, the amp is on USB. No open project uses the Kat; Katana SysEx is documented in
  snhirsch/katana-midi-bridge (`F0 41 dev 00 00 00 33 12 addr data sum F7`, editor mode `7F 00 00 01 = 01`).
  The UWE5622 must be peripheral (the app) and central (the Kat) at once: untested.
- The app's MainActivity is `singleTask` so a zip opened from Files lands in the running app (`onNewIntent`).
- Images: everything that ends up in the image lives in `userpatches/`; `bash -n` and `py_compile` must
  pass. Don't commit `__pycache__`.
- Never copy into the image root with plain `cp -a` or `rsync -a`: the files keep the runner's uid, and a
  non-root `/` or `/etc` breaks systemd's service folders (no Bluetooth, no hotspot). Use
  `--no-preserve=ownership`; the build and `check_image.sh` fail otherwise.
- Nothing slow in an audio callback: on the A53 a block of 128 samples is 2.7 ms and the x86 dev box is about 8 times
  faster. The band's drummer network and bass search once ran at each bar line in pso-jam's callback (3 to 4.5 ms on
  the board) and every bar line dropped out; they are planned a bar ahead on its main thread now (SPEC, the band).
  Time a callback's worst block on x86 before shipping anything that runs once a bar or once a beat.
- A service that talks to JACK needs `JACK_PROMISCUOUS_SERVER=jack` (the server runs as user jack); pi-Stomp's
  `wait-for-jack.sh` inherits the unit's environment. The same goes for programs the agent starts (Tone match's recorder lacked it up to
  v0.2.97).
