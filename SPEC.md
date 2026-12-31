# piStompOrange specification

## Goals

1. Flash, power on, play. No keyboard, screen or setup wizard.
2. No audible dropouts in normal use. The system adjusts itself, but never mid-song.
3. Good tone: NAM A2 captures (run as A2-Lite) plus cab IRs and the pi-Stomp effect set.
4. Controlled from an Android phone (Samsung Galaxy S25 Ultra as reference).
5. Two boards in the same room work side by side.

## Hardware

| Part | Notes |
|---|---|
| Orange Pi Zero 3, 2 GB | Allwinner H618, 4x Cortex-A53 @ 1.512 GHz, UWE5622 Wi-Fi 5 + BT 5.0 |
| Focusrite Scarlett Solo 4th Gen | USB class compliant. Input 1 = front 1/4" (guitar), Input 2 = rear XLR |
| microSD | 16 GB+, A1/A2 |
| Power | 5 V / 3 A USB-C |

## Software stack

| Layer | Component | Source |
|---|---|---|
| OS | Armbian minimal, Debian 13 (trixie), kernel 6.18 `current`, locked to tag `v6.18.68` | Armbian build framework, pinned commit; `userpatches/extensions/pso-base.sh` |
| Kernel v0.2 | Same, rebuilt with `PREEMPT_RT`, `HZ=1000` | `userpatches/extensions/pso-rt.sh` |
| Audio server | jack2 1.9.22 (`jack2-pistomp`) | pi-Stomp apt repo (arm64, trixie) |
| Plugin host | `mod-host-pistomp` | pi-Stomp |
| Editor | `mod-ui` (port 80), browsepy file manager (port 8081; Flask from Debian, `unicategories` is our stand-in in `/usr/lib/python3/dist-packages`) | pi-Stomp |
| Plugins | pi-Stomp factory LV2 set, NAM LV2 (A1 + A2), cabsim | treefallsound.com, pi-Stomp |
| Agent | `/usr/lib/pso/agent.py` (port 8090 + Bluetooth LE) | this repo |
| Helpers | `pso-tuner`, `pso-meter`, `pso-click` (C JACK clients), `pso-routing.lv2` (Split, Mixer, In, Out) | this repo, built in the image |
| App | Android, Kotlin + Jetpack Compose | `android/` |

User `pistomp` (uid 1000) owns the data in `/home/pistomp/data`, as pi-Stomp expects.

## Boot sequence

1. `pso-firstboot` (every start): names the board `piStomp-XXXX` (hash of the SoC SID), hostname `pistomp-xxxx`;
   sets the root file system's `commit=5` in `/etc/fstab` (Armbian's 600 s would lose a preset saved up to ten
   minutes before the plug is pulled) and fsck pass 1, and remounts with it.
2. `pso-tune`: performance governor and each core's ceiling at the chip's own top speed (`cpuinfo_max_freq`,
   1416 or 1512 MHz by speed bin; logged), USB IRQs on core 1 at FIFO 90 (above JACK's 80), others on core 0, USB
   autosuspend off. jack's drop-in runs `pso-tune irq` before every start, as the USB controller's interrupt
   thread can appear after boot-time tuning. `/etc/default/cpufrequtils` sets no MIN/MAX_SPEED: a 0 there was
   handed on as a limit and the kernel clamped the CPU to 480 MHz (v0.2.21: 47,000 dropouts in 19 min with NAM).
   mod-host and pso-btsink keep retrying while JACK settles (`StartLimitIntervalSec=0`). pso-btsink's wait for JACK
   runs with `JACK_PROMISCUOUS_SERVER=jack JACK_NO_START_SERVER=1`: without them (v0.2.95) it never saw the server,
   failed every 33 s and asked D-Bus to start a server four times a second. mod-ui may take up to 300 s to start
   (`TimeoutStartSec`): a cold first start went past systemd's 90 s, was killed and started again.
3. `pso-latency`: holds `/dev/cpu_dma_latency` at 0 (no deep idle states).
4. `jack.service` (pi-Stomp unit) with our drop-in:
   - `pso-audio-config` picks the first USB card with capture (waits up to 8 s), reads the
     buffer from `tune.py boot`, writes `/etc/default/jack`. It turns the interface's "Direct Monitor"
     off (Scarlett), so the dry guitar doesn't mix with the pedal's sound (`PSO_DIRECT_MONITOR=keep` leaves it).
   - pi-Stomp's `jack-prep` falls back to a loopback card if the interface is missing,
     so the editor still runs. Plugging in and pulling out (udev, `pso-audio-restart hotplug add|remove`): the chain
     restarts in order onto the interface when one that records appears while audio runs on the stand-in, onto the
     stand-in when the interface audio runs on is gone, and once more when that same interface comes back before
     JACK noticed (a loose cable). Events run one at a time and the state is checked again after each restart, so a
     quick unplug and replug ends on the interface. A USB MIDI controller (no capture) or a second interface never
     restarts audio. `interface_ok` (app: "No interface", the LEDs, the self-tuner) also needs the card still there,
     so a pulled interface shows at once and its dropouts don't raise the buffer.
   - `CPUAffinity=1 2 3`. Everything else is limited to core 0 (`system.conf.d`).
5. `mod-host` (cores 1-3), `mod-ui` loads the last board (`last.json`, first boot: NAM).
6. `aw859a-wifi` (Armbian) loads `sprdwl_ng`, which loads the UWE5622 firmware; `aw859a-bluetooth`
   attaches the controller on `/dev/ttyBT0` and, with our drop-in, retries every 5 s without a limit.
7. `pso-network`: hotspot (`pso-hotspot`, hostapd) or client Wi-Fi (below). Without `wlan0` after 30 s it reloads `sprdwl_ng`; on
   failure systemd runs it again every 20 s.
8. `pso-agent`: HTTP API, Bluetooth LE, dropout guard, board LEDs. Bluetooth LE starts once an adapter shows up and
   starts again when bluetoothd restarts.

Boot trims: U-Boot doesn't wait for a key (`BOOTDELAY=0` in `pso-base.sh`; a key on the serial console still
stops it); masked: NetworkManager-wait-online, systemd-networkd-wait-online, rsyslog (the journal is in RAM),
keyboard-setup, console-setup, Armbian's desktop and hardware-monitor units, e2scrub_reap, ModemManager; the agent
no longer waits for mod-ui, so Bluetooth and the app link come up while the editor starts. Target: sound in 5 s,
10 s at most. What's left is measured on the board (Startup time).

The kernel is locked to one tag (`pso-base.sh`, hook `mainline_kernel_decide_version`): Armbian's 6.18 branch
moves on, and our board patches (for example `axp313a-dcdc-ramp-delay`) stop applying when it does.

**Startup time** (`GET /api/boot`, Settings, Startup time): from systemd's monotonic timestamps, per boot. Steps:
Linux started (userspace), Audio engine (`jack.service` ready), Sound (first board playing, marked by the agent),
Wi-Fi (`pso-network`), Bluetooth (LE registered), Editor (`mod-ui`), Everything started. Also the eight slowest
units (`systemd-analyze blame`) and the last 10 boots (`/var/lib/pso/boots.json`). U-Boot's time before Linux
(about 2 s) is not measured.

## Audio tuning

- 48 kHz. Buffer ladder (period x periods): `64x3, 128x2, 128x3, 256x2, 256x3`.
- Start rung: v0.2 rt = `128x2`, v0.1 stable = `128x3`.
- Guard: follows `journalctl -u jack`. Dropout lines (`xrun`, `not finished`, `Process error`)
  within one second count once. Ignored: first 90 s after JACK starts, 20 s after a board load.
- 3 dropouts in 15 minutes at rung r: pending = r+1, floor = r+1 (r is never used again).
- 2 hours with zero dropouts at rung r, and r-1 >= floor: pending = r-1.
- Pending changes apply only when audio restarts: next boot, or "Apply" in the app.
- `PSO_BUFFER=128x2` in `/etc/pso/pso.conf` disables the tuning.
- State: `/var/lib/pso/tune.json`. Reset: app → Audio → Reset tuning, or `python3 /usr/lib/pso/tune.py reset`.

Other settings: `threadirqs` and `usbcore.autosuspend=-1` on the kernel command line,
journal in RAM, `vm.swappiness=1`, small dirty-page limits, unneeded timers masked.

## NAM

- The NAM plugin is upstream neural-amp-modeler-lv2 (`NAM_REF` in `image.yml`), built in CI on a native arm64
  runner in Debian trixie with `-mcpu=cortex-a53`, `DEFAULT_QUALITY_SCALE=0.25` and the static LSTM models: NAM A1
  and A2 captures and AIDA-X (RTNeural `.json` / `.aidax`) models in the same block. Same plugin URI as pi-Stomp's
  older build (no A2), which the image keeps if the CI job fails (`pso-build.txt` in the bundle says which).
- NAM LV2 `quality_scale` default patched from 1.0 to 0.25 → A2 files run as A2-Lite.
  Saved `quality_scale` values in factory boards set to 0.25 too.
- Bundled A1 captures classified at build time: WaveNet with 16+ channels (or LSTM with
  hidden size > 20) is "standard", too heavy for this CPU, and deleted (about 100 MB).
- 20 factory presets, written by `scripts/presets/make_presets.py` (from the plugins' own TTL: `plugins.json`)
  into `usr/lib/pso/presets/` and checked by `scripts/presets/test_factory.py` (up to date, every value in range,
  every input wired once, no stereo into mono, effects in playing order, every amp into a cab, only DIE Reverb after
  NAM since NAM can put out NaN on load, every effect a pick, none of `board.BROKEN`). Every cab is the IR loader:
  the built-in 2x12 or a 1960 4x12 (five mics, copied at build time from the British 1960A bundle). Levels: each
  preset's Out level makes it about -20 dBFS RMS, peaks under -1 dBFS (`LEVELS`).
- `scripts/presets/render` (not in CI: it downloads the 1 GB plugin bundle): renders every preset through the
  pedal's own arm64 plugins under qemu with a small LV2 host (`host.c`: worker, state restore for NAM and IR files,
  atom ports) over a synthesized clean part and pi-Stomp's metal DI, then measures level, peak, NaN, tails and
  balance, and loads every preset in turn in one process as mod-host does on preset changes. It found: the British
  1960A and VeJa Cabinet put out +300 dB garbage from their second copy on; Calf's Mono Compressor puts out NaN when
  its first sound is loud; a 26 dB level spread. Those plugins are now refused (`board.BROKEN`, not in the list). `prepare_content.py` removes every other board (the
  plugin bundle's pi-Stomp boards; Empty stays), copies these in, links the files they load from user-files (the
  NAM preset plays `NAM Models/Tone3000/_current.nam`, the IR loader `Speaker Cabinets IRs/piStompOrange/piStompOrange
  2x12.wav`, a cab IR made at build time by `cabir.py`, which also makes `piStompOrange 1x12 open back.wav`, the
  bright open-back cab tone match tries for bright songs; the agent makes either on start when it is missing, so an
  update brings it too), adds their tags to `pso-presets.json` and puts them in
  the bank in order. Every preset has an In (hum Auto; noise Auto on the high-gain and fuzz ones) and an Out.
  Orange Crunch loads at power-on. 22 boards in all: these, Empty, and mod-ui's own fallback `default.pedalboard`
  (mod-ui loads it when a preset can't be read and copies one in when it is missing), rewritten as In straight to
  Out in place of pi-Stomp's; mod-ui lists it as "Default", the agent leaves it out of the presets.
- Starter amps (app, Tones, Amps): the 8 trending TONE3000 amps that have an A2 capture, one capture each,
  downloaded with the player's own account and saved under `NAM Models/Tone3000`. The image ships no TONE3000
  captures (each belongs to its maker).
  In the demo, Starter amps and any capture or IR saved or played are also kept on the phone (`files/demo-models`)
  and sent to the first real pedal that connects over Wi-Fi (each file once, then removed from the phone).
- Factory boards with NAM point at `NAM Models/Tone3000/_current.nam` (a symlink), via a
  `default.nam` symlink in each effect folder. Initial target: a light bundled capture,
  amp names preferred.
- `POST /api/models?default=1` replaces `_current.nam` and the agent reloads the current board if it uses it.
  The app's "Play it now" no longer relies on that (most boards name their own capture file): it uploads
  without `default` and sets the file of the board's amp capture block itself.

## Wi-Fi

`/etc/pso/pso.conf`:

| Key | Default | Meaning |
|---|---|---|
| `PSO_WIFI_MODE` | `auto` | `auto` / `ap` / `client` / `off` |
| `PSO_AP_SSID` | empty = board name | Hotspot name |
| `PSO_AP_PSK` | `pistompwifi` | Hotspot password, 8 to 63 characters. The first phone that connects replaces the factory one with 14 random letters and digits (no 0/O, 1/l/I) and keeps it; Settings, Hotspot password shows it there. The pedal is headless, so nothing is made up on the pedal itself |
| `PSO_AP_BAND`, `PSO_AP_CHANNEL` | `a`, `36` | 5 GHz (out of Bluetooth's way). If hostapd can't start it (no country, chip refuses), `pso-hotspot` starts 2.4 GHz channel 6 instead and warns; `/api/status` `band` says which runs. `bg` for 2.4 GHz |
| `PSO_CLIENT_SSID`, `PSO_CLIENT_PSK` (and `_2`, `_3`) | empty | Up to three networks to join (home, rehearsal room, a phone's hotspot); the first is the newest. Set through `/api/wifi/home` or the Bluetooth Wi-Fi characteristic |
| `PSO_COUNTRY` | empty | Two-letter Wi-Fi country (`NL`, `US` ...) for the hotspot (`iw reg set` and hostapd `country_code`); empty = world rules, where 5 GHz usually can't start. The app fills it from the phone (mobile network, SIM, then language settings) when empty; no Wi-Fi restart, used from the next start |

Hotspot: `pso-hotspot.service` (started by `pso-network`), hostapd plus dnsmasq on `wlan0`, pedal at
`10.42.0.1/24`, DHCP 10.42.0.10 to .254, WPA2-CCMP, no PMF. NetworkManager lets go of `wlan0` while it runs and
takes it back when it stops (client mode). NetworkManager's own AP mode (wpa_supplicant) comes up on the UWE5622,
but the driver never passes a phone's join up to it, so no phone can connect; hostapd works (tested on the board).
The driver refuses the WMM queue settings (`res=-95` in the log), which is harmless.
`auto` scans, tries the remembered networks it hears first (then the rest) for 25 s each (one network: twice),
then starts the hotspot. How it went is in `/run/pso/join` (`joined`/`failed`, name, nmcli's last line); the agent
turns it into words (`join` in `/api/status` and `/api/wifi/home`, `j` in the Bluetooth status): "Joined Home",
"Couldn't join Home: the password is wrong" (or "it isn't in range", "it didn't answer in time").
On any network the pedal announces itself over mDNS as `_pso._tcp` on port 8090 (avahi,
`/etc/avahi/services/pso.service`); the app's Pedals screen lists those under "On this Wi-Fi".

`GET /api/wifi/scan` lists the networks the pedal hears (`nmcli device wifi list --rescan yes`; while the hotspot
holds the radio, `iw dev wlan0 scan ap-force`), strongest first, without hidden ones and its own hotspot:
`{networks: [{ssid, signal 0-100, secure, band}]}`. The app's Pedal Wi-Fi page offers them for "Network to join";
the password is typed once (Android doesn't give apps saved passwords), or comes from a Wi-Fi code (`WIFI:S:..;P:..;;`,
on a router's sticker or another phone's Share screen) read by Google Play services' code scanner. "This phone's Wi-Fi"
fills the name of the network the phone is on (Android tells it only with the location permission; the last one
before the phone joined a pedal is kept). `GET /api/wifi/home` gives `{networks: [names], join}`; `POST` with
`{op: add|remove, ssid, psk, join}` adds one in front (a known one keeps its password when none is given) or forgets
one; adding restarts Wi-Fi unless `join` is false. "Put a pedal on your Wi-Fi" on the Pedals screen sends
`{s, p}` to the Bluetooth Wi-Fi characteristic (paired phones), reads the status until the pedal says it joined (or
not), then connects to it there when the phone is on the same network.

`pso.conf` is a shell file that root's scripts load, so the agent writes every value in single quotes
(`shlex.quote`) and rejects control characters: nothing typed in the app can run as a command. Passwords
are written but never read back over the network.

## Agent HTTP API (port 8090)

| Method | Path | Body / query | Result |
|---|---|---|---|
| GET | `/api/status` | | name, variant, kernel, wifi, ssid, ip, period, nperiods, latency_ms, pending, xruns, xruns_15m, cpu (max of cores 1-3), temp, board, interface, interface_ok, ble |
| GET | `/api/presets` | | `{current, presets: [{i, title, bundle, tags, mtime, plays}], setlists: [{name, bundles}], active, order}` (bank order, then the rest; see Preset library) |
| GET | `/api/preset/export` | `?all=1` or `?bundles=a|b` | a zip: each `.pedalboard` folder (scenes are inside it), `user-files/...` with the models and cabinet files they use, and `pso-presets.json` (`tags`, `links`, `files`) |
| POST | `/api/preset/import` | `?preview=1` and the zip (400 MB at most, written straight to `~/data/.pso-import.zip`) | `{presets: [{name, title, clash}], files: [{path, state: new|same|different}]}` |
| POST | `/api/preset/import` | `?mode=keep|replace|skip`, no body: the zip kept by the preview (or a raw zip, 200 MB) | `{ok, added, replaced, skipped, files}`; see Preset library |
| POST | `/api/preset/order` | `{bundles[]}` | your own order (Presets, Your order) |
| POST | `/api/preset/tags` | `{bundle, tags[]}` | up to 8 tags of 24 characters |
| POST | `/api/setlist/save` / `remove` / `use` | `{name, bundles[], old?}` / `{name}` / `{name}` (empty: all presets) | a rename onto another list's name gets a number (`{name}` in the answer) |
| POST | `/api/preset/delete` | `{bundle}` | the preset off the pedal with its tags, setlist places and order; 409 with a reason for the one playing, Empty, or one that's gone |
| POST | `/api/preset/volume` | `{db}` | every output pair's Out level (-30 to +12 dB), then the preset is saved |
| GET | `/api/wifi/scan` | | networks the pedal hears (see Wi-Fi) |
| GET/POST | `/api/wifi/home` | `{op, ssid, psk, join}` | remembered networks (names only) and the last join result (see Wi-Fi) |
| GET | `/api/midi` | | `{inputs, bluetooth, found, scanning, mappings, last, learning, learned}` (see MIDI foot controllers) |
| POST | `/api/midi/learn`, `/learn/stop` | `{seconds}` | listen for the next message |
| POST | `/api/midi/mappings` | `{mappings[], merge}` | all mappings, or with `merge` only those for the same messages |
| POST | `/api/midi/scan`, `/connect`, `/forget` | `{seconds}` / `{address, name}` / `{address}` | Bluetooth MIDI controllers |
| GET | `/api/snapshots` | | mod-ui snapshot list |
| GET | `/api/tune` | | tuning state |
| GET | `/api/config` | | editable keys of pso.conf; passwords come back empty, `PSO_AP_PSK_DEFAULT` = `1` while the factory hotspot password is in use |
| GET | `/api/levels` | | `{active, in: [{name, db, hold, clip}], out: [...]}`: peak dBFS since the last read, highest peak and clip count since the last reset. Starts `pso-meter`, which stops 10 s after the last read |
| POST | `/api/levels/reset` | | clears the highest peak and the clip counts |
| GET | `/api/boot` | | startup steps, slowest units, earlier boots |
| GET | `/api/diag` | | failed units, CPU speed per core (capped or not), temperature, JACK dropouts this boot, sound cards, last 40 warnings, last 100 lines of jack, mod-host, mod-ui and pso-*, and `dropouts`: the last 10 from the dropout trace (`xruntrace.py`: the busiest programs and interrupts since the last 2 s sample, network KB/s, CPU MHz, temperature, seconds since the audio start and the last preset load, the program JACK named as late ("the band was late (pso-jam)"), and a likely cause in words; the log report has the last 40) |
| GET | `/api/logs` | | the log report as a text file (`logreport.py`): versions, board, health, dropouts, failed services, this boot's and the previous boot's lines from the pedal's services, warnings, kernel warnings; IPs, MACs, Bluetooth addresses, Wi-Fi names and passwords, paired device names, the pedal's host name, e-mails, the API token, keys and web query strings are replaced on the pedal before it leaves. The app's Settings, Send logs saves it and opens the share sheet; nothing is ever sent by itself |
| GET | `/api/dev` | | `{on, ssh}`: whether the app's terminal key is in root's `authorized_keys` |
| POST | `/api/dev/key` / `/api/dev/off` | `{key}` | adds (replaces) / removes the app's SSH key; only from the hotspot (10.42.0.x reaching 10.42.0.1) |
| GET | `/api/models` | | NAM files and the current default |
| POST | `/api/command` | text: `load:N`, `next`, `prev`, `snap:N`, `wifi:on`, `wifi:off`, `apply`, `tune:reset` | `{ok}` |
| POST | `/api/models` | raw `.nam` (or `.aidax` / `.json`, `.wav` IR), `?name=…&default=1` | saves to `NAM Models/Tone3000/` (`.wav` to `Speaker Cabinets IRs/Tone3000/`), synced; answers `{path, size, sha256}` of what is on the card (the app deletes its own copy only when the SHA-256 matches) |
| GET | `/api/userfiles` | | `{files: [{path, name, kind (amp, cab, reverb), top, folder, size, mtime, presets[], current}]}`: `NAM Models` (.nam, .aidax, .json), `Aida DSP Models`, `Speaker Cabinets IRs` and `Reverb IRs` (.wav); `presets` are the titles that name the file in a .ttl or link to it (through `_current.nam` too); `current` is the default amp |
| POST | `/api/userfiles/rename` | `{path, name}` | a new name in the same folder (its ending kept); every preset that uses the file follows: paths in its .ttl and .json files as written (plain or %-encoded), links straight at it, `_current.nam`; then checked (`missed` names any preset still on the old name) and the playing preset is loaded again; refused (400) for a taken or empty name, a file outside those folders, or when the playing preset uses it and has unsaved changes; answers `{path, presets, missed, files}` |
| POST | `/api/userfiles/remove` | `{paths[]}` | deletes those files (only of those kinds, inside those folders, no links), never the default amp; empty subfolders go; answers `{removed, kept: [{path, why}], files}` |
| GET | `/api/update` | | `{version, state, detail, at, can_go_back, signed_only}`; state: running, installing, trial, done, failed, rolled_back |
| POST | `/api/update` | raw `pso-update.tar.gz`, `?sha256=&sig=` | 202; `pso-update apply` in its own unit; `sig` is the base64 Ed25519 signature from `pso-update.json` |
| POST | `/api/update/fetch` | | 202; the pedal downloads the latest update from GitHub itself |
| POST | `/api/update/rollback` | | 202; back to the files before the last update |
| GET | `/api/ping` | | `{ok, version}`: the agent answers (what update trials wait for) |
| GET | `/api/system` | | full updates (docs/UPDATES.md): `{ab, why_not, variant, version, slot, other{version}, can_go_back, trial, order, left, running, progress{state, percent, note, downloaded, download_total, version, error}, last{result, version, previous, failed}}` |
| POST | `/api/system/check` | `?base=` or `?relay=PORT` | the newest system on offer (502 when the pedal can't reach it) |
| POST | `/api/system/install` | `?base=` or `?relay=PORT` | 202; `pso-sysupdate install` in its own unit, below the audio. `relay`: a port on the asking phone, which relays GitHub |
| POST | `/api/system/cancel` / `go-back` / `restart` | | stop (the pedal stays as it is) / the other slot on trial / restart now |
| POST | `/api/models/default` | `?path=` relative to `NAM Models` | sets `_current.nam` |
| POST | `/api/config` | JSON of keys | checks and writes pso.conf (an empty password keeps the current one), restarts Wi-Fi if needed |
| POST | `/api/power` | `?action=reboot|poweroff` | |

Login: on the pedal's own hotspot (a phone at 10.42.0.x that reached 10.42.0.1) and from the pedal itself, no key is
needed: the WPA2 password is the gate. Anywhere else every call except `GET /api/status` needs
`Authorization: Bearer <key>`, or it gets 401. See Security.

| Method | Path | Body / query | Notes |
|---|---|---|---|
| GET | `/api/token` | | `{token}`; only on the pedal's hotspot (403 elsewhere) |
| POST | `/api/token/new` | | a new key, `{token}`; every other phone has to fetch it again; also clears the web allow list |
| POST | `/api/web/allow` | | lets the caller's IPv4 address reach mod-ui (80) and the file manager (8081) until the pedal restarts (16 at most, oldest dropped) |

## Board editing API (port 8090)

The agent keeps a live model of the current board from mod-ui's websocket (`board.py`) and edits
through mod-ui, so the classic editor, mod-host and the app stay in sync.

| Method | Path | Body | |
|---|---|---|---|
| GET | `/api/board` | | blocks with `col`/`row`/`next`, `files` (what it loads: `cabsim` an IR, `nammodel`, `aidadspmodel`; only on blocks with a file) (and `lanes`, `mixer` on a Split), `ins` (with `next` blocks, `direct` outputs and `gain`), `outs` (with `level`, `pan`, `mute`), `edited`, `bpm` |
| GET | `/api/block?id=` | | controls (range, default, unit, toggle, enum, log) and file parameters. A setting with a few fixed values is never a knob (`control_kind`): toggled or a whole number 0/1 is a switch; an enumeration, labelled points naming every whole value, or a whole number with two to five values (mode 1 or 2) is a row of choices |
| GET | `/api/plugins` | | audio effects by category (`category_of` in `board.py`: the picks' own group, then whole words of the name, then mod-ui's LV2 tags; worked out on every call, so a cached list follows new rules), each with `best` (one of the picks in `/usr/lib/pso/picks.json`, see docs/EFFECTS.md; no picks file: all best); fetched once in the background after start and kept in `/var/lib/pso/plugins.json` until a plugin folder changes (mod-ui needs up to a minute to build it). mod-ui's `/effect/list` has no ports, only `iotype` (1 mono, 2 stereo, 0 anything else, 3 instrument, 4 MIDI): 1 and 2 are in, 0 is looked up with `/effect/get` (mono in, stereo out is 0), a failed lookup (4 s) keeps the effect and the list is built again next time, kept after three tries |
| GET | `/api/files?types=` | | NAM models / IRs from user files |
| POST | `/api/board/param` | `{id, symbol, value}` | websocket `param_set` |
| POST | `/api/board/bypass` | `{id, on}` | |
| POST | `/api/board/file` | `{id, uri, path}` | websocket `patch_set` (NAM model, IR) |
| POST | `/api/board/remove` / `move` | `{id}` / `{id, dir}` | reconnects around / swaps neighbours |
| POST | `/api/board/moveby` | `{id, steps}` | drag and drop: along a plain stretch of lane one jump (taken out once, put in once); past a Split or Mixer step by step |
| POST | `/api/board/add` | `{uri, after, lane?, role?}` or `{uri, before, role?}` | after a block, an interface input, or on one lane of a Split; or right before a block or Split (takes what fed it, channel by channel). `role` (`NAM_amp`, `NAM_amp_cab`, `NAM_pedal`, `NAM_outboard`) names the instance after it, e.g. `/graph/NAM_amp_cab`: `/api/board` then shows the block as "NAM amp+cab" with `role: "amp-cab"`; saved presets keep the instance name, so the role stays |
| POST | `/api/board/replace` | `{id, uri, role?}` → `{id}` | swap an effect for another in the same place: same feeds and destinations, channel by channel; the old one goes |
| POST | `/api/board/split` | `{id, lanes}` | Split before the block, Mixer after it; the block stays on lane A, other lanes start empty |
| POST | `/api/board/addlane` / `removelane` | `{id}` / `{id, lane}` | lanes B to D (four at most) |
| POST | `/api/board/tolane` | `{id, split, lane}` | move a block to the end of another lane |
| POST | `/api/board/newlane` | `{uri, inputs[], outputs[]}` | a lane of its own from interface input(s) to output(s); replaces an empty lane on the same jacks |
| POST | `/api/board/emptylane` | `{inputs[], outputs[], remove?}` | a lane with no blocks: inputs wired straight to outputs (plays dry); `remove` takes it away |
| POST | `/api/board/input` / `output` | `{id, inputs[]}` / `{id, outputs[]}` | which jacks a lane starts or ends at; only the connections that change are touched, then checked (once more for any mod-ui dropped) |
| POST | `/api/board/io` | `{jack, gain}` or `{jack, level, pan, mute, own}` | input trim (-24 to +24 dB); output pair level (-60 to +12 dB), balance, mute; `own`: this jack alone (-60 to +12 dB) |
| POST | `/api/master` | `{in?, out?}` (dB) | the pedal's master input (-24 to +24) and output (-60 to +12), for every preset; answers both |
| GET/POST | `/api/metronome` | `{on, volume, beats, accent, sound}` | click track, follows the board tempo |
| POST | `/api/btaudio/forget` | `{address}` | unpair a phone or tablet |
| POST | `/api/board/tempo` | `{bpm}` | websocket `transport-bpm` |
| GET/POST | `/api/scenes`, `/api/scene/load|save|saveas|rename|remove` | | mod-ui snapshots (a preset keeps at least one) |
| POST | `/api/preset/save` | `{title, asNew}` | |
| POST | `/api/tuner/start?ref=&mute=` / `/api/tuner/mute?on=` / GET `/api/tuner` / POST `/api/tuner/stop` | | note, cents, Hz, input dB, mute |
| GET/POST | `/api/btaudio`, POST `/api/btaudio/pair` | `{enabled, mode, volume, pan}` | also `device` (only one with a music link; with several, the one playing), `codec`, `playing`; with `?check=1` also `problem` (why no music is heard, in words, or ""; it runs several processes and a JACK client, so only the Play along page asks; the check runs in the background and the answer carries the last finished one, so the page never waits on it; Bluetooth tools get 4 s timeouts) |
| POST | `/api/btaudio/restart` | | restarts `pso-bluealsa` and `pso-btsink`, then the status |

## Preset library

Tags and setlists are the agent's, in `~/data/pso-presets.json` (`{tags: {bundle-folder: [..]}, setlists: [{name,
bundles: [bundle-folder, ..]}], active}`), keyed by the bundle's folder name, which stays the same when a preset is
saved again. `next` / `prev` (Gig, footswitch commands) go through the setlist in use, in its order; from a preset
outside it, Next starts it. `plays` counts how often each preset started (not the one at power on; written without
a disk flush, a lost count is no loss); `order` is your own order (Arrange presets in the app).

Export follows links (factory boards are links) and takes the files the presets use: a link inside a bundle that
leads into `user-files` (mod-ui saves a model as a link in the effect's folder; factory boards point at
`_current.nam`, which leads on to the real capture) goes in as `user-files/<path of the real file>` and is listed in
`links` (`{"Board.pedalboard/effect-1/default.nam": "NAM Models/Tone3000/Plexi.nam"}`); a `user-files` path written in
a `.ttl` (cabinet files) goes in too. Import first writes the files: one already there with the same content is used
as it is, a missing one is written, one with the same name and other content is kept and the new one gets a free
name (`Plexi (2).nam`, or the copy brought in before), and the presets' `.ttl` paths are changed to it. Then each
`.pedalboard` folder goes to mod-ui's `/pedalboard/install/` (it picks a free name) and the links are made again in
the new bundle. A preset whose name is taken: `keep` adds it beside yours, `replace` removes yours first (not the
one playing; the new one takes its place in setlists and keeps its tags and plays), `skip` leaves it out (and its
files, when nothing else comes in). Import skips paths that climb out of the zip. The app shows the preview (presets,
names you already have, files new, the same or different) and asks before anything is added. A zip opened or shared
from another app (Files, a chat) is copied into the app and added once the pedal is connected over Wi-Fi.
Every save (preset, scene, tags, import, Preset volume) is followed by `sync`: pulling the plug is how a pedal is
switched off.

## MIDI foot controllers

`midi.py` in the agent. Every MIDI input on ALSA's sequencer (`aconnect -i -l`, without System, Midi Through,
mod-host, JACK and the like) is read by one `aseqdump -p port,port..`, started again when the ports change; USB
controllers show as `usb` (a sound card), Bluetooth ones as `bluetooth` (the port belongs to bluetoothd: BlueZ's MIDI
support makes a connected BLE MIDI device a sequencer port). A message gets a key: `pc:ch:n`, `cc:ch:n`,
`note:ch:n`, a Roland "set" message (DT1, `F0 41 dev model 12 addr4 value.. sum F7`, checksum checked)
`roland:model:addr`, anything else `sysex:hex`. Roland messages are matched by the setting they change, so a Kat
switch that sends a Katana's BOOST on and off is one mapping. Mappings live in `~/data/pso-midi.json`:
`{key, action, arg, every, name}`; actions `next`, `prev`, `preset` (index), `program` (the preset with the program
number, for `pc:ch:*`), `scene` (number), `scene_next`, `stomp` (a block kind such as `drive`, `modulation`,
`delay`, `reverb`, the first of it in whatever preset plays, or a block id), `tap` (tap tempo from the last gaps,
to the board tempo), `knob` (`{id, symbol, min, max, curve}`, CC 0-127 across the range: expression pedals; `curve`
even, slow (x², more travel at the heel, like a volume pedal) or fast (1-(1-x)²)). A CC or note
switch fires when it goes down; its release (value 0) is skipped unless `every` (switches that send on and off by
turns). Learn listens up to 20 s, keeps the first message and what follows for a second, and says what it heard and
whether the switch lets go by itself (then `every` is off); nothing fires meanwhile. The last eight messages are kept
for the app's monitor.

Page turners and other foot switches that act as a keyboard (USB or Bluetooth HID): keyboards on bus USB or Bluetooth
in `/proc/bus/input/devices` (not gpio-keys, HDMI CEC or mice) are read from `/dev/input/eventN` (struct input_event),
one reader each, found again every 2 s; a key down or up (not its repeat) is a message `key:code` ("Key Page down"),
learned and mapped like any switch. Find also keeps devices with the BLE HID service (`00001812-...`) or a page turner's
name.

Bluetooth controllers: Find runs `bluetoothctl --timeout 10 scan le` and keeps devices with the BLE MIDI service
(`03b80e5a-ede8-4b33-a751-6ce34ec4c700`) or a name with AIRSTEP or MIDI. Connect trusts and connects (pairing allowed
for 40 s, for controllers that ask), and remembers it; every 15 s a remembered one that isn't connected is tried
again, so switching it back on is enough. Forget disconnects and untrusts it. The image check warns when bluetoothd
has no MIDI support.

App: Settings, Foot controllers: what is connected (USB or Bluetooth), Bluetooth controllers (remembered, found, Find),
What the switches do (tap to change, x to remove, Add a switch learns one), Last messages. "Set up a controller"
works for any controller: press a switch (or hold it, for a long press), it shows what was heard, a name (Switch 1,
Switch 2... or the switch's own name when it is already mapped) and a starting action by the order pressed (previous
preset, next preset, next scene, tap tempo, then drive, modulation, delay, reverb, compressor on or off, scene 1; a
switch already mapped keeps its action), Keep it or Press again; the same switch twice is pointed out; Set so far lists
them (x leaves one out); Save merges them with the other mappings.

## Tuner

`pso-tuner` (C, built in the image): JACK client on `system:capture_1`; the realtime callback
only copies into a ring buffer, analysis (YIN on 2x-decimated audio, 85 ms window, 43 ms hop)
runs in a normal thread at nice 10. Runs only while the app's tuner is open; stops 10 s after the
last poll. Mute (`/api/tuner/start?mute=1`, `/api/tuner/mute?on=`; on by default, the app remembers it): every Out in use
muted while the tuner runs (a preset picked meanwhile too), each Out's own mute put back when it closes or stops being
polled. Measured error on synthetic guitar tones: ≤ 0.4 cent from 41 Hz to 660 Hz.

## Lanes (parallel paths)

The Board draws `planChain()` (`ChainPlan.kt`, plain Kotlin, no Compose):

- Every lane start (a block an interface input feeds, or one nothing feeds, shown "No input") gets an
  In label on its row.
- Every lane end (a block that plays to the interface, or goes nowhere) gets a "+" right after its last
  block and an Out label at the right edge, on its row.
- Empty Split lanes get a "+" in their first spot.
- Empty lanes (an input wired straight to outputs: `ins[].direct`) get a row of their own under the rest:
  In, "+", Out. They play the input dry until the first effect goes in; that "+" calls `newlane` with
  the same jacks, which removes the direct connection. Removing the last block of a lane leaves an empty
  lane (its input passes straight through), the same rule.
- A "+" tile with no text sits under everything: "New lane" (pick input and outputs; makes an empty lane).
- Empty rows close up.

Checks without a phone: `scripts/chain-test/run.sh` (the Gradle module `android/chaintest`, which compiles
the app's own `Models.kt`, `DemoGraph.kt`, `DemoPedal.kt` and `ChainPlan.kt` on a plain JVM) drives the demo
pedal (whose `DemoGraph.kt` follows the same edit rules as `board.py`) through 21 lane edits, lays out each
result with `planChain()`, checks it (no two things share a cell, every block reaches an output and has a
cable in, every lane end has its "+" right after its last block, every empty lane has a "+", every block can
be scrolled into a phone-sized view, a pinch keeps the block under the fingers in place) and draws a PNG per
step in `android/chaintest/build/chain`. `python3 scripts/board-test/test_board.py` runs the real `board.py`
against a fake mod-ui.

Like the rows on a Quad Cortex or the paths on a Helix. Two plugins of our own, built into the image
as `pso-routing.lv2` (`userpatches/overlay/rootfs/usr/lib/pso/routing/`):

- **Split**: stereo in, four stereo lanes out (A to D). Type Y sends the full signal to every lane;
  A/B leans it towards lane A or B ("Route A/B", centre = both at full level); Crossover sends lows to
  lane A and highs to lane B (Linkwitz-Riley 24 dB/octave at "Crossover"). Lanes C and D always get
  the full signal.
- **Mixer**: four stereo lanes in, stereo out; level (-60 to +12 dB), balance pan and polarity per
  lane, and an output level. Gains are smoothed, so moving a control never clicks.

Checked offline: the crossover sums back flat at 100 Hz, 800 Hz and 5 kHz; four lanes at 0 dB sum to
+12 dB; a lane's polarity flip cancels an identical lane.

`board.py` edits work on ports, so stereo stays stereo: taking a block out hands each of its output's
destinations the signal that fed the matching input channel; dual-mono Split lanes feed a mono block
from the left channel only (no +6 dB from summing identical signals). Moving the Split left or the
Mixer right takes the neighbouring block into lane A (a longer parallel section); the other way takes
it out. A block can't step out of a section sideways; it moves between lanes with "Move to lane".
Removing the Split or Mixer removes lanes B to D and their blocks, and keeps lane A.

Layout: columns by longest path from the inputs. Rows: each interface input in use starts a lane, each
extra lane of a Split (and any plain fan-out made in the classic editor) gets the next row. The
snapshot gives every block its `col`, `row` and `next`; a Split adds `lanes [{lane, row, next, empty}]`
and its `mixer`; `ins` and `outs` list every interface jack with the row it starts or ends and the
blocks on it. Interface jacks come from mod-ui (`add_hw_port`), so a bigger interface shows more.

### Both sides of a stereo effect

Many factory boards play a stereo effect's left output only and send the dry signal to the right, or feed one input
of a stereo effect; through headphones the effect then sits on one side. One second after every board load,
`board.py` (`stereo_fixes`) gives each stereo pair both sides: a stereo effect whose right output is unused takes over
the right input of the stereo effect after it (the dry feed there goes), or the free right jack after Out 1/3/…; a
stereo effect fed on one input gets the same signal on the other. A board that changed is saved once, so it loads
right from then on. Mono effects and lanes set to a single output are left alone.

### The Empty preset

`Empty.pedalboard` (`emptyboard.py`): In 1 straight to Out 1 and 2, no effects, to build a preset from scratch.
The image makes it (`prepare_content.py`, kept out of the bank) and the agent writes it again on every preset
refresh when it is missing or something was saved over it (an effect in it, or another name). `/api/presets`
lists it last with `empty: true`; the footswitches step past it; Save while it plays always saves as new (titled
"New preset" when the name is still Empty), so it stays empty; an imported preset called Empty never replaces it.
The app shows it on top of All presets as "Empty, Start from scratch", with no number and no menu, keeps it out of
setlists and your own order, and offers only Save as new from it.

### One load at a time

Preset loads go one at a time (`LOAD_LOCK` in `agent.py`): a load holds the lock until mod-ui says `loading_end`.
Picks that come in while one loads wait, and only the newest of them loads (`LOAD_SEQ`); Next/Previous step on
from the preset on its way (`STATE["want"]`), so three quick presses move three presets. Footswitch picks run on
their own thread so the MIDI reader never waits. The stereo fix after a load runs under the same lock (`Board.busy`)
and is tied to that load's number (`Board.load_gen`, bumped on `loading_start`): it does nothing, or stops at once,
when another preset has started loading, and its save happens only while the fixed preset is still the one loaded.
Before this, a fix landing in the next load wired the old preset's connections into it, so the old effects kept
playing next to a dry signal, and the save could keep that mix in the new preset for good.

Every load clears the old preset first (`/reset`, as mod-ui's own editor does): mod-ui's `load_bundle` only adds
effects and cables to what is already there, so without it the old preset (or the effects added to Empty) kept
playing next to the new one.

### Audio restart keeps what you were playing

A buffer change, Restart audio, an update or plugging in the interface restarts mod-ui, which then loads the last
saved preset: unsaved edits would be lost. `board.py` keeps a copy of the board when its websocket comes back
(`capture`: effects, cables, knobs, on/off, files, the bundle it came from) and, once mod-ui has loaded, puts the
difference back (`restore`: removes extra effects, adds missing ones, cables, knobs, files; meters are never set).
Only when the same preset came back and the restart was less than 5 minutes ago; the stereo fix's save is skipped
then, so a restore is never saved by itself and the preset still shows as edited.

## In and Out (trim, level, balance, mute)

`pso-routing.lv2` also has **In** (mono, `gain` -24 to +24 dB, `master` -24 to +24 dB) and **Out** (stereo, `level`
-60 to +12 dB, `pan` balance, `mute`, each jack's own `level_l` / `level_r` -60 to +12 dB, `master` -60 to +12 dB),
smoothed so nothing clicks. Every control port points at its default until the host connects it, and run does
nothing until the audio ports are connected: a mod-host still running an older description of the plugin (after an
update, before the audio restarts) leaves the new ports unconnected and gets their defaults, never a crash.

A lane on one jack of a pair (Out 2 alone) gets that jack's own level in the Out sheet (`own` in `/api/board/io`, on
the pair's `level_l` or `level_r`); a lane on both gets the pair's level, balance and mute. The **master input and
output** are the pedal's, for every preset: `POST /api/master {in, out}` keeps them in pso.conf (`PSO_MASTER_IN`,
`PSO_MASTER_OUT`), sets `master` on every In and Out and, when not 0 dB, puts an In or Out on every jack in use;
`board.py` sets them again after every preset load. `/api/board` has `master` and `levels` (false while the running
In/Out are older than the update: the app hides both until the audio restarts). The Out sheet and the In sheet show
the master slider on top. `board.py` puts them on the jacks the first time a level is changed,
named after the jack: `/graph/pso_in_N` between `capture_N` and what it fed, `/graph/pso_out_N` before the pair
`playback_N` + `playback_N+1` (pairs 1+2, 3+4). They are saved with the preset. `board.py` keeps two views:
`raw`, what mod-ui has, and `conns`, the same graph with In/Out folded away, which the layout, the app and every lane
edit use; each connect or disconnect on a jack is mapped onto the In/Out block (`_real`). Their URIs are kept out of
the effect list. The app shows them at the top of the socket sheet (tap an In or Out label) with a live meter. The
demo pedal (`DemoGraph.kt`) keeps the same values per jack; both checks have a step for them.

### Hum and noise removal (In)

The In block also takes out mains hum and hiss, sample by sample with no added delay (`pso-routing.c`). Ports:
`hum` (0 Off, 1 Auto, 2 50 Hz, 3 60 Hz), `noise` (0 Off, 1 Auto, 2 Manual), `noise_thresh` (-96 to -30 dB, Manual),
`noise_depth` (0 to 40 dB, Manual); outputs `hum_found` (Hz), `hum_lines` (harmonics notched) and `noise_floor`
(dB), which mod-ui sends as `output_set` and `board.py` keeps with the jack's values. All default to Off, so presets
made before sound the same.

- **Hum.** Notches (double-precision biquads) on the mains frequency and its harmonics up to the 20th (1 kHz at 50
  Hz, 1.2 kHz at 60: a single coil's buzz reaches that far): 3 Hz wide up to the 4th, then wider in step (15 Hz at
  the 20th). Auto listens at a quarter of the sample rate (after two poles at 1.5 kHz) with one-second Hann-windowed
  Goertzel bins (1 Hz apart) on every harmonic of 50 and 60 Hz and on the bins 3 Hz either side: hum is a steady line
  exactly there, a note isn't. The bins 1 Hz either side say how far each line is off (2(c-a)/(a+2b+c), exact for
  Hann): the mains is followed as it drifts (within 1%), listening bins and notches with it (retuned keeping the
  filters' state, so no click), in Auto and Manual. Without that a mains 0.2 Hz off left the 9th harmonic uncut. A
  mains wins a second when two of its own harmonics (300, 600, 900 and 1200 Hz count for neither) stand 10 dB over their
  neighbours and the other's don't; four such seconds settle it, ten change it. Busy playing decides nothing, so
  Auto settles in the pauses (and the hum is there before you play). Each harmonic is learnt on its own (on after 3
  clear seconds, off again at 0), so only harmonics that carry hum are notched; Manual notches all of them. Notches
  fade in and out (no clicks; a notch that is off isn't run), and a change of mains fades out, swaps and fades back.
- **Across preset changes.** Each preset has its own In, so a preset change makes a new one. What the last In learnt
  (mains, its drift, the harmonics, the noise floor) is kept in the plugin library (one per mod-host process; the
  last to learn wins) and a new In starts from it: no hum or hiss for the first seconds after a change.
- **Noise.** Split at 2 kHz with a one-pole crossover (low + high add back exactly). Each half has its own RMS level
  (5 ms) and noise floor, and a 1:3 downward expander below twice its floor (+6 dB), down to the depth: between notes
  the whole input goes down, and as a note dies away its top end goes first. The gain opens in 1 ms; it closes in
  12 ms after a note stopped short and in 150 ms while a note dies away (the level 5 ms against 100 ms says which,
  as ISP's Decimator does). The floor is the quietest 50 ms of each 2 s, the quietest of the last five; once learnt
  it rises at most 1 dB per 2 s and never above -50 dBFS, so long soft playing isn't taken for noise. Auto picks the
  depth from the floor (floor + 88, 6 to 24 dB); Manual takes the level and depth, and keeps the learnt gap between
  the full band and the top end.
- **Checked** by `scripts/clean-test/test_clean.py` (builds the plugin, feeds it made-up notes, hum and hiss through
  its LV2 entry points): Off is untouched; 50 and 60 Hz found and their six harmonics learnt; hum cut 70 dB or more;
  buzz on a drifted mains (50.2 and 59.8 Hz, odd harmonics to the 19th) cut 50 dB or more, Auto and Manual; after a
  preset change the hum and hiss are down from the first second;
  notes within 1.5 dB (a note next to an empty harmonic within 0.1 dB); no hum made up from notes near 100/120/150/180
  Hz; -80 dB hum found between notes and kept through 40 s of non-stop playing; hiss down about 15 dB between notes,
  the top end 6 dB as notes die away, notes untouched, no delay, a stopped note's hiss gone within 40 ms, a ringing
  note not choked, 40 s of soft playing left alone. CI runs it before every update.
- **Updates.** Updates carry `pso-routing.so` built for the pedal (aarch64) by CI; `pso-update` stages it with the
  ttl in `/var/lib/pso/routing-staged`, and `pso-plugins-install` (mod-host's `ExecStartPre`, as root) swaps it into
  `~/.lv2/pso-routing.lv2` only while mod-host is stopped: the next audio start or boot. Swapping it under a running
  mod-host left mod-host with the old description and the new code (ports never connected: the screech after the
  update). Until then `/api/update` says `restart_audio: true` (the Updates page: "Updated. Restart audio to finish"
  with the button, and the version it came from), `/api/board` says `clean: false` and `levels: false`. Images build
  it from source as before.
- **App.** Tap an In: under Trim, Hum (Off, Auto, 50 Hz, 60 Hz) and Noise (Off, Auto, Manual, with Level and Depth),
  each with a line saying what it found. Saved with the preset, like the trim.

## Pickup (your pickup made to sound like another)

Built into the input: the In block on each interface input (`#in`, ports 11 to 18: `pickup` on or off, `pu_source`,
`pu_target`, `pu_position`, `pu_tone`; out `pu_found_hz`, `pu_found_type`, `pu_sure`) runs it after hum and noise,
switched on and off from the input menu (tap the lane's input: Pickup, then Sounds like, Your pickup, Position,
Tone); a 20 ms fade either way, nothing computed while it is off. The agent offers it once the running In block has
it (`pickup_ok`, after an update from the next audio start). It is saved with the preset, like the trim. The same
engine is still a block in our bundle (`#pickup`, mono, `routing/pickup.h`) for presets that use it.
docs/PICKUP.md has the why and the numbers.

- **Your pickup:** Auto (default) or Single coil, Hot single coil, P90, Humbucker, Hot humbucker, Active.
  **Sounds like** (20): Single coil, Hot single coil, P90, Humbucker, Hot humbucker, Active, Acoustic; ten real pickup
  families from the UIUC measurements (50s single coil, Tele bridge, Tele neck, Jazzmaster, Noiseless single, Mini
  humbucker, PAF humbucker, Firebird, Gretsch style, Vintage P90; `pickup_named.h` from `scripts/pickup-test/named.py`);
  Acoustic small body, Acoustic jumbo, Piezo (numbers 7 to 19: older presets keep theirs). **Position:** As
  played, Neck, Bridge (Tele bridge and Tele neck default to theirs). **Tone** (the target's tone pot), **Mix**, **Level**.
- **Conversion:** the pickup's loaded resonance (peak and Q; the types are measured pickups through the circuit
  model, `scripts/pickup-test/pickups.py`) is undone and the target's put in its place: one second-order filter.
  The bilinear transform is pre-warped between the two peaks. A ceiling at 1.8 times the target's peak (at least
  9 kHz) keeps a dark pickup's lifted top from hissing. A shelf for one coil against two, and the position EQ.
  Level matched over 300 Hz to 1.2 kHz. A brightness guard: above 5 kHz the chain lifts at most 15 dB over the
  middle (12 for the acoustics); a high shelf at 4.5 kHz takes off the rest. A change crossfades over 2048 samples.
- **Acoustic:** turned into GuitarSet's pickup (5.7 kHz, Q 1.3: the body's reference), then the measured body
  (`pickup_body.h`: high-pass, ten peaks, a shelf that Tone darkens) and a ceiling at 12 kHz. Small body: the low
  resonances 22 % higher, 4 dB weaker; jumbo: 12 % lower, 2.5 dB stronger. Piezo: no body, a 90 Hz cut, +4 dB at
  1.4 kHz, -3 dB at 250 Hz.
- **Auto:** thirds of an octave (630 Hz to 10 kHz) in the 40 ms after each attack and over all playing, forgetting
  over about 10 s; every half second of playing a 26-32-2 network (`pickup_model.h`, `scripts/pickup-test/train.py`)
  gives the peak and Q; the median of the last eight, followed smoothly. "Sure" grows with the attacks heard and
  how well the estimates agree; under 0.3 the block passes the guitar dry (faded). A new block starts from what the
  last one found (a preset change keeps it). Outputs: `found_hz`, `found_type` (1 to 5: what it sounds like; never
  Active), `sure`.
- **App.** On Auto the block's page starts with "Your guitar sounds like a humbucker" and its peak, or "Listening to
  your guitar". The choices come before the knobs; a list longer than four is shown in rows of three.
  `/api/board/block` returns the plugin's outputs as `readings`.
- **Checks:** `scripts/pickup-test/test_pickup.py` (CI: `--quick`, on arm64).

## Levels

`pso-meter` (C, built in the image): JACK client with `in_N` ports fed by `system:capture_N` and `out_N` ports that
follow every source of `system:playback_N` (checked each second). Every 50 ms it prints peak dBFS per port (floor
-90) and clip counts (|x| ≥ 0.9886). Runs only while the app reads `/api/levels`.

In the app: a small meter under each In and Out label on the Board (label red for 1.5 s after a clip), the socket
sheet's meters, and **Settings, Input level**: live bars with the target band (-12 to -6 dBFS peaks), and "Check my
level", which clears the highest peak, counts down 10 s while you play your loudest part, then says per input whether
to turn the interface's gain knob up or down. The Scarlett has no software gain control, so the pedal can't set it.

## Updates without reflashing

CI (`image.yml`, job `update`) packs `userpatches/overlay/rootfs` with the run number as `pso-update.tar.gz` and
`pso-update.json` (`run`, `sha256`, `size`) on the `latest` release, after `bash -n` and `py_compile` on every file.
`pso-update` on the pedal:

- `apply FILE SHA256`: checksum, 50 MB free, unpack to `/var/lib/pso/update/new`, `bash -n` / Python parse of every
  file before anything is copied. Replaced files go to `update/backup` (and added ones are listed) for "Go back".
  Each file is installed root-owned to `FILE.pso-new` and renamed over the old one. Never touched: `pso.conf`,
  `identity`, `version`, `variant`. `/etc/pso/version` becomes `v0.<variant>.<run>`. systemd reloads, pso-console,
  pso-tune and pso-agent restart; the audio doesn't (its new scripts apply at its next start).
- Trial: 3 minutes later (`systemd-run --on-active=180`), and at every boot while the state is `trial`
  (`pso-update-verify.service`), the agent must answer on `127.0.0.1:8090`, or `rollback` runs by itself.
- `fetch`: the same, downloaded by the pedal (home Wi-Fi or Ethernet).
- Units new in an update (`etc/systemd/system/*.service|*.timer` with a `WantedBy`) are enabled in the trial and
  disabled again by `rollback`.
- Signed updates: when the repository secret `PSO_UPDATE_SECRET` is set, CI derives an Ed25519 key from it
  (`userpatches/update-key.sh`: seed = SHA-256 of the secret), signs the tarball (`"sig"` in `pso-update.json`) and
  bakes the public key into the image as `/etc/pso/update-key.pem` (the private key never leaves the runner).
  A pedal with that key refuses any update whose signature doesn't check (`openssl pkeyutl -verify -rawin`);
  `pso-update` never replaces the key itself. Without the secret, images take SHA-256-checked updates as before.
- Quick updates hand over to the `pso-update` they bring (checked with `bash -n` first), so a bug in the old one
  doesn't stop updates. Python files without `.py` (by their first line) are checked too. The compiled boot scripts
  ride along; a newer stage 1 goes on trial at the next start.
- Kernel, packages, plugins and factory content: full updates (A/B, below).

## Full updates (A/B)

docs/UPDATES.md. The card: U-Boot, boot state at 12 and 13 MiB (CRC-checked U-Boot environment, two copies), boot
partition (FAT, bootable: stage 0 `/boot.scr`, never updated; stage 1 `pso/boot.scr`), slot A, slot B, data
(`LABEL=pso-data`, bound over `/home/pistomp/data` by `pso-data`). CI turns Armbian's image into the card
(`scripts/ab/make_card_image.py`: fstab with `/dev/root` and `/data`, compiled boot scripts, `/etc/pso/system-version`,
the system shrunk) and its system into the update (`scripts/ab/make_update.py`: index of 4 KiB block hashes, pack (in parts of 1 GiB:
`.pack.000`, ...) of
xz chunks, signed manifest). `pso-layout` makes slot B and the data partition at the first start. `pso-sysupdate`
installs (only changed chunks downloaded, every block and the whole slot checked, settings carried over, the slot
and a newer stage 1 on trial), keeps or gives back at each start (`pso-bootcheck`, health: the agent answers and,
with an interface, mod-host runs), guards trial starts (`pso-bootguard`: watchdog, 7 minute deadline), goes back on
request, and hands over to the updater the manifest names.

The app (Settings, Updates) reads GitHub's `latest` release over the phone's internet network: a newer
`piStompOrange-app-N.apk` is downloaded and handed to Android's installer (FileProvider, `REQUEST_INSTALL_PACKAGES`);
a newer pedal update is downloaded, checked against its SHA-256, and posted to `/api/update` (with its signature) over
the pedal's network. On start (Wi-Fi connect and the Pedals screen, at most every 30 min, not in demo) the app
checks quietly and says "Update available" with an Update button on the Board and on Pedals. "Let the pedal download it" when the pedal is on a normal network; "Go back to the previous version".

## Status on the HDMI screen

`pso-console.service` checks the pedal's state every 5 s and redraws tty1 only when it changed: name, image,
kernel; the hotspot's name, password and band (like the sticker on a router); `nmcli` devices; IPv4 addresses; Bluetooth controller state; CPU speed (LIMITED when below the chip's top
speed); temperature; sound cards; JACK dropouts since boot; failed units; the last 10 warnings and errors of this
boot, without Python tracebacks (`pso-network` and `pso-hotspot` log their failures as warnings). For boards with a
screen but no keyboard or network. `systemctl stop pso-console`
gives the screen back.

## Security

- **Wi-Fi**: the hotspot is WPA2 with AES (CCMP) only. The factory password `pistompwifi` is public: the first phone
  that connects gives the pedal a strong one (14 random letters and digits) and keeps it, then reconnects with it.
  Settings, Hotspot password shows it on that phone; paired phones read it over Bluetooth; an unpaired one can type it
  there. Lost it: switch the pedal off and on and pair within 3 minutes, or use Ethernet. "Hotspot password" changes it.
  Passwords are never sent back by the HTTP API.
- **sudo**: `pistomp` has no password-free sudo (nothing installed calls sudo: mod-ui runs as root, the rest as `jack`
  or `pistomp`; pi-Stomp's `pistomp-audio`, whose IRQ helper uses sudo, isn't installed). SSH takes keys only.
- **Bluetooth LE**: Status and Presets are readable by anyone nearby (nothing secret in them). Commands
  (`encrypt-write`) and the hotspot name and password (`encrypt-read`) need an encrypted link, which needs a paired
  phone. The pedal pairs (Just Works) only in the 3 minutes after Bluetooth comes up at power-on, or in the play-along
  window opened from the app, or for 40 s while it connects to a Bluetooth MIDI controller (some ask to pair); the
  adapter isn't pairable outside them. The green LED blinks fast while pairing is open. A home network written to the
  Wi-Fi characteristic (`encrypt-write`) also needs a paired phone; passwords never come back over the network.
  A paired phone reads the hotspot password when it connects, so it keeps working after the password changes.
- **SSH**: keys only, for every user (`/etc/ssh/sshd_config.d/pso.conf`). The app's terminal adds its own key for
  root, and only from the hotspot.
- **API key**: the agent makes a random key at first start (`secrets.token_hex(24)`, `/var/lib/pso/api-token`, mode
  600). On the hotspot no key is needed. On any other network (home Wi-Fi, Ethernet, a phone's hotspot) every API
  call but `GET /api/status` needs `Authorization: Bearer <key>` (checked with `hmac.compare_digest`). A phone gets
  the key over the hotspot (`GET /api/token`, which the app calls on every connect) or over Bluetooth from a paired
  phone (`k` in the Wi-Fi characteristic). The app keeps one key per pedal name and sends it on every call. Settings,
  "Sign out other phones" makes a new key (`POST /api/token/new`): other phones then need the hotspot or Bluetooth
  once more. If the key stops working mid-session, the app disconnects and says so.
- **Editor and file manager**: mod-ui (80) and browsepy (8081) can't check a key, so an iptables chain `PSO_WEB`
  (set up by the agent at start) lets in only loopback, the hotspot (10.42.0.0/24 to 10.42.0.1), and addresses that
  called `POST /api/web/allow` with the key; everything else gets a TCP reset. The app calls it before opening the
  Classic editor. A computer on the home network can't open the editor; it can join the pedal's hotspot instead.
- **Not covered yet**: user `pistomp` keeps `sudo` without a password (pi-Stomp's packages expect it); with SSH
  keys-only it can't log in remotely.

## Developer terminal

Settings, Developer, Terminal: a root shell in the app. Turning it on makes an RSA 3072 key in the app's private
storage (JSch) and sends the public half to `POST /api/dev/key`, which writes it to `/root/.ssh/authorized_keys`
tagged `pso-app` and starts `ssh`. The terminal is xterm.js (bundled in `assets/term`) in a WebView, talking to a JSch
shell channel (`xterm-256color`) over the pedal network. The pedal's host key is trusted the first time and checked
after that; after a reflash the app asks before trusting the new one. xterm.js only draws (its hidden textarea has
`inputmode=none`, phone keyboards compose badly in it): typing goes into a native command line under it, sent with
Enter; the extra keys (Tab, Ctrl C, Ctrl D, Esc, arrows, Ctrl Z, Ctrl L) send what is typed plus the key. The page
reports its size (`Pso.ready`, `Pso.resize`, a ResizeObserver) so the shell wraps right. "Export .txt" saves the whole
scrollback (`dump()`) as `<pedal>-terminal-<date>.txt` through the share sheet; "Log in again" reconnects. "Turn off"
removes the key from the pedal and the phone.

## Metronome

`pso-click` (C, built in the image) is a JACK client playing a click into `system:playback_1/2`,
started by the agent only while the metronome is on. The agent writes `bpm`, `vol`, `beats`,
`accent` and `sound` lines to its stdin and follows the board tempo, so tap tempo changes the click
without restarting the bar. Sounds: click (sine burst), beep, stick (noise); the bar's first beat
is higher and louder. Settings other than on/off persist in `/var/lib/pso/metronome.json`.
Timing checked offline: onsets every 24000 samples at 120 BPM / 48 kHz.

## Tone match (a preset built from a song)

Design, measurements and tests are in `docs/TONEMATCH.md`.
- **Programs and files:**
  - `pso-tonematch` (`tonematch/pso-tonematch.c`, `tonematch.h`): recording, reading tones, guitar parts,
    fingerprints, the tone map lookup, the match EQ, the separation residual;
  - `pso-lv2render` (`tonematch/lv2render.c`, also the preset render host);
  - `pso-demucs` (demucs.cpp at a fixed commit with our patch; its 52 MB weights, sha256 pinned);
  - `tonebuild.py`, the builder;
  - `presetgen.py`, the preset writer shared with make_presets.py;
  - `tonematch_ctl.py`, the agent's side;
  - `tonematch/rigs.json`, 222 players;
  - `tonematch/tonemap.txt`, built in CI;
  - `tonematch/fingerprints.txt`, the factory presets.
- **Flow:**
  1. Record song and dry guitar together.
  2. Audio engine off.
  3. Separation, as the residual.
  4. The guitars, the main one first.
  5. A chain built per guitar: rig and map seeds, then renders of the player's take.
  6. Audio on.
  7. The player picks a guitar, and it is written as a new preset named after the song, then loaded.
  8. Optional fine-tune EQ.
- **The song's artist:** from BlueZ's MediaPlayer1 (AVRCP), read with busctl.
- **API:**
  - `GET /api/tonematch`;
  - `POST /api/tonematch {action}` with `listen`, `use` (part, name), `try` (part, preset), `tune`, `amount`,
    `remove_eq`, `save`, `reset`.
- **App:** Play, Tone match: Listen (a countdown), progress, the guitars with Try it (plays without saving, from
  `/var/lib/pso/tonematch/trial`; saving it makes a real preset) and Use this, close presets, See it on the board,
  fine-tune; Earlier listens (the last 10 kept in `/var/lib/pso/tonematch/listens`, the newest on show after a
  restart, `action: open`; listening again keeps the one before); the player's rig looked up on TONE3000 by itself (amps and full rigs), Get it puts the best
  capture on the pedal, Build again with it (`action: again`: the same recording and picked-out guitars, no
  listening or separating). With Play along off: Set up Play along (Back returns to Tone match).

- **A newer map, from the app.** The Tone map workflow publishes `tonemap.txt.gz`, `tonemap.key` (the tone code it
  was made from: what makes a map fit the code, not which points it holds) and `tonemap.version` (the first 16 hex of
  the map's SHA-256) to the "tonemap" release. Images and software updates record their own tone code
  (`tonematch/tonemap.code`; `tonemap.key` and `tonemap.version` too when they carry the published map). Settings,
  Updates shows "Tone match map" with its points and, when a map for this tone code is published in a version not
  here (a first one, or a better map for the same code: more points, other reference guitars), "Get the newer map,
  2.6 MB"; the download must match its version. A release from before versions is taken only when this code has no
  published map yet. Nothing downloads unless tapped: `GET /api/tonemap` (`?fresh=1`) runs `pso-tonemap check`,
  `POST /api/tonemap/get` runs `pso-tonemap get` (idle priority): to `/data/tonemap` (kept across full updates),
  written whole then renamed, at least 1,000 points. Tone match builds with it from the next listen; a software
  update to other tone code goes back to its own map.

## Jam (drums and bass that follow you)

`pso-jam` (C, `usr/lib/pso/jam/`) is a JACK client of its own, like the looper. It listens to the dry guitar
(`system:capture_1`) and the looper's output, and plays drums and bass into `system:playback_1/2`. The design, the
kits and their licences, and the tests are in `docs/JAM.md`.

- 22 styles (`styles.txt`, grids with verse, chorus, intro, ending and fills) and 7 kits (`kits.txt`). Live Room,
  the kit of the rock, pop, blues, funk, soul and country styles: DrumGizmo's DRSKit (CC BY 4.0), a real acoustic kit
  whose hits were recorded on 13 mics, mixed to stereo once (`scripts/band-train/mix_drs.py`), 12 hits per drum, never
  the same hit twice running; it is in the repository as FLAC and decoded into `/usr/share/pso/drums/DRS` (53 MB;
  about 26 MB of memory when playing: the band keeps samples as 16-bit). And Hydrogen's
  GMRockKit and TR808 (GPL), and drum_sklad's Sixties Rock, Sixties Basic, Jazzkit and Drumulator (public domain).
  The kits are fetched at fixed commits by `jam/fetch_kits.sh` and trimmed to 16-bit WAVs (about 29 MB in
  `/usr/share/pso/drums`). The update pack carries them too; `pso-update` skips files that haven't changed. Five
  bass voices: Fingered and Picked play a recorded bass (Karoryfer's Fashionbass, CC0: 11 notes, 3 dynamics, 2
  takes, tuning corrected per note, about 17 MB in `/usr/share/pso/drums/Fashionbass`, fetched by `jam/fetch_bass.sh`
  at a fixed commit like the kits); Slap, Upright and Synth, and all five without the recording, are modelled (a
  digital waveguide per string, two strings taking turns): pluck and pickup position, a
  stiff string's slight sharpness in the highs, brighter when played harder, an amp with low end, a gentle
  compressor and a top that opens up with the playing; in tune to a cent. The bass plays like a player: the one
  strongest, the notes between lighter, harder when the guitar digs in, with the drummer's kick when it plays on
  the step and a touch behind the beat otherwise. Once the progression is known, the bar's last note leads into the
  next chord on about 60 % of the bars (a half step below or above for jazz, soul and shuffles; its fifth or a half
  step below for rock and pop; a step below for country and latin), and four-bar phrases may end on an octave pop. In sixteenth grooves a ghost note sometimes leads into a beat (more
  when the guitar digs in), and a note now and then rings through a rest.
- The beat (`jam/beat.h`, `jam/beatnet.h`, `jam/beatnet_model.h`): every 10 ms, 96 semitone bands and the note-onset
  strength; a small causal network (dilated convolutions, about 61,000 weights, trained on real guitar playing only:
  Free Music Archive songs with the guitar split out and GuitarSet, never on IDMT, `scripts/band-train/`) gives a
  beat and downbeat signal and how likely each tempo is. The tempo is scored over what was heard: the onsets'
  comb, the network's tempo head, and a preference for the chosen style's tempo (half an octave wide). The beats
  are found by dynamic programming over the onsets, then followed steadily (the tempo within 3 %, moved by 2 % of
  each beat's error; the beat's place pulled by 20 %, and re-checked every two seconds over the last few: two checks
  in a row a beat-fraction off move it). The bar's one
  comes from the downbeat signal when it is clear, else from where the chord changes land. `PSO_JAM_OLD_TEMPO=1`
  runs the earlier tempo finder (`analysis.h`). Results and how they were measured: `docs/BAND-PLAN.md`.
- Following you, each one a setting:
  - Start when I play: listens (at least two bars, and the same tempo leading for a second and a half), then comes
    in on the one at your tempo (on the next beat when the one isn't clear). Start now with following on: the band
    plays its style's tempo and moves to yours once it's sure.
  - Half time, Double time (`half`, `double`): one press when the band took half or twice your beat.
  - Fills: at a change of part, and once the progression is known, on the last bar of the player's phrase (eight
    bars, or the progression if longer); while following and not knowing the phrase, none.
  - Follow my chords: the bass plays your chord, including power chords; under a solo, the progression it learned.
    The chord is decided each half beat from everything heard in it, the low notes counting towards the root, and a
    change must be worth a cost (a causal hidden Markov model, `jam/chordvote.h`): about half the changes of reading
    every hop, at the same accuracy on GuitarSet (`scripts/band-test/eval_chords.py`; numbers in docs/BAND-PLAN.md).
    What it hears: a small network's notes (`jam/chordnet.h`: a log-frequency spectrum, one bin a semitone,
    this hop and the two before, through two layers of 256; trained on GuitarSet's played notes with every key shift,
    each take also as other guitars through the pedal's Pickup block, `scripts/band-train/chord_train.py`; IDMT never
    trained on), blended 35 % with the spectrum's peaks (`AN_MIX`, chosen on GuitarSet's held-out player). Against
    the peaks alone: IDMT root 71.6 to 72.8 %, major/minor 68.5 to 71.6 %; GuitarSet's held-out player 69.5 to
    70.3 % and 65.6 to 67.4 %, with no more changes. The network alone hears IDMT best (74 %) but takes the passing
    notes of jazz and bossa comping for changes; the blend is better on both.
    Between decisions it switches early when the new chord already beats the current one clearly (from 30 % of the
    half beat on, by a margin), so a change on the beat is played within it: root right 71.6 % on IDMT (69.9 %
    before) and 74.9 % on GuitarSet comp (73.9 %), for about 8 % more changes.
    Once the progression is known, the bass plays the next chord on the bar line (a player who knows the song) and
    holds it for a beat; then what is heard decides again, and taking the expected chord costs less than another.
  - Follow how hard I play: the chorus groove when you dig in, back down when you play softly.
  - Stop when I stop: a fill and an ending. A rest is not a stop: a bar's break keeps the band playing (it ends after
    a bar and three quarters of quiet); a last chord struck on the one and left to ring, with nothing new on the
    next one, ends the song.
  - Ending (`ending`): a fill and the style's last bar (0), one hit on the one with the bass ringing a bar (1), or the
    groove fading over two bars (2). End plays the same ending.
  - Count in.
  - The bass player (with the drummer, the "Human players" switch): from bars real bass players play
    (`jam/bass_library.h`: the 3,000 most shared of 1.14 million 4/4 bass bars in 12,280 songs of the Lakh MIDI
    Dataset's clean subset, CC BY 4.0; `scripts/band-train/bass_bars.py`), it picks the ones closest to the style's
    written bar (every written note kept, at most three more), settles on one per part and varies it: at the end
    of a phrase a slightly busier bar (70 %), elsewhere another close one now and then (20 %). Each note keeps the
    players' strength and timing; a dense line nothing real comes close to plays as written.
  - Plays like a real drummer (`drummer`, on by default): the trained drummer (`jam/drummer.h`, `drummer.bin`, trained on
    the Groove MIDI Dataset, CC BY 4.0) plays each verse and chorus bar of four sixteenth beats: ghost notes, accents,
    timing; written kick and snare always kept, extras only on drums the bar uses, no extra crash; fills, intros,
    endings, triplets and 3/4 as written. Once a bar, about 90,000 multiply-adds. Status `drummer`, `has_drummer`.
  - The drummer's network and the bass player's search run off the audio thread: at each bar line the audio thread
    asks for the bar after, pso-jam's main thread plans it for the verse and the chorus (`jam_plan_*` in `jam.h`), and
    the next bar line only copies it. Together they took 3 to 4.5 ms on the A53, more than a 128-sample block (2.7 ms):
    v0.2.95 had 27 dropouts in 5 minutes, each "pso-jam was not finished". A bar whose plan isn't there in time (a
    style change, the bar line moved) plays as written. Status `planned`: [bars planned in time, verse and chorus bars
    played]. Tests and demos plan at once (`plan_sync`).
- One tempo with the board. When following is off, the board's tempo (tap, a preset, the tempo sheet) drives the
  band, and a style brings its tempo. When following is on, the band's tempo becomes the board's, once per change
  of a bpm or more, so delays and the looper follow.
- `jam_ctl.py` starts it on first use and starts it again after a crash. Settings are kept in `/var/lib/pso/jam.json`.
  When JACK restarts, `pso-jam` (and `pso-looper`) join the new server, with the kit (and the loops) still in memory.
- Commands from the agent come on stdin, read with `linein.h` (a plain read, not stdio, so lines sent together are
  never left waiting). Status is a JSON line about 4 times a second.
- API:
  - `GET /api/jam`
  - `POST /api/jam {action}`: `start|stop|stopnow|fill|verse|chorus|toggle|arm|startstop|half|double`
  - `POST /api/jam {settings}`
  - MIDI action `jam`
- App: a Band strip on Gig (start or stop, Fill, Verse or Chorus, beat lights) and the Band page (styles, tempo with
  Half time and Double time while it plays, kits, basses, levels, what it follows). The app's MIDI mappings offer Looper and Band actions.
- Checked by:
  - `scripts/jam-test/test_jam.py`: the core, the styles and following a guitar (a rest is not a stop);
  - `scripts/band-train/check_c.py`: the C tracker against the trained network in Python;
  - `scripts/band-test/eval_tempo.py`: tempo and beats on labelled real takes (GuitarSet, IDMT; not in CI);
  - `test_ctl.py`: the agent's side;
  - `test_jack.py`: a real JACK server, including a restart.

## Looper

`pso-looper` (C, `usr/lib/pso/looper/`, built in the image and, for updates, in CI on arm64) is a JACK client of its
own, so loops keep playing through preset changes. It records what the preset sends to the outputs: it wires its
inputs to whatever feeds `system:playback_1/2` (mod-host's plugins, a monitor client between them and the outputs
such as MOD's `mod-monitor`, or `system:capture_*` on the Empty preset) except the pedal's own players (`pso-*`: the
band, the metronome, Tone match) and a phone over Bluetooth (`alsa*`), and again on every graph change; its outputs
go to `system:playback_1/2`. Its status says how many sources it hears (`sources`); with none the Looper page says
"The looper hears nothing from the preset". Record before the effects (setting `dry`, command `source dry|wet`,
status `dry` as wired and `want_dry` as asked): its inputs take `system:capture_1/2` instead and its outputs go
wherever those inputs go (the preset's In blocks and `pso-jam:in`, never the tuner, the meters or itself), so the
preset plays the loops live and a preset change re-amps them; it switches only once every track is empty (a loop
is never recorded dry and then again through the preset). After the effects stays the default: plain playback,
the loops never share the preset with the live guitar. The core (`looper.h`) is
realtime safe: constant work per sample, one memory pool taken at the start (pre-touched and locked), no locks.

- Three tracks, stereo. Track 1 sets the loop; tracks 2 and 3 are rounded to whole multiples of it and stay in step
  (each keeps the master's position at its start). Every recording and overdub is a layer of its own: undo and redo
  go back through all of them (up to 64 layers, or as many as memory holds); a new overdub after undo replaces the
  undone layers. Undo during an overdub drops it. An overdub finishes its first round as the loop plays on.
- One-button use, as on a loop pedal: record, then play, overdub, play; stop, play from the top. Holding the
  footswitch 1.5 s undoes, 3 s clears (midi.py, when the switch sends its release).
- Auto-record: a press arms it; the first note above the threshold starts it, with 20 ms before the note kept.
- Count-in (`countin`, with sync on and a tempo): the first loop (no other track holding one) clicks a bar at the
  tempo (higher on the one, in the looper's own output), then records from the downbeat, sample exact; a press during
  the count stops it. Tracks 2 and 3 never count in.
- End of a recording: with sync on, rounded to whole beats at the board tempo (a whole bar when within half a beat),
  at least a bar. With sync off and "loop sets the tempo" on, `looper_tempo` works out the loop's tempo from its note
  starts (beat grid fit, 60 to 180 bpm, the slower one when every other beat is accented, none without 4 clear note
  starts) and the agent makes it the board tempo, once per fresh loop.
- Multiply (twice as long, the loop repeats in it), reverse, half speed (interpolated), decay (older layers fade
  each round while overdubbing), fade out (4 s), level per track, play all / stop all / clear all.
- Memory: an eighth of the board's RAM, 60 to 300 s of stereo. Saved loops are 32-bit float WAVs in
  `~/data/loops` (all tracks mixed or one); a WAV (any rate, 16/24/32-bit or float) loads into an empty track,
  stopped, as a backing track.
- API: `GET /api/looper` (tracks, settings, memory, saved loops), `POST /api/looper` `{action, track}` or settings
  (`autorec`, `sync`, `set_tempo`, `countin`, `decay`, `threshold`, `level` + `track`), `/api/looper/save|load|delete`,
  `GET /api/looper/file?name=`. MIDI action `looper` with `button|stop|undo|redo|clear|playall|stopall|multiply|
  reverse|half|fade` and a track.
- Checked by `scripts/looper-test`: `test_looper.py` (the core: playback exact, overdubs, undo/redo through all
  layers, auto-record keeps the attack, the count-in (clicks, the one higher, records from the downbeat, cancel), rounding, tracks in step, decay, multiply, reverse, half speed, fade, memory
  running out, tempo found at 75/100/128/140 bpm and none for a held chord, no clicks), `test_ctl.py` (the agent's
  side with a stand-in), `test_jack.py` (a real JACK server, dummy driver: wiring, playback, a preset change, overdub,
  save and load).

## Bluetooth audio in ("Play along" in the app)

Phone or tablet → A2DP → BlueALSA (`pso-bluealsa`, sink role) → `bluealsa-aplay` → ALSA
`pso_bt` (softvol, stereo control on the interface = volume and constant-power pan) → JACK plugin
→ `system:playback_1/2`, mixed with the guitar. Its JACK client runs on the audio cores.

| Mode | Buffer | Codec preference |
|---|---|---|
| Low latency | 60 ms | SBC (medium) |
| Balanced | 120 ms | SBC-XQ |
| Quality | 200 ms | SBC-XQ+, aptX / aptX HD when the build can receive them |

`pso-bluealsa` passes only options and codecs that the installed BlueALSA's `--help` lists for `a2dp-sink`
(Debian's 4.3.1 has no AAC, and its LDAC only sends): one it doesn't take stops the daemon and no phone is heard.
`pso-btsink` is bound to JACK and comes back with it (`jack.service` wants it): every audio restart (buffer change,
interface plugged in, self-tuning) used to leave it stopped. The volume and pan control appears on the interface only
when a phone first plays; `pso-btsink` sets it as soon as it's there.
`pso-bt-alsa` (run by `pso-audio-config` before each audio start) writes `pso_bt` with its volume control on a card
that is there: the interface, else any other card (the loopback stand-in), else no volume stage at all. A softvol on a
missing card can't open, and then nothing from the phone was heard. `pso-btsink` plays a second of silence through
`pso_bt` first and falls back to `pso_bt_plug` (full level) when it doesn't open. `pso-bluealsa` is `PartOf`
`bluetooth.service`: a bluetoothd restart (late Bluetooth firmware) dropped BlueALSA's speaker registration, so phones
connected with no music link. `problem` also says when the player can't open its device (its log), when the player's
ports feed nothing (they are wired to the outputs first, and reported only if that doesn't hold) and when the volume
is 0. The player's JACK client is named `pso-bt` in `pso_bt` (the ALSA JACK plugin otherwise names it after the
program, `bluealsa-aplay.P.<pid>.0`, and the agent's old check for `alsa-jack` reported "doesn't reach the outputs"
while music played); `pso_bt_plain` is the same without the name, for a plugin too old for it.
`scripts/bt-test/test_bt_alsa.sh` plays through the device into a real JACK server (44.1 kHz into 48 kHz) and checks
its ports feed Out 1 and 2 and that the agent finds them.

A2DP itself adds about 150 to 250 ms; it is for backing tracks, not for monitoring.
`/api/btaudio` also lists paired devices (`devices: [{address, name, connected}]`). `problem` names the first of: the
receiver (`pso-bluealsa`) or the player (`pso-btsink`) failed or stopped ("activating" is not a problem); a phone that
can send music (Audio Source) is on classic Bluetooth (`btmgmt con`, BR/EDR) with no A2DP link (turn on Media audio;
a phone on BLE for the app alone doesn't count); music runs (`bluealsa-cli info`: Running) but no `alsa-jack` port is
in JACK (skipped when `jack_lsp` can't answer). The app shows it over Playing now with Restart Bluetooth audio and
asks every 3 s while the page is in front (not while a slider change is on its way; the app-wide poll every 6 s skips that too and doesn't ask for `problem`). Pairing opens for 2 minutes from the app (Just Works, auto-trusted); outside that window the
agent rejects new devices. Device class: audio / loudspeaker.

## Board LEDs

`pso-agent` drives the two LEDs through `/sys/class/leds` (`leds.py`), writing only when the pattern changes. On the
Orange Pi Zero 3 the device tree's names are swapped and the lines active-low: the LED that looks green is
`red:status` (kernel heartbeat; seen on a board, it stays lit and goes dark twice per beat), so green here means
`red:status` driven inverted, and red means `green:power`, taken to be wired the same way (not yet seen lit).
`PSO_LED_MAP=dt` in `pso.conf` uses the names as they are. Before the agent runs, the green LED shows the kernel
heartbeat: lit, dark twice every 1.3 s. "Booting" lasts until something is up, at most 120 s of uptime.

| State | Green (power LED) | Red (status LED) |
|---|---|---|
| Booting | off | heartbeat |
| Ready, waiting for the app (Bluetooth LE or Wi-Fi up) | slow blink (1 s) | off |
| App connected (Wi-Fi request in the last 8 s, or Bluetooth status subscribed) | steady | off |
| Pairing open (3 minutes after power-on, or play along) | fast blink | off |
| Problem after boot: no audio interface, no Wi-Fi (unless turned off) or no Bluetooth | as above | fast blink |
| Audio dropout | as above | one 150 ms flash |

`PSO_LEDS=off` in `pso.conf` (also settable with `POST /api/config`) keeps both dark. Armbian's LED save/restore (`armbian-led-state`) is disabled so the
last pattern doesn't come back at boot.

## Bluetooth LE

Advertises the board name and service `7a3b0001-5d1e-4c8e-9b3a-2f0c1d5e7a10`.

| UUID suffix | Characteristic | Flags | Content |
|---|---|---|---|
| `0002` | Status | read, notify (2 s) | JSON `{n,v,w,s,ip,l,b,x,c,t,pb,i,p,pw,j}` (`j`: the last try to join a network, in words) |
| `0003` | Presets | read (long) | JSON `{c: current, p: [[i, title], …]}` |
| `0004` | Command | encrypted write (paired phones) | `load:N`, `next`, `prev`, `snap:N`, `wifi:on|off|restart`, `apply`, `btpair` |
| `0005` | Wi-Fi | encrypted read and write (paired phones) | read: JSON `{s: hotspot name, p: password, m: mode, k: API key}`; write: `{s, p}`, a network to join (added first, Wi-Fi restarts) |

Status carries `pw: true` while pairing is open. Bluetooth cannot reboot or change settings. See Security.
Use it for "stage mode": Wi-Fi off, presets switched over Bluetooth.

## Android app

- minSdk 29, target 35. Permissions: Bluetooth scan/connect, Wi-Fi state, network change, internet, location (asked only
  when "This phone's Wi-Fi" needs the network's name; Android 11 and older also for Bluetooth scans). Opens zips
  (`application/zip`, View and Send) as presets to add. Google Play services' code scanner reads Wi-Fi codes (no camera
  permission: Play services shows the camera).
- **Pedals**: BLE scan for the service UUID; also "Connect without Bluetooth" (SSID prefix
  `piStomp-`) and a manual address for pedals on your own network.
- **Connect**: `WifiNetworkSpecifier` (SSID from BLE, saved password). The pedal network is
  app-only; the phone keeps mobile data. Pedal requests go through that `Network`;
  TONE3000 requests go through the phone's internet network.
- **Quality of life**: undo and redo of knob moves and effects on/off (50 steps, cleared on a preset change); "Back
  to <preset>" for 8 s after any preset change; a block's settings saved by name on the phone (Prefs `block_settings`,
  by plugin URI) and used on that effect in any preset from the block menu; the app opens on the last tab used.
- **Board**: chain, block editor, scenes, tempo, tuner. The block editor's size is the player's: drag the bar on
  its top edge (portrait) or left edge (landscape), 25 to 90 % of the board, kept for next time; dragging it
  nearly shut closes the block. Tapping the preset name opens Presets, on the Board and in Gig; picking a preset there
  goes back to where you came from. Save asks first: Save (this preset) or Save as new (under the name typed); a new one gets the tags of the preset it came from, which Change swaps for others before saving (the app sets them with `/api/preset/tags` on the bundle the save returns). A block
  dropped somewhere along a plain lane shows there at once while the pedal rewires (`movedLocally`). Scenes: hold one
  for Store, Save as new, Rename and Delete. The effect list shows why it didn't load, with Try again. On a phone held
  upright a long plain lane (no Split, nothing else on its row) wraps onto rows of as many blocks as fit at 85 %
  size or more; its cable turns down to the next row and a held block can be dragged across rows (`wrapped()` in
  `ChainPlan.kt`, checked by scripts/chain-test). Dropping a block onto another lane of a Split moves it to the end of
  that lane (`dropLane`); each lane of a Split with two or more is lettered (A to D) at its start; holding an empty
  lane's + offers to remove the lane. Holding a knob (or tapping its value) opens it full screen: the value large, a
  slider as wide as the screen, Less and More steps, Type a value and Reset. NAM blocks show an amp-head face.
  **Gig**: preset, scenes, stomps, tempo, tuner, backing track; the
  pads share the screen height (96 to 200 dp on a tablet, 84 to 120 dp on a phone), so on a tablet in landscape
  they fill the screen; with a setlist in use the preset pads are its presets. **Presets** (a grid of cards on a tablet):
  search, sort (Bank order, Your order, A to Z, Last saved, Most played), a style filter from the tags, setlists as a row of buttons (the one picked is
  in use; hold it, or Change, to edit: order, take out, add), and per preset (hold it or its ⋮): Play it, Tags (common ones and every tag in use to tap, New tag to type one, Add or Enter; up to 8),
  Setlists, Preset volume (the preset playing), Export. ⋮ in the header: New setlist, Arrange presets (your own order:
  up and down, A to Z), Add presets from a file (a zip picked on the phone; what's in it first, then Keep both,
  Replace mine or Leave those out for names you have), Export all presets (share sheet). **Tones**, **Settings** (Wi-Fi, buffer, Bluetooth audio,
  TONE3000, classic editor, power). Phone portrait, landscape and tablet layouts (≥ 720 dp: side by side).
  Demo mode runs every screen against an in-app pretend pedal (`DemoPedal.kt`).
- **Pedal status** (sheet from the Board's latency chip or Settings): latency, CPU, temperature,
  dropouts, pending buffer change with Apply; Restart audio, Restart pedal and Turn off (both asked first). Works over
  Wi-Fi, or over Bluetooth when Wi-Fi is off.
- **Pedals nearby**: "On this Wi-Fi" lists pedals found by mDNS (`_pso._tcp`, NsdManager) on the phone's own network;
  "Put a pedal on your Wi-Fi" hands a network to a pedal over Bluetooth (see Wi-Fi). A pedal not heard over Bluetooth for 15 s leaves the list (switched off); one restarted or turned
  off from the app leaves it at once.
- **Classic editor**: mod-ui in a WebView bound to the pedal network (Board ⋮ or Settings, More).
- **Quick tour**: four pages (Board, Gig, Play, Presets and Tones) after the first pedal connects over Wi-Fi, and from
  Settings, Help. Screens fade into each other (140 ms).
- **Amps and cabinets** (Settings, On the pedal; Tones, On the pedal): the pedal's amp captures and cabinet files
  by kind (Amps, Cabinets, Reverb IRs when there are any) and folder, search, count and size; each row says if it
  is the default amp, which presets use it, its size. Tap: where it is, the presets, Make it the default amp
  (.nam), Rename (the presets that use it follow; refused while the playing preset uses it with unsaved
  changes), Delete. Select: tick several, Pick the unused ones, Delete N. Delete asks first and names the presets
  that lose the file; the default amp can't be ticked or deleted.
- **Tones (TONE3000)**: 25 a page, the next page loads on reaching the end (Show more if it fails); the list keeps its
  place and search when a tone is opened and closed (its `LazyListState` lives in the view model; a new search or
  filter goes back to the top). Every group but Cab IRs has NAM / AIDA-X (`format=nam` or `format=aida-x`; AIDA-X
  models are saved as `.json`, or `.aidax` when TONE3000 names them so, next to the NAM captures, and play in the NAM
  block). NAM has a capture size filter (Any, Standard, Lite, Feather, Nano: `sizes=` to the API, and the results filtered by their
  `sizes` too). Grouped by TONE3000's gear field: Amps (`amp`), Amp + cab (`amp-cab`, formerly
  `full-rig`), Pedals (`pedal`), Cab IRs (format `ir`), Outboard (`outboard`); Trending and Newest use
  `/tones/search?sort=…&gears=…&format=…`, Favorites `/tones/favorited?gear=…`. Uploads ending in `.wav` go
  to `Speaker Cabinets IRs/Tone3000` and "Play it now" loads them into the board's first cab block.
  "Play it now" works out where the capture belongs on the preset playing (`TonePlan.kt`, `planTone`), by the
  tone's gear: a NAM block counts as the amp unless its role says otherwise (`role` on `/api/board` blocks).
  * Amp: the NAM amp plays it (turned on if off). No NAM amp but an amp sim: Swap it for a NAM amp (replace), or
    Add a NAM amp before it and turn it off. Neither: Add a NAM amp before the cab (or the first modulation, delay,
    reverb or Split), else at the end of lane 1. With no cab on, it says an amp capture alone sounds harsh.
  * Amp + cab: its own NAM amp+cab block plays it (whatever amp and cab came back on go off). Else, with a NAM amp:
    no cab on, it just plays there; a cab on: Play it in the NAM amp with the cab off, or keep the cab on, or Add a
    NAM amp+cab block right after the amp (amp and cab off). With an amp sim: Swap it for a NAM amp+cab, or add one
    before it and turn it off (cabs off too). Neither: Add a NAM amp+cab where an amp would go (cabs off).
  * Pedal: its own NAM pedal block, else Add a NAM pedal before the amp (or cab, ...), or Swap a drive for one.
  * Outboard: its own NAM outboard block, else Add one after the last amp or cab.
  * Cab IR: the cab block (turned on if all are off); with none, Add a cab after the amp. With a NAM amp+cab on it
    says you would hear two cabs.
  When the right block is there and nothing changes it plays at once; otherwise a sheet lists the ways, best first
  (Cancel keeps the file on the pedal). The app makes the changes (`/api/board/bypass`, `/add` or `/replace` with the
  role), then `/api/board/file`, so it plays through your own chain; a bar at the bottom of the tone page says what
  is playing, with Stop and Keep (leave it in; saving the preset keeps it there). Stop puts the preset back: the
  file before the first capture tried, or the block added for it goes; blocks turned off come back on and blocks
  turned on go off. A block swapped in stays (the app says so; loading the preset again brings the old one back).
  The next capture of the same kind goes into the block the last one went into. Each file is downloaded and sent once per session; playing it again only switches the
  block. "Save to pedal" only stores it. A capture can't be streamed or paused: it is the amp itself, a small file
  the pedal must have to play through it. The demo pedal takes uploads and file changes too.
  Each tone shows what TONE3000 has on it: pictures (`images`), the creator (display name or username, avatar,
  verified), description, gear type, makes, capture counts (A2, A1, custom, IRs), sizes, downloads, favorites,
  license, publish date, tags and links, with "Add to favorites" (`PUT`/`DELETE /tones/{id}/favorite`) and "Open on
  TONE3000". Pictures load over the phone's internet network, scaled down and cached in memory. Null JSON fields
  show as nothing (never the word "null"). Pictures are asked for like a browser asks (Cloudflare in front of
  assets.tone3000.com can turn away Android's default client), redirects are followed by the app, the phone's
  default network is tried when the internet network fails, and a picture that still fails says why on its tile
  (tap to try again). Pictures load in demo mode too (TONE3000 is real there); only the screen tests switch
  them off. `T3K_IMAGE_TEST=1 ./gradlew :app:testDebugUnitTest --tests '*ToneImageTest*'` fetches and decodes
  real TONE3000 pictures with Android's decoder (needs internet). Files from "Play it now" and "Save to pedal" are downloaded by the
  phone and stored on the pedal's SD card (`NAM Models/Tone3000/`, `Speaker Cabinets IRs/Tone3000/`).
- **TONE3000 sign-in and models**: OAuth device flow with the publishable key (default: community key
  `t3k_pub_Ej7NYu-huVjA5TwLPTb_7xTblnD4ghQG`, or your own in Settings). Trending,
  favorites, search. Models from `/models?tone_id=…`,
  downloaded with the bearer token, uploaded to `/api/models`. Tokens refresh automatically.
- **Board pan and zoom** (`ChainMath` in `ChainPlan.kt`, `BoardCamera` in `Chain.kt`): by default the chain
  shrinks to fit the screen (70 to 100 %). One finger pans both ways and flings; two fingers zoom 50 to 160 %
  around the point between them and pan; a double-tap on the empty board goes to 100 % there or back to fit;
  "Fit" goes back too. Scroll bars show when the chain is bigger than the screen. Selecting a block, or adding
  one, scrolls just enough to show it (above the editor when it is open). A block's touch target is its whole
  cell, name included.
- **Block editor**: parameter cells take vertical drags (fine steps when you move sideways while dragging);
  the editor header shows the parameter and value in large type during a drag, where the finger doesn't cover
  it. A long editor scrolls with a bar on its right that you can drag or tap.
- **Tap tempo** counts the moment the finger lands.
- **Keep the screen on** (Settings, Screen, on by default): the screen stays on while the app is open.
- **Settings**: Pedal (status, Startup time); Screen (Full screen, Keep the screen on); Sound (Input level, Play
  along, Tempo and metronome, Latency); Connection (Pedal Wi-Fi, Hotspot password: on the pedal it changes the
  pedal's password, otherwise the one this phone uses; Sign out other phones); Amp captures (TONE3000); Developer (Terminal); More
  (Classic editor, Restart, Shut down, Disconnect). Settings is a tab in the main app, not only on the pedal list.
- **Bluetooth pairing**: when the pedal's pairing is open (or the phone is already paired), connecting reads the
  hotspot password over the encrypted link and saves it. Android asks once to pair.

## Build

- `.github/workflows/image.yml`: matrix stable/rt on `ubuntu-24.04`, Armbian `compile.sh`
  with `userpatches/`, `.img.xz` + sha256 to the `latest` release. Each image is published as soon as it is
  built (stable in about 20 minutes, rt after it). Armbian's built packages (`output/packages-hashed`, mostly the
  kernel) are cached per variant with `KEEP_HASHED_DEB_ARTIFACTS=yes`; Armbian names them by a hash of their
  inputs, so a cached kernel is reused only when its config and patches are unchanged. Without the cache the rt
  kernel compile alone takes about 45 minutes.
- `.github/workflows/android.yml`: the lane check (`:chaintest:test`), the screen snapshots
  (`:app:verifyPaparazziDebug`; differences uploaded as `snapshot-failures`), then the APK (about 3 minutes in
  all) to the `latest` release.
- App, locally: `cd android && ./gradlew :app:assembleDebug` (Gradle wrapper 8.11.1; needs an Android SDK
  with platform 35 in `local.properties` or `ANDROID_HOME`).
- Screen snapshots (Paparazzi, `android/app/src/test/.../ScreensTest.kt`): every screen of the real app
  against the demo pedal on a Galaxy S25 Ultra-sized phone in portrait and landscape and a Tab S6 Lite in
  portrait and landscape. `./gradlew :app:recordPaparazziDebug` writes them to
  `android/app/src/test/snapshots/images`; `verifyPaparazziDebug` compares against them. Bottom sheets are drawn
  in place there (`LocalInlineSheets`: a real sheet is its own window, which Paparazzi can't capture), so the
  effect browser, tempo and pedal status sheets have snapshots too; so do the quick tour and the presets with a
  setlist. docs/STORE.md lists the ones that serve as store screenshots.
- Pedal-side checks without a pedal: `scripts/board-test/test_board.py` (lane edits against a fake mod-ui),
  `scripts/preset-test/test_presets.py` (tags, setlists, zip export and import with models and name clashes, most
  played and your own order, Wi-Fi scan parsing, home networks and the join result), `scripts/led-test/test_leds.py`,
  `scripts/midi-test/test_midi.py` (ports, messages, Katana messages, learn, every action, tap tempo, expression,
  Bluetooth search), `scripts/hotplug-test/test_hotplug.sh` (plugging the interface in and out against a fake
  `/proc/asound` and systemctl).
- Signed updates: the `update` job signs with `PSO_UPDATE_SECRET` when that repository secret exists, and the
  `build` job bakes the matching public key into the image.
- `userpatches/customize-image.sh` runs inside the image: packages, users, overlay files (copied
  without the runner's owners: everything outside `/home` is root's, and the build fails otherwise),
  plugins, boards, `prepare_content.py`, services.
- `scripts/image-check/check_image.sh IMAGE.img.xz` reads the built root filesystem with `debugfs` (no boot,
  no mount): system folders and every overlay file owned by root, the UWE5622 units, modules, firmware and
  attach helper, bluetoothd, NetworkManager, dnsmasq, netplan handing over to NetworkManager, and our
  services enabled, `pso-tuner`, `pso-meter`, `pso-click` and `sshd` present, and the public update key when CI
  had `PSO_UPDATE_SECRET` (never a private key). The Images workflow runs it on each
  image; a failing image is not released.
- Flashing: write the unpacked `.img`. Tools that don't unpack `.xz` themselves (EtchDroid on Android) write the
  compressed bytes and the board doesn't start; unpack first (ZArchiver on Android).

## Known limits

- The UWE5622 Wi-Fi/Bluetooth driver is out of tree; on the RT kernel it is untested.
  If Wi-Fi fails on v0.2, use Ethernet or v0.1 and report it.
- A1 "standard" NAM captures are too heavy for this CPU at low buffers.
- mod-ui is a desktop editor: usable on a phone in landscape, better on a tablet.

## Loop ends and the shared beat (31 Dec)
- `looper/loopend.h`: the first loop runs from its first note over as many whole bars as cover the last one, whenever the
  button was pressed; early, the bar finishes. Tempo from the playing, or the beat heard. `bars` (0 auto, 1 to 16) ends
  recording by itself when a beat is heard. `shorter`, `longer`: a bar less or more. GuitarSet, players not tuned on
  (`scripts/looper-test/eval_end.py`): 74 % exact by ear (4 bars 83 %, 8 bars 98 %), 95 % with a beat heard.
- `beatclock.h`: the metronome, the band and the loops publish their beat in `/dev/shm/pso-clock`; who starts later joins
  who already plays. The band starts on the metronome's or a loop's next one, the looper records from it.
- The band follows a player's tempo only past 0.5 %, and its beat only past 3 % of one, a quarter at a time over two beats.
