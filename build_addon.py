# -*- coding: utf-8 -*-
"""Zip addon/ into an installable .nvda-addon.

    python3 build_addon.py

An NVDA add-on package is a plain zip with manifest.ini at the root, so the
contents of addon/ go in, not the folder itself.
"""

import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "addon")
DIST = os.path.join(HERE, "dist")
SKIP_DIRS = {"__pycache__", ".mypy_cache"}
SKIP_SUFFIX = (".pyc", ".pyo")


def version():
	with open(os.path.join(ADDON, "manifest.ini"), encoding="utf-8") as f:
		text = f.read()
	match = re.search(r"^version\s*=\s*(\S+)", text, re.MULTILINE)
	return match.group(1) if match else "0.0.0"


def build():
	if not os.path.isdir(ADDON):
		raise SystemExit("no addon directory at %s" % ADDON)
	os.makedirs(DIST, exist_ok=True)
	target = os.path.join(DIST, "positionalAudio-%s.nvda-addon" % version())
	files = 0
	with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
		for root, dirs, names in os.walk(ADDON):
			dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
			for name in names:
				if name.endswith(SKIP_SUFFIX):
					continue
				full = os.path.join(root, name)
				relative = os.path.relpath(full, ADDON).replace(os.sep, "/")
				archive.write(full, relative)
				files += 1
	print("%s (%d files, %.1f MB)" % (
		target, files, os.path.getsize(target) / 1e6))
	return target


if __name__ == "__main__":
	sys.exit(0 if build() else 1)
