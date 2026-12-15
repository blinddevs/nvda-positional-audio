# Third-party notices

## OpenAL Soft

Files: `addon/lib/win64/soft_oal.dll`, `addon/lib/win32/soft_oal.dll`

- Version: 1.24.3, released 2025-03-30
- Upstream: https://openal-soft.org/ , https://github.com/kcat/openal-soft
- Licence: GNU Lesser General Public License, version 2 or later
  (`addon/lib/COPYING.openal-soft.txt`)
- State: unmodified, byte for byte as published in
  `openal-soft-1.24.3-bin.zip`
- SHA-256:
  - win64/soft_oal.dll: `4f7f49003562e1056fd0f25274d021d94e9eaceb9b0c5eba9c3df5123e4e355d`
  - win32/soft_oal.dll: `1b94dfada7c78a14a58106f75e8876c84c85881fd7a83941ce7e9033f3109adf`
- Upstream readme shipped alongside: `addon/lib/README.openal-soft.txt`

The add-on loads this library at runtime with `ctypes`, by absolute path, and
does not modify it. The add-on's own source is MIT licensed. Anyone
redistributing the add-on must keep the licence text and the source
availability above with the DLL.

The default HRTF dataset compiled into that DLL is derived from the SADIE II
database and is provided upstream under the Apache 2.0 licence.

## pffft

OpenAL Soft's FFT implementation, also inside the DLL. Licence text:
`addon/lib/LICENSE-pffft.txt`.
