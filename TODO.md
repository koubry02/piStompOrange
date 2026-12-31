# TODO

## Now
- [ ] From the board's log (v0.2.97, 31 Dec): dropouts nearly gone (2 since the update, one while loading a preset); Bluetooth
      works. Tone match never saw JACK (its recorder was started without JACK_PROMISCUOUS_SERVER): fixed, to try on
      the board from recording to the built tone
- [ ] From the board's log (v0.2.95, 31 Dec), fixed: the band's bar line ran the drummer network and the bass search
      in the audio block (27 dropouts in 5 min), the Bluetooth player never saw JACK (failed every 33 s), mod-ui
      killed at 90 s on a cold start, a Wi-Fi MAC and a phone's Bluetooth address left in the log. Still to look
      at: something reloads systemd six times in the first two and a half minutes (only the units' warnings show it)
- [ ] Unfinished, on branch claude/gracious-mayer-n737yg (821b6b9): `jf_steady` (a drummer's hold; drifts, fails
      test_jam) and `jf_learn` (play the progression first; written, untested, needs pso-jam commands learn/taught and the
      app). Then: drums only (`drums_only` is in jam.h; needs command and app), a button for another beat in the same
      style, the looper's `clock`/`ending` in the app
- [ ] The band (owner, 31 Dec): it keeps correcting the tempo, hard to play with; a "play the progression first"
      start: the band learns it, comes in and follows it
- [ ] On the board, first try of v0.2.72 (26 Dec), to debug with access to the pedal:
      - Play along: doesn't work
      - Tone match: couldn't get it to work yet. Found (27 Dec): the guitar separator (pso-demucs) was never built
        into any image (cmake had no `make`), so Tone match worked from the whole mix; fixed, and the image check now
        requires it. Comes with the next image or full update (not a quick update)
      - Band: promising, needs a lot of refinement; it starts when you play, and the tempo from your playing doesn't
        work, or barely
      - Looper: no sound from it. Likely cause found (27 Dec): it recorded only from sources named effect_*, mod-host*
        or system:capture_*; a monitor client between mod-host and the outputs would leave it recording silence. Now
        it takes every source but the pedal's own players, and the Looper page says when it hears nothing. Check on
        the board
      - A log the pedal sends somewhere it can be read remotely: done as Settings, Send logs (a .txt you share
        yourself, see below)
- [x] The band, step 1 (26 Dec, docs/BAND-PLAN.md): a beat network trained on real guitar playing only, tempo from
      onsets + its tempo head + the style's tempo, steady following (tempo right on 78.9 % of 610 unseen takes, was
      54.6 %; IDMT 83 %), a recorded bass, steadier chords, fills at the player's phrase ends,
      listen then come in on the one, Half time / Double time, a rest is not a stop
- [x] Logs for debugging without the pedal: Settings, Send logs shares a .txt (scrubbed on the pedal: no IPs, MACs,
      Wi-Fi names or passwords, device names, host name, e-mails, tokens or keys); never sent by itself
- [x] Band tempo: waiting longer when unsure was measured (players 0 to 2): listening the full 10 s gains only 1.7 points
      of Acc1 for twice the wait, so it stays off; the misses left are octave and style errors more listening won't fix
- [ ] UI overhaul of the app: together with the owner (not to be started alone; kept here until then)
- [ ] On the board after the next image: the pickup on the input (tap the input, Pickup on): the new targets by ear,
      the acoustic without fizz, Auto's "sounds like", CPU with it on
- [ ] The band, next steps (docs/BAND-PLAN.md): tempo further (95 % asked; 78.9 % now): longer listening when unsure,
      more real guitar data (GOAT and MoisesDB once access is granted); the
      chords quicker on fast changes (in part: early switching when the new chord is clear took IDMT to 71.6 %; deciding at each strum was worse; then the chord reading: a network hearing the notes, blended with the peaks, trained also on other pickups: IDMT root 72.8 %, maj/min 71.6 %; next, other real guitars to train on (GOAT)). Genre detection was tried
      and dropped (19 %, about chance)
- [ ] On the board after the next image: the new band's listening (comes in after about 5 s, on the one), Half time
      and Double time, a bar's rest and a last ringing chord
- [x] Tone map from the app (Settings, Updates, "Get the newer map", 25 Dec): no image needed when the map is
      published later or improved; nothing downloads unless tapped. A signature on the map still to do
- [x] Pickup block (25 Dec): your pickup made to sound like a single coil, P90, humbucker, active or an acoustic;
      Auto finds your pickup (a network trained on 12,000 simulated guitars, checked on EGFxSet and IDMT
      recordings); acoustic body from GuitarSet's 360 mic-and-pickup takes (docs/PICKUP.md)
- [ ] Pickup block on the board: listen on real guitars (Auto's label and the conversions by ear), the A53's CPU,
      then use it in Tone match (correct for your pickup against the song guitar's)
- [ ] Audio engine speed pass: NAM builds compared on arm64 (`scripts/bench/nam`, Bench workflow, on CI's Neoverse-N2).
      Every variant's output was identical, and none was faster across the board:
      - multiframe2: +21% for A2 at quality 0.25 (the pedal's default), but -12% at 1.0 and -8% for feather;
      - clang: +9% for standard, -6% for LSTM;
      - LTO, frames32/128, inline GEMM and no-PLT: within 2%.
      Next: the same bench on the board's A53 (in-order, so the ranking may change), then pick per measured use; the
      audio restart's steps are now timed on the Startup time page
- [ ] Tone match: on the board after the next image. Check:
      - the time to build on the A53;
      - pso-demucs memory with the audio off;
      - a play-along on a real song (several guitars);
      - the AVRCP title and artist from a phone.
      Then the tone map with more reference guitars, and the measured MUSDB results in docs/TONEMATCH.md.
- [x] Jam: the trained drummer (Groove MIDI Dataset): ghost notes, accents, feel; docs/JAM.md
- [x] Jam: the bass player learned from real bass lines (27 Dec: Lakh MIDI clean, 1.14 million bars, 12,280 songs;
      `jam/bassplayer.h`, `jam/bass_library.h`)
- [x] Tone match: a map check in the tests (test_tonemap.py: every point a chain the pedal can build, the header's
      count, tone lengths, nearest finds a point itself first; the image's map and, with TONEMAP=, the published one:
      both pass, 560 and 23306 points)
- [ ] Tone match: test the published CI map against no map and the local one (8 MUSDB songs and the presets: distance
      to the real guitar, renders, seconds, the nearest point alone); a compact map format (numbered chains or
      binary, 1 to 4 MB; changing it means a map rebuild, so with the next map change)
- [x] Tone match: a brighter cab IR for songs brighter than our cabs (MUSDB's 80s Rock asked for +10 dB at 4 to 8 kHz):
      "piStompOrange 1x12 open back", made by cabir.py like the 2x12 (+8 dB at 4 to 8 kHz over it, less low end),
      made by the agent on start after an update; the builder tries it with the other cabs
- [ ] Tone match: re-run MUSDB's 80s Rock (and the 8 songs) with the open-back 1x12 among the cabs
- [x] Tone match: TONE3000 lookup on its own (the player's amps and full rigs listed, Get it fetches the best capture
      to the pedal, Build again with it reuses the recording and the picked-out guitars)
- [x] Fourth UX pass: every screen recorded and every flow walked; pedal not answering shown, preset delete, name
  clashes (scenes, setlists), Use this once, Back to a deleted preset, undo on removed blocks, tuner unmute on crash,
  name boxes (docs/UX-AUDIT.md)
- [x] UI pass, then UX pass, over the whole app: the killer features (Band, Looper, Play along, Tone match) up front
      in a Play tab, nothing hidden in Settings; no AI tells (docs/UX-AUDIT.md), DESIGN.md
- [x] Dropout trace: at each dropout the agent records what was going on (busiest programs, interrupts, network, CPU
      speed and heat, time since the audio start and the last preset load) and a likely cause, in the logs and /api/diag
- [ ] Independent lanes on different cores; read the dropout trace from the board first
- [ ] On the board after the next image: the Band (start when I play, chords, chorus when digging in, a solo, the
      ending; a footswitch mapped to it; CPU next to a NAM preset); a JACK restart with loops and the band playing
- [ ] On the board after the next image: the looper (Gig view and the Looper page, a footswitch mapped to it): record,
      overdub, undo, change preset while it plays, auto-record, a loop setting the tempo; CPU with three tracks
- [ ] On the board after the next image: Play along with the interface in and out; if a phone connects with no sound,
      what Play along says
- [ ] On the board after the next image: play each of the 20 factory presets, levels close to each other, no
      clicks on change; NAM Amp and IR plays the amp picked on TONE3000
- [ ] On the board after the next image: pull the interface out while playing (app says No interface, red LED), put
      it back (sound back in about 5 s), wiggle it out and in fast, plug the AIRSTEP Kat over USB (no audio gap)
- [ ] Screech in Playgnd and Metal 90s after the update, that kept going after a preset change: three causes fixed,
      check on the board. Each load now clears the old preset first (`/reset`: the old effects kept playing); the
      update no longer swaps the In/Out plugin under a running mod-host (staged until the next audio start); an
      unconnected port reads its default instead of crashing. Both boards are gone with the new factory presets. If it
      still happens: `journalctl -u mod-host -b`, `jack_lsp -c`.
- [ ] On the board after the next update: TONE3000 Play it now on a preset with an amp sim, with no amp, a full rig
      with the cab on, a pedal and an IR; Stop puts each back; a NAM amp+cab block keeps its name after saving
- [ ] On the board after the next update and an audio restart: Hum and Noise on an In (Auto finds the hum and says
      which; Noise Auto says the hiss level; no clicks switching; CPU of In with both on; single-coil buzz near a
      lamp or a laptop charger gone; after a preset change no hum or hiss coming back)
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
- [x] Snapshot buttons in Live: the scenes on Gig (A to D, filled when on) are the snapshots
- [ ] Presets on the board: levels match when switching, no dropouts, scenes and stomps for live use; a few song-style
      ones and some without NAM (lowest CPU); acoustic sim and bass
- [ ] A2 amps in the image itself, if TONE3000 creators allow redistribution (credit in the image); until then
      Starter amps in the app fetch them with the player's own TONE3000 account
- [x] A full looper: record, overdub, play, stop, undo and redo, clear (footswitches, MIDI, the app); three tracks
      of layers; half speed, reverse, fade out; loops end on the tempo's beat or bar; a bar of count-in; across
      preset changes; save, load, share as WAV; memory shown
- [x] Looper: record before the effects as an option (Looper page, Record: After the effects, the default, plain
      playback; Before the effects, loops of the dry guitar played into the preset, re-amped live by a preset change;
      switches once every track is empty, so a loop is never recorded twice); test_dry.py
- [ ] On the board: the looper before the effects (a preset change re-amps the loop; the band hears it; CPU unchanged)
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
- [x] Expression pedal curves (even, slow, fast); Bluetooth and USB page turners as switches (keys learned like MIDI)
- [ ] Deferred: MIDI, still open:
      - Ready-made setups for other boards (M-VAVE Chocolate, BOSS FS-1-WL and EV-1-WL, Paint Audio MIDI
        Captain, Morningstar, Line 6 FBV, Sonicake/Cuvave); today they work through learn
      - Mappings per preset, a tuner action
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
      - [x] Full updates (A/B, docs/UPDATES.md): two system slots and a data partition, U-Boot boot scripts with
        three starts per slot and a trial for new boot scripts, delta downloads (only changed 4 KiB blocks), signed,
        resumable, settings carried over, health check and watchdog on trial starts, automatic return, Go back,
        the updaters update themselves, the phone relays for a pedal without internet. Tested in U-Boot under qemu
        and on loop devices (scripts/ab-test). Needs one last reflash (the card layout).
      - [x] Full update pack in parts of 1 GiB (GitHub takes files under 2 GB; v0.X.70 had one 1.7 GB pack): manifest
        format 2; an updater that knows only format 1 fetches the new one and hands over (tested with v0.X.70's)
      - [ ] On the board: first start of the A/B card (slot B and data made, presets moved), a full update over home
        Wi-Fi and through the phone, a power cut while writing, a trial that fails (three starts, back on the old
        system), the hardware watchdog (/dev/watchdog on the H618), Go back, an update while playing (no dropouts)
- [ ] Read-only root (the data partition is there now): root mounted read-only, `/home/pistomp/data`, `/var/lib/{pso,bluetooth}`, `/etc/pso` and the NetworkManager
      connections on the data partition. Until then: root writes out every 5 s (was 600 s), is checked at start,
      and the agent syncs after every save

## Security, still open
- [ ] On the board: key works over home Wi-Fi, 401 without it, editor blocked from a laptop on the home network until "Classic editor" is opened from the app, "Sign out other phones"

## Ideas
- [ ] Custom I2S audio board (PCM1808 + PCM5102A) instead of USB

## Done

- [x] Jam: drums and bass that follow you (tempo, chords and power chords, dynamics, solos over the learned changes,
      ending with you), 22 styles, 6 kits, 5 basses, Band strip and page in the app, footswitch actions; the looper
      and the band survive a JACK restart; tested offline, with the agent side, and in a real JACK server

- [x] Looper: three tracks in step, unlimited overdubs with undo/redo, auto-record, rounding to the beat or the loop
      setting the tempo, multiply, reverse, half speed, decay, fade, saved loops; plays on through preset changes;
      footswitch (hold to undo or clear); tested offline and in a real JACK server
- [x] Bluetooth audio: the device opens with or without the interface (its volume control on a card that is there,
      or none), the player falls back rather than stay silent, BlueALSA restarts with bluetoothd, more reasons shown
- [x] Every picked effect put through a loud first block, a dirty heap and a second copy (`torture.py`): rkr Vibe and
      VeJa Bass Cabinets read memory they never set (NaN after some preset changes); out, presets changed
- [x] Presets rendered through the pedal's own plugins (`scripts/presets/render`): levels matched (they were 26 dB
      apart); the British 1960A and VeJa Cabinet (+300 dB garbage from their second copy on, so a scream after a
      preset change) and Calf's Mono Compressor (NaN when a preset loads while you play) replaced by the IR loader
      and ZamComp, and refused by the pedal
- [x] Hum and noise Auto, better: notches up to the 20th harmonic (single-coil buzz), the mains followed as it
      drifts (a 0.2 Hz drift left the high harmonics uncut), and a new In after a preset change starts from what the
      last one learnt
- [x] 20 factory presets in place of pi-Stomp's boards and the old Orange ones: every style (clean, crunch, lead,
      high gain, fuzz, ambient, funk, country, jazz, bass), every kind of block, two with lanes, one with NAM and an
      IR; tags, the same set in the demo; `scripts/presets/test_factory.py` checks them
- [x] Pedal update finishing: the new In/Out/Split/Mixer wait for the next audio start (staged, put in before
      mod-host starts); the Updates page says "Updated. Restart audio to finish" with the button and the old version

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
