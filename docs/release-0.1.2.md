Positional audio engine 0.1.2.

Same engine as 0.1.1, with one fix that matters on machines where HRTF is not
available.

## What changed

- If the engine is running without HRTF, the add-on now says so before opening
  the demo or the audio check, instead of leaving a user with a demo they
  cannot solve. Without HRTF the engine still pans and attenuates, but there
  is no front, back or height.
- The bundled Windows library carries its HRTF dataset internally, so nothing
  external is needed for this on Windows; the warning is for the cases where
  something else disables it, such as an `alsoft.ini` that turns HRTF off.

## What it does

NVDA's own sound output can pan a sound left or right. This add-on gives a
sound a position in space: left or right, in front or behind, above or below,
near or far, rendered with HRTF so it is heard over ordinary headphones the
way it would be heard in a room. Any other add-on can call it, so real-time
action games inside NVDA become possible.

- **Engine** for add-on authors: `docs/tutorial.txt` in the source, plus a
  complete one-file example in `examples/positionalExample`.
- **Demo game**, NVDA+alt+p: a drone circles you at varying height. Turn with
  the left and right arrows, aim up and down, press space when it sounds
  straight ahead.
- **Audio check**, NVDA+alt+shift+p: a sound circles you, then goes over your
  head and under your feet.
- **OpenAL Soft 1.24.3**, bundled unmodified for Win64 and loaded at runtime.
  LGPL 2 or later; see NOTICE.md in the source.

## Requirements

NVDA 2026.1 or later. Headphones for the front, back and height cues. NVDA's
sound split should be off; the add-on warns when it is on.

## Verifying it yourself

`python3 tests/validate_bundle.py <the .nvda-addon>` runs NVDA's own bundle
and manifest validation on the file. The repository's tests also render real
audio through OpenAL Soft and measure it: front and back differ in signal
shape by 0.55 with HRTF on and 0.0000 with it off, and a side sound reaches
one ear 703 microseconds early.
