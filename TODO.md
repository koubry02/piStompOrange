# TODO

## Now
- [ ] Hum and noise Auto: better at finding hum and hiss, fewer artefacts (pso-routing.c, clean-test)
- [ ] 20 new factory presets in place of the old ones: every style and feature, logical order, each block with its
      model or IR, levels matched, tags; the same set in the demo
- [ ] On the board after the next image: pull the interface out while playing (app says No interface, red LED), put
      it back (sound back in about 5 s), wiggle it out and in fast, plug the AIRSTEP Kat over USB (no audio gap)
- [ ] Screech in Playgnd and Metal 90s (pi-Stomp factory boards) that keeps going after changing preset. Findings,
      nothing changed yet:
      - A sound that outlives the preset is not the preset's own effects (mod-ui removes them on load). Likely
        mod-host died or hung and jack keeps replaying its last buffer, so nothing after it can change the sound.
      - Main suspect, the update: pso-update swaps ~/.lv2/pso-routing.lv2/pso-routing.so under a running mod-host.
        mod-host's plugin list still has the old In ports (3); once no In is left (a preset load removes them all)
        the next one dlopens the new .so, which has 10 ports. Ports 3-9 (hum, noise, threshold, depth, meters)
        are never connected and in_run reads *p[I_HUM] etc. with no NULL check: crash or garbage on every preset.
        Check: does it still happen after Restart audio or a reboot? `journalctl -u mod-host -b`, `jack_lsp -c`.
      - The boards themselves, if it happens after an audio restart too: Playgnd's Bollie Delay has feedback 50 %
        and cross-feed 46 % with both outputs summed into PlateX2's left input (its right input and Bollie's right
        input open), then SooperLooper; Guitarix Amp X cab model 18. Metal 90s: MVerb gain 100 % (max) with its
        right input open, into MDA Ambience; digital delay feedback 35 %. Shared with 8 other factory boards:
        C* Noisegate, x42 TinyGain, Big Muff. Bypass blocks one by one with the meter on Out to find it.
      - Also check the stereo fix (fix_stereo) on these two: it wires the open stereo inputs after load; make sure
        it never makes a loop.
      - Fix ideas: In/Out/Split/Mixer treat an unconnected port as its default; stage the new plugin until the
        next audio start (below); a watchdog that restarts audio when mod-host stops answering; drop or repair
        both boards in prepare_content.py if they are at fault.
- [ ] Pedal update finishing: after "Update pedal" the In sheet says "Hum and noise removal comes with the next audio
      start" with Restart audio now. Expected (the update never restarts audio), but weird:
      - The new In block is swapped in while audio runs (see the screech above). Stage it in /usr/lib/pso/routing
        and copy it into ~/.lv2 only in pso-audio-restart / at boot, before mod-host starts.
      - Say it once, where the update ends: "Updated. Restart audio to finish" with the button, instead of a note
        in one sheet. Show the update result (version before and after, /var/lib/pso/update/state) in Settings.
      - Check on the pedal: `cat /var/lib/pso/update/state /etc/pso/version`, `journalctl -t pso-update`; after
        Restart audio the note must go (mod-ui restarts and the agent re-checks the In block's ports).
- [ ] On the board after the next update: TONE3000 Play it now on a preset with an amp sim, with no amp, a full rig
      with the cab on, a pedal and an IR; Stop puts each back; a NAM amp+cab block keeps its name after saving
- [ ] On the board after the next update and an audio restart: Hum and Noise on an In (Auto finds the hum and says
      which; Noise Auto says the hiss level; no clicks switching; CPU of In with both on)
- [ ] On the board after the next update: switch presets quickly (app and footswitch); the old preset's effects never
      keep playing next to a dry signal. Presets saved while the bug hit may hold another preset's effects: check
      the ones that sound wrong and fix or rebuild them (the factory set is TreeFallSound/pi-stomp-pedalboards)
- [ ] On the board after the next flash: Add effect lists the effects (the agent read mod-ui's list wrongly: it has no
      ports, only `iotype`, so every effect was left out); Play along gives sound (phone paired, plays), also after
      "Restart audio now"; if not, Play along now says why (receiver, player, no music link, not reaching the
      outputs), and `journalctl -b -u pso-btsink -u pso-bluealsa` has the rest
- [ ] On the board after the next flash: hotspot on 5 GHz once the app has set the country (`/api/status` band), 2.4 GHz fallback without a country; first connection replaces the factory password and reconnects, a paired second phone joins by itself
- [ ] Audio engine slow to start and restart (reported on the board while the CPU was at 480 MHz): measure again at full speed (Settings, Startup time; `systemd-analyze critical-chain mod-ui.service`)
- [x] Images with the lanes work (v0.1.10, v0.2.10): flashed, no Bluetooth and no hotspot; fixed (root ownership)
- [ ] Flash the next build on both boards (unpacked `.img` with EtchDroid); check boot, hotspot, Bluetooth pairing in the
      3-minute window, LEDs, Scarlett detection, sound
- [ ] On the board: meters and Input level against the Scarlett, Direct Monitor really off, In/Out trim and level
      (mod-ui loads `pso_in_N` / `pso_out_N`, presets save and load them), Startup time numbers
- [ ] On the phone: developer terminal (key, host key, xterm.js keyboard, extra keys), Android's pairing prompt when
      reading the Wi-Fi characteristic, reconnect after changing the hotspot password
- [ ] Boot time on the board (Settings, Startup time) after the first trims (no U-Boot delay, masked units, agent not
      waiting for mod-ui); next candidates: mod-ui's start and first board load, no initrd (root by PARTUUID), armbian-ramlog
- [ ] 3-hour soak test on each image at its settled buffer: zero dropouts
- [ ] Measure real round-trip latency (loopback cable, `jack_iodelay`) for each rung

## Next (from REVIEW.md)
- [ ] On the phone and tablet: the terminal with the new command line (typing, Enter, extra keys, Export .txt), and
      that output shows; if not, `journalctl -u ssh` on the pedal and the app's "Log in again"
- [ ] Spillover between presets (the delay and reverb tail rings on after a switch): not possible with mod-ui as it
      is, loading a board removes every plugin first. Needs both boards loaded at once (two mod-host instances, or
      presets built as scenes of one board) and a crossfade; revisit with the CPU numbers from the board
- [ ] On the board: preset zip export and import (a factory board and one of yours), tags and setlists survive a
      restart, Next in Gig follows the setlist, Preset volume sets and saves the Out level
- [ ] Try the touch pass on the phone and tablet: pan and fling feel, pinch around the fingers, double-tap, editor scroll bar, header value while dragging
- [ ] Test lanes on the board: Split/Mixer plugin load in mod-ui, CPU of four lanes with NAM on two
- [ ] TONE3000: check the size filter against the live API (the app also filters the results itself)
- [ ] A demo video for the store (docs/STORE.md says what to film)
- [ ] Test on the board: pso-click timing under load, lanes with real stereo plugins, drag moves of 3+ places, IR "Play it now"

- [ ] AIDA-X: measure on the board (CPU and dropouts at 64/128 frames, an AIDA-X model vs NAM A2-Lite, same amp);
      the NAM block already plays AIDA-X `.json` / `.aidax` models. The separate AIDA-X plugin (DPF, OpenGL UI) only
      if it sounds or runs better; TONE3000 AIDA-X files in the app if it serves them
- [ ] NAM: compare the Cortex-A53 build with pi-Stomp's on the board (CPU per capture, A1 light and A2 at Quality
      0.25 and 1.0); try `WAVENET_FRAMES` / multiframe settings with NeuralAudio's ModelTest
- [ ] Snapshot buttons in Live
- [ ] Presets on the board: levels match when switching, no dropouts, scenes and stomps for live use; a few song-style
      ones and some without NAM (lowest CPU); acoustic sim and bass
- [ ] A2 amps in the image itself, if TONE3000 creators allow redistribution (credit in the image); until then
      Starter amps in the app fetch them with the player's own TONE3000 account
- [ ] A full looper
      - Record, overdub, play, stop, undo and redo, clear; from footswitches, MIDI and the app
      - Several layers and tracks; half speed, reverse, fade out; record before or after the effects; tempo
        sync with the metronome and a count-in; quantized start and stop; loop length shown in the app
      - Keeps playing across preset changes; save and load loops; export a loop as a WAV to the phone
      - Within this CPU and RAM (the loop lives in memory; how long a loop fits is shown)
- [ ] AIRSTEP Kat: XSONIC's own table says the Kat Edition has no Bluetooth MIDI (only the full AIRSTEP has it); its
      Bluetooth is a bridge for the BTS app, and it talks to the Katana over USB as the USB host. So over Bluetooth
      the pedal may see nothing from its switches without a Katana on the other end (maybe the amp's replies, which
      learn would take). Try it once; if nothing comes, the ways left: a full AIRSTEP (Bluetooth MIDI, PC/CC), or the
      pedal's USB-C as a USB device that looks like a Katana to the Kat (needs OTG on the Zero 3's USB-C and the
      Katana's USB identity and SysEx replies; big, uncertain)
- [ ] On the board with the AIRSTEP Kat: find it (Settings, Foot controllers, Find Bluetooth controllers),
      connect, and check that BlueZ turns it into a MIDI port (`aconnect -i -l`; the image check warns when
      bluetoothd has no MIDI support); what it sends with no Katana attached, in Channel and Effect mode, short and
      long presses (Last messages); that the app's own Bluetooth link keeps working while the Kat is connected
      (UWE5622 as peripheral and central at once); reconnect after the Kat is switched off and on; USB as the fallback
- [ ] MIDI, still open:
      - Ready-made setups for other boards (M-VAVE Chocolate, BOSS FS-1-WL and EV-1-WL, Paint Audio MIDI
        Captain, Morningstar, Line 6 FBV, Sonicake/Cuvave); today they work through learn
      - Curves for expression pedals, mappings per preset, tuner and looper actions
      - Bluetooth HID page turners (they act as a keyboard)
      - MIDI out (program change, clock) to drive other gear in sync
- [ ] On the board: a preset zip with a model and a cabinet file into a second pedal (files land in user-files,
      a different file with the same name comes in as "name (2)" and the preset uses it), Replace mine and Leave
      those out; Most played counts; a zip opened from Files or shared from a chat
- [ ] On the board: Put a pedal on your Wi-Fi over Bluetooth (the phone stays on home Wi-Fi), three remembered
      networks (the one in range wins), "Couldn't join: the password is wrong", the pedal under On this Wi-Fi
      (mDNS `_pso._tcp`), the Wi-Fi code scanner (Google Play services)
- [ ] Updates, still open:
      - On the board: update from the app, from home Wi-Fi, "Go back", the automatic return when the agent doesn't
        answer, a power cut during an update, a signed update (and one refused when the signature is wrong)
      - Full updates (kernel, packages, plugins, content): A/B root partitions, trial boot, automatic return.
        Plan: two root partitions (A and B, about 3 GB each) and a data partition, U-Boot picks the slot from
        `armbianEnv.txt` with a boot counter (`bootcount`, `altbootcmd`), the update writes the other slot from a
        compressed root image in the release, the agent marks the slot good after a minute of working audio, a
        failed boot falls back by itself. Needs a new partition layout (one last reflash) and a board to test on:
        a mistake here leaves a pedal with no screen unable to start
- [ ] Read-only root with a separate data partition (safe power pulls). Goes with the A/B layout above: root
      mounted read-only, `/home/pistomp/data`, `/var/lib/{pso,bluetooth}`, `/etc/pso` and the NetworkManager
      connections on the data partition. Until then: root writes out every 5 s (was 600 s), is checked at start,
      and the agent syncs after every save

## Security, still open
- [ ] On the board: key works over home Wi-Fi, 401 without it, editor blocked from a laptop on the home network until "Classic editor" is opened from the app, "Sign out other phones"

## Ideas
- [ ] Custom I2S audio board (PCM1808 + PCM5102A) instead of USB

## Done

- [x] Out: a lane on Out 1 or Out 2 alone sets that jack's own level; master input and output for every preset;
      In/Out/Split/Mixer read an unconnected port as its default (no crash under an older mod-host after an update)

- [x] Block editor: settings with a few values (on/off, mode 1 or 2, labelled steps) are switches and choices, not knobs

- [x] Play along: "didn't send its settings (HTTP 500)" fixed (the route read a query it never parsed); a failed read now
      shows the pedal's own words

- [x] Changing preset (or picking Empty) clears the old one first: its effects no longer keep playing (`/reset`)
- [x] Audio restart (buffer, Restart audio, update, interface) keeps the preset and its unsaved edits
- [x] Effect groups by whole words and mod-ui tags: Acceleration2 and gain tools in Utility, only real cabs in Cab,
      gates in Dynamics; TONE3000 cab IRs go only into a block that loads IRs (or a new IR loader)

- [x] Interface plugged in late, pulled out, put back (also quickly, a loose cable): audio follows, MIDI-only USB
      devices and a second interface never restart it; "No interface" shows at once (scripts/hotplug-test)

- [x] Effect picks: the add sheet shows the best ~116 of 545 effects (MOD forum, PiPedal ratings, CPU), "Show all effects" for the rest (docs/EFFECTS.md)
- [x] Empty preset (In 1 to Out 1/2, no effects) to start from scratch: always there (written again if missing or
      saved over), never saved over (Save makes a new preset), stepped past by the footswitches, on top in the app
- [x] TONE3000: the list keeps its place and search after opening a tone; NAM / AIDA-X choice; Play it now puts each
      kind where it belongs (amp, amp + cab with the cab off, pedal, outboard, cab IR) and offers to add a NAM block
      (NAM amp, NAM amp+cab, NAM pedal, NAM outboard: roles kept in the instance name) or swap an amp sim or drive
      for NAM; Stop undoes it
- [x] Hum and noise removal in the In block (20 Dec): Auto finds 50/60 Hz hum and learns which harmonics carry it,
      notches only those; Noise Auto learns the hiss floor and depth, split at 2 kHz, release follows the playing;
      Manual for both; no added delay; updates now bring our plugin built for the pedal; checked off the pedal
- [x] Block menu (hold a block, or ⋮ in its editor): Replace (the effect list opens on the block's type, any other type
      a tap away), Add effect before; Add effect before the split on a Split (board.py and the demo, both checked)
- [x] Preset change race (20 Dec): one load at a time, the newest pick wins, Next steps on from the preset on its way;
      the stereo fix after a load stops when another preset starts loading and saves only into its own preset
      (before, the old preset's effects could keep playing beside a dry signal, and get saved into the new one)
- [x] Amps and cabinets on the pedal (20 Dec): list by kind and folder with the presets that use each file and the
      default amp, rename (every preset that uses it follows: .ttl and scene paths, links, _current.nam; checked;
      the playing preset reloads, refused with unsaved changes), make default, delete one or several (Pick the unused ones), never the default amp; the demo's
      kept downloads leave the phone only when the pedal's SHA-256 of the upload matches
- [x] Demo keeps TONE3000 downloads (Starter amps, saved or played captures and IRs) on the phone and sends them
      to the first real pedal that connects; Starter amps in the demo no longer hides the card for the real pedal
- [x] Fixes (20 Dec): Add effect was always empty on the pedal (mod-ui's `/effect/list` gives `iotype`, not ports);
      Play along shows only a device with a music link as playing, says why there's no sound, Restart Bluetooth audio
- [x] Preset tags (20 Dec): New tag field in Tags (Add or Enter), every tag in use offered; Save as new takes the
      playing preset's tags, Change picks others before saving
- [x] Foot controller setup for any controller (20 Dec): "Set up a controller" replaces the AIRSTEP Kat setup; press
      each switch in turn (or hold for a long press), name it, keep the suggested action or pick another, save
- [x] Dev round (20 Dec): preset zips carry the amp models and cabinet files their presets use (the real file
      behind `_current.nam`), import shows what's inside first (presets, names you already have, files new, the
      same or different) and asks: keep both, replace yours, leave those out; a different file with a taken name
      comes in under a free name; Most played and Your order (Arrange presets); preset zips open from other apps;
      home Wi-Fi: three remembered networks (the one in range first), the join result in words, this phone's
      Wi-Fi name, Wi-Fi code scan, Put a pedal on your Wi-Fi over Bluetooth, pedals on the phone's Wi-Fi found by
      mDNS; MIDI foot controllers: USB and Bluetooth (BLE MIDI) controllers, learn, mappings (next and previous
      preset, a preset, program number, scene, next scene, effect on or off by kind or block, tap tempo,
      expression to a knob), Katana messages matched by setting, a quick setup for any controller, last messages monitor,
      remembered Bluetooth controllers reconnect by themselves
- [x] Dev round (19 Dec): terminal typing in a native command line with Enter and extra keys, xterm.js only draws,
      Export .txt, Log in again; "Update available" on start (Board and Pedals) with signed updates (Ed25519 from
      the `PSO_UPDATE_SECRET` secret) and new services in an update enabled; drop a block onto another lane, lane
      letters on the chain, later lanes move up after removing one, hold an empty lane's + to remove it;
      full-screen value panel (big slider, steps, type a value, Reset); amp-head face for NAM blocks; presets:
      tags, sort (bank, A to Z, last saved), style filter, setlists (Next and Gig follow the one in use), Preset
      volume, export one or all as a zip, add from a zip; TONE3000 load more and capture size filter; networks the
      pedal hears for home Wi-Fi; quick tour after the first connection (and in Settings); fade between screens;
      sheet snapshots; power pulls: root written out every 5 s, checked at start, sync after saves; docs/STORE.md
- [x] Tablet round (19 Dec): a lane set to Out 1 and back to Out 1/2 plays on both again (only changed connections
      touched, then checked); effects stuck on one side in factory boards (AmpBud and others) play on both; the effect
      list no longer hangs on "Loading effects" (fetched at start, kept on disk, Try again); a preset picked from
      Presets returns to Board or Gig; dropped blocks land at once; scenes can be renamed and deleted; Save asks
      (Save or Save as new); Restart audio, Restart pedal and Turn off in Pedal status; a switched-off pedal leaves
      Pedals nearby
- [x] Updates without reflashing: CI publishes `pso-update.tar.gz` (the pedal's own files) with its SHA-256; the app
      downloads it over the phone's internet and sends it to the pedal, or the pedal fetches it on home Wi-Fi;
      checked before anything is copied, old files kept for "Go back", automatic return if the pedal doesn't answer
      within 3 minutes (also after a power cut); settings and name never touched. App updates: Settings, Updates
      downloads the newer APK and opens Android's installer
- [x] NAM built for the Cortex-A53 in CI (upstream neural-amp-modeler-lv2: NAM A2 captures, Quality knob, AIDA-X
      models); the image keeps pi-Stomp's build if that job fails
- [x] Content: A1 Standard captures deleted from the image; 14 ready-to-play Orange presets (30 boards in all),
      Orange Crunch at power-on; Starter amps in the app (8 trending A2 amp captures from TONE3000 to the pedal)
- [x] The first phone that connects replaces the factory hotspot password with a strong one (Settings shows it, paired phones get it over Bluetooth); Startup time shows the audio engine's first start and how often it started; no password-free sudo for `pistomp`, 5 GHz hotspot by default with 2.4 GHz fallback, Wi-Fi country from the phone; Bluetooth audio in comes back after every audio restart, its volume is set when a phone first plays, BlueALSA gets only codecs it has; no 8 s wait for a missing interface on audio restarts; the app shows the preset that plays (mod-ui answers `/pedalboard/current` with a bare path, which the agent took for broken JSON, so the preset, the chain snapshot and "Sound (preset playing)" stayed empty)
- [x] CPU no longer capped at 480 MHz (cpufrequtils got a 0 limit), USB interrupts above JACK at every jack start, no tracebacks from dropped phone connections, status screen with CPU, dropouts and warnings only, `/api/diag`, mod-host and pso-btsink keep retrying at boot
- [x] TONE3000 Play it now goes into the amp (or cab) block, with Stop and Keep; no re-download when playing a capture again
- [x] Tablet landscape: Gig pads fill the screen, Presets as cards in columns; phone portrait: a long lane wraps onto rows; TONE3000 pictures load like a browser asks and say why when they fail
- [x] TONE3000: pictures and everything TONE3000 knows about a tone, favorites from the app, no "null" on A2 captures; block editor resizable by dragging its edge; bigger preset names (Presets, Gig), Gig preset name opens Presets
- [x] Hotspot: phones couldn't join NetworkManager's AP on the UWE5622; now hostapd plus dnsmasq (`pso-hotspot`), tested on the board. Agent reports it and the Ethernet (`end0`) address
- [x] Image: `/home/pistomp` (plugins, pedalboards, user files) was left out of every image; file manager crashed (no Flask)
- [x] Security: pso.conf values quoted and checked (no command injection), passwords not readable from the API, factory
      password warning and change from the app, Bluetooth commands and Wi-Fi password only for paired phones, pairing
      only 3 minutes after power-on, SSH keys only
- [x] Developer terminal: root shell in the app (JSch + xterm.js), key added only from the hotspot
- [x] In/Out on the jacks: trim per input, level/balance/mute per output pair (In and Out plugins folded out of the graph)
- [x] Level meters on the sockets, Settings → Input level with a 10 s check, Scarlett Direct Monitor off at audio start
- [x] Startup time in Settings (per step, slowest units, last 10 boots); kernel locked to v6.18.68 (pso-base)
- [x] Settings reachable from the main app; Keep the screen on works whenever the app is open
- [x] Board LEDs show the pedal's state: green ready / connected / pairing, red problem or dropout (`PSO_LEDS`); check the colours on the board
- [x] Images: root ownership fix (no Bluetooth, no hotspot before), image check in CI, Wi-Fi and Bluetooth retries
- [x] Local build (Gradle wrapper 8.11.1), Paparazzi snapshots of every screen on phone and tablet both ways, lane check as a Gradle module; CI runs both, emulator job dropped
- [x] Touch pass (docs/UX-AUDIT.md): one-finger pan both ways with fling, pinch around the fingers, double-tap fit/100 %, scroll bars, selected and new blocks scroll into view, bigger block targets, editor scroll bar, value shown in the editor header while dragging, switch-style on/off cells, tap tempo on touch-down, keep the screen on
- [x] Redesign after research (docs/UX-AUDIT.md): true black, Barlow, cell editor, footswitch gig view, AI tells removed
- [x] Empty lanes (input straight to outputs until the first effect); "+" right after each lane's last block; board.py check in the repo
- [x] Every lane has its own "+" and Out label; "+ New lane" tile; pinch zoom with Fit; lane layout checked off the phone (scripts/chain-test)
- [x] Tones grouped by TONE3000 gear; cab IRs; full screen option
- [x] Lanes: four-lane Split (Y, A/B, crossover) and Mixer (level, pan, polarity per lane) plugins; lanes from any interface input to any output
- [x] Play along page no longer sticks on "Reading the pedal's settings": the pedal answers at once (the
      "why no sound" check runs in the background, Bluetooth tools time out after 4 s) and the app shows what went
      wrong with Try again
- [x] One Back rule; closable block editor; drag and drop; tempo sheet and metronome; Play along page; settings as pages; cancellable TONE3000 sign-in
- [x] Native board editor (chain, blocks, knobs, files, add/move/remove), scenes, gig view, presets
- [x] Tuner (pso-tuner, YIN), tap tempo, undo, unsaved-changes guard, one-tap bypass
- [x] Bluetooth audio in (A2DP sink) with volume, pan and latency modes
- [x] Demo mode; phone, landscape and tablet layouts; emulator screenshots in CI (now on request only)
- [x] Logo, adaptive and themed icons, DESIGN.md
- [x] Image build: Armbian + pi-Stomp MOD stack, stable and RT variants
- [x] Self-tuning buffer with dropout guard (never mid-song)
- [x] CPU isolation, IRQ pinning, performance governor
- [x] Hotspot / client Wi-Fi with fallback, unique board names
- [x] Agent API + Bluetooth LE service
- [x] NAM forced to A2-Lite; heavy A1 captures set aside
- [x] TONE3000 integration design (device flow) in the app
