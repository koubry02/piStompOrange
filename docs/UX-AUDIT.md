# UX audit and redesign notes

Research done December 2026 against the products guitarists compare us with, and against the
published lists of "AI-made UI" tells. Every rule in [DESIGN.md](../DESIGN.md) traces back to
something here.

## What the big guys do

**Neural DSP Quad Cortex** (touchscreen, CorOS 4.2, Quad Cortex Control). Pure black screen.
The preset name is the largest thing on it, with the bank and slot ("1A") in front of it in a
contrasting colour; an unsaved preset is shown in italics. The Grid draws blocks as small
squares with a line icon, framed in the block's category colour, joined by a thin line; a
bypassed block is dimmed. Tapping a block opens its parameter editor in the bottom half of the
screen with the grid still visible: each parameter is a cell with its name, its value and a
knob whose arc is the category colour; double-tap restores the default, tapping the number
lets you type one. Gig View is a 2 x 4 grid of footswitch tiles, the active one filled solid
with dark text. The tuner is black with one big white note, the neighbouring notes faded at
either side, and turns green in tune.

**Line 6 Helix Stadium** (2025). Same black, same "1A" preset header, undo and redo in the
header. Blocks are small icons on a line, selection is a white outline, bypass is dimmed. The
selected block's controls sit in an "inspector" bar at the bottom, tinted with the category
colour, with eight parameters as value-over-slider columns and a big power button at the end.
Tapping a parameter opens a panel with a description, a large slider, Reset and Learn.
Focus View adds a picture of the real amp and an XY pad. Reviews call it "the easiest and most
enjoyable modeller to use"; some forum users dislike the 3D renders.

**Fender Tone Master Pro control app, Positive Grid Spark, IK TONEX, Boss Tone Studio,
Cortex Cloud mobile.** Photo-real pedals and amp faces. The recurring complaints in store
reviews and forums: connection problems above everything else; apps that need the internet
to change a sound (a Nano Cortex owner couldn't tune at a festival with no signal); phone-only
layouts that waste a tablet; gestures you can't discover (Spark hides model swapping behind a
double-tap); library management that can't delete; "UI designed to look nice in promo
screenshots, not for the tasks you actually do" (TONEX).

### Lessons we took

1. Black background, white type, colour only where it carries meaning (category, on/off, in tune).
2. The preset name is the headline; its number sits in front in the accent colour; edits show as italics.
3. Chain = small framed icons on a line. On = lit in its colour, bypassed = dimmed, selected = white frame. Names under the icons, because a phone can't show a tooltip.
4. The selected block's controls dock under the chain (beside it on a landscape phone). The chain never disappears while you edit.
5. Parameters are cells: name, value, knob. The whole cell is the drag target. Double-tap resets, tapping the value types one.
6. Gig view is footswitches: big tiles, active ones filled solid.
7. Tuner: one big note, neighbours faded, green in tune, input level underneath.
8. Works with no internet. TONE3000 is the only online feature and is optional.
9. Tablets get their own layouts: a navigation rail, more parameter columns, four-wide gig grids.
10. Nothing is hidden behind a gesture alone: every long-press action is also in a visible menu.

## AI-made UI tells, and what we removed

Sources: the "LLM UI Smells" gist (Taylor Finley, Dec 2026, via Simon Willison), The Fountain
Institute's "7 tells", the anti-slop lists on GitHub and UX Planet.

| Tell | Where we had it | Now |
|---|---|---|
| Colored status dots on everything | green dot on every block tile, connection dot in the top bar, dot before the block name, dot in banners | gone; on/off is brightness, health is a single word that only gets coloured when something is wrong |
| "Fingernail" cards with a coloured top edge | 3 dp category bar on top of every block tile and gig tile | gone; the frame and icon carry the colour |
| Cards inside cards | Backing-track panel holding slider rows; banners as bordered cards | flat cells on black, 2 dp gaps |
| Small grey "eyebrow" labels | "Preset" above the preset name, "Scenes" before the scene chips | gone |
| Fake telemetry strip | latency / DSP / dropouts / temperature always on the Board | one quiet number; details in a status sheet |
| Instruction copy leaking into the UI | "Drag knobs up or down · slide sideways for fine · double-tap resets · hold to type" | gone; the gestures follow the hardware conventions players already know |
| Middle dots as separators everywhere | "A · Rhythm", "latency · 128x2", "Tap tempo · BPM" | gone |
| Default font | Roboto (system) | Barlow Semi Condensed, bundled (OFL) |
| Same radius on everything, pills | 8 to 12 dp on all surfaces, pill chips | 4 dp on controls, 6 dp on blocks, no pills |
| Toggle switches from the component kit | Material switches | square hardware-style toggle and a lit power button |

## Interaction audit

Every screen: how you get in, how you get out, what each control does.

### System Back (was: closed the app from any screen, dropping the pedal)

One handler decides, in this order:

1. A dialog or bottom sheet is open: it closes (the platform does this).
2. Tuner open: closes the tuner.
3. Pedal status or tempo sheet open: closes it.
4. A block editor is open on the Board: closes it.
5. A settings page is open: back to the Settings list (or to the Gig screen if you came from there).
6. Classic editor: goes back in the editor's own pages, then returns to Settings.
7. A tone's captures in Tones: back to the tone list.
8. Settings while not connected: back to Connect.
9. Any screen other than home (Board over Wi-Fi, Gig in stage mode): goes home.
10. At home: the first press shows "Press back again to disconnect and close"; a second press within 2.5 s disconnects and closes. A stray thumb mid-song can't drop the pedal.

Predictive back is on (`enableOnBackInvokedCallback`).

### Connect

| Control | Does |
|---|---|
| Pedal row / Connect | joins the pedal's Wi-Fi (asking it over Bluetooth for its network first) and opens the Board |
| Stage mode | connects over Bluetooth only, opens Gig; Wi-Fi stays off on the pedal |
| Join the pedal's Wi-Fi | joins any network called piStomp-… without Bluetooth |
| Try the demo | the whole app against a pretend pedal |
| Address + Connect | for a pedal on your own network |
| App settings | Settings, with a back arrow to Connect |

### Board (home)

| Control | Does |
|---|---|
| Preset number and name | opens Presets |
| ⋮ (preset) | Save as new preset, Pedal status, Classic editor |
| BPM | tempo sheet: −/+, type a BPM, big Tap pad, metronome (on/off, volume, beats per bar, accent, sound) |
| Tuner | opens the tuner |
| Undo | undoes the last knob move (greyed when there is nothing to undo) |
| Latency / warning | opens Pedal status |
| Save | saves the preset; orange when there are unsaved edits |
| Scene | loads it; hold for Store current settings (active scene) or Save as new scene |
| + after the scenes | new scene from the current settings |
| Block | opens its editor (slides up; the chain stays visible) |
| Hold a block and drag sideways | moves it; an orange line marks where it lands |
| Hold a block and let go | menu: Turn on/off, Add effect after, Split into lanes here (or Move to lane B…), Move left, Move right, Remove |
| Hold the Split | Add effect on lane A/B…, Add a lane, Remove lane…, Move split left/right, Remove lanes |
| Hold the Mixer | Move mixer left/right, Add effect after, Remove lanes |
| "+" right after a lane's last block | effect browser; adds after that block (every lane has one) |
| "+" on an empty Split lane | effect browser; first block of that lane |
| In / Out at the ends of a lane | pick the interface jacks for that lane (an empty lane's sheet also has Remove this lane) |
| "+" with no text under the lanes | New lane: pick an input and outputs, Add lane; it shows In, "+", Out and plays dry until its first effect |
| "+" on an empty lane | effect browser; the first effect replaces the dry connection |
| Pinch the board | zoom; "Fit" returns to fitting the chain on screen (the default, 70 to 100 %) |
| Editor ⋮ | the same block menu, for people who don't long-press |
| Editor power button | turns the block on or off |
| Editor × (or Back) | closes the editor |
| Parameter cell | drag up/down; move sideways while dragging for fine; double-tap resets; tap the value or hold to type |
| File cell (model, IR) | file browser with search; the current file is highlighted |
| Remove | always asks first |

### Gig

| Control | Does |
|---|---|
| ‹ › | previous / next preset (with a buzz) |
| Scene tiles | load the scene; filled = active |
| Stomp tiles | on/off; filled in the effect's colour = on |
| Tap | tap tempo; hold for the tempo sheet |
| Click | metronome on/off |
| Tuner | opens the tuner |
| Play along | opens the Play along page; the slider sets the music level |

Never asks about unsaved edits: on stage, switching wins.

### Presets, Tones, Settings

Presets: tap loads (asks about unsaved edits outside Gig); Save; ⋮ Save as. Tones: group chips (Amps,
Amp + cab, Pedals, Cab IRs, Outboard), Trending / Newest / Favorites, search within the group; a tone
opens its captures with a back arrow; Play it now / Save to pedal.
Settings is a short list in four groups, each row opening its own page with a back arrow:
**Pedal** (status), **Sound** (Play along, Tempo and metronome, Latency), **Connection**
(Pedal Wi-Fi, This phone), **Amp captures** (TONE3000), **More** (Classic editor, Restart,
Shut down, Disconnect). Each row shows its current value on the right. Restart and Shut down ask first.

### TONE3000 sign-in (was: a dialog you couldn't close, and the browser opened at the same time)

Connect account shows a dialog first: what will happen, the code for another device, and two
buttons. Nothing leaves the app until you tap Open tone3000.com. Cancel, Back or tapping outside
stops waiting. When the site approves, the dialog closes by itself.

### Lanes (parallel paths)

How the big guys do it: Helix splits a path into A and B with a Split block (Y, A/B or crossover)
and joins them with a Merge block that has level, pan and polarity per path; Quad Cortex has four
rows, each row can start at its own input and end at its own output, and splitter and mixer blocks
join rows.

We do both. "Split into lanes here" on any block puts a Split before it and a Mixer after it; the block
stays on lane A and lane B starts empty with a "+" on it. A Split holds up to four lanes, each a whole
line of effects. Tap the Split for its type (Y, A/B, crossover); tap the Mixer for level, pan and
polarity per lane. Move the Split or Mixer left and right to take more blocks into the section; move a
block to another lane from its menu. Each lane starts at the interface input shown on its left and
ends at the outputs on its right: tap them to change them. The "+" under the lanes makes a lane of its
own, for a second instrument or a mic, to any outputs the interface has. It starts empty (In, "+", Out)
and plays the input dry until its first effect, like an empty row on a Quad Cortex.
