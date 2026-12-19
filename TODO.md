# TODO

## Now
- [ ] On the board after the next flash: Play along gives sound (phone paired, plays), also after "Restart audio now"; if not, `journalctl -b -u pso-btsink -u pso-bluealsa`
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
- [ ] Setlists per gig; spillover between presets; per-preset output level
- [ ] Drag a block down onto another lane (now from its menu); lane tags (A to D) drawn on the chain
- [ ] Renumber lanes after removing one in the middle (now A and C stay A and C)
- [ ] Snapshots of the sheets (effect browser, tempo, jacks, pedal status): Paparazzi doesn't draw bottom sheets, so split their content into composables it can render
- [ ] Try the touch pass on the phone and tablet: pan and fling feel, pinch around the fingers, double-tap, editor scroll bar, header value while dragging
- [ ] Full-screen value panel for a parameter (Helix-style: big slider, description, Reset)
- [ ] Remove an empty lane from a long-press too (now from its In or Out sheet)
- [ ] TONE3000: paging (load more), size filter (lite/feather/nano), show tone images
- [ ] Test lanes on the board: Split/Mixer plugin load in mod-ui, CPU of four lanes with NAM on two
- [ ] Amp-head visual for NAM blocks; motion pass; first-connection onboarding
- [ ] Store-quality screenshots and a demo video
- [ ] Test on the board: pso-click timing under load, lanes with real stereo plugins, drag moves of 3+ places, IR "Play it now"

- [ ] Optimized NAM LV2 build for Cortex-A53 (gcc 14, `-mcpu=cortex-a53`, `WAVENET_FRAMES=128`, multiframe convolution); compare with ModelTest
- [ ] AIDA-X amp captures next to NAM: the AIDA-X LV2 plugin (RTNeural LSTM/GRU models, `.json` / `.aidax`) in
      the image, as a "Neural amp" choice in the app's add sheet and amp picker. Much lighter on the CPU than NAM
      WaveNet, so more room for effects, lanes and a smaller buffer on the H618. Measure on the board: CPU and
      dropouts at 64/128 frames, AIDA-X vs NAM A2-Lite, same amp. Models: bundled ones, file upload, and TONE3000
      if it serves AIDA-X files; ready-to-play presets may use AIDA-X where it sounds as good
- [ ] Factory "Orange" boards built around A2-Lite + cab IR + light effects
- [ ] Snapshot buttons in Live
- [ ] Good A2 amp captures in the image, A1 Standard ones out
      - Today the bundled collection (pi-Stomp user files) has 259 captures: 222 A1 Standard, too heavy for this
        board and only set aside, and 37 Lite/Feather that are nearly all pedals (Tube Screamer, SD-1, OD808, MXR
        M77, boosts, HM-2). The default amp is a Friedman DSM power-amp-only capture: no full amp out of the box
      - Ship a curated set of A2 full-amp captures from TONE3000 (clean, edge of breakup, crunch, plexi, high gain,
        metal, bass), only ones whose licence allows redistribution, with credit to the creators in the image
      - Delete the A1 Standard captures at build time instead of moving them aside; keep the light pedal ones
      - Default amp: a good A2 crunch amp instead of the DSM power amp; the ready-to-play presets below use this set
- [ ] Ready-to-play presets: 20 to 30 of our own in the image, so a new pedal is playable at once
      - Clean, edge of breakup, crunch, classic rock, blues lead, 80s and modern high gain, metal, funk, country,
        ambient (delay and reverb), shoegaze, acoustic sim, bass, and a few song-style ones
      - Most built around a NAM amp (one per preset, A2-Lite) plus a cab IR, with effects around it; each picks
        a fitting light capture (bundled, or a free TONE3000 one shipped in the image) and the app can swap the
        amp for another from TONE3000. A few without NAM for the lowest CPU and latency
      - Checked for dropouts on the board, sensible levels so switching between them doesn't jump in volume
      - Named in plain words, first in the preset list, with scenes and stomps set up for live use
      - Next to pi-Stomp's own 15 boards (already in the image)
- [ ] Give the pedal your home Wi-Fi from the phone, without typing it
      - The network the phone is on is filled in (name; Android doesn't hand apps saved passwords)
      - Scan the QR code Android shows under Wi-Fi, Share (name and password in one go), or paste it
      - Sent over the encrypted Bluetooth link (paired phones) or the pedal's Wi-Fi; the pedal tries it, says
        whether it joined, and falls back to its own hotspot if not; several home networks remembered
      - Then the app finds the pedal on the home network by itself (mDNS `piStomp-XXXX.local`)
- [ ] A full looper
      - Record, overdub, play, stop, undo and redo, clear; from footswitches, MIDI and the app
      - Several layers and tracks; half speed, reverse, fade out; record before or after the effects; tempo
        sync with the metronome and a count-in; quantized start and stop; loop length shown in the app
      - Keeps playing across preset changes; save and load loops; export a loop as a WAV to the phone
      - Within this CPU and RAM (the loop lives in memory; how long a loop fits is shown)
- [ ] MIDI control over USB and Bluetooth, for every common foot controller
      - USB MIDI and Bluetooth MIDI (BLE) controllers and expression pedals; several at once
      - Learn from the app: press a switch, pick what it does (preset, scene, stomp on/off, tap tempo, tuner,
        looper, a knob for an expression pedal); ranges and curves; saved per preset or for all
      - Ready-made setups for popular boards: XSONIC AIRSTEP (also the Kat editions for BOSS Katana; the owner
        has one), M-VAVE Chocolate, BOSS FS-1-WL and EV-1-WL, Paint Audio MIDI Captain, Morningstar,
        Line 6 FBV, Sonicake/Cuvave, and generic class-compliant ones
      - Wireless first for the AIRSTEP (it has Bluetooth): the pedal connects to it as a Bluetooth MIDI device
        while still serving the app over Bluetooth LE; check the UWE5622 does both at once, USB as the fallback
      - Find out what the AIRSTEP Kat sends (it is made to talk to a Katana over USB, and its MIDI may need
        switching on in the AIRSTEP app); if it only speaks the Katana's own messages, translate those
      - Bluetooth HID page turners (they act as a keyboard) work too
      - MIDI out (program change, clock) to drive other gear in sync
- [ ] Preset categories, sorting and tags
      - Categories (Clean, Crunch, High gain, Ambient, Bass, Songs ... and your own), shown as filters on Presets
      - Sort by number, name, recently played, recently changed or most played; drag to reorder
      - Tags (song, gig, amp, guitar), several per preset; filter and search by them; kept in exports
- [ ] Import and export presets and scenes, one at a time or in bulk as a zip
      - Export: pick one, several or all; the zip carries the presets, their scenes and stomps, and the NAM
        models and IRs they use, so it plays the same on another pedal
      - Import: open a zip (or a single preset) from the phone, a share or a download; see what's inside, choose
        what to add, and keep or rename on a name clash. Missing models or IRs are named, not silently skipped
      - Share from the app (Drive, mail, chat), and use it as a backup before updates or a reflash
- [ ] Updates without reflashing the SD card, pulled from the GitHub `latest` release, and fast:
      - Pedal: Settings, "Update the pedal". The phone downloads (the pedal's hotspot has no internet) and sends it
        over the pedal's Wi-Fi; with Ethernet or home Wi-Fi the pedal pulls it itself
      - Over home Wi-Fi: the pedal joins it (pso.conf client mode), checks the release itself, downloads in the
        background and installs when told to (or at the next power-on if the user chose that); full updates
        preferably this way, not over mobile data
      - Small updates in seconds: a per-build tarball of the overlay (agent, scripts, services) plus changed
        packages, applied and services restarted, no reboot when the kernel didn't change
      - Full updates (kernel, base system): A/B root partitions (write the new image to the idle one, switch on
        the next boot, fall back to the old one if it doesn't come up); settings, presets and keys kept
      - Only builds whose checksum and signature match; never while audio runs unless the user asks
      - A failed update never breaks the pedal: power cut, full SD card, bad download or an update that doesn't
        boot leaves the old version running. Small updates go to a new folder and switch over in one step (old
        one kept for "Go back"); full updates boot the new partition on trial and return to the old one by
        themselves if the pedal isn't up and answering within a few minutes. The app says what happened in plain
        words and offers "Try again" or "Go back to the previous version"
      - App: checks the `latest` release on start, shows "Update available", downloads the APK and hands it to
        Android's installer (one tap; Android asks once to allow installs from the app)
- [ ] Read-only root with a separate data partition (safe power pulls)

## Security, still open
- [ ] On the board: key works over home Wi-Fi, 401 without it, editor blocked from a laptop on the home network until "Classic editor" is opened from the app, "Sign out other phones"

## Ideas
- [ ] Custom I2S audio board (PCM1808 + PCM5102A) instead of USB

## Done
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
