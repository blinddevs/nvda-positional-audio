# Design notes

Four questions came with this job: which library, what the API looks like,
what the real latency is, and how it coexists with NVDA's own audio. Answers
below, with what was measured and what is still open.

## 1. The engine: OpenAL Soft

The engine has to do four things: pan, distance, elevation, and do it without
Python being able to starve the audio.

**OpenAL Soft** does all of it. It is a software implementation of the OpenAL
3D API: distance attenuation, doppler, directional sources, and HRTF for
binaural output over headphones, with an HRTF dataset derived from the SADIE II
database. It runs its own mixer thread on its own device handle, so once a
sound is started the Python side only sends small commands, and the GIL has
nothing to do with playback. It ships as a single DLL of about 3 MB, with
WASAPI, DirectSound and WinMM backends on Windows and a file-writer backend
that makes it testable without a sound card.

Licence: **LGPL 2 or later**, not GPL. That matters twice:

- The user's rule is MIT over GPL. LGPL is not GPL: it allows a program that
  links to it to keep its own licence, provided the library can be replaced.
  This add-on loads the DLL at runtime by absolute path with `ctypes`, which
  is dynamic linking, and ships the DLL unmodified with its licence text and
  a pointer to the source.
- NVDA is GPL 2, and the add-on development guide asks for third-party code
  with GPL-2-compatible licences. LGPL 2 is compatible, MIT is compatible.

The engine's own code started out all MIT. The add-on store review pointed
out what the development guide implies: an add-on is a derived work of NVDA,
so the part that imports NVDA has to be GPL 2 or later. So the licence is now
split by file. The engine (`engine.py`, `sounds.py`) imports nothing from
NVDA and stays MIT, and anyone may reuse it under MIT alone. The plugin, the
demo, the audio check and the help file are GPL 2 or later. MIT is compatible
with the GPL, so the engine travels inside a GPL package. `LICENSE` states
the split and every source file names its licence on its second line.

What was rejected, and why:

| Option | Licence | Why not |
| --- | --- | --- |
| BASS (sound_lib, used by some NVDA add-ons) | Proprietary freeware | No HRTF in the free tier, 3D needs the paid add-on, not open source |
| FMOD | Proprietary | Licence fee above a revenue threshold, redistribution terms |
| Steam Audio | Apache 2.0 | Does HRTF well, but only processes a stream you mix yourself, so you also need a host audio engine, and the binary is large |
| miniaudio | MIT-0 | Small and MIT, own mixing thread, but no HRTF: panning and attenuation only, which is the problem being solved |
| Our own panner in Python | MIT | Cannot produce interaural time differences or pinna cues without a filter set, and would fight the GIL |
| Windows XAudio2 / DirectSound directly | n/a | No HRTF, and much more code for the same result |

Costs of the choice, stated plainly: the add-on carries a 3 MB DLL, LGPL
obligations apply to redistribution, and the HRTF cue is personal to the
listener.

## 2. The API

Small on purpose. Six verbs: load, play at a position, move it, listener
pose, stop, loop.

```python
from globalPlugins.positionalAudio import engine as pa

pa.init()
step = pa.load("step.wav")
voice = step.play(x=1.5, y=0.0, z=0.0, loop=True, gain=0.8)
voice.move(x=0.0, y=1.5, z=0.0)
voice.gain = 0.5
pa.listener.set_pose(x=0.0, y=0.0, z=0.0, yaw=90.0, pitch=-10.0)
voice.stop()
pa.shutdown()
```

Conventions chosen for a game author rather than for OpenAL:

- metres, `x` right, `y` forward, `z` up;
- `yaw` degrees clockwise from straight ahead, `pitch` degrees up or down.

OpenAL uses right-handed coordinates with `+Y` up and `-Z` forward, so the
engine converts on the way in (`to_al_position`, `orientation_vectors`), and
those two functions are unit-tested.

Voices are pooled (64 by default) so gameplay does not allocate during play.
If the pool runs out the engine raises instead of silently dropping a sound.

One trap worth naming: an OpenAL context is current per thread, so a game loop
on a background thread gets silence until it calls `make_current()` once. The
engine exposes that, the audio check uses it, and a test covers it.

## 3. Latency

Two parts: what the engine costs, and what the device costs.

The engine cost was measured (`tests/bench_calls.py`, 2000 calls each):

| Call | mean | p95 |
| --- | --- | --- |
| `voice.move` | 1.5 us | 1.6 us |
| `listener.set_pose` | 4.0 us | 4.1 us |
| `voice.gain` | 1.3 us | 1.3 us |
| `play` + `stop` | 9.5 us | n/a |

So Python adds microseconds. Everything else is the audio path: OpenAL Soft
buffers in periods, and a sound is heard after the current buffer drains.
At 48 kHz, the default 1024-frame period is 21 ms; with the default few
periods buffered plus WASAPI shared mode, a realistic total is roughly 40 to
80 ms. Lowering `period_size` in `lib/alsoft.ini` trades glitch resistance for
a shorter delay; 256 frames with 2 periods is about as low as a busy machine
will take.

What makes positional audio unusable is not a fixed delay but a wandering one,
and secondarily a delay long enough to break cause and effect: above roughly
150 to 200 ms, a player stops connecting their key press to the sound. A
steady 50 ms is fine for the kind of game this enables.

The Windows figures above are estimates from the buffer sizes, not
measurements. This repo could not measure them without Windows; the number to
get on a real machine is the gap between `play()` and the first audible
sample, and `stats()` plus `openal-info64.exe` from the OpenAL Soft binary
package are the tools for it.

## 4. Coexistence with NVDA's audio

Facts, from NVDA's own sources:

- NVDA 2026.1 and later output through WASAPI only; winmm support and the
  `WinmmWavePlayer` class were removed. NVDA's sounds and speech have their own
  audio session, which is how the system volume mixer can show "NVDA" and
  "NVDA sounds" separately.
- NVDA's sound split works by setting the per-channel volume of *other*
  applications' audio sessions through `IAudioSessionEnumerator`. It is
  explicitly not a mixer: a stereo stream in the "other applications" channel
  keeps only that one channel.

This add-on opens its own WASAPI stream in NVDA's process. Consequences:

- Speech and game audio are separate streams mixed by Windows. Neither blocks
  the other; the engine's mixing thread is independent of NVDA's speech
  thread.
- If sound split is on and treats this stream as "other applications", the
  game audio lands in one ear and the spatialisation is destroyed. The add-on
  reads `config.conf["audio"]["soundSplitState"]` at start-up and warns, and
  the audio check says so too.
- Audio ducking lowers other sessions while NVDA speaks. If this stream counts
  as another session, game audio dips while NVDA talks. That is usually
  desirable.

Unverified, and needing one session on Windows: which session Windows
attributes the stream to, whether ducking applies, and whether sound split
catches it.

## What the demo proves

The demo asks the player to face a drone and fire. It is solvable only with
real positional cues:

- With HRTF on, front and back differ in signal shape by 0.55 and side sounds
  arrive 703 us earlier at one ear.
- With HRTF off, front and back are the same signal shape, differing only by
  3.4 dB of level, and a side sound leaves one ear silent, so there is no
  timing cue at all. A player using panning alone has to guess.
- Height has no panning representation whatsoever; the test
  `test_yaw_only_player_cannot_lock_an_elevated_target` encodes that the game
  cannot be won without aiming up and down.

## Loading inside NVDA

There is no Windows here, so the add-on could not be run by a real NVDA. What
was done instead, in two layers:

1. **NVDA's own loader, on the built package** (`tests/test_nvda_load.py`).
   The `.nvda-addon` is unzipped the way NVDA installs it, its
   `globalPlugins/positionalAudio` folder is put on the `globalPlugins` package
   path the way `addDirsToPythonPackagePath` does, and then NVDA's real
   `globalPluginHandler.py`, `scriptHandler.py`, `baseObject.py` and
   `garbageHandler.py` from `release-2026.3.2` are imported and run. That real
   loader finds the plugin, instantiates it, applies the real `script`
   decorator to both scripts, starts the engine with HRTF enabled, opens the
   demo and logs nothing. Only the Windows and GUI modules underneath are
   faked.
2. **A source audit of every NVDA symbol used** (`tests/audit_nvda_api.py`),
   run against `release-2026.3.2` and `master`: `gui.mainFrame`,
   `sysTrayIcon.toolsMenu`, `ui.message`, `speech.speakMessage`,
   `speech.cancelSpeech`, `scriptHandler.script` and its `description` and
   `gesture` parameters, `scriptCategory`, `config.conf["audio"]
   ["soundSplitState"]`, `globalPluginHandler.GlobalPlugin`,
   `addonHandler.initTranslation`, and the manifest fields NVDA reads.

That audit paid for itself immediately. In current NVDA, `initTranslation()`
installs `_` and the `ngettext` family into the **calling module's globals**,
not into builtins. An earlier version of this add-on read the fallback from
`builtins` and assigned it to `_` afterwards, which would have replaced NVDA's
translation function with a pass-through on every real install. The fallback is
now defined only when `_` is missing, which is the case outside NVDA.

A second finding from doing this against two branches: `master` has moved to
lazy annotations (`baseObject.py` refers to a name defined later in the file),
so it will not import on Python 3.13 the way the release does. Auditing against
the release branch is the meaningful check; `master` is kept as an early
warning.

### The install failure, and what actually caused it

Arvin's NVDA refused the first build with "Failed to open add-on package file
... missing file or invalid file format". Running NVDA's own
`addonHandler.AddonBundle` on the artifact reproduced it, and the manifest
validator gave the reason: `VdtTypeError` on `description`.

That value contained commas. NVDA reads the manifest with ConfigObj, and
ConfigObj parses a comma-separated value as a list of strings, so the `string()`
validator rejected it and `AddonBundle` raised `AddonError("Manifest file has
errors.")`. The zip layout was fine the whole time: `manifest.ini` at the root,
no stray files, no compiled Python. Nothing about the download was wrong either.

The fixes: the description has no commas; `build_addon.py` refuses to build a
manifest whose values would parse as lists, checks the layout, and reads the
finished archive back; `tests/test_manifest.py` covers the comma trap; and
`tests/validate_bundle.py` runs NVDA's real bundle and manifest validation on
the artifact, which now reports no manifest errors and a compatible add-on.

Two changes came with it. `minimumNVDAVersion` went from 2025.1.0 to 2026.1.0,
and the Win32 DLL was dropped: NVDA 2026.1 and later are 64-bit only, so a
32-bit DLL can never be loaded, and claiming 2025.x support was a claim nothing
here tested. The package is now 1.3 MB instead of 2.7 MB.

What this still cannot prove: that NVDA's wx GUI creates the demo window, that
NVDA's audio session mixes with ours on Windows, and that anything is audible.

## Testing approach

`ALSOFT_DRIVERS=wave` makes OpenAL Soft write its output to a wav file instead
of a device, so the real engine, the real mixer and the real HRTF run on a
headless Linux box. The tests then measure the recording: channel balance,
interaural delay by cross-correlation, and spectral shape difference using a
repeating 2048-sample noise stimulus so the measurement is stable rather than
noise-dependent.

The plugin and demo are exercised with NVDA and wx stubbed (`tests/stubs.py`),
which catches import errors, missing API calls and lifecycle mistakes without
a screen reader.

## Sources

- OpenAL Soft, version and licence: https://www.openal-soft.org/
- OpenAL Soft 1.24.3 release: https://github.com/kcat/openal-soft/releases/tag/1.24.3
- NVDA 2026.1 changes (Python 3.13.12, 64-bit, WASAPI only, winmm removed):
  https://download.nvaccess.org/releases/2026.1/documentation/changes.html
- NVDA WASAPI work: https://github.com/nvaccess/nvda/pull/14697
- NVDA sound split: https://github.com/nvaccess/nvda/pull/16071 and the user
  guide at https://download.nvaccess.org/releases/stable/documentation/en/userGuide.html
- NVDA config keys (`soundSplitState`):
  https://github.com/nvaccess/nvda/blob/master/source/config/configSpec.py
- NVDA global plugin loading (a module in `globalPlugins` must expose
  `GlobalPlugin`, which is why the engine lives inside the plugin package):
  https://github.com/nvaccess/nvda/blob/master/source/globalPluginHandler.py
- NVDA developer guide, packaging and licences:
  https://download.nvaccess.org/documentation/developerGuide.html
