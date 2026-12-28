Positional audio engine 0.1.3.

A licensing release. The add-on does exactly what 0.1.2 does; nothing about
the engine, the demo or the audio check has changed.

## What changed

- The licence is now split by file, which is what the add-on store review
  asked for. The part that talks to NVDA, meaning the plugin, the demo game,
  the audio check and the help file, is under the GNU General Public License,
  version 2 or later. NVDA is GPL 2 or later and an add-on is a derived work
  of it, so that part has to be.
- The engine, `engine.py` and `sounds.py`, stays under the MIT licence. It
  imports nothing from NVDA, and anyone can still take those two files and use
  them under MIT alone.
- `LICENSE` now states which files are under which licence and carries the
  text of both. `LICENSE-MIT` is the MIT text on its own. Every source file
  names its licence on its second line as an SPDX identifier, so there is
  nothing to guess.
- The package carries `doc/en/LICENSE.txt`, written there by the build, so an
  installed add-on has its terms without going back to the repository.
- OpenAL Soft 1.24.3 is still bundled unmodified under LGPL 2 or later, and
  the notices for it and for pffft are unchanged in `NOTICE.md`.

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

## Requirements

NVDA 2026.1 or later. Headphones for the front, back and height cues. NVDA's
sound split should be off; the add-on warns when it is on.

## Verifying it yourself

`python3 tests/validate_bundle.py <the .nvda-addon>` runs NVDA's own bundle
and manifest validation on the file, and `python3 tests/test_licence.py`
checks that every source file's licence matches `LICENSE`. The repository's
tests also render real audio through OpenAL Soft and measure it: front and
back differ in signal shape by 0.55 with HRTF on and 0.0000 with it off, and a
side sound reaches one ear 703 microseconds early.
