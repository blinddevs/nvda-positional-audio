# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""The licence has to stay honest as files are added.

The add-on store review asked for GPL 2 or later on the part of the add-on
that talks to NVDA, while the engine stays MIT. That only holds if every file
says which it is. These tests read the files, not a list kept by hand, so a
new file that forgets its licence fails the build.
"""

import os
import sys
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import build_addon

GPL = "GPL-2.0-or-later"
MIT = "MIT"

# The files that import NVDA, and so have to be GPL 2 or later.
NVDA_FACING = [
	"addon/globalPlugins/positionalAudio/__init__.py",
	"addon/globalPlugins/positionalAudio/demo.py",
	"addon/globalPlugins/positionalAudio/check.py",
	"examples/positionalExample/globalPlugins/positionalExample.py",
]

# The engine: no NVDA imports, MIT so other programs can reuse it.
ENGINE = [
	"addon/globalPlugins/positionalAudio/engine.py",
	"addon/globalPlugins/positionalAudio/sounds.py",
]

NVDA_IMPORTS = (
	"addonHandler",
	"globalPluginHandler",
	"scriptHandler",
	"import gui",
	"import ui",
	"import speech",
	"import config",
	"import logHandler",
)


def read(relative):
	with open(os.path.join(ROOT, relative), encoding="utf-8") as f:
		return f.read()


def spdx(text):
	"""The SPDX identifier on the second line, or None."""
	lines = text.splitlines()
	if len(lines) < 2 or not lines[1].startswith("# SPDX-License-Identifier:"):
		return None
	return lines[1].split(":", 1)[1].strip()


def python_files():
	found = []
	for base, dirs, names in os.walk(ROOT):
		dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "dist", ".nvda_src")]
		for name in names:
			if name.endswith(".py"):
				found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
	return sorted(found)


class LicenceTests(unittest.TestCase):
	def test_every_python_file_names_a_licence(self):
		for relative in python_files():
			with self.subTest(file=relative):
				self.assertIn(spdx(read(relative)), (GPL, MIT))

	def test_nvda_facing_files_are_gpl(self):
		for relative in NVDA_FACING:
			with self.subTest(file=relative):
				self.assertEqual(spdx(read(relative)), GPL)

	def test_engine_files_are_mit(self):
		for relative in ENGINE:
			with self.subTest(file=relative):
				self.assertEqual(spdx(read(relative)), MIT)

	def test_engine_does_not_import_nvda(self):
		"""MIT is only honest if the engine really is independent."""
		for relative in ENGINE:
			text = read(relative)
			for symbol in NVDA_IMPORTS:
				with self.subTest(file=relative, symbol=symbol):
					self.assertNotIn(symbol, text)

	def test_nvda_facing_files_do_import_nvda(self):
		"""If one of these stopped using NVDA it could be MIT, and this list
		would be wrong. Catch that here rather than in review."""
		for relative in NVDA_FACING:
			text = read(relative)
			with self.subTest(file=relative):
				self.assertTrue(any(symbol in text for symbol in NVDA_IMPORTS))

	def test_licence_files_exist_and_say_what_they_are(self):
		gpl = read("LICENSE")
		self.assertIn("GNU GENERAL PUBLIC LICENSE", gpl)
		self.assertIn("either version 2 of the License, or (at your option) any later", gpl)
		for relative in NVDA_FACING:
			self.assertIn(relative, gpl)
		mit = read("LICENSE-MIT")
		self.assertIn("MIT License", mit)
		self.assertIn("THE SOFTWARE IS PROVIDED \"AS IS\"", mit)

	def test_notice_names_both_licences_and_the_dll(self):
		notice = read("NOTICE.md")
		self.assertIn("GPL 2 or later", notice)
		self.assertIn("MIT", notice)
		self.assertIn("soft_oal.dll", notice)
		self.assertIn("LGPL", notice)

	def test_package_carries_the_licence(self):
		target = build_addon.build()
		with zipfile.ZipFile(target) as archive:
			self.assertIn(build_addon.PACKAGE_LICENCE, archive.namelist())
			packed = archive.read(build_addon.PACKAGE_LICENCE).decode("utf-8")
		self.assertEqual(packed, read("LICENSE"))


if __name__ == "__main__":
	unittest.main(verbosity=2)
