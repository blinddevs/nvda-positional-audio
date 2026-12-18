First public release of the positional audio engine for NVDA.

## What it does

NVDA's own sound output can pan a sound left or right. This add-on gives a
sound a position in space: left or right, in front or behind, above or below,
near or far, rendered with HRTF so it is heard over ordinary headphones the
way it would be heard in a room. Any other add-on can call it, so real-time
action games inside NVDA become possible.

## What is in it

- **Engine** for add-on authors: load a mono wav, play it at a point in space,
  move it while it plays, loop it, stop it, and set where the listener is and
  which way they face. Positions are in metres, yaw in degrees.
- **Demo game**, NVDA+alt+p: a drone circles you at varying height. Turn with
  the left and right arrows, aim up and down, press space when it sounds
  straight ahead. It cannot be won with left/right panning alone.
- **Audio check**, NVDA+alt+shift+p: a sound circles you, then goes over your
  head and under your feet, so you can hear whether your headphones carry the
  space.
- **OpenAL Soft 1.24.3**, bundled unmodified for Win64 and loaded at runtime,
  so nothing has to be installed on the user's machine. LGPL 2 or later; see
  NOTICE.md and lib/COPYING.openal-soft.txt in the source.

## Requirements

NVDA 2026.1 or later, which is the first 64-bit release. Headphones for the
front, back and height cues. NVDA's sound split should be off; the add-on
warns when it is on.

## Fixed in this version

The first build was refused by the installer with "missing file or invalid
file format". The cause was the manifest description: it contained commas, and
NVDA reads manifests with ConfigObj, which parses a comma-separated value as a
list, so the manifest validator rejected it. The description no longer has
commas, the build script now refuses to produce a manifest whose values would
parse as lists, and every release is checked with NVDA's own
`addonHandler.AddonBundle` before it is published.

## Verifying it yourself

`python3 tests/validate_bundle.py <the .nvda-addon>` runs NVDA's own bundle and
manifest validation on the file. The repository's test suite also renders real
audio through OpenAL Soft and measures the result: channel balance, interaural
delay, and the spectral difference between front and back, which is 0.55 with
HRTF on and 0.0000 with it off.

Developers: see `docs/tutorial.txt` for how to use the engine from another
add-on, and `examples/positionalExample` for a complete one-file example.
