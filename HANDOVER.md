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

The pedal makes its own Wi-Fi hotspot `piStomp-XXXX` (password `pistompwifi`), advertises over BLE, and
runs an HTTP agent on port 8090 that the app talks to. mod-ui stays available as the "Classic editor".

## 3. Where things are

```
.github/workflows/image.yml     Images: matrix stable/rt, Armbian pinned at ARMBIAN_REF, release "latest"
.github/workflows/android.yml   App: APK to release "latest" (~2 min); emulator shots only on manual run
userpatches/customize-image.sh  runs inside the image: packages, users, overlay, builds C tools and plugins
userpatches/extensions/pso-rt.sh  PREEMPT_RT kernel config
userpatches/overlay/rootfs/     files copied into the image
  usr/lib/pso/agent.py          HTTP API (port 8090), BLE, metronome, Bluetooth audio, TONE3000 uploads
  usr/lib/pso/board.py          live model of the current board from mod-ui's websocket; all lane edits
  usr/lib/pso/tune.py           self-tuning buffer (never changes while audio runs)
  usr/lib/pso/prepare_content.py  factory boards, NAM model prep
  usr/lib/pso/pso-tuner.c       JACK tuner (YIN)
  usr/lib/pso/pso-click.c       JACK metronome
  usr/lib/pso/routing/          pso-routing.lv2: Split (4 lanes, Y / A-B / crossover) and Mixer
  usr/local/sbin/pso-*          network, Bluetooth sink, audio config, first boot, tuning scripts
  etc/systemd/...               services and overrides (CPU isolation, priorities)
android/app/src/main/java/com/koubry/pistomporange/
  PedalViewModel.kt   all app state and actions (one ViewModel)
  PedalLink.kt        HTTP to the pedal over the pedal Network
  PedalBle.kt         BLE scan and fallback control
  Models.kt           Block, Lane, Jack, Control, BlockDetail... (plain Kotlin)
  ChainPlan.kt        where every block, cable, "+" and label goes on the Board (plain Kotlin, tested)
  DemoGraph.kt        Kotlin port of board.py's graph rules, for demo mode and tests
  DemoPedal.kt        pretend pedal answering the same API (demo mode, tests, screenshots)
  Tone3000.kt         TONE3000 API client (device-flow sign-in, browse by gear, models, download)
  Prefs.kt            SharedPreferences
  ui/App.kt           navigation, Back rule, overlays, TONE3000 sign-in dialog
  ui/BoardScreen.kt   preset header, scenes, chain host, block editor (Inspector), effect browser
  ui/Chain.kt         the chain view (draws ChainPlan), drag and drop, block menu, jack sheet
  ui/GigScreen.kt     stage view; ui/Tempo.kt tempo sheet; ui/Tuner.kt; ui/BtAudio.kt Play along
  ui/Screens.kt       Pedals, Presets, Tones, Settings pages, pedal status sheet, classic editor
  ui/Controls.kt      knobs, cells, buttons, rows; ui/Theme.kt tokens, category colours, Barlow font
scripts/chain-test/   off-phone check of lanes (demo pedal + ChainPlan), PNG per step
scripts/board-test/   board.py against a fake mod-ui
scripts/screens.sh    emulator screenshots (used by the manual CI job)
docs/UX-AUDIT.md      research on the big modelers, AI tells, Back rules, every control and what it does
docs/app-design.pdf   older design PDF made from real screens (predates lanes; regenerate when needed)
DESIGN.md REVIEW.md SPEC.md README.md TODO.md CLAUDE.md
```

There is no Gradle wrapper in the repo; CI uses Gradle 8.11.1 through `gradle/actions/setup-gradle`.
Add a wrapper (`gradle wrapper --gradle-version 8.11.1`) when you set up local builds.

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
  `ChainGeo` turns cells into pixels, `Chain.kt` draws it. Zoom: fits the screen (70 to 100 %) by
  default, pinch 50 to 160 %, "Fit" to go back.
- Every lane edit exists twice, in `board.py` and `DemoGraph.kt`. Change both; add a step to
  `scripts/board-test` and `scripts/chain-test`.

Known gaps: lane letters don't renumber after removing a middle lane (A and C stay A and C); moving a
block between lanes is only in its menu (no drag down); the Split/Mixer plugins and lane edits have not
yet run on a real board.

## 5. Testing

Fast, local, no phone:

```sh
# lanes: demo pedal through 21 edits, checks + one PNG per step in /tmp/chain
JSON_JAR=/path/to/json.jar scripts/chain-test/run.sh /tmp/chain     # needs kotlinc on PATH
# board.py against a fake mod-ui
python3 scripts/board-test/test_board.py
# image scripts
bash -n userpatches/customize-image.sh; python3 -m py_compile userpatches/overlay/rootfs/usr/lib/pso/*.py
```

org.json for the chain test: build it from https://github.com/stleary/JSON-java or take it from Maven
Central (`org.json:json`). With Maven access, the cleaner move is to turn chain-test into a JVM unit
test under `android/app/src/test` (ChainPlan, DemoGraph and DemoPedal have no Android dependencies).

Real screens without the emulator: the previous environment had no Google Maven, so it could not build
the app. Claude Code has it. Recommended next step: add **Paparazzi** (cashapp) and snapshot tests that
start `PedalViewModel` in demo mode (`startDemo(poll = false)`, then `openAfterDemo(...)` the same way
`MainActivity` does for screenshots) and render Board, Board with editor, mixer editor, tempo sheet, New
lane sheet, Gig, Tones, Settings pages, Tuner, in phone portrait, phone landscape and tablet (Tab S6
Lite is 1200 x 2000 px, about 800 x 1333 dp). Then drop the emulator job. The `screens` job in
android.yml and `scripts/screens.sh` still work if needed (Actions, App, Run workflow, tick screens;
about 10 minutes; pushes to branches `screenshots-phone` and `screenshots-tablet`).

CI: Images build only on changes under `userpatches/` (about an hour, and a new push cancels the running
one); App builds on changes under `android/`. Both publish to the rolling `latest` prerelease. Without
the secrets `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD` and `ANDROID_KEY_ALIAS` the APK is
debug-signed, so he has to uninstall before installing a new build. Setting those secrets is for him.

## 6. State on 18 Dec 2026

Released (`latest`): images v0.1.4 stable and v0.2.4 rt (built before the lanes work), APK builds up to
the current commit. An Images build with all of the lanes work, IR uploads and empty lanes was started
by the last push; check it finished.

Done and in the app: redesigned UI (true black, Barlow Semi Condensed, cell editor, category colours,
no AI tells), one Back rule, closable block editor, drag to move, long-press menus, scenes, Gig view,
tuner, tap tempo and metronome, Play along (Bluetooth audio in, volume, pan, delay mode), Settings as
pages, TONE3000 sign-in that can be cancelled and never opens the browser by itself, Tones grouped by
gear (Amps, Amp + cab, Pedals, Cab IRs, Outboard; Trending, Newest, Favorites), cab IR uploads, lanes
with Split and Mixer, empty lanes, multiple inputs and outputs, board zoom, full screen option (Settings,
This phone), demo mode.

Never run on hardware yet (needs his boards): the images since v0.1.4, pso-click timing under load,
pso-routing.lv2 loading in mod-ui from `~/.lv2/pso-routing.lv2`, lane edits with real stereo plugins,
CPU with four lanes and NAM, IR "Play it now", Bluetooth sink latency modes, the RT kernel with the
UWE5622 Wi-Fi driver.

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
9. TONE3000 has amps, whole setups and other types; group them using the metadata.
10. "Screenshots on GitHub Actions are shitty, find a way to test here quickly; don't generate the PDF
    and shots there": local checks, emulator job only on request. Next: Paparazzi (section 5).

## 8. Suggested next steps, in order

1. Local build + Paparazzi snapshots; look at every screen in phone portrait, landscape and tablet; run
   the four-persona critique on them and fix what they find.
2. Check the Images build, then help him flash and test on the boards (TODO "Now").
3. Lane polish: renumber lanes after removal, drag a block down to another lane, lane letters on the
   chain, remove an empty lane by long-press.
4. TONE3000: load more pages, size filter (lite/feather/nano suit this CPU), tone images.
5. Regenerate docs/app-design.pdf from the Paparazzi images when the screens settle.
6. The rest of TODO.md (looper, setlists, MIDI learn, OTA, read-only root).

## 9. Gotchas

- Never change the JACK buffer while audio runs; buffer changes apply at the next audio start (`tune.py`).
- Pedal requests must go through the pedal `Network` (`PedalLink`); TONE3000 through the phone's
  internet network. Mixing them breaks one or the other.
- `board.py` is fed by mod-ui's websocket; edit through mod-ui's HTTP API (`/effect/add|connect|...`),
  never straight to mod-host, or the classic editor and the app drift apart.
- `list_plugins` hides the Split and Mixer; they are added only through the lane actions.
- Demo mode is also the test fixture: keep `DemoPedal` answering every endpoint the app calls.
- Images: everything that ends up in the image lives in `userpatches/`; `bash -n` and `py_compile` must
  pass. Don't commit `__pycache__`.
