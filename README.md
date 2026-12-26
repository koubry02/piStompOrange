<p align="center"><img src="branding/logo.png" alt="piStompOrange" width="520"></p>

# piStompOrange

A ready-to-flash guitar multi-effects image for the **Orange Pi Zero 3**, built around the
MOD pedalboard engine (the same mod-host + mod-ui that MODEP and pi-Stomp use), with
**NAM A2** amp captures, a USB audio interface, and an **Android app** for control.

Plug in power, your interface and your guitar. The pedal starts its own Wi-Fi hotspot
and announces itself over Bluetooth; the app finds it and connects.

The interface can go in after power-on and come out and back in while the pedal runs: the sound stops for about
5 seconds while the pedal moves over, and the preset reloads as last saved (unsaved changes are lost). Without an
interface the app shows "No interface" and the editor keeps working.

| Image | Kernel | Default buffer | For |
|---|---|---|---|
| **v0.1 stable** | Armbian 6.18, low-latency preemption | 128 x 3 (about 13 ms round trip) | First test, maximum compatibility |
| **v0.2 rt** | Armbian 6.18 rebuilt as PREEMPT_RT | 128 x 2 (about 10.5 ms), self-tunes down to 64 x 3 | Lowest latency |

Both images self-tune the buffer (see [Audio](#audio-no-dropouts)).

## Download

Releases → [latest](../../releases/tag/latest):

- `piStompOrange-v0.1.N-stable-orangepizero3.img.xz`
- `piStompOrange-v0.2.N-rt-orangepizero3.img.xz`
- `piStompOrange-app-N.apk` (Android 10 or later)

## Flash

1. Flash the `.img.xz` to a microSD card (16 GB or more, A1/A2 class) with
   [balenaEtcher](https://etcher.balena.io/) or Raspberry Pi Imager ("Use custom"); both unpack it for you.
   From an Android phone with EtchDroid: unpack it first (ZArchiver, "Extract here", about 4.7 GB) and flash
   the `.img`. EtchDroid writes an `.xz` as it is, and the board then doesn't start at all (no light pattern,
   no network). EtchDroid needs a USB card reader, not the phone's own card slot.
2. Put the card in the Orange Pi, plug in the Scarlett on the USB-A port and power the
   board from a solid **5 V / 3 A** USB-C supply.
3. First boot takes about 2 minutes (it expands the filesystem and names the board).

## Connect

1. Install the APK on your phone and open it.
2. Your pedal appears as **piStomp-XXXX** (each board has its own name, so two pedals
   never clash). Tap it.
3. Android asks to pair with the pedal (Bluetooth) and to join its Wi-Fi; accept both. The pedal only pairs
   with a new phone in the **first 3 minutes after you switch it on** (green light blinking fast); a paired
   phone learns the Wi-Fi password by itself. Your phone keeps mobile data.
4. The pedal leaves the factory with the Wi-Fi password `pistompwifi`. The first time the app connects it gives the
   pedal a strong password of its own and connects again with it (tap the pedal once more). Settings, Hotspot password
   shows it; paired phones get it over Bluetooth by themselves. The hotspot is on 5 GHz (2.4 GHz if 5 GHz can't
   start); the app gives the pedal your phone's country, which 5 GHz needs.
5. **Board** shows the chain of the current preset; **Gig** is the stage view with big switches; **Play** has the
   band, the looper, Play along and Tone match as big tiles that light up while they run; **Presets** and
   **Settings** close the bottom bar (the side rail on a tablet). **Tones** (TONE3000) sits next to Presets: tap
   "Tones" in its title. A quick tour shows what each one is for the first time (again from Settings, Quick tour).

Home Wi-Fi: Settings, Pedal Wi-Fi, Look for networks lists the networks the pedal hears; pick yours, type its password
once, Save. The pedal joins it when it's in range and makes its own hotspot otherwise.

Without the app: join Wi-Fi `piStomp-XXXX` and open `http://10.42.0.1` in a browser.

Board lights: green blinks slowly when the pedal is ready, stays on while the app is connected and blinks
fast while the pedal accepts a new phone (3 minutes after power-on, or Play along pairing). Red blinks fast when something is wrong (no audio interface, Wi-Fi or
Bluetooth) and flashes once on an audio dropout. `PSO_LEDS=off` in `/etc/pso/pso.conf` turns them off.

Pedal not showing up after 3 minutes? Images up to v0.1.10 / v0.2.10 had no Bluetooth and no hotspot (fixed in
the next build). No light pattern and no address on your router even with Ethernet: the card was probably
written without unpacking the image (see Flash). Otherwise plug in Ethernet, open the app's Terminal (Settings,
Developer) or connect a screen and keyboard, and send the output of `systemctl --failed` and
`journalctl -b -u aw859a-wifi -u aw859a-bluetooth -u pso-network -u pso-agent`.

**A screen helps:** with HDMI plugged in, the pedal shows its name, network devices and addresses, Bluetooth,
anything that failed and the latest Wi-Fi, Bluetooth and agent log lines, refreshed every 5 seconds. A photo of it
is the quickest way to report a problem.

### Other ways to connect

- **Home Wi-Fi or a phone's hotspot:** on the Pedals screen, "Put a pedal on your Wi-Fi" sends it over Bluetooth
  while your phone stays on its own Wi-Fi ("This phone's Wi-Fi" fills the name; "Scan a Wi-Fi code" reads the code on
  a router's sticker or on another phone's Wi-Fi Share screen, so you don't type the password). Or Settings → Pedal
  Wi-Fi when connected. The pedal remembers three networks, tries the ones in range, says whether it got in ("the
  password is wrong") and falls back to its own hotspot. On your Wi-Fi the app lists it under "On this Wi-Fi".
- **Ethernet:** plug a cable in; the pedal takes an address by DHCP and answers on
  `http://pistomp-xxxx.local`.
- **Off the pedal's own hotspot** (home Wi-Fi, Ethernet, a phone's hotspot) the pedal only answers phones that
  have its key. A phone gets the key by connecting once through the pedal's hotspot, or by pairing over Bluetooth.
  The MOD editor and file manager answer only the hotspot and phones that opened the Classic editor in the app;
  a computer can join the pedal's hotspot and open `http://10.42.0.1`. Lost a phone? Settings, "Sign out other
  phones".
- **Terminal in the app:** Settings → Developer → Terminal → Turn on (from the pedal's hotspot). A root shell
  for logs and fixes; Turn off removes its key again.
- **SSH from a computer:** keys only, no passwords. Put your computer's public key in
  `/home/pistomp/.ssh/authorized_keys` (or `/root/.ssh/authorized_keys`) from the app's terminal, then
  `ssh pistomp@10.42.0.1`. A screen and keyboard on the board still log in with `pistomp` / `pistomp`.

## Foot controllers (MIDI)

Settings → Foot controllers. Plug a USB MIDI controller into the pedal, or Find Bluetooth controllers and Connect
(a remembered one reconnects by itself when you switch it on). Add a switch: press it, then pick what it does: next
or previous preset, a preset, a scene, next scene, an effect on or off (a kind, such as Drive or Delay, in every
preset, or one block), tap tempo, or a knob for an expression pedal. Last messages shows what each switch sends.

**Any controller:** "Set up a controller" asks you to press each switch in turn (hold one for its long press), learns
whatever it sends (program changes, CCs, notes, Katana messages) and suggests what each does in the order you press
them; name them, change any, save when you have the ones you use. Works the same for USB and Bluetooth controllers.
The AIRSTEP Kat Edition has no Bluetooth MIDI of its own (it bridges the BOSS app to a Katana), so it may send the
pedal nothing; being checked on the board.

## Play along

Settings → Play along → Pair a new phone or tablet, then pick `piStomp-XXXX` in the
device's Bluetooth settings. YouTube, Spotify or a lesson app now plays through the pedal's
outputs with its own volume and pan (also in Gig view). Bluetooth adds 150 to 250 ms to the
track only; your guitar stays at full speed. Put the pedal hotspot on 5 GHz for the cleanest stream.

## Looper

Gig view has a looper under Tap, Click and Tuner: one big switch (record, then play, overdub, play), Undo and Stop.
The Looper page has three tracks that stay in time (track 1 sets the loop, tracks 2 and 3 are whole multiples of
it), overdubs as layers you can undo and redo one by one, auto-record from your first note or a bar counted in, loops that end on the
beat (or that set the tempo, so delays, the metronome and the drums follow your loop), double length, reverse, half
speed, fade out, overdubs that let the older layers fade, a level per track, and saved loops you can load into a
track or share to your phone. Loops keep playing when you change presets. A foot controller can run it too
(Controllers, mapping "Looper"): press to record, overdub and play; hold for undo, hold longer to clear.

## Tone match

Play, Tone match. Play a song on your phone over Bluetooth, press Listen at a part with the guitar, and play
along for eight seconds. The pedal finds the guitars in the song and builds a preset for each from its own amps,
pedals, cabs and effects, fitted to your guitar. When a song has several guitars, you choose which one. It knows
222 famous players' rigs (Gilmour, Hendrix, SRV, The Edge, Hetfield...) and starts from theirs when it recognises
the song. Try it plays a built tone before you keep it; Use this saves it as a new preset named after the song. The last ten listens stay on the pedal, so leaving the page or listening again loses nothing. You can fine-tune it by playing the part
again. Signed in to TONE3000, it finds captures of the player's real amps by itself: get one and build again
from the same recording, with the capture as the amp. The sound stops for about a minute while it builds. See
docs/TONEMATCH.md.

## Logs

Something went wrong? Settings, Send logs: the pedal makes a text file of what it did (this start and the one
before), with every IP address, Wi-Fi name, password, device name and key taken out on the pedal, and the app opens
the share sheet so you can send it however you like. Nothing is ever uploaded by itself.

## Pickup (sound like another guitar)

Tap the input of a lane and switch Pickup on (it is built into the input, after hum and noise). It makes your pickup
sound like a single coil, a P90, a humbucker, a hot humbucker, an active pickup, an acoustic guitar (small body,
jumbo, piezo) or one of ten named classics (50s single coil, Tele bridge and neck, Jazzmaster, PAF, Firebird...). On Auto it works out your pickup by itself while you play,
and follows when you switch pickups. Built from 338 measured pickups and 360 recordings of a real acoustic. See
docs/PICKUP.md.

## Band (drums and bass that follow you)

Gig view has a Band strip under the looper. The big switch starts the band; press it again and it ends the song at
the end of the bar. Fill and Verse or Chorus sit beside it. The Band page has 22 styles (rock to bossa nova, with
the genre's feel), 6 drum kits, 5 basses and their levels.

Turn on "Start when I play" and the band waits for you, then comes in on the beat at your tempo. From there:
- the bass plays the chords you play, power chords included;
- dig in and the band goes to the chorus groove;
- take a solo and it keeps the progression it heard;
- stop and it plays a fill and ends with you.

The pedal's tempo follows the band, so delays and the looper stay in time. A loop playing on its own counts as you
playing. A footswitch can start and stop the band, play a fill or switch verse and chorus (Controllers, mapping
"Band"). The drummer plays like a real one: a small network trained on ten drummers' playing (the Groove MIDI
Dataset) adds ghost notes, accents and a human feel, never the same bar twice. The drum kits come from Hydrogen (GPL)
and drum_sklad (public domain); see docs/JAM.md.

## Tuner, tempo and metronome

Tuner: Tuner on the Board, Gig or Play. Mute (lit) keeps the pedal silent while you tune, on by default. Tempo: tap the BPM button for the tempo sheet (tap pad,
exact BPM, metronome with volume, beats per bar, accent and sound). In Gig view, Tap taps the
tempo (hold it for the sheet) and Click switches the metronome on and off. Tempo-synced delays
follow the tempo.

## Editing the chain

Tap a block to open its editor; close it with × or Back. Hold a block and drag it sideways to move
it, or onto another lane; hold and let go for its menu (also under ⋮ in the editor): Replace swaps the effect for
another in the same place (the list opens on the same type of effect), Add effect before and after. Hold a knob (or tap its value) to open it full screen: a big
slider, fine steps, type a value, Reset. Hold a scene to store, rename or delete it. Save asks whether to replace the preset
or save as a new one. The effect list shows the best of each kind first (picked from MOD forum and PiPedal ratings,
see [docs/EFFECTS.md](docs/EFFECTS.md)); "Show all effects" or a search reaches every one. Pedal status (tap the latency) has Restart audio, Restart pedal and Turn off. In and Out sheets have a Master level for the whole pedal, and a lane on one output jack sets that jack's own level. Restarting audio (or a buffer change) keeps the preset you were on, unsaved edits too. Changing preset clears the old one first.

Lanes: "Split into lanes here" puts a Split and a Mixer around a block. Up to four lanes, each a whole
line of effects; the Split can be Y, A/B or a crossover, the Mixer has level, pan and polarity per lane.
Each lane starts at an interface input and ends at outputs you can pick (tap In or Out), with a "+"
right after its last block. Lanes are lettered A to D on the chain; removing one moves the later ones up. Hold the
"+" of an empty lane to remove it. The "+" under all the lanes adds a new lane, for example for a second
instrument on input 2: it starts empty and plays the input as it is until you add an effect.

Levels: a small meter sits under each In and Out on the board (the label turns red when it clips). Tap an In for
its trim (-24 to +24 dB) and an Out for the level, balance and mute of that pair of outputs, with a live meter;
they're saved with the preset. The In also takes out hum and hiss, with no delay: Hum on Auto finds 50 or 60 Hz
hum and the harmonics it sits on (up to about 1 kHz, following the mains as it drifts) and takes out only those,
and keeps what it learnt when you change presets; Noise on Auto learns your hiss and turns it down between
notes and as notes die away (Manual: set the level and depth yourself). Settings → Input level helps set the interface's gain knob: play your loudest part
for 10 seconds and it says turn up, turn down or good (peaks between -12 and -6 dB).

Moving around the board: drag it with one finger (any direction), pinch to zoom where your fingers are,
double-tap an empty spot for full size or back to fitting the screen ("Fit" does that too). Scroll bars
show when the board is bigger than the screen, and a block you select or add scrolls into view. While you
turn a knob, its value shows large at the top of the editor, where your finger isn't.

Tones: TONE3000 captures grouped the way TONE3000 files them (amps, amp + cab, pedals, cab IRs,
outboard), trending, newest or your favorites. Cab IRs go to the pedal's IR folder and load into the
cab block.

Presets: the pedal starts on **Orange Crunch**, one of 20 factory presets that between them use every kind of
block: Clean Sparkle, Edge of Breakup, Orange Crunch, Plexi Crunch, Blues Lead, Rock Rhythm, Modern Metal, Lead
Delay, Ambient Wet and Dry (two lanes), Funk Wah, Country Slapback, Jazz Warm, Fuzz Rock, Doom Fuzz, Phaser Crunch,
Surf Tremolo, Octave Lead, NAM Amp and IR (your TONE3000 amp through the built-in cab IR), Two Amps Stereo (two
lanes) and Bass DI. Each is tagged and in playing order: dynamics, drive, amp, cab, EQ, modulation, delay, reverb.
**Empty** sits on top of the list: In straight to Out, to build a preset from scratch;
Save from it makes a new preset, so Empty stays empty (the footswitches skip it). On Presets: search, sort (bank order, your order, A to Z, last saved, most played),
filter by style, and hold a preset (or tap its ⋮) for Tags (tap one, or type a new one), Setlists, Preset volume (how loud it is next to the
others, saved with it), Export and Delete (not the one playing; Empty stays). Setlists put presets in playing order for a gig; while one is in use, Next and
Previous and the Gig pads go through it. Save as new keeps the tags of the preset it came from; Change picks others. ⋮ at the top: New setlist, Arrange presets (your order), Add presets from a
file, Export all presets (a zip to Drive, mail or another pedal, with scenes, tags and the amp models and cabinet
files they use). Adding a zip shows what's in it first and asks what to do with names you already have (keep both,
replace yours, leave those out); a model with the name of a different one of yours comes in under a new name. A zip
opened from Files or shared from a chat goes to the pedal too. Tones → Starter amps fetches eight popular A2 amp captures from TONE3000 in one go (in the demo they wait on the phone and go to your pedal when you first connect)
(needs the phone on the internet). The NAM block also plays AIDA-X models (`.json`, `.aidax`).

Settings, Screen: Full screen hides the status bar; Keep the screen on (on by default) stops the phone
locking while the app is open. Settings, Startup time shows how long the pedal took to play after power-on,
step by step, with the slowest parts and earlier starts.

## Checks without a phone

- `scripts/chain-test/run.sh`: drives the demo pedal through lane edits, lays out each result with the same
  code the Board uses, checks it (and the board's pan and zoom) and draws a PNG per step in
  `android/chaintest/build/chain`.
- `cd android && ./gradlew :app:recordPaparazziDebug`: every screen rendered in seconds, no emulator, on a
  phone (portrait, landscape) and a Tab S6 Lite (both ways), in `android/app/src/test/snapshots/images`.
  `verifyPaparazziDebug` compares against them (CI runs it on every app change).
- `python3 scripts/board-test/test_board.py`: the pedal's `board.py` against a fake mod-ui.
- `python3 scripts/preset-test/test_presets.py`: tags, setlists, preset zips with models and name clashes, most
  played and your order, Wi-Fi scan, home networks.
- `python3 scripts/midi-test/test_midi.py`: MIDI ports and messages (Katana ones too), learn, mappings, tap tempo.
- `python3 scripts/led-test/test_leds.py`: the board LED patterns against a fake `/sys/class/leds`.
- `bash scripts/hotplug-test/test_hotplug.sh`: plugging the interface in and out while the pedal runs.
- `scripts/image-check/check_image.sh piStompOrange-….img.xz`: a built image read without booting it (file
  owners, Wi-Fi and Bluetooth drivers, firmware and services). CI runs it before an image is released.

## Design

[App design PDF](docs/app-design.pdf) (real screens), [DESIGN.md](DESIGN.md), [REVIEW.md](REVIEW.md).

## Demo

"Try the demo" on the first screen runs the whole app against a pretend pedal.

## TONE3000

In the app: Settings → TONE3000 → Connect account. The app shows a code; tap Open tone3000.com and
confirm (one time). Then **Tones** lists amps, amp + cab rigs, pedals, cab IRs and outboard gear,
trending, newest or your favorites, with search; scroll down for more, and for amps and pedals pick a capture
size (Standard, Lite, Feather, Nano: smaller ones leave the pedal more room), or switch to AIDA-X models (they play in the
NAM block too). Opening a tone and going back keeps your place in the list. "Play it now" sends a capture and plays it
where it belongs on the preset: an amp in your NAM amp, a full rig (amp + cab) with your cab turned off, a pedal
before the amp, outboard gear after it, a cab IR in the cab block. When that block isn't there it offers a few ways
(add a NAM amp, NAM amp+cab, NAM pedal or NAM outboard block, swap an amp sim or a drive for NAM, turn a cab off), and
Stop puts the preset back as it was. "Save to pedal" only stores it. **On the pedal** (in Tones
or Settings) lists the amp captures and cabinet files the pedal has, which presets use each one and which is the
default amp; rename one (the presets that use it follow), make another the default, or delete one or several (Pick the unused ones). Delete names the presets
that lose the file first; the default amp stays.

A2 files hold a Full and a Lite network; the pedal runs **A2-Lite**, which this CPU handles
comfortably. The key used is TONE3000's public community key unless you enter your own.

## Audio: no dropouts

- The audio engine has cores 1 to 3 to itself; Wi-Fi, Bluetooth and the editor run on core 0.
- CPU locked at full clock, USB power saving off, USB interrupts on the audio side.
- **Self-tuning buffer.** The pedal counts dropouts while you play. If they repeat, the next
  start uses a safer buffer and never goes back to the one that failed. After 2 clean hours
  it tries one step lower latency at the next start. It never changes while you play: a
  change applies at the next power-on, or when you tap **Apply** in the app (about 5 s of
  silence).
- Fixed buffer instead: Settings → Audio buffer (64x3 … 256x3).

Scarlett Solo 4th Gen: guitar into the front **Input 1** jack with **Inst** on. The pedal turns the
Scarlett's **Direct** monitoring **off** at every audio start, so you don't hear the dry guitar on top of
the effects (`PSO_DIRECT_MONITOR=keep` in `/etc/pso/pso.conf` leaves it alone).

## Updates without reflashing

Settings → Updates shows the newest app and pedal software on GitHub. "Download and install" gets the new app and opens
Android's installer. "Update the pedal" downloads the pedal update on the phone and sends it over the hotspot ("Let the
pedal download it" when the pedal is on your home Wi-Fi). The pedal keeps the old files: if it doesn't answer within
3 minutes it puts them back by itself, and "Go back to the previous version" does it by hand. The app says "Update
available" on the Board and the pedal list when there is one.

Full updates (the whole system: kernel, packages, plugins, factory content) come with the A/B card (every image built from now on):
Settings → Updates → Full updates → Install. The new system is written next to the running one while you play,
downloading only what changed (through the phone when the pedal is on its own hotspot; keep the app open), and checked
block by block. One restart finishes it. If the new system doesn't start properly three times, the pedal goes back
to the old one by itself; "Go back to …" does it by hand. Presets, captures and settings stay. A pedal on an older
card gets there with one reflash (export your presets first: Presets menu, Export all presets). docs/UPDATES.md has
the details; a card of 16 GB or more is needed for two systems.

Signed updates: add a repository secret `PSO_UPDATE_SECRET` (any long random text; Settings, Secrets and variables,
Actions). From then on CI signs each pedal update and bakes the matching public key into new images, and those
pedals refuse an update that isn't signed with it. Without the secret, updates are checked by SHA-256 only.

Pulling the plug is fine: the pedal writes changes to the card within 5 seconds (a save at once) and checks the card
at start.

## Two boards

Each board names itself from its chip serial number, and the app lists every pedal in range.
Flash v0.1 on one and v0.2 on the other to compare them side by side.

## Build it yourself

GitHub Actions builds both images (on changes in `userpatches/`; stable first, about 20 minutes, rt after it,
faster once its kernel is cached) and the APK (on changes in `android/`)
([Images](.github/workflows/image.yml), [App](.github/workflows/android.yml)).
Locally, on Ubuntu 24.04 with Docker:

```sh
git clone https://github.com/armbian/build armbian && cd armbian
git checkout <ARMBIAN_REF from .github/workflows/image.yml>
cp -r ../userpatches . && echo rt > userpatches/overlay/pso-variant
./compile.sh build BOARD=orangepizero3 BRANCH=current RELEASE=trixie BUILD_MINIMAL=yes \
  BUILD_DESKTOP=no KERNEL_CONFIGURE=no EXPERT=yes ENABLE_EXTENSIONS=pso-base,pso-rt
# stable: echo stable > userpatches/overlay/pso-variant and ENABLE_EXTENSIONS=pso-base
```

App signing: add the repository secrets `ANDROID_KEYSTORE_B64` (base64 of a `.jks`),
`ANDROID_KEYSTORE_PASSWORD` and `ANDROID_KEY_ALIAS`. Without them the APK is debug-signed,
so each build must be uninstalled before installing the next.

See [SPEC.md](SPEC.md) for how it works, [TODO.md](TODO.md) for what's next and [HANDOVER.md](HANDOVER.md) to pick up the work.

## Credits

- [pi-Stomp](https://github.com/TreeFallSound/pi-gen-pistomp) (TreeFallSound): arm64 packages
  for jack2, mod-host, mod-ui, factory plugins, pedalboards and user files.
- [MOD Audio](https://github.com/mod-audio) for mod-host and mod-ui.
- [Armbian](https://github.com/armbian/build) for the Orange Pi Zero 3 OS and kernel.
- [Neural Amp Modeler](https://github.com/sdatkinson/neural-amp-modeler) and
  [neural-amp-modeler-lv2](https://github.com/mikeoliphant/neural-amp-modeler-lv2).
- Bundled light captures from [pelennor2170/NAM_models](https://github.com/pelennor2170/NAM_models) (GPL-3.0).
- The Band's drummer is trained on the [Groove MIDI Dataset](https://magenta.tensorflow.org/datasets/groove)
  (Gillick, Roberts, Engel, Eck, Bamman; Magenta; CC BY 4.0). Drum kits: Hydrogen (GPL) and drum_sklad (public domain).

Licenses of the bundled components apply to the images (mod-ui is AGPL-3.0).
