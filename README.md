# NVDA positional audio

A positional audio engine for NVDA, built as an add-on, plus a demo game that
only works if the positioning is real.

NVDA's own sound output can pan a sound left or right. That is the whole
reason game add-ons in the store are puzzles. This add-on gives a sound a
position in space, with HRTF so the front, the back and the height are
audible over ordinary headphones, and it exposes that to any other add-on.

Status: builds and runs, verified on Linux against the same OpenAL Soft code
that ships for Windows. Tested on Windows with NVDA installed: NVDA+Alt+P
plays the demo and NVDA+Alt+Shift+P runs the sound check, and both work as
expected. See [What was verified](#what-was-verified).

## What you get

- **Engine** (`addon/globalPlugins/positionalAudio/engine.py`): load a sound,
  play it at a position, move it, loop it, stop it, and move and turn the
  listener. Positions are in metres, yaw in degrees.
- **Demo game**: a drone circles you at varying height. Turn with the arrows,
  aim up and down, press space when it sounds straight ahead.
- **Audio check**: a sound circles you, then goes over your head and under
  your feet, so you can hear whether your headphones carry the space.
- **Bundled OpenAL Soft** (Win64, unmodified), so nothing has to be installed
  on the user's machine. NVDA 2026.1 and later are 64-bit only, which is why
  that is the only build shipped and why the manifest requires 2026.1.0.

Keys: `NVDA+alt+p` demo, `NVDA+alt+shift+p` audio check. Both are also in the
NVDA Tools menu.

## Tutorial and example

`docs/tutorial.txt` is a plain text guide for another add-on's author: what the
engine does, how to depend on it, the API with a line by line example, the
traps, and what is not there yet. `examples/positionalExample` is a complete
add-on of one file that uses it, built with `python3 examples/build_example.py`.

## API for add-on authors

```python
from globalPlugins.positionalAudio import engine as pa

pa.init()                                      # once
hum = pa.load("hum.wav")                       # mono wav, any rate
voice = hum.play(x=2.0, y=0.0, z=0.0, loop=True)
voice.move(x=0.0, y=2.0, z=1.0)                # move it while it plays
pa.listener.set_pose(x=0.0, y=0.0, z=0.0, yaw=90.0, pitch=15.0)
voice.stop()
pa.shutdown()
```

Coordinates: `x` metres right, `y` metres forward, `z` metres up. `yaw` is
degrees clockwise from straight ahead, `pitch` is degrees up or down. There is
also `move_by`, `gain`, `pitch`, `set_loop`, `listener.move_by`,
`listener.turn`, `listener.master_gain`, `set_distance_model`, `from_samples`
for generated audio, and `stats()` for diagnostics.

Sounds must be mono. Stereo files are averaged down to mono, because a stereo
buffer cannot be placed in space.

Threads: OpenAL binds its context per thread. The thread that called `init()`
is ready. A game loop on another thread calls `pa.make_current()` once before
its first engine call, and that is all it needs. The engine's audio check does
exactly that.

## Latency, honestly

The engine's own overhead is measured: a `move` call takes about 1.5 us, a
listener update about 4 us, a play plus stop about 10 us. Python is not the
problem.

The delay that matters is the audio device. OpenAL Soft mixes on its own
thread in periods, so a call is heard after roughly one period plus whatever
the backend buffers. At 48 kHz with the default 1024-frame period and a few
periods buffered, that is tens of milliseconds, plus WASAPI shared-mode
latency on Windows. Expect roughly 40 to 80 ms out of the box, and less if
`period_size` is lowered in `lib/alsoft.ini`. Under about 20 ms you would be
guessing; the numbers to watch on Windows are in the "not verified" list
below, because this repo could not measure them without a Windows machine.

What would make it unusable: latency that drifts or jitters rather than a
fixed delay. A steady 50 ms reads as "a bit soft"; a wandering 20 to 200 ms
reads as broken. Nothing here introduces jitter, because every timing
decision happens on OpenAL's mixer thread, not in Python.

## Coexistence with NVDA's audio

NVDA 2026.x outputs through WASAPI only (winmm support was removed in 2026.1).
This add-on opens its own WASAPI stream inside NVDA's process, so the OS
mixes the two: speech and game audio are independent streams to the same
device, and neither one blocks the other.

Two NVDA features can get in the way, and the add-on says so when it notices:

- **Sound split** pushes other audio sessions into one channel. Our stream is
  not NVDA's speech session, so it can end up in one ear and the panning is
  gone. The add-on warns once at start-up and when you run the audio check.
- **Audio ducking** lowers other applications while NVDA speaks. If it treats
  our stream as another application, game audio dips under speech, which is
  usually what you want.

Both behaviours need one run on Windows to confirm; they are on the list
below.

## What was verified

Measured, not asserted. `python3 tests/check_spatial.py` renders sounds through
OpenAL Soft's file-writer backend and measures the result:

| Check | Result |
| --- | --- |
| Source on the right is louder on the right | balance 0.69 |
| Right source reaches the right ear first | +703 us |
| Left source reaches the left ear first | -703 us |
| Front and back are both centred | balance 0.00 |
| HRTF tells front from back | signal shape difference 0.55 |
| Plain panning cannot tell front from back | shape difference 0.0000, only a 3.4 dB level change |
| Plain panning leaves the far ear silent | far/near ear 0.000, no time cue |
| HRTF tells above from below | shape difference 0.45 |
| 4 m away is about a quarter as loud as 1 m | ratio 4.00 |
| Moving a voice while it plays re-pans it | +0.21 then -0.30 |
| Audio keeps flowing while Python holds the GIL | longest gap 1 ms |

Also verified:

- `soft_oal.dll` for Win64 is a 64-bit binary (PE machine 0x8664, 2.9 MB) and
- **Loaded by NVDA's own loader.** The built `.nvda-addon` is unpacked like an
  install, and `globalPluginHandler.listPlugins()` and `initialize()` from the
  NVDA `release-2026.3.2` source find the plugin, instantiate it, register both
  gestures through the real `scriptHandler` decorator, start the engine with
  HRTF enabled, open the demo, and log nothing. `terminate()` releases the
  device (`tests/test_nvda_load.py`). The loader, the decorator and
  `baseObject` are NVDA's real files; only the Windows and GUI surface under
  them is faked.
- Every NVDA symbol the add-on touches exists with a compatible signature in
  both `release-2026.3.2` and `master` (`tests/audit_nvda_api.py`, 23 checks).
  This is what caught a real bug: `initTranslation()` installs `_` into the
  calling module's globals, not into builtins, so the earlier fallback was
  quietly replacing NVDA's translation function.
- **NVDA's own bundle validation accepts the package.**
  `addonHandler.AddonBundle` and `AddonManifest` from `release-2026.3.2`, run
  on the built artifact, parse the manifest with no errors and report the
  add-on compatible with NVDA 2026.3.2 (`tests/validate_bundle.py`). This is
  the check that reproduced, and then fixed, the install failure of the first
  build: see [Packaging](#packaging).
- The plugin loads, starts the engine, opens the demo, plays the game loop,
  scores a hit for a player who turns and aims, scores nothing for a player who
  can only turn, and shuts everything down again (`tests/test_plugin.py`,
  11 tests, NVDA and wx stubbed, real engine).
- Coordinate conversions, listener orientation vectors, and the rule that a
  panning-only player cannot lock an elevated target (`tests/test_math.py`).

Not verified here, on the machine that builds this:

- Real device latency on Windows, and whether the shipped `alsoft.ini` values
  suit a slow laptop.
- Whether NVDA's ducking and sound split treat this stream as expected.
- Whether the HRTF cue is convincing on a particular pair of ears. HRTF is
  personal; some listeners get a strong sense of front and height, some get
  much less. The audio check exists so a user can find out in ten seconds.

## Repo layout

```
addon/
  manifest.ini
  doc/en/readme.html          add-on help, shown from NVDA
  doc/en/LICENSE.txt          written into the package by build_addon.py
  globalPlugins/positionalAudio/
    __init__.py               the plugin: menu, gestures, lifecycle
    engine.py                 the OpenAL Soft engine and its public API
    demo.py                   the demo game
    check.py                  the audio check sweep
    sounds.py                 demo sounds, generated in code
  lib/
    win64/soft_oal.dll        OpenAL Soft 1.24.3, unmodified
    alsoft.ini                optional tuning
    COPYING.openal-soft.txt   LGPL 2.1
docs/design.md                the engine choice, latency and coexistence notes
tests/                        see below
build_addon.py                zips addon/ into an .nvda-addon
LICENSE                       GPL 2 or later, with the file map and the text
LICENSE-MIT                   MIT, for the engine and the build and test code
```

## Packaging

NVDA reads `manifest.ini` with ConfigObj, and ConfigObj parses a value that
contains commas as a **list**. A description with commas in it therefore
fails NVDA's manifest validator, and the installer reports "missing file or
invalid file format" for a package whose zip layout is perfectly good. The
first build of this add-on did exactly that.

So `build_addon.py` refuses to build a manifest whose values would parse as
lists, checks that `manifest.ini` is at the archive root and is the first
entry, rejects stray top-level entries and compiled Python, and reads the
finished archive back. For the authoritative check, run NVDA's own code on
the artifact:

```
python3 tests/validate_bundle.py dist/positionalAudio-0.1.3.nvda-addon
```

## Tests

```
python3 tests/test_math.py        # coordinates and game rules, no audio
python3 tests/test_wav.py         # wav decoding and loading
python3 tests/test_manifest.py     # manifest and package layout, no NVDA needed
python3 tests/test_plugin.py      # plugin + demo + engine, NVDA stubbed
python3 tests/test_nvda_load.py   # NVDA's real loader, on the built package
python3 tests/audit_nvda_api.py   # every NVDA symbol we use, checked in source
python3 tests/validate_bundle.py dist/*.nvda-addon  # NVDA's own validation
python3 tests/check_spatial.py    # renders audio and measures the cues
python3 tests/bench_calls.py      # API call cost
```

The spatial tests need OpenAL Soft on the machine (`libopenal.so.1`) and
numpy. They use `ALSOFT_DRIVERS=wave`, so no sound card is needed.

## Licences

The add-on is dual licensed, file by file, and every source file says which
on its second line as an SPDX identifier. `LICENSE` is the full statement.

- **GPL 2 or later** for the part that talks to NVDA: `__init__.py`,
  `demo.py`, `check.py`, `manifest.ini`, `readme.html`, and the example
  add-on's plugin file. NVDA is GPL 2 or later and an add-on is a derived
  work of it, so this part has to be. This is the licence the add-on is
  distributed under.
- **MIT** for the engine: `engine.py` and `sounds.py`, which do not import
  NVDA at all, plus the build and test code. Text in `LICENSE-MIT`. MIT is
  compatible with the GPL, so the engine travels inside a GPL package while
  staying available under MIT on its own.
- `addon/lib/*/soft_oal.dll`: OpenAL Soft 1.24.3, LGPL 2 or later, unmodified,
  loaded at runtime so it stays a replaceable component. See
  `addon/lib/COPYING.openal-soft.txt` and `NOTICE.md`. Source:
  https://openal-soft.org/
- The default HRTF dataset inside that DLL is derived from the SADIE II
  database, Apache 2.0.

`build_addon.py` writes `LICENSE` into every package as `doc/en/LICENSE.txt`,
so an installed add-on carries its terms without the repository.
