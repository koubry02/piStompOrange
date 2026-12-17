# piStompOrange app design

Reference: the Quad Cortex touch UI (signal-chain grid, scenes, gig view), FabFilter and
Mixing Station touch controls, Material 3 dark theme rules. The goal is a tool that reads
like hardware: calm, dark, dense where it helps, huge where you play live.

## Principles

1. **The signal chain is the home screen.** You see what you hear: blocks in order, colored by type.
2. **Two modes.** Edit (detail, small type, everything reachable) and Gig (four things, huge, no accidental edits).
3. **One accent.** Orange means "selected / active / primary action". Category colors only mark block types.
4. **No decoration.** No gradients, glows, skeuomorphic chrome or fake LEDs. Flat surfaces separated by tone.
5. **Every control forgives.** Double-tap resets, long-press types a value, destructive actions undo.
6. **State is always visible.** Latency, CPU, dropouts and connection sit in one quiet status strip.

## Color

Dark only (stage use). Surfaces step up in tone, never in saturation (Material dark: avoid pure
black, lighter surfaces for higher elevation, desaturated accents for 4.5:1 text contrast).

| Token | Hex | Use |
|---|---|---|
| `bg` | `#0B0C0E` | App background |
| `surface1` | `#131518` | Panels, sheets |
| `surface2` | `#1A1D21` | Cards, blocks (off) |
| `surface3` | `#22262B` | Pressed, inputs |
| `line` | `#2A2F36` | Hairlines, outlines |
| `text` | `#ECEEF1` | Primary text (15.9:1 on bg) |
| `text2` | `#A2A9B2` | Secondary text (7.9:1) |
| `text3` | `#6C737D` | Hints, units, disabled (4.1:1, large or non-essential only) |
| `accent` | `#FF7A1A` | Selection, active preset, primary button, knob arc |
| `onAccent` | `#16110C` | Text on accent |
| `ok` | `#46C28E` | Healthy (0 dropouts, connected) |
| `warn` | `#E8B04A` | Pending change, warm CPU |
| `bad` | `#E5544B` | Dropouts, errors, destructive |

### Block categories

Saturation kept moderate so a full grid isn't a rainbow; the colour sits in a 3 dp top bar
and the icon, not the whole tile. Bypassed blocks drop to `text3`.

| Category | Hex | | Category | Hex |
|---|---|---|---|---|
| Amp / NAM | `#E8A33D` | | Modulation | `#A98BE8` |
| Cab / IR | `#B98B6A` | | Delay | `#5AA2E8` |
| Drive / Distortion | `#E2654F` | | Reverb | `#46BCC4` |
| Dynamics / Gate | `#57B79A` | | Pitch / Synth | `#E07BB0` |
| EQ / Filter | `#8FA0F0` | | Utility / Other | `#8A919B` |

## Type

System sans (Roboto on Android) with tabular figures for every number (`tnum`), so values don't jitter.

| Style | Size / weight | Use |
|---|---|---|
| Display | 44 sp / 600 | Gig view preset name |
| Title | 22 sp / 600 | Screen titles, preset name in edit |
| Heading | 16 sp / 600 | Sheet titles, block name |
| Body | 14 sp / 400 | Lists, descriptions |
| Label | 12 sp / 500, +0.4 sp tracking | Knob labels, chips, tab labels (sentence case) |
| Value | 13 sp / 500 tnum | Knob values |
| Micro | 11 sp / 500 | Units, status strip |

Sentence case everywhere. No ALL CAPS labels.

## Layout

- 4 dp base, 8 dp rhythm. Screen padding 16 dp. Card radius 12 dp, block radius 10 dp, chip radius 8 dp.
- Touch targets ≥ 48 dp. Gig buttons ≥ 88 dp tall.
- Blocks: 76 dp square, 8 dp gaps, chain drawn as a 2 dp line between them, input and output jacks at the ends.
- Phone portrait: chain scrolls horizontally, editor opens as a bottom sheet over the lower half so the chain stays visible. Landscape/tablet: editor docks to the right.

## Controls

**Knob** (FabFilter / Mixing Station conventions):
- Drag up/down anywhere on the knob, about 200 dp for the full range. Speed-independent.
- Fine mode: while dragging, move your finger sideways away from the knob; adjustment slows down up to 10x.
- Double-tap: reset to the plugin's default.
- Long-press: type an exact value.
- 270° arc track in `line`, value arc in the block's category colour (accent when selected), value text under the knob, unit in `text3`.
- Haptic tick at the default value and at min/max.

**Toggle parameter**: pill switch. **Enumeration**: segmented control up to 4 options, else a list sheet.
**File parameter** (NAM model, IR): row with the file name; tap opens a searchable file list.

**Stomp** (gig view): full-width tile, name + state, tap toggles bypass, colour bar shows category.

## Screens

1. **Pedals**: nearby pedals (Bluetooth), each with name, signal and build. Primary: Connect. Secondary: Stage (Bluetooth only).
2. **Board** (home): preset name (tap → presets), scenes A–H, the chain, status strip. Tap block → editor. Long-press block → bypass. `+` → add block by category. Editor has bypass, remove, move left/right.
3. **Gig**: preset name (Display), 8 scenes as a 4 x 2 grid, up to 4 stomps, previous/next preset. Locked against accidental edits.
4. **Presets**: searchable list, current highlighted, save, save as, rename.
5. **Amps**: TONE3000 trending / favourites / search → captures → Use or Save.
6. **Settings**: Wi-Fi, buffer, TONE3000, classic editor (MOD web UI), power.

Navigation: bottom bar with Board, Gig, Presets, Amps, Settings (5 items, icons + labels).

## Motion and feedback

- 150 ms ease-out for state changes, 220 ms for sheets. No spring/bounce.
- Every change is optimistic in the UI and confirmed by the pedal; on failure the control snaps back and a snackbar explains.
- Snackbars for results, never dialogs. Dialogs only for destructive confirmations and value entry.

## Copy

Short, verb-first, sentence case. "Save preset", "Add block", "Dropouts: 0". No exclamation marks,
no "successfully", no "please".
