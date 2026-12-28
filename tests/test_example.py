# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Run the example add-on the way NVDA would, against the real engine.

The two add-ons are laid out in one globalPlugins package, which is what NVDA
does with installed add-ons, and the example is imported from there. The
engine is real and renders to a file; NVDA and wx are stubbed.
"""

import importlib
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import stubs


class ExampleTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		wave_out = os.path.join(tempfile.gettempdir(), "posaudio-example.wav")
		with open(wave_out + ".ini", "w") as f:
			f.write("[general]\nhrtf = true\n[wave]\nfile = %s\n" % wave_out)
		os.environ["ALSOFT_DRIVERS"] = "wave"
		os.environ["ALSOFT_CONF"] = wave_out + ".ini"
		cls.spoken = stubs.install()

		# One globalPlugins package holding both add-ons, as NVDA merges them.
		cls.root = tempfile.mkdtemp(prefix="nvda-example-")
		package = os.path.join(cls.root, "globalPlugins")
		os.makedirs(package)
		open(os.path.join(package, "__init__.py"), "w").close()
		os.symlink(
			os.path.join(ROOT, "addon", "globalPlugins", "positionalAudio"),
			os.path.join(package, "positionalAudio"),
		)
		os.symlink(
			os.path.join(ROOT, "examples", "positionalExample", "globalPlugins", "positionalExample.py"),
			os.path.join(package, "positionalExample.py"),
		)
		sys.path.insert(0, cls.root)

		# Start the engine the way the positionalAudio plugin does.
		cls.engine = importlib.import_module("globalPlugins.positionalAudio").engine
		cls.engine.init()

	@classmethod
	def tearDownClass(cls):
		cls.engine.shutdown()
		sys.path.remove(cls.root)
		shutil.rmtree(cls.root, ignore_errors=True)

	def setUp(self):
		self.spoken.clear()
		self.module = importlib.import_module("globalPlugins.positionalExample")
		self.module.SECONDS = 0.3
		self.plugin = self.module.GlobalPlugin()
		self.addCleanup(self.plugin.terminate)

	def test_engine_import_is_live(self):
		self.assertIs(self.module.pa, self.engine)

	def test_circle_plays_and_finishes(self):
		self.plugin.script_circle(None)
		deadline = time.monotonic() + 5.0
		while time.monotonic() < deadline:
			if any("finished" in text for text in self.spoken):
				break
			time.sleep(0.05)
		self.assertTrue(
			any("finished" in text for text in self.spoken),
			"the circle should finish and say so: %r" % (self.spoken,),
		)
		# The voice was released, so the pool is back to full.
		self.assertEqual(self.engine.stats()["free_voices"], self.engine.stats()["voices"])

	def test_second_press_stops_it(self):
		self.plugin.script_circle(None)
		time.sleep(0.05)
		self.plugin.script_circle(None)
		self.assertTrue(any("stopped" in text.lower() for text in self.spoken))

	def test_missing_engine_is_handled(self):
		# Simulate the positional audio add-on not being installed: a module
		# set to None in sys.modules makes the import raise ImportError.
		saved = sys.modules.get("globalPlugins.positionalAudio")
		sys.modules["globalPlugins.positionalAudio"] = None
		sys.modules.pop("globalPlugins.positionalExample", None)
		try:
			module = importlib.import_module("globalPlugins.positionalExample")
			self.assertIsNone(module.pa)
			plugin = module.GlobalPlugin()
			plugin.script_circle(None)
			self.assertTrue(
				any("needs the Positional audio engine" in text for text in self.spoken),
				self.spoken,
			)
		finally:
			if saved is not None:
				sys.modules["globalPlugins.positionalAudio"] = saved
			sys.modules.pop("globalPlugins.positionalExample", None)


if __name__ == "__main__":
	unittest.main(verbosity=2)
