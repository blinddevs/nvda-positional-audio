# Add-on Store submission, prepared but not submitted

This is the exact material for submitting version 0.1.2 to the NVDA Add-on
Store, prepared on 18 December 2026. Nothing here has been sent to NV Access.

Version 0.1.1 is the build Arvin installed and tested. 0.1.2 adds one message:
the add-on now says so when the engine is running without HRTF, because in
that state the demo cannot be solved and a user would blame the add-on. The
engine itself is unchanged.

## How submission works now

NV Access does not take a pull request any more. The route is the
"Add-on registration" issue form in the `nvaccess/addon-datastore` repository:

    https://github.com/nvaccess/addon-datastore/issues/new?template=registerAddon.yml

The form asks for six things. A bot then downloads the add-on from the given
URL, reads its manifest, generates the JSON metadata file
(`addons/positionalAudio/0.1.2.json`), runs VirusTotal on the package, and
opens the pull request itself. Everything else in the JSON comes from the
manifest, so the manifest has to be right, which is why the bundle is checked
with NVDA's own `addonHandler.AddonBundle` before release.

First submission of a new add-on ID also needs a human approval from NV Access
to add the publisher to the approved submitters list. That can take up to two
weeks.

## The six form answers

Download URL
: `https://github.com/blinddevs/nvda-positional-audio/releases/download/v0.1.2/positionalAudio-0.1.2.nvda-addon`

Source URL
: `https://github.com/blinddevs/nvda-positional-audio`

Publisher
: `Arvin`

Channel
: `stable`

License Name
: `MIT`

License URL
: `https://github.com/blinddevs/nvda-positional-audio/blob/main/LICENSE`

## The JSON the bot should generate

`docs/store/positionalAudio-0.1.2.json` is that file, written out in advance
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
- `sha256` of that exact file, `B4F8C884...45AB`, checked against the built
  file after release.
- `license` MIT, with the LGPL OpenAL Soft component recorded in `NOTICE.md`
  in the source and named in the release notes.

## Open decisions before submitting

1. Licence label. The add-on's own code is MIT; it bundles OpenAL Soft under
   LGPL 2 or later. `MIT` is the honest label for the add-on's code and the
   component is documented in the source. The alternative is a compound label
   such as `MIT with LGPL 2.1 component`, which no other add-on in the store
   uses as far as this repository checked.
2. Publisher. `Arvin` is the manifest author. It could be `Arvin (blinddevs)`
   if the org should be named.
3. VirusTotal. The package contains a third-party DLL, which raises the chance
   of a heuristic flag. A flag is not a rejection: NV Access reviews it, and
   the file is the unmodified OpenAL Soft release with a published sha256 in
   `NOTICE.md`.

## After submitting

The bot's pull request runs validation and, if it passes, merges and the
add-on appears in the store. Validation failures are commented on the issue,
and fixing them means resubmitting the form.
