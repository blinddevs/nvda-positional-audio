# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""The package has to survive NVDA's manifest reader, which is ConfigObj.

The failure that prompted these tests: a manifest description containing
commas is parsed as a *list* of strings, NVDA's validator rejects the
manifest, and the installer reports "missing file or invalid file format" for
a package that looks perfectly fine otherwise.
"""

import os
import sys
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import build_addon


GOOD = """name = positionalAudio
summary = Positional audio engine
description = Real positional audio for NVDA.
version = 0.1.1
author = Arvin
url = https://github.com/blinddevs/nvda-positional-audio
minimumNVDAVersion = 2026.1.0
lastTestedNVDAVersion = 2026.3.0
"""


class ManifestTests(unittest.TestCase):
	def test_shipped_manifest_is_accepted(self):
		values = build_addon.check_manifest(build_addon.read_manifest())
		self.assertEqual(values["name"], "positionalAudio")
		self.assertEqual(values["version"], values["version"].strip())

	def test_comma_in_unquoted_value_is_refused(self):
		bad = GOOD.replace(
			"description = Real positional audio for NVDA.",
			"description = Real positional audio for NVDA, with commas, in it.",
		)
		with self.assertRaises(build_addon.BuildError) as caught:
			build_addon.check_manifest(bad)
		self.assertIn("comma", str(caught.exception))

	def test_quoted_comma_is_allowed(self):
		quoted = GOOD.replace(
			"description = Real positional audio for NVDA.",
			'description = "Real positional audio for NVDA, with commas, in it."',
		)
		values = build_addon.check_manifest(quoted)
		self.assertTrue(values["description"].startswith('"'))

	def test_missing_required_key_is_refused(self):
		for key in ("name", "summary", "description", "version", "author"):
			lines = [line for line in GOOD.splitlines() if not line.startswith(key + " =")]
			with self.assertRaises(build_addon.BuildError):
				build_addon.check_manifest("\n".join(lines))

	def test_bad_version_is_refused(self):
		with self.assertRaises(build_addon.BuildError):
			build_addon.check_manifest(GOOD.replace("version = 0.1.1", "version = one"))

	def test_minimum_above_last_tested_is_refused(self):
		bad = GOOD.replace("minimumNVDAVersion = 2026.1.0", "minimumNVDAVersion = 2027.1.0")
		with self.assertRaises(build_addon.BuildError):
			build_addon.check_manifest(bad)

	def test_two_part_api_version_is_refused(self):
		bad = GOOD.replace("minimumNVDAVersion = 2026.1.0", "minimumNVDAVersion = 2026.1")
		with self.assertRaises(build_addon.BuildError):
			build_addon.check_manifest(bad)


class PackageTests(unittest.TestCase):
	def test_built_package_layout(self):
		target = build_addon.build()
		with zipfile.ZipFile(target) as archive:
			names = archive.namelist()
			self.assertEqual(names[0], "manifest.ini")
			top = {name.split("/")[0] for name in names}
			self.assertEqual(top, {"manifest.ini", "doc", "globalPlugins", "lib"})
			self.assertNotIn("__init__.py", names)
			self.assertIn("lib/win64/soft_oal.dll", names)
			self.assertIn("globalPlugins/positionalAudio/engine.py", names)
			self.assertIsNone(archive.testzip())
			manifest = archive.read("manifest.ini").decode("utf-8")
			self.assertNotIn("win32", " ".join(names))
			build_addon.check_manifest(manifest)


if __name__ == "__main__":
	unittest.main(verbosity=2)
