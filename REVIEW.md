# Four reviews of the app

Done against real screens from the phone (Pixel 7 Pro) and tablet (Pixel Tablet)
emulators, not mockups. Later changes (lanes, Tones, zoom) were checked with scripts/chain-test and
on the owner's phone. Each review ends with what was fixed and what is still open
(also tracked in TODO.md).

## 1. Working guitarist

**What I want on a board:** one glance tells me the preset, the scene and whether I'm
about to feed back. Tuner one tap away, always. Tap tempo that delay trails follow.
Scenes that switch without a gap. Big targets I can hit with a pick in my hand. A backing
track from my tablet with its own level. And the board never surprises me mid-song.

**Verdict:** the bones are right: the chain reads left to right like a real board, the
gig view is big and calm, the amp is a real NAM capture. Before this round it lacked the
two things I'd use every night: a tuner and tap tempo.

Fixed this round:
- Tuner: full-screen, 120 sp note, ±50 cent bar, green inside ±3 cents, input meter with
  clip warning, 432/440/442/444 Hz reference. Under 0.5 cent error in tests on the guitar range.
- Tap tempo on the Board header and in the Gig view. Hold it to type a BPM. Tempo-synced delays follow.
- Backing track: Bluetooth audio from the phone or tablet into the pedal, with volume and pan in Gig view.
- Switching presets with unsaved edits asks first (never in Gig view, where speed wins).

Still open: looper, setlists ordered per gig, delay/reverb spillover between presets,
MIDI footswitch learn from the app, per-preset output level.

## 2. UI designer

**Verdict:** a disciplined dark palette, one accent, category colours kept to a 3 dp bar
and an icon. That's the Quad Cortex lesson applied correctly. The type scale is tidy and
numbers use tabular figures. The first real renders still showed layout debt.

Fixed this round:
- Knobs now sit on an even grid (2 to 4 columns by width) instead of bunching left.
- In/Out shown as jack sockets, not radio-button circles.
- Tablet Board: bigger blocks (92 dp), a wider 460 dp editor, and the empty left half now
  holds tempo, tuner and the backing track.
- Tablet Gig: two columns (performance left, utilities right), so stomps are no longer
  squashed by the backing-track panel.
- No more truncated labels ("Center" → "C" on the pan readout).

Still open: an amp-face visual for NAM blocks (capture name large, like a head),
landscape phone layout tuned separately from tablet, custom font for display sizes.

## 3. UX designer

**Verdict:** interactions follow pro-audio conventions (drag knobs vertically, slide sideways for
fine control, double-tap to reset, hold to type) and every change is optimistic and confirmed
by the pedal. The gaps were discoverability and safety.

Fixed this round:
- Bypass is a visible 32 dp on/off target on each block (long-press still works).
- The amp opens in the editor by default, so the phone's lower half is never empty.
- A one-line gesture hint under each block's name teaches the knob controls.
- Undo for knob moves (50 steps, grouped per gesture).
- "Edited" marker on the preset name, and the Save icon turns orange when there's something to save.
- Demo mode to learn the app before the pedal is built.

Still open: drag to reorder blocks (now: move left/right buttons), parallel paths editing,
onboarding for first connection, haptic confirmation on preset change in Gig view.

## 4. Product designer

**Verdict:** it now has an identity: the logo is the app's own knob, so the icon, the controls and
the name tell one story. It feels like a tool rather than a settings app. To be
top-tier it needs signature moments: a beautiful amp block, a tuner people show their
friends, and transitions that feel like hardware.

Fixed this round:
- Logo and adaptive/themed app icon from one mark; wordmark in sentence case.
- Tuner as a signature screen.
- Consistent component set (tiles, pills, panels, row buttons) across all screens.

Still open: motion pass (block selection, scene change), an amp-head visual for NAM
captures, illustrated empty states, store-quality screenshots and a short demo video.
