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
| OS | Armbian minimal, Debian 13 (trixie), kernel 6.18 `current` | Armbian build framework, pinned commit |
| Kernel v0.2 | Same, rebuilt with `PREEMPT_RT`, `HZ=1000` | `userpatches/extensions/pso-rt.sh` |
| Audio server | jack2 1.9.22 (`jack2-pistomp`) | pi-Stomp apt repo (arm64, trixie) |
| Plugin host | `mod-host-pistomp` | pi-Stomp |
| Editor | `mod-ui` (port 80), browsepy file manager (port 8081) | pi-Stomp |
| Plugins | pi-Stomp factory LV2 set, NAM LV2 (A1 + A2), cabsim | treefallsound.com, pi-Stomp |
| Agent | `/usr/lib/pso/agent.py` (port 8090 + Bluetooth LE) | this repo |
| App | Android, Kotlin + Jetpack Compose | `android/` |

User `pistomp` (uid 1000) owns the data in `/home/pistomp/data`, as pi-Stomp expects.

## Boot sequence

1. `pso-firstboot`: names the board `piStomp-XXXX` (hash of the SoC SID), hostname `pistomp-xxxx`.
2. `pso-tune`: performance governor, USB IRQs on core 1, others on core 0, USB autosuspend off.
3. `pso-latency`: holds `/dev/cpu_dma_latency` at 0 (no deep idle states).
4. `jack.service` (pi-Stomp unit) with our drop-in:
   - `pso-audio-config` picks the first USB card with capture (waits up to 8 s), reads the
     buffer from `tune.py boot`, writes `/etc/default/jack`.
   - pi-Stomp's `jack-prep` falls back to a loopback card if the interface is missing,
     so the editor still runs. A udev rule restarts the chain when the interface appears.
   - `CPUAffinity=1 2 3`. Everything else is limited to core 0 (`system.conf.d`).
5. `mod-host` (cores 1-3), `mod-ui` loads the last board (`last.json`, first boot: NAM).
6. `pso-network`: hotspot or client Wi-Fi (below).
7. `pso-agent`: HTTP API, Bluetooth LE, dropout guard.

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

- NAM LV2 `quality_scale` default patched from 1.0 to 0.25 → A2 files run as A2-Lite.
  Saved `quality_scale` values in factory boards set to 0.25 too.
- Bundled A1 captures classified at build time: WaveNet with 16+ channels (or LSTM with
  hidden size > 20) is "standard" and moves to `NAM Models/A1 Standard - too heavy for this board`.
- Factory boards with NAM point at `NAM Models/Tone3000/_current.nam` (a symlink), via a
  `default.nam` symlink in each effect folder. Initial target: a light bundled capture,
  amp names preferred.
- The app replaces `_current.nam` when you choose "Send and use"; the agent reloads the
  current board if it uses it.

## Wi-Fi

`/etc/pso/pso.conf`:

| Key | Default | Meaning |
|---|---|---|
| `PSO_WIFI_MODE` | `auto` | `auto` / `ap` / `client` / `off` |
| `PSO_AP_SSID` | empty = board name | Hotspot name |
| `PSO_AP_PSK` | `pistompwifi` | Hotspot password (8+ chars) |
| `PSO_AP_BAND`, `PSO_AP_CHANNEL` | `bg`, `6` | 2.4 GHz for compatibility; `a` for 5 GHz |
| `PSO_CLIENT_SSID`, `PSO_CLIENT_PSK` | empty | Network to join first in `auto` |

Hotspot: NetworkManager `ipv4.method shared`, pedal at `10.42.0.1/24`, WPA2-CCMP, power save off.
`auto` tries the client network twice for 25 s, then starts the hotspot.

## Agent HTTP API (port 8090)

| Method | Path | Body / query | Result |
|---|---|---|---|
| GET | `/api/status` | | name, variant, kernel, wifi, ssid, ip, period, nperiods, latency_ms, pending, xruns, xruns_15m, cpu (max of cores 1-3), temp, board, interface, interface_ok, ble |
| GET | `/api/presets` | | `{current, presets: [{i, title, bundle}]}` (bank order, then the rest) |
| GET | `/api/snapshots` | | mod-ui snapshot list |
| GET | `/api/tune` | | tuning state |
| GET | `/api/config` | | editable keys of pso.conf |
| GET | `/api/models` | | NAM files and the current default |
| POST | `/api/command` | text: `load:N`, `next`, `prev`, `snap:N`, `wifi:on`, `wifi:off`, `apply`, `tune:reset` | `{ok}` |
| POST | `/api/models` | raw `.nam`, `?name=…&default=1` | saves to `NAM Models/Tone3000/` |
| POST | `/api/models/default` | `?path=` relative to `NAM Models` | sets `_current.nam` |
| POST | `/api/config` | JSON of keys | writes pso.conf, restarts Wi-Fi if needed |
| POST | `/api/power` | `?action=reboot|poweroff` | |

No authentication: it is reachable only on the pedal's WPA2 hotspot or your own network.

## Bluetooth LE

Advertises the board name and service `7a3b0001-5d1e-4c8e-9b3a-2f0c1d5e7a10`.

| UUID suffix | Characteristic | Flags | Content |
|---|---|---|---|
| `0002` | Status | read, notify (2 s) | JSON `{n,v,w,s,ip,l,b,x,c,t,pb,i,p}` |
| `0003` | Presets | read (long) | JSON `{c: current, p: [[i, title], …]}` |
| `0004` | Command | write | `load:N`, `next`, `prev`, `snap:N`, `wifi:on|off|restart`, `apply` |

Bluetooth never carries the hotspot password and cannot reboot or change settings.
Use it for "stage mode": Wi-Fi off, presets switched over Bluetooth.

## Android app

- minSdk 29, target 35. Permissions: Bluetooth scan/connect (no location), Wi-Fi state,
  network change, internet.
- **Pedals**: BLE scan for the service UUID; also "Connect without Bluetooth" (SSID prefix
  `piStomp-`) and a manual address for pedals on your own network.
- **Connect**: `WifiNetworkSpecifier` (SSID from BLE, saved password). The pedal network is
  app-only; the phone keeps mobile data. Pedal requests go through that `Network`;
  TONE3000 requests go through the phone's internet network.
- **Live**: preset grid, current board, latency, CPU, temperature, dropouts, pending buffer
  change with Apply. Works over Wi-Fi, or over Bluetooth when Wi-Fi is off.
- **Edit**: mod-ui in a WebView bound to the pedal network.
- **Amps (TONE3000)**: OAuth device flow with the publishable key (default: community key
  `t3k_pub_Ej7NYu-huVjA5TwLPTb_7xTblnD4ghQG`, or your own in Settings). Trending,
  favorites, search (`architecture=2`, `format=nam`). Models from `/models?tone_id=…`,
  downloaded with the bearer token, uploaded to `/api/models`. Tokens refresh automatically.
- **Settings**: hotspot password, pedal Wi-Fi mode and client network, audio buffer,
  TONE3000, reboot / power off.

## Build

- `.github/workflows/image.yml`: matrix stable/rt on `ubuntu-24.04`, Armbian `compile.sh`
  with `userpatches/`, `.img.xz` + sha256 to the `latest` release.
- `.github/workflows/android.yml`: Gradle build, APK to the `latest` release.
- `userpatches/customize-image.sh` runs inside the image: packages, users, overlay files,
  plugins, boards, `prepare_content.py`, services.

## Known limits

- The UWE5622 Wi-Fi/Bluetooth driver is out of tree; on the RT kernel it is untested.
  If Wi-Fi fails on v0.2, use Ethernet or v0.1 and report it.
- A1 "standard" NAM captures are too heavy for this CPU at low buffers.
- mod-ui is a desktop editor: usable on a phone in landscape, better on a tablet.
