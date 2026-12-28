# Add-on Store submission, version 0.1.3

The exact material for submitting version 0.1.3 to the NVDA Add-on Store.

History. 0.1.2 was submitted on 18 December 2026 as issue 13968 in
`nvaccess/addon-datastore`, which opened pull request 13970. The reviewer,
josephsl, asked two things: testing on Windows with NVDA installed (done and
reported on 25 December), and whether the part of the add-on that calls NVDA
is GPL 2 or later, because an add-on is a derived work of NVDA. 0.1.3 is the
answer to the second question: same behaviour, licence split by file, engine
still MIT. It is a new version, so it goes through the form again rather than
changing the bytes behind the 0.1.2 release.

## How submission works now

NV Access does not take a pull request any more. The route is the
"Add-on registration" issue form in the `nvaccess/addon-datastore` repository:

    https://github.com/nvaccess/addon-datastore/issues/new?template=registerAddon.yml

The form asks for six things. A bot then downloads the add-on from the given
URL, reads its manifest, generates the JSON metadata file
(`addons/positionalAudio/0.1.3.json`), runs VirusTotal on the package, and
opens the pull request itself. Everything else in the JSON comes from the
manifest, so the manifest has to be right, which is why the bundle is checked
with NVDA's own `addonHandler.AddonBundle` before release.

First submission of a new add-on ID also needs a human approval from NV Access
to add the publisher to the approved submitters list. That can take up to two
weeks.

## The six form answers

Download URL
: `https://github.com/blinddevs/nvda-positional-audio/releases/download/v0.1.3/positionalAudio-0.1.3.nvda-addon`

Source URL
: `https://github.com/blinddevs/nvda-positional-audio`

Publisher
: `Arvin`

Channel
: `dev`

License Name
: `GPL v2 or later`

License URL
: `https://github.com/blinddevs/nvda-positional-audio/blob/main/LICENSE`

## Why the channel is dev

The submission guide says that if `lastTestedNVDAVersion` refers to an NVDA
API version that is not finalised, the channel must be `beta` or `dev`.
`transform/nvdaAPIVersions.json` lists NVDA 2026.3 as `"experimental": true`,
and the manifest's `lastTestedNVDAVersion` is 2026.3.0, which is the version
the add-on was actually tested against. So `dev` it is, and the 0.1.2
submission used `dev` for the same reason. The add-on can move to `stable`
in a later version once it has been tested against a released NVDA API
version, such as 2026.2, and the manifest says so.

## The licence answer, in one paragraph

The add-on is licensed file by file. The files that import NVDA and register
scripts with it, which are `__init__.py`, `demo.py` and `check.py`, plus the
help file and the manifest, are GPL 2 or later. The engine, `engine.py` and
`sounds.py`, imports nothing from NVDA and stays MIT, so it can be reused by
another add-on under MIT alone; MIT is compatible with the GPL, so it can
travel inside a GPL package. OpenAL Soft is bundled unmodified under LGPL 2 or
later and is loaded at runtime, so it remains a separate, replaceable
component. `LICENSE` states all of this and carries the text of the GPL;
`LICENSE-MIT` carries the MIT text; every source file names its licence on its
second line. The package itself contains `doc/en/LICENSE.txt`.

`tests/test_licence.py` enforces the split: it fails if a Python file has no
licence identifier, if an NVDA-facing file is not GPL, or if an engine file
starts importing NVDA.

## The JSON the bot should generate

`docs/store/positionalAudio-0.1.3.json` is that file, written out in advance
and checked against `addon-datastore`'s own `addonVersion_schema.json` with
jsonschema. It is a prediction of what the bot will produce, kept so the
values can be reviewed before anything is sent.

The values that matter:

- `addonId` `positionalAudio`, matching the manifest name.
- `displayName` `Positional audio engine`, matching the manifest summary.
- `homepage` matching the manifest url.
- `minNVDAVersion` 2026.1.0 and `lastTestedVersion` 2026.3.0, both matching the
  manifest and both present in the datastore's `nvdaAPIVersions.json`.
- `URL` pinned to the release tag, so it always serves the same bytes.
- `sha256` of that exact file, `41A85531...41A9E7`, checked against the built
  file after release.
- `license` `GPL v2 or later`, with the LGPL OpenAL Soft component recorded in
  `NOTICE.md` in the source and named in the release notes. `GPL v2` is the
  form's own default; `or later` is what the source files say, so the label
  says the same.

## Open decisions before submitting

1. VirusTotal. The package contains a third-party DLL, which raises the chance
   of a heuristic flag. A flag is not a rejection: NV Access reviews it, and
   the file is the unmodified OpenAL Soft release with a published sha256 in
   `NOTICE.md`.

## After submitting

The bot's pull request runs validation and, if it passes, merges and the
add-on appears in the store. Validation failures are commented on the issue,
and fixing them means resubmitting the form.

The 0.1.2 submission (issue 13968, pull request 13970) still needs closing,
since 0.1.3 replaces it.
