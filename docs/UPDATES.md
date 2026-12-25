# Updates

Four kinds, from smallest to biggest. Every one is checked before anything changes, and every one that can stop
the pedal from working comes back by itself.

| Kind | What changes | How long | Restart | If it goes wrong |
|---|---|---|---|---|
| App | the Android app | a minute | the app | Android keeps the old one |
| Quick update (`pso-update`) | our own files: agent, scripts, services, our plugin and JACK programs, boot script | seconds | no (audio keeps playing) | the agent must answer within 3 minutes, else the old files come back |
| Full update (`pso-sysupdate`) | the whole system: kernel, packages, plugins, factory content, our files | 5 to 15 minutes, while you play | one | three failed starts and the boot script starts the old system again |
| Boot script (stage 1) | how the card picks and starts a system | comes with either update | the next one | two failed starts and the previous script runs again |

The updaters update themselves first: a quick update runs the `pso-update` inside it, a full update runs the
`pso-sysupdate` its manifest names. So a bug in an updater is fixed by the next update, not stuck forever.
U-Boot itself is never written by an update (a bad write there would need the card reflashed); everything that
decides what to start lives in the boot script, which updates safely.

## The card (A/B)

```
0        8 KiB   U-Boot (SPL and U-Boot proper, from Armbian's image)
12 MiB           boot state, 16 KiB; 13 MiB: its copy
16 MiB   p1      BOOT, FAT, the only partition marked bootable: /boot.scr (stage 0), pso/boot.scr (stage 1)
         p2      slot A, ext4: a whole system (/boot with its kernel, initrd, device tree, armbianEnv.txt)
         p3      slot B, ext4: the other system
         p4      data, ext4 (LABEL=pso-data): presets, captures, user files, the updates' bookkeeping
```

MBR, not GPT: the H618 boot ROM reads U-Boot from 8 KiB, where GPT's partition table would be. The card image
CI publishes holds p1 and p2 only (sized to the system, small to download and flash). At its first start
`pso-layout` makes room from the card's own size: 6 GiB slots on a 16 GB card, 8 GiB on 32 GB and up; slot B's
start is wiped (an earlier use of the card can't leave a system there); the data partition takes the rest. A card
too small for two slots gets no slot B: quick updates still work, full updates need a bigger card. Every step
checks what is already there, so a power cut half way is finished at the next start. Armbian's own resize is
masked (it would give the whole card to slot A).

`pso-data` binds `/data/pistomp-data` over `/home/pistomp/data` before mod-ui and the agent start. The first
start copies the image's factory files there; a newer system adds only factory files it has never offered
(`/data/.factory/seen`), so nothing the player deleted or changed comes back.

## Starting (U-Boot)

U-Boot's distro boot runs `/boot.scr` from the bootable partition: **stage 0**, written once with the card and
never updated. It reads the boot state and picks the stage-1 script:

1. `pso/boot-new.scr` while it is on trial (`PSO_SCR_TRY` > 0; each start uses one);
2. `pso/boot.scr`;
3. `pso/boot-old.scr` (kept while boot.scr is being replaced);
4. none worked: it starts slot A, then B, itself.

A damaged script fails its CRC and is skipped in the same start. **Stage 1** (`usr/lib/pso/boot/boot.cmd`) picks
the slot: the first in `PSO_ORDER` with a start left (`PSO_A_LEFT`, `PSO_B_LEFT`; each start takes one before
anything is loaded), writes the state, then does what Armbian's boot script does (armbianEnv.txt, device tree,
overlays, fixups) with the slot's own files, and starts it with `root=PARTUUID=<slot>` and `panic=10` (a kernel
that dies restarts and uses up a start). No start left anywhere: three each again.

The boot state is U-Boot environment in its checksum format (`env export -c`): CRC32, then `NAME=value\0` pairs.
Two copies, written one after the other, each flushed: a power cut leaves the old state or the new one. U-Boot
imports only the `PSO_` names. `pso-sysupdate` reads and writes the same format.

| Variable | Meaning |
|---|---|
| `PSO_ORDER` | the slots in the order to try, `A B` or `B A` |
| `PSO_A_LEFT`, `PSO_B_LEFT` | starts left before the slot is given up (3 when kept) |
| `PSO_TRIAL` | the slot an update just wrote, checked harder before it is kept (`0`: none) |
| `PSO_SCR_TRY` | starts left for `pso/boot-new.scr` |

## After each start (Linux)

- `pso-bootguard.service`, early, only on a trial start: feeds the hardware watchdog (a hung kernel or init
  restarts the pedal) and restarts it if the start hasn't been kept within 7 minutes (an emergency shell, a
  service that never comes up). It stays up through an emergency shell (`IgnoreOnIsolate`).
- `pso-bootcheck.service` (`pso-sysupdate boot-ok`), after everything started: on a trial start it waits up to 4
  minutes for the pedal to come up (the agent answers; with an audio interface, the audio engine runs), else
  restarts. Then it gives the slot its three starts back, puts it first, finishes a boot script on trial (the old
  one kept as boot-old.scr first), and notices a return to the old slot ("went back", shown in the app). A newer
  boot script in the running system goes on trial for the next start; never an older one.

## A full update

`pso-sysupdate install` (from the app: Settings, Updates, Full updates, Install):

1. Reads `pso-system-<variant>.json` and its Ed25519 signature (`.json.sig`; required when the image has
   `/etc/pso/update-key.pem`). Wrong image (stable on rt), too big for the slot, unsigned: refused, nothing changed.
2. When the manifest names a different `pso-sysupdate`, downloads it, checks its SHA-256 and lets it do the rest.
3. Takes the other slot out of the boot order first (no starts left), so a power cut while it is written starts
   the running system.
4. Reads the index (`.idx`: an 8-byte SHA-256 prefix of every 4 KiB block, the place of every 256 KiB chunk in
   the pack), then reads the running slot once and notes where each block it needs already is. ext4 keeps file
   data in 4 KiB blocks, so an unchanged file is found wherever it moved.
5. Downloads only the chunks with something new (HTTP range requests on the pack, adjacent ones in one request,
   ahead of the writing in a thread; GitHub's redirect followed, an expired link asked again, a dropped connection
   resumed), builds each chunk from local blocks and downloaded ones, checks every block against the index and
   writes it. The running slot is in use while this happens: all-zero blocks are made, never borrowed from its free
   space, and a chunk whose borrowed blocks changed since they were read comes from the download instead. Progress is saved every so often: run again after a cut and it carries on.
6. Reads the whole slot back from the card and checks it against the image's SHA-256.
7. Copies the settings that live in the system's own files into the new slot: pedal settings (`/etc/pso`), Wi-Fi
   networks, Bluetooth pairings, SSH keys, machine id, mixer levels, `/var/lib/pso` (not the old slot's update
   leftovers). Presets and files are on the data partition already.
8. Puts the new slot's boot script on trial when it is newer, and the slot on trial: `PSO_ORDER` new first,
   three starts, `PSO_TRIAL`.

The app then says "Restart to finish". The install runs in its own unit below the audio (`Nice=19`, idle I/O, batch
scheduling). Stop leaves the pedal as it was. Go back (when the other slot still holds a system that worked) puts it
on trial and restarts into it.

A pedal without internet (on its own hotspot) gets the files through the phone: the app starts a small relay (only
the update's file names, only for the pedal) and the pedal downloads from it; it checks everything, so the phone
only carries bytes.

## What is published

`image.yml`, per image (rt, stable): the card image (`piStompOrange-v0.X.N-<variant>-orangepizero3.img.xz`),
`pso-system-<variant>.json` (+ `.json.sig`), `.idx`, the pack in parts of 1 GiB (`.pack.000`, `.pack.001`, ...:
GitHub takes files under 2 GB; the pedal reads the parts as one file, a range across a boundary from both; manifest
format 2, format 1 had one `.pack`), and `pso-sysupdate`. A pedal whose updater knows only format 1 fetches the one the
manifest names and lets it install, as with any change to the format. The manifest goes up last, so a
pedal never reads one whose pack isn't there yet. Quick updates as before (`pso-update.tar.gz`, `pso-update.json`),
now with the compiled boot scripts inside. Nothing is published unless the A/B tests pass.

## Tests

| Test | What it runs |
|---|---|
| `scripts/ab-test/test_boot.py` | stage 0 and stage 1 in U-Boot v2026.10 (the pedal's version) under qemu, with test systems in the slots: first start, update kept, a new system that crashes, panics, hangs or has a broken kernel falls back after three starts, empty slot, damaged state copies, foreign variables ignored, boot script trial (works, restarts, damaged, returns), boot-old.scr, no stage 1 at all, refill, Go back |
| `scripts/ab-test/test_sysupdate.py` | pso-sysupdate on a card on loop devices against a server that redirects like GitHub: delta download, signatures, damaged data, dropped connections and expired links, resume, the updater handing over (and a tampered one refused), keep, went back, guard and watchdog, Go back, too big, wrong image, a cut state write, what counts as healthy |
| `scripts/ab-test/test_layout.py` | make_card_image.py on an Armbian-like image; pso-layout on 16, 32 GB and small cards with slot A mounted, run again, cut short, an old system where slot B goes; pso-data's first copy and merge |
| `scripts/ab-test/test_quick.py` | pso-update on a copy of a system: install, settings kept, the new pso-update taking over, Go back, damaged, broken script or Python, broken new updater, signed and unsigned |
| `scripts/ab-test/test_e2e.py` | all of it together: the published card, first start, update to v2 with a new boot script, a broken v3 that falls back by itself, Go back into it refused |

`eval "$(scripts/ab-test/setup.sh)"` builds U-Boot for qemu and fetches a test kernel and busybox (cached). The
loop-device tests need root.

## Before the first board

Tested in emulation and on loop devices only. On the board (TODO.md): the first start of a new card (layout, data
partition), a full update over home Wi-Fi and through the phone, a power cut while writing, the hardware watchdog
(`/dev/watchdog`, sunxi), a trial start that fails, Go back.
