# Third-party notices

## How this add-on is licensed

The add-on is dual licensed, file by file. `LICENSE` is the full statement,
and every source file names its licence on its second line as an SPDX
identifier.

- **GPL 2 or later** (`GPL-2.0-or-later`) for the part that talks to NVDA:
  `addon/globalPlugins/positionalAudio/__init__.py`, `demo.py`, `check.py`,
  `addon/manifest.ini`, `addon/doc/en/readme.html`, and the example add-on's
  plugin file. NVDA is GPL 2 or later and an add-on is a derived work of it,
  so this part has to be GPL 2 or later.
- **MIT** for the engine, which does not import NVDA at all:
  `addon/globalPlugins/positionalAudio/engine.py` and `sounds.py`. The text is
  in `LICENSE-MIT`. These two files stay usable under MIT on their own.

MIT is compatible with the GPL, so MIT code may be shipped inside a GPL work:
the package as a whole is distributed under GPL 2 or later, and the engine
files remain available under MIT from the source repository.

The components below are not ours to relicense and keep their own terms.

## OpenAL Soft

Files: `addon/lib/win64/soft_oal.dll`

- Version: 1.24.3, released 2025-03-30
- Upstream: https://openal-soft.org/ , https://github.com/kcat/openal-soft
- Licence: GNU Lesser General Public License, version 2 or later
  (`addon/lib/COPYING.openal-soft.txt`)
- State: unmodified, byte for byte as published in
  `openal-soft-1.24.3-bin.zip`
- SHA-256:
  - win64/soft_oal.dll: `4f7f49003562e1056fd0f25274d021d94e9eaceb9b0c5eba9c3df5123e4e355d`
- Upstream readme shipped alongside: `addon/lib/README.openal-soft.txt`

The add-on loads this library at runtime with `ctypes`, by absolute path, and
does not modify it. The LGPL library is therefore a separate component that a
user can replace. Anyone redistributing the add-on must keep the licence text
and the source availability above with the DLL.

The default HRTF dataset compiled into that DLL is derived from the SADIE II
database and is provided upstream under the Apache 2.0 licence.

## pffft

OpenAL Soft's FFT implementation, also inside the DLL. Licence text:
`addon/lib/LICENSE-pffft.txt`.
