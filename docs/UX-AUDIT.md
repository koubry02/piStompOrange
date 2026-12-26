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
| On this Wi-Fi | pedals the phone finds on its own network (mDNS); tap one to connect there |
| Put a pedal on your Wi-Fi | sends a network (name and password, or a scanned Wi-Fi code) to the nearest pedal over Bluetooth, waits for it to join, then connects |
| Address + Connect | for a pedal on your own network |
| App settings | Settings, with a back arrow to Connect |

### Board (home)

| Control | Does |
|---|---|
| Preset number and name | opens Presets |
| ⋮ (preset) | Save as new preset, Pedal status, Classic editor |
| BPM | tempo sheet: −/+, type a BPM, big Tap pad, metronome (on/off, volume, beats per bar, accent, sound) |
| Tuner | opens the tuner |
| Undo | undoes the last knob move or effect on/off (greyed when there is nothing to undo); Redo appears beside it once something was undone |
| Back to <preset> | for 8 s after any preset change (app, footswitch, pedal): one tap back to the one before |
| Latency / warning | opens Pedal status |
| Save | saves the preset; orange when there are unsaved edits |
| Scene | loads it; hold for Store current settings (active scene) or Save as new scene |
| + after the scenes | new scene from the current settings |
| Block | opens its editor (slides up; the chain stays visible) |
| Hold a block and drag sideways | moves it; an orange line marks where it lands; dropped onto another lane of a Split, it goes to the end of that lane |
| Hold a block and let go (same menu as the editor's ⋮) | menu: Turn on/off, Replace (the effect browser opens on the block's type), Add effect before, Add effect after, Split into lanes here (or Move to lane B…), Move left, Move right, Remove |
| Hold the Split | Add effect before the split, Add effect on lane A/B…, Add a lane, Remove lane…, Move split left/right, Remove lanes |
| Hold the Mixer | Move mixer left/right, Add effect after, Remove lanes |
| "+" right after a lane's last block | effect browser; adds after that block (every lane has one) |
| "+" on an empty Split lane | effect browser; first block of that lane; hold it to remove the lane (asks first); later lanes move up a letter |
| Letters A to D at the start of a Split's lanes | which lane is which (only with two lanes or more) |
| In / Out at the ends of a lane | pick the interface jacks for that lane (an empty lane's sheet also has Remove this lane) |
| "+" with no text under the lanes | New lane: pick an input and outputs, Add lane; it shows In, "+", Out and plays dry until its first effect |
| "+" on an empty lane | effect browser; the first effect replaces the dry connection; hold it to remove the lane (asks first) |
| Drag the board | pans both ways at once and keeps gliding when you let go; scroll bars show when the board is bigger than the screen |
| Pinch the board | zooms around the point between your fingers (50 to 160 %); two fingers also pan; "Fit" returns to fitting the screen (the default, 70 to 100 %) |
| Double-tap the empty board | 100 % around that spot, or back to fit |
| Select a block, or add one | the board scrolls just enough to show it, above the editor when it is open |
| Editor ⋮ | the same block menu, for people who don't long-press |
| Editor power button | turns the block on or off |
| Editor × (or Back) | closes the editor |
| Chain on a phone held upright | a long plain lane wraps onto rows, read left to right; hold a block and drag it to another row to move it there |
| Bar on the editor's edge (top in portrait, left in landscape) | drag to make the editor bigger or smaller; the size is kept; drag it nearly shut to close |
| Parameter cell | drag up/down; move sideways while dragging for fine; double-tap resets; tap the value or hold for the full-screen panel (value large, a slider across the screen, Less and More, Type a value, Reset). While you drag, the editor header shows the parameter and its value in large type |
| Bar on the right of a long editor | drag it or tap it to scroll (the cells take vertical drags themselves) |
| On/off cell | the whole cell switches; a small switch shows the state by its thumb's side, not only its colour |
| File cell (model, IR) | file browser with search; the current file is highlighted |
| Remove | always asks first |

### Gig

| Control | Does |
|---|---|
| ‹ › | previous / next preset (with a buzz); through the setlist in use, if one is |
| Preset name | opens the preset list |
| Scene tiles | load the scene; filled = active |
| Stomp tiles | on/off; filled in the effect's colour = on |
| Tap | tap tempo, counted when the finger lands; hold for the tempo sheet |
| Click | metronome on/off |
| Tuner | opens the tuner |
| Play along | opens the Play along page; the slider sets the music level |

Never asks about unsaved edits: on stage, switching wins. The pads grow to fill the screen height, so a tablet in
landscape is all big targets with nothing empty below.

### Quality of life (December 2026)

From what players ask Neural DSP and Line 6 for (Quad Cortex feature requests: block presets, assign to all scenes, a
metronome without accents; Helix: undo, quick save):

- Undo covers turning an effect on or off, not only knobs, and Redo puts back what Undo took away.
- Back to the last preset, for 8 s after any change: a wrong footswitch press on stage is one tap away.
- A block's settings saved by name (block menu, Save these settings) and put on the same effect in any preset (Use
  <name>), kept on the phone.
- The app opens on the tab used last (Board, Gig or Play).
- Already there: the metronome's accent can be turned off; tuner mute, on by default.

Second UI and UX passes (after the QoL pass): every screen recorded again and looked at. Play on a phone on its side
had two tall columns that pushed the band's and looper's pads out of view: four low tiles there now. Saved block
settings could be used but never removed: the save box lists the ones kept for that effect, a tap takes a name, Forget
removes one. The new pieces checked as flows: Back to <preset> toggles between the two presets; a tone being tried
saves as a real preset; tuner mute comes undone by itself if the app goes away (the tuner stops after 10 s unpolled).

### Third UI pass: what the big ones do, and the platforms (December 2026)

Read: the Quad Cortex product documentation (Neural DSP, PDF), the Helix Stadium web manual (Line 6), Material 3
Expressive (Google) and Liquid Glass (Apple). Taken from them:

- Quad Cortex Gig View: switch tiles with the effect's icon in a frame, a large letter, the icon struck through when
  off. Our Gig tiles now do the same (stomps with their icon, scenes with their letter).
- Quad Cortex header "3A Beast lead": the scene letter after the preset number (Board header, 21B).
- Quad Cortex block menus with an icon per item (Change device, Reset, Remove): ours too.
- Helix Focus View's meters and per-block defaults: saved block settings came in the QoL pass; an XY morph between
  saved settings is a candidate for later.
- Material 3 Expressive: spring physics and physical feedback (every control sinks and springs back), predictive Back
  (pages shrink and follow the thumb).
- Apple: content first, controls that react to the finger.
- Tuner: a strobe beside the needle, as players set intonation with.
- Play tiles show what runs, live: the band's beat, the loop going round, the build's progress.

### Fourth pass: every screen recorded, every flow walked, the edge cases (December 2026)

All 39 screens recorded on phone, phone on its side, tablet and tablet on its side, and looked at; then each flow
walked as a player would, against Nielsen's ten heuristics (status shown, undo, no dead ends, errors in plain words).

| Was | Now |
|---|---|
| The pedal unplugged or out of range: the app looked connected, edits went nowhere | after 6 s without an answer the header reads "Not answering" in red and Board and Gig say so in a line; it clears by itself when the pedal answers |
| No way to delete a preset from the app | preset menu, Delete, last and red, with a confirmation; it takes the preset's tags, setlist places and order with it. The preset playing can't go (the line says to pick another first), Empty never does |
| "Use this" in Tone match pressed twice saved two presets | after the first, the button reads "Saved as Song" and rests |
| Back to <preset> after that preset was deleted or the list re-ordered loaded the wrong one | it goes by the preset's folder; if it's gone it says so |
| Undo after a block was removed changed nothing and used up a step | edits on blocks that are gone are skipped |
| A saved block setting from an older plugin could set knobs out of range | values kept inside each knob's range; knobs the effect lost are left out |
| The tuner's mute could stay on if the tuner crashed | the pedal unmutes whenever the tuner ends, however it ends |
| Name boxes: no keyboard, Done did nothing, any length | the name comes up selected with the keyboard open, Done confirms, spaces trimmed, 40 letters (120 for file names; a longer name already there can still be edited) |
| A new scene could be named like one already there ("Scene 3" after deleting one) | the first free number |
| A new setlist, or a rename, onto a name already in use replaced that list, on the pedal too | it gets a number ("Gig 2") and a line says so |
| Toggle's touch area 30 dp tall; segmented choices and header buttons 36 to 40 dp | 48 dp toggle box, 44 dp choices and header buttons |
| Pedal status: three buttons in a row cut "Restart audio" | two on a row, Turn off below |
| Tuner strobe stripes ran past the screen edges | clipped to its box |
| Two orange "Play it now" while a capture played | only the playing one is orange |

### Words pass: labels and values (December 2026)

The app read as generated: a description under almost every row ("How long the pedal takes to play after you plug it
in"), a tagline on every tile ("Drums and bass that follow you"), a paragraph under controls (Latency, Play along,
Band, Looper, In), instructions in placeholders ("Name (leave empty for ...)"), "Recommended" and "Best for most
people". The pro editors players praise (HX Edit, Cortex Control, Ableton, FabFilter, Teenage Engineering) show names
and values and keep explaining in a manual. Changed:

- Settings rows: name and value only (Pedal: "Wi-Fi", Latency "10.5 ms", Play along: the device).
- Tiles and strips: what it is doing now (Band: the style, or "Solo"; Looper: Empty, Stopped, Playing, Recording;
  Play along: Off, On or the device; Tone match: From a song, the last song, Failed).
- Explanations moved to a "?" in the header of Band, Looper, Play along, Tone match, Latency, Startup time, Input
  level, Pedal Wi-Fi, Foot controllers, Updates, Hotspot password and TONE3000: nothing is lost, the page stays clean.
- Status lines kept only where they carry data, as fragments: "Hiss at -72 dB", "50 Hz, 5 harmonics", "Peak 2.9 kHz",
  "Clipping: gain down", "3 of 61 MB, keep playing".
- Dialogs: one line of consequence ("The saved preset keeps it until you save.", "Export it first to keep a copy.").
- Messages after an action: short ("Updated to v0.2.72. Checking for 3 minutes.", "Saved. Wi-Fi restarting.").
- The tour: four quick lines per part, like a hardware quick start.

### Pickup block (December 2026)

Tap the Pickup block. On Auto, at the top: "Your guitar sounds like a humbucker", then "Its peak is at 2.9 kHz.
Heard while you play, and followed if you switch pickups." Before it is sure: "Listening to your guitar", "Play a
few notes and chords. Until then you hear your guitar as it is." Then the choices, in plain pickup names: Your
pickup (Auto first), Sounds like, Position (As played, Neck, Bridge); then Tone, Mix and Level. Seven choices in one
row cut "Hot humbucker" to "Hot hu...": lists longer than four now wrap in rows of three. No jargon (no "resonance",
no "Q"); the peak in kHz is a real measurement, shown once.

### Send logs (December 2026)

Settings, under Startup time: "Send logs", "A text file for when something goes wrong. No addresses, names or
passwords." A tap fetches the report ("Getting them" while it does), then Android's share sheet with
piStompOrange-logs-<date>.txt. No upload anywhere, no account.

### Pickup on the input (December 2026)

The Pickup is no longer hidden in the block list: tap a lane's input. Under Trim, Hum and Noise sits "Pickup" with a
switch, and the line under it says what you hear: "Your guitar as it is" when off, the pickup it sounds like when on.
On: what Auto heard ("Your guitar sounds like a humbucker, peak 3.0 kHz", or "Listening to your pickup: play a few
notes"), then Sounds like (20 pickups, wrapping chips), Your pickup (Auto first), Position and Tone. The whole row
toggles, not just the switch. On a pedal still running the old input: "Pickup: restart audio to add".

### Updates: full updates (December 2026)

Settings, Updates: App; Pedal (Software, the quick update); Full updates (System, "Kept to go back to", the newer
system and Install). While it runs: what it is doing in words, a bar, "Downloaded 54 of 61 MB", "You can keep
playing", Stop. Then "v0.2.72 is ready. Restart the pedal to finish" with Restart now. After the restart, for a week:
"Updated to v0.2.72 (from v0.2.60)" or, in the warning colour, "The new system didn't start properly, so the pedal
went back to v0.2.60. Nothing of yours changed." Go back asks first. A pedal on the old card is told what a reflash
needs (export the presets first). docs/UPDATES.md.

### Play (was: the band, the looper and Tone match under Gig's last scroll or inside Settings)

The things you play with rather than set up get their own tab, between Gig and Presets: Spark sells its amp on Smart
Jam and Auto Chords, so ours go where a player looks first, not at the bottom of a list.

| Control | Does |
|---|---|
| Band, Looper, Play along, Tone match tiles | open their page; each says what it's doing now ("In E minor, chorus", "2 tracks playing", the phone's name, the step of a build) and lights in the accent while it runs |
| Band pad, Fill, Chorus | start or stop the band, a fill, verse or chorus, without leaving the tab |
| Loop pad, Undo, Stop | the looper's track pad (record, play, overdub) |
| Tap, Click, Tuner | as on Gig |

Tones (TONE3000) moved off the bottom bar to keep it at five tabs: Presets and Tones share a tab, their titles read
"Presets  Tones" with the other one dim and a tap away. A page opened from a tab keeps that tab lit (the Band from
Play lights Play, not Settings), and Settings from the bar always opens its own list.

Tone match: with Play along off the page offers "Set up Play along" (it said where to go and left you to find it);
Back from there returns to Tone match. While it listens it counts down the seconds left to play. After "Use this",
"See it on the board" shows the new preset's chain.

### Presets, Tones, Settings

Presets: Empty sits on top ("Start from scratch", no number, no menu; Save from it only makes a new preset). Tap loads (asks about unsaved edits outside Gig); Save asks Save or Save as new; Save as new shows the tags it will get (the playing preset's) with Change. Search; a sort button that
says what it does (Bank order, A to Z, Last saved, tap for the next); a row of styles from the tags (Any style, then
each tag, tap one to filter). Setlists as a row above (All presets, then each list; the one picked is in use, so Next
and the Gig pads go through it); hold a setlist or tap Change to edit it on its own page (order with up and down,
take out, tap the rest to add; Rename, Delete asks first). Each preset: hold it, or its ⋮, for Play it, Tags (common
styles and every tag in use to tap, a New tag field with Add or Enter), Setlists (a switch per list), Preset volume (only for the one playing; a slider
in dB, Set and save), Export. The header ⋮: New setlist, Add presets from a file, Export all presets. On a tablet the
presets are cards in columns, so a whole set is visible at once. Tones: group chips (Amps,
Amp + cab, Pedals, Cab IRs, Outboard), Trending / Newest / Favorites, a capture size row for NAM groups (Any size,
Standard, Lite, Feather, Nano), search within the group; the list loads its next page when you reach the end (Show
more if that fails); each tone
has its first picture beside it; a tone opens with its pictures, creator, description, what it captures, sizes,
downloads, favorites, license, tags and links, Add to favorites, Open on TONE3000, then its captures with Play it
now / Save to pedal. The list keeps its place when you come back from a tone; NAM / AIDA-X picks the model format. Play
it now puts the capture where it belongs (amp in the NAM amp, full rig with the cab off, pedal before the amp,
outboard after it, IR in the cab); when the preset has no block for it, a sheet offers a few plain ways ("Add a NAM
amp before V30 4x12", "Play it in Friedman DSM, turn V30 4x12 off"), best first; while you try
captures a bar at the bottom says "Playing ..." with Stop (your own amp back) and Keep, and that capture's own
buttons turn into Stop and Keep.
Settings is a short list in groups, each row opening its own page with a back arrow:
**Pedal** (status, Startup time), **Screen**, **Sound** (Input level, Play along, Tempo and metronome, Latency), **Connection**
(Pedal Wi-Fi, Foot controllers, Hotspot password, Sign out other phones), **Amp captures** (TONE3000), **Developer** (Terminal), **More** (Classic editor, Restart,
Shut down, Disconnect). Each row shows its current value on the right. Restart and Shut down ask first.
**Screen** has Full screen and Keep the screen on (on by default: while the app is open, the phone doesn't lock).
**Help**, Quick tour: the four pages shown after the first connection (Board, Gig, Play, Presets and Tones), Skip, Back, Next,
Start playing. Pedal Wi-Fi, Networks to join: the three the pedal remembers (x forgets one) and how the last try went
in words ("Couldn't join Home: the password is wrong"); This phone's Wi-Fi fills the name, Scan a Wi-Fi code fills name
and password, What the pedal hears lists networks (band, how strong); Add and join.
Amps and cabinets (Settings or Tones, On the pedal): a kind row (Amps, Cabinets), search, "5 files, 2.4 MB",
then one group per folder; a row is the file's name with "Default amp, in 3 presets, 283 KB" under it. Tap for
what you can do (Rename, Make it the default amp, Delete; after a rename it says how many presets followed); Select ticks several, Pick the unused ones, Delete N; Delete
always asks and names the presets that lose the file. The default amp can't be ticked.
Foot controllers: Connected (USB, Bluetooth), Bluetooth controllers (Find, Connect, x forgets), What the switches do
(tap to change, x removes, Add a switch: press it, then pick), Last messages (what each switch sends, so you can see it
works). Set up a controller works for any controller: press a switch, it shows what it heard, a name and a
starting action, with Keep it and Press again, then listens for the next; Set so far lists them; Save when done. No
controller is named in the app. The action picker says what a switch does in a guitarist's words: Next preset,
Drive on or off, Tap tempo, Moves Amp Gain; no MIDI terms except where the message itself is shown.
Presets: sort adds Your order and Most played; Arrange presets moves them up and down. Adding a zip first says what's
in it ("Add 2 presets?", the ones you already have, the models and cabinet files: new, already here, or the name of a
different file of yours, which comes in under a new name), then Keep both, Replace mine, Leave those out.
Terminal: the shell above only draws; a command line under it (with Enter) and a row of extra keys do the typing,
because phone keyboards guess and compose inside a terminal. Export .txt saves the whole session; Log in again
reconnects.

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

## Touch pass (December 2026)

Research for a pass on touch, pinch, scrolling and small comforts, done against real renders of every
screen (Paparazzi, phone portrait and landscape, Tab S6 Lite both ways).

### What the books and guidelines say

- **Steven Hoober, *Designing Mobile Interfaces* (with Eric Berkman) and *Touch Design for Mobile
  Interfaces*.** People grip phones in many ways and change grip often; they aim best at the centre of
  the screen and worst at the edges and corners. Targets can be about 7 mm in the middle, 9 mm at the
  edges and 11 to 12 mm in the corners and at the top and bottom; spacing between targets matters as much
  as their size. [Smashing cheatsheet](https://www.smashingmagazine.com/2023/04/accessible-tap-target-sizes-rage-taps-clicks),
  [Fitts' law in the touch era](https://smashingmagazine.com/2022/02/fitts-law-touch-era/),
  [Hoober on 44 px](https://medium.com/@shoobe01/44-px-why-apple-is-wrong-6bd6f6846871).
- **Josh Clark, *Designing for Touch* and *Tapworthy*.** Gestures are invisible: a long press is found
  only by curious or expert users, so it should be a shortcut to something that is also reachable another
  way. [Sample chapter](https://www.uxmatters.com/mt/archives/2020/02/designing-for-touch.php),
  [UIE article](https://articlesdev.uie.com/?p=271).
- **Luke Wroblewski, *Mobile First*.** The core touch gestures are tap, double tap, drag, swipe, pinch,
  spread and press; stay with them. [Chapter 5](https://lukew.com/mobilefirst/07-chapter-5/index.html).
- **Material and Apple guidelines.** 48 x 48 dp (Android) or 44 x 44 pt (Apple) targets with 8 dp between
  them; pinch and double-tap zoom; custom gestures only as shortcuts, never instead of standard ones.
  [Android touch target size](https://support.google.com/accessibility/android/answer/7101858),
  [Material gestures](https://m2.material.io/design/interaction/gestures),
  [Apple gestures](https://developer.apple.com/design/human-interface-guidelines/gestures).
- **Nielsen Norman Group.** About 1 x 1 cm for quick, accurate taps; on touch, the finger covers what is
  under it, so show a value above or beside the control being dragged.
  [Touch target size](https://www.nngroup.com/articles/touch-target-size/),
  [Slider controls](https://nngroup.com/articles/gui-slider-controls/).
- **Controls inside scrolling panels.** Lists own vertical drags; a control that also wants vertical drags
  needs another way to scroll, such as a scroll bar you can grab.
  [Nokia touch UI guide](https://docs.huihoo.com/symbian/nokia-symbian3-developers-library-v0.8/GUID-28A0E021-C702-4AAF-9C64-B60B09B40176.html).
  Helix Stadium avoids the problem with pages swiped sideways in its Inspector
  ([manual](https://manuals.line6.com/en/helix-stadium/live/the-focus-view)).
- **Musicians' timing.** Steady tapping lands within about 25 ms of the beat half the time; the press is
  the moment that counts, so tap tempo should count the touch, not the release.
  [Tapping accuracy](https://mazurka.org.uk/info/present/20060629-charm/charm-20060630_files/slide0027.htm).

### What we found and changed

| Found | Changed |
|---|---|
| The board scrolled one way at a time (two nested scrollers), so diagonal moves stuttered and there was no glide | One finger pans both ways and flings, like a map |
| Pinch zoomed around the top left corner, so the block you aimed at slid away | Pinch zooms around the point between the fingers, and two fingers pan; checked off the phone (scripts/chain-test) |
| On a phone in portrait most of the chain was off screen with nothing saying so; only a cut-off name hinted at it | Scroll bars along the bottom and right whenever the board is bigger than the screen |
| Selecting a block that was off screen opened its editor with the block still hidden; a new block could land out of sight | The board scrolls just enough to show the selected or new block, above the editor |
| At the fitted zoom (70 %) blocks are about 41 dp, under the 48 dp guideline | The whole cell, name included, is the touch target (about 55 x 64 dp at 70 %); the "+" tiles too |
| No quick way between fit and full size | Double-tap the empty board: 100 % there, or back to fit (a shortcut; "Fit" and pinch still work) |
| Knob cells take vertical drags, so a long editor (the four-lane mixer) could only scroll from the 2 dp gaps | A scroll bar you can grab or tap on the right of the editor, shown only when it overflows |
| The finger covers the value of the knob it is turning | While dragging, the editor header shows the parameter and value in large type |
| On/off cells were a flat grey bar that read as a disabled field, and on/off showed by colour only | A small switch whose thumb sits left (off) or right (on) |
| Tap tempo counted on release, adding the length of each tap to the timing | Counts when the finger lands |
| The phone could lock in the middle of a song | Keep the screen on while the app is open (Settings, Screen; on by default) |
| "Fit" was a 32 dp target | 48 dp tall |

Kept on purpose: vertical drag on knob cells (the convention players know from hardware editors and
FabFilter-style plugins), and no swipe to change presets in Gig view (an accidental swipe mid-song costs
more than it saves).


Effect list: 545 effects was a wall of junk (test tones, recorders, five copies of one filter). The add sheet
now shows the picks, the best of each kind (docs/EFFECTS.md), with one plain "Show all effects (N more)" row
at the end of the list; a search always covers every effect.
