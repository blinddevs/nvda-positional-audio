# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Run the real add-on: plugin load, engine start, demo game loop, shutdown.

The NVDA and wx surfaces are stubbed, but the engine is the real engine and
the audio really is rendered (to a file, through OpenAL Soft's wave backend).
This is the closest thing to running the add-on that a Linux box can do.

    python3 tests/test_plugin.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON_PLUGINS = os.path.join(os.path.dirname(HERE), "addon", "globalPlugins")
sys.path.insert(0, HERE)

import stubs


def setup_audio_env():
	wave_out = os.path.join(tempfile.gettempdir(), "posaudio-plugin-test.wav")
	conf = wave_out + ".ini"
	with open(conf, "w") as f:
		f.write("[general]\nhrtf = true\n[wave]\nfile = %s\n" % wave_out)
	os.environ["ALSOFT_DRIVERS"] = "wave"
	os.environ["ALSOFT_CONF"] = conf


class PluginTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		setup_audio_env()
		cls.spoken = stubs.install()
		sys.path.insert(0, ADDON_PLUGINS)
		import positionalAudio
		import positionalAudio.demo as demo

		cls.plugin_module = positionalAudio
		cls.demo = demo

	def setUp(self):
		self.spoken.clear()
		self.plugin = self.plugin_module.GlobalPlugin()
		self.addCleanup(self._cleanup)

	def _cleanup(self):
		try:
			self.plugin.terminate()
		except Exception:
			pass

	def test_engine_starts_with_hrtf(self):
		engine = self.plugin_module.engine
		info = engine.stats()
		self.assertTrue(info["ready"])
		self.assertEqual(info["hrtf"], "enabled")
		self.assertTrue(info["hrtf_specifier"])

	def test_menu_items_added(self):
		menu = self.plugin_module.gui.mainFrame.sysTrayIcon.toolsMenu
		labels = [item.label for item in menu.items]
		self.assertEqual(len(labels), 2)
		self.assertTrue(any("demo" in label.lower() for label in labels))

	def test_demo_opens_and_speaks_instructions(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		self.assertIsNotNone(frame)
		self.assertTrue(frame._timer.IsRunning())
		self.assertTrue(any("drone" in text for text in self.spoken))
		# Opening it twice focuses the same window instead of stacking.
		self.plugin.open_demo()
		self.assertIs(self.plugin._frame, frame)

	def _face_target(self, frame, use_pitch=True):
		target = frame._target
		frame._yaw = target.azimuth
		frame._pitch = target.elevation if use_pitch else 0.0
		self.plugin_module.engine.listener.set_pose(
			yaw=frame._yaw, pitch=frame._pitch
		)

	def test_player_who_turns_and_aims_scores(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		for _ in range(5):
			self._face_target(frame, use_pitch=True)
			frame.on_tick(None)
			frame.fire()
		self.assertGreaterEqual(frame._score, 4)

	def test_player_who_only_turns_never_hits_a_high_target(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		frame._target.elevation = 35.0
		frame._target.climb = 0.0
		for _ in range(4):
			self._face_target(frame, use_pitch=False)
			frame.on_tick(None)
			frame.fire()
		self.assertEqual(frame._score, 0)
		self.assertEqual(frame._misses, 4)

	def test_arrow_keys_turn_the_listener(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		engine = self.plugin_module.engine
		start_yaw = engine.listener.yaw
		frame.on_char(stubs.FakeKeyEvent(self.plugin_module.wx.WXK_RIGHT))
		self.assertAlmostEqual(engine.listener.yaw, (start_yaw + self.demo.TURN_STEP) % 360.0)
		frame.on_char(stubs.FakeKeyEvent(self.plugin_module.wx.WXK_UP))
		self.assertGreater(engine.listener.pitch, 0.0)

	def test_escape_closes_the_demo(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		frame.on_char(stubs.FakeKeyEvent(self.plugin_module.wx.WXK_ESCAPE))
		self.assertIsNone(self.plugin._frame)

	def test_terminate_releases_everything(self):
		self.plugin.open_demo()
		frame = self.plugin._frame
		self.plugin.terminate()
		self.assertTrue(frame.destroyed)
		self.assertFalse(self.plugin_module.engine.is_ready())
		menu = self.plugin_module.gui.mainFrame.sysTrayIcon.toolsMenu
		self.assertEqual(menu.items, [])
		# Nothing left to clean up a second time.
		self.plugin.terminate()

	def test_a_worker_thread_can_drive_the_engine(self):
		"""OpenAL contexts are per thread. Any thread other than the one that
		called init() must bind the context with make_current() first, which
		is exactly what the audio check does."""
		import ctypes
		import threading

		engine = self.plugin_module.engine
		sound = engine.from_samples([0.2] * 4410, 44100, "thread-test")
		voice = sound.play(x=1.0, y=0.0, z=0.0)
		result = {}

		def worker():
			engine.make_current()
			voice.move(x=-3.0, y=0.0, z=2.0)
			lib = engine._engine.al
			lib.alGetSourcefv.argtypes = [
				ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_float)
			]
			buf = (ctypes.c_float * 3)()
			lib.alGetSourcefv(voice._source, 0x1004, buf)
			result["position"] = tuple(buf)
			result["error"] = lib.alGetError()

		thread = threading.Thread(target=worker)
		thread.start()
		thread.join(5.0)
		self.assertEqual(result.get("error"), 0)
		# Engine space (-3 right, 0 forward, 2 up) is OpenAL (-3, 2, 0).
		self.assertAlmostEqual(result["position"][0], -3.0, places=3)
		self.assertAlmostEqual(result["position"][1], 2.0, places=3)
		self.assertAlmostEqual(result["position"][2], 0.0, places=3)
		voice.stop()

	def test_audio_check_starts_and_stops(self):
		self.plugin.run_check()
		sweep = self.plugin._sweep
		self.assertIsNotNone(sweep)
		sweep.set()
		self.plugin._sweep = None
		self.assertTrue(self.plugin_module.engine.is_ready())

	def test_hrtf_warning(self):
		"""A silent downgrade to plain panning has to be reported: without
		HRTF the demo cannot be solved, and the user would blame the add-on."""
		engine = self.plugin_module.engine
		self.assertIsNone(self.plugin_module.hrtf_note())
		real_stats = engine.stats
		engine.stats = lambda: {"ready": True, "hrtf": "disabled"}
		self.addCleanup(setattr, engine, "stats", real_stats)
		note = self.plugin_module.hrtf_note()
		self.assertIn("without HRTF", note)

	def test_sound_split_warning(self):
		config = self.plugin_module.config
		config.conf["audio"]["soundSplitState"] = 0
		self.assertIsNone(self.plugin_module.sound_split_note())
		config.conf["audio"]["soundSplitState"] = 2
		note = self.plugin_module.sound_split_note()
		self.assertIn("sound split", note.lower())
		config.conf["audio"]["soundSplitState"] = 0


if __name__ == "__main__":
	unittest.main(verbosity=2)
