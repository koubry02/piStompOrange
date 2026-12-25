# Design

The app is a pedal's screen in your hand. It follows the hardware the players already know
(Quad Cortex, Helix Stadium) and avoids everything that makes an interface look generated.
The research behind every rule is in [docs/UX-AUDIT.md](docs/UX-AUDIT.md).

## Principles

1. **Stage first.** True black, white type, big targets, readable at arm's length under lights.
2. **Colour means something.** The accent is for "this is active / do this". Category colours appear only on effect blocks and their controls. Green is "in tune", and on the looper and the band "playing" (the hardware looper habit: red records, green plays); nothing else.
3. **On is lit, off is dim.** No status dots. A bypassed block, stomp or parameter is dimmed like an unlit LED.
4. **Never lose the signal chain.** Editing happens in a panel under (or beside) the chain.
5. **Nothing is hidden behind a gesture only.** Every long-press action is also in a visible ⋮ menu.
6. **No decoration.** No eyebrow labels, cards in cards, coloured card tops, gradients, glows or instruction text.
7. **Plain words.** Sentence case, no jargon where a word will do ("Play along", "Delay").
8. **Labels and values, not sentences.** Like a Helix, a Quad Cortex or a Teenage Engineering screen: a row is a name
   and its live value ("Latency 10.5 ms", "Pedal Wi-Fi Automatic"), a switch is a name and its state, a tile is a name
   and what it is doing now ("Looper Playing", "Band Funk"). No subtitle that explains what a row is for, no tagline
   on a tile, no paragraph under a control, no "Recommended", no "Best for most people".
9. **Status only when it carries data.** A line under a control shows what the pedal found or is doing, as a short
   fragment: "Hiss at -72 dB", "50 Hz, 5 harmonics", "Peak 2.9 kHz", "Listening". Warnings say what is wrong and the
   fix in one line: "Clipping: gain down", "No audio interface on USB-A".
10. **Explanations go in the "?".** A page whose controls need a sentence (Band, Looper, Play along, Tone match,
   Latency, Input level, Pedal Wi-Fi, Foot controllers, Updates, Hotspot password, TONE3000) has a "?" in its header
   that opens a short guide: one plain paragraph per control. The page itself stays labels and values.
11. **Fields name the field.** A placeholder is the field's name or an example of its value, never an instruction.
   Confirm dialogs: the title is the action, the body one short line with the consequence, if any.

The writing rules come from Apple's HIG on labels (label practically, explain only when the label isn't enough), the
pro audio editors players praise (HX Edit, Cortex Control, Ableton, FabFilter: clean, clear, unambiguous, values on
screen) and the lists of AI tells designers keep (helper text under everything, generic microcopy, eyebrow labels).

## Tokens

| Token | Value | Use |
|---|---|---|
| bg | #000000 | everything |
| cell | #111214 | parameter cells, sheets |
| raised | #1B1C1F | buttons, selected rows |
| high | #26282C | pressed, tracks |
| line | #2B2D31 | hairlines, frames |
| text / text2 / text3 | #F2F2F0 / #A4A6AA / #6B6E73 | |
| accent | #FF7A1A | active scene, primary button, preset number, current item |
| ok / warn / bad | #3FD07F / #F0B429 / #FF4D3D | in tune / attention / error or destructive |

Category colours: amp #E8463C, cab #C79A6B, drive #FFB020, dynamics #8FD14F, EQ #B7B9BD,
modulation #B57CFF, delay #3E9BFF, reverb #2FD3C7, pitch #FF6FB5, utility #9EA2A8.

Shapes: 4 dp corners on controls, 6 dp on blocks. No pills. Gaps between cells are 2 dp of black.

## Type

Barlow Semi Condensed (bundled, OFL): narrow enough for long amp names, tabular figures for values.

| Style | Size / weight | Use |
|---|---|---|
| hero | 34–40 sp bold | preset name, tuner note (150 sp) |
| title | 28 sp bold | screen titles |
| heading | 19 sp semibold | block name, section titles |
| body | 16 sp medium | rows, buttons |
| label | 14 sp semibold | parameter names |
| value | 15 sp semibold, tabular | parameter values |
| small | 13 sp medium, tabular | block names, hints |

## Components

- **Preset header**: number in the accent, then the scene letter (21B, as hardware shows it), name in hero; italic while it has unsaved edits. Under it: BPM (orange while the click runs), Tuner, Undo (Redo beside it once something was undone), a health word (latency, or a warning), Save (orange when there is something to save).
- **Scenes**: letter in the accent plus name; the active scene is filled.
- **Chain**: lanes, one row each: In label, blocks as framed icons with names joined by a cable, "+" right after the last block, Out label at the right edge. Split lanes stack below their Split and join at the Mixer; an empty lane is In, "+", Out. A text-less "+" under everything starts a new lane. Fits the screen by default (70 to 100 %). One finger pans both ways and glides; pinch zooms around the fingers; double-tap the empty board for 100 % or back to fit; "Fit" goes back. Thin scroll bars (3 dp, text3) show when the board is bigger than the screen. A selected or new block scrolls into view. The whole cell, name included, is a block's touch target. Hold and drag to move; an orange line shows where the block lands.
- **Block editor**: slides up from the bottom (in from the right on a landscape phone). Header tinted with the block colour, with its category, name, ⋮, power button, close. Parameters as cells: name, value, knob in the block colour. While a knob is dragged the header shows its name and value large (the finger covers the cell). On/off cells carry a small switch whose thumb side shows the state. A long editor gets a grab-able scroll bar on its right, because the cells take vertical drags. File parameters (NAM model, IR) as a wide cell with Change.
- **Amp-head face**: NAM blocks are drawn as a small amp head (outline cabinet, a control strip with four knobs, a grille) in the amp colour, so the amp stands out in the chain.
- **Value panel**: a knob held (or its value tapped) opens full screen: name and block in the header, the value at 56 sp, the range, a slider across the screen, Less and More, Type a value, Reset to the default.
- **Choice buttons**: filters, sizes and setlists in a row, the same square-cornered (4 dp) buttons as the Tones groups: raised grey, filled accent when picked. Only for picking, never as decoration or status.
- **Gig switches**: big tiles; on = filled with the block colour and dark text. After the Quad Cortex's Gig View: an
  effect's tile has its icon in a small black frame in its colour, struck through while it is off; a scene's tile
  has its letter large in the top corner.
- **Back to the last preset**: for 8 s after a preset change, a raised button "Back to <name>" under the preset name
  (Board and Gig), one tap to undo a wrong press.
- **Navigation**: Board, Gig, Play, Presets, Settings in the bottom bar (a rail on tablets). Play holds the things you
  play with (Band, Looper, Play along, Tone match) as big tiles: icon, name and what it is doing now; a tile lights in
  the accent while it runs. Tones shares the Presets tab: both titles read "Presets  Tones", the other one dim and a
  tap away. A page opened from a tab keeps that tab lit.
- **Sheets** for choosing (effects, files, tempo, pedal status); **pages** with a back arrow for settings.
- **Dialogs** only to confirm something destructive or to ask for a value.

## Motion and feedback

Every switch, tile and button sinks a little under the finger (to 95 %) and springs back when it lets go: a spring
(damping 0.5), as Material 3 Expressive asks for physical feedback, never a timed curve. The band's and looper's pads
ease between colours (180 ms). The tuner's needle is spring-damped like a meter's; the strobe's bands drift with the
cents and stand still in tune. Predictive Back on every page: while the thumb swipes back, the page shrinks to 90 %
and follows it with rounded corners, so you see where you'd land. Panels slide (150–250 ms, standard easing). Screens fade into each other (140 ms); the quick tour's pages slide a
little in the direction you go. No bounce, no stagger. Haptics on knob default and
ends, resets, long-press, scene/stomp/preset switches and tap tempo. Tap tempo counts the touch, not the
release. Scrolling a block into view takes 220 ms.

## Touch

Targets 48 dp or more (blocks at small zooms count their name as part of the target). Every gesture is a
shortcut for something visible: long-press menus are also under ⋮, pinch and double-tap also have "Fit".
Controls never fight the scroller they sit in: knob cells own vertical drags, so long panels get a scroll
bar to grab. See the touch pass in [docs/UX-AUDIT.md](docs/UX-AUDIT.md).
