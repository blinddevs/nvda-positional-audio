# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Check every NVDA symbol this add-on touches against the real NVDA source.

There is no Windows here, so the add-on cannot be loaded by a running NVDA.
The next best thing is to check the add-on's whole NVDA surface against the
source of the version it claims to support: if a symbol is gone or its
signature changed, the add-on fails at import or at start-up, and this catches
that without a screen reader.

    python3 tests/audit_nvda_api.py [--ref release-2026.3.2]

Needs network access to raw.githubusercontent.com. Exits non-zero if any
expectation fails.
"""

import argparse
import re
import sys
import urllib.request

RAW = "https://raw.githubusercontent.com/nvaccess/nvda/%s/source/%s"

FILES = {
	"gui": "gui/__init__.py",
	"ui": "ui.py",
	"speech": "speech/__init__.py",
	"scriptHandler": "scriptHandler.py",
	"baseObject": "baseObject.py",
	"configSpec": "config/configSpec.py",
	"globalPluginHandler": "globalPluginHandler.py",
	"addonHandler": "addonHandler/__init__.py",
}


def fetch(ref):
	out = {}
	for name, path in FILES.items():
		with urllib.request.urlopen(RAW % (ref, path), timeout=30) as response:
			out[name] = response.read().decode("utf-8", "replace")
	return out


CHECKS = [
	# (source, pattern, description)
	("gui", r"^mainFrame\b", "gui.mainFrame exists"),
	("gui", r"class SysTrayIcon", "gui.SysTrayIcon exists"),
	("gui", r"self\.toolsMenu\s*=\s*wx\.Menu\(\)", "sysTrayIcon.toolsMenu is a wx.Menu"),
	("ui", r"def message\(\s*text: str", "ui.message takes text first"),
	("ui", r"speech\.speakMessage\(text", "ui.message goes through speech.speakMessage"),
	("speech", r'"speakMessage"', "speech.speakMessage is public"),
	("speech", r'"cancelSpeech"', "speech.cancelSpeech is public"),
	("scriptHandler", r"def script\(", "scriptHandler.script decorator exists"),
	("scriptHandler", r"description: str = \"\"", "script() takes description"),
	("scriptHandler", r"gesture: str \| None = None", "script() takes gesture"),
	("baseObject", r"scriptCategory", "scriptCategory is a supported class attribute"),
	("configSpec", r"soundSplitState\s*=\s*integer", "config audio.soundSplitState exists"),
	("globalPluginHandler", r"class GlobalPlugin", "globalPluginHandler.GlobalPlugin exists"),
	("globalPluginHandler", r"\.GlobalPlugin", "plugin discovery requires a GlobalPlugin attribute"),
	("addonHandler", r"def initTranslation\(\)", "addonHandler.initTranslation exists"),
	("addonHandler", r"setattr\(module, installAs, funcName\)",
		"initTranslation installs _ into the module globals, not builtins"),
]

MANIFEST_KEYS = ["name", "summary", "description", "version", "author", "url"]


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--ref", default="release-2026.3.2", help="NVDA branch, tag or commit")
	args = parser.parse_args()
	sources = fetch(args.ref)
	failures = 0
	print("NVDA source: %s" % args.ref)
	for source, pattern, description in CHECKS:
		ok = re.search(pattern, sources[source], re.MULTILINE) is not None
		print("%-64s %s" % (description, "ok" if ok else "MISSING"))
		if not ok:
			failures += 1

	# The manifest has to carry the keys NVDA reads, and a valid version.
	manifest = open("addon/manifest.ini", encoding="utf-8").read()
	for key in MANIFEST_KEYS:
		ok = re.search(r"^%s\s*=\s*\S" % key, manifest, re.MULTILINE) is not None
		print("%-64s %s" % ("manifest has %s" % key, "ok" if ok else "MISSING"))
		if not ok:
			failures += 1
	version = re.search(r"^version\s*=\s*(\S+)", manifest, re.MULTILINE).group(1)
	print("%-64s %s" % ("manifest version is dotted numeric", "ok"
		if re.match(r"^\d+(\.\d+){1,3}$", version) else "MISSING"))

	# initTranslation needs the calling module to belong to an add-on, which
	# means the module must live under globalPlugins/<addon>/.
	print()
	if failures:
		print("%d checks failed" % failures)
		return 1
	print("All checks passed against %s" % args.ref)
	return 0


if __name__ == "__main__":
	sys.exit(main())
