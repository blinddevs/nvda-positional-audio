# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Load the built add-on with NVDA's own plugin loading code.

Not a stub of the loader: `globalPluginHandler.py`, `scriptHandler.py` and
`baseObject.py` are the real files from the NVDA source tree, fetched for the
version being checked. Only the Windows and GUI surface below them is faked.

The add-on is installed the way NVDA installs it: the .nvda-addon is unzipped
into an add-ons directory, and its globalPlugins folder is put on the
globalPlugins package path, which is what addDirsToPythonPackagePath does.

    python3 tests/test_nvda_load.py [--ref release-2026.3.2]

Needs network access the first time to fetch the NVDA source files.
"""

import argparse
import os
import shutil
import sys
import tempfile
import types
import unittest
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(HERE, ".nvda_src")
RAW = "https://raw.githubusercontent.com/nvaccess/nvda/%s/source/%s"
NVDA_FILES = [
	"baseObject.py",
	"scriptHandler.py",
	"globalPluginHandler.py",
	"garbageHandler.py",
]

BUILT = None


def fetch_nvda(ref):
	os.makedirs(CACHE, exist_ok=True)
	target = os.path.join(CACHE, ref)
	os.makedirs(target, exist_ok=True)
	for name in NVDA_FILES:
		path = os.path.join(target, name)
		if os.path.isfile(path):
			continue
		with urllib.request.urlopen(RAW % (ref, name), timeout=30) as response:
			with open(path, "wb") as out:
				out.write(response.read())
	return target


class _Log(object):
	def __init__(self):
		self.records = []

	def _record(self, level, *args, **kwargs):
		self.records.append((level, " ".join(str(a) for a in args)))

	def info(self, *args, **kwargs):
		self._record("info", *args)

	def warning(self, *args, **kwargs):
		self._record("warning", *args)

	def error(self, *args, **kwargs):
		self._record("error", *args)

	def exception(self, *args, **kwargs):
		self._record("exception", *args)

	def debug(self, *args, **kwargs):
		pass

	def debugWarning(self, *args, **kwargs):
		self._record("debugWarning", *args)

	def problems(self):
		return [r for r in self.records if r[0] in ("warning", "error", "exception")]


LOG = _Log()
SPOKEN = []


def stub_modules():
	"""Everything NVDA provides that this add-on touches, except the three
	real modules the loader itself lives in."""
	wx = types.ModuleType("wx")
	wx.ID_ANY = -1
	wx.WXK_LEFT, wx.WXK_RIGHT, wx.WXK_UP, wx.WXK_DOWN = 314, 316, 315, 317
	wx.WXK_SPACE, wx.WXK_ESCAPE, wx.WXK_F1 = 32, 27, 340
	wx.EVT_CHAR_HOOK, wx.EVT_CLOSE, wx.EVT_TIMER, wx.EVT_MENU = "char", "close", "timer", "menu"

	class _Item(object):
		def __init__(self, ident, label):
			self.id, self.label = ident, label

	class _Menu(object):
		def __init__(self):
			self.items = []

		def Append(self, ident, label):
			item = _Item(ident, label)
			self.items.append(item)
			return item

		def Delete(self, item):
			if item in self.items:
				self.items.remove(item)

	class _Timer(object):
		def __init__(self, owner):
			self.running = False

		def Start(self, interval):
			self.running = True

		def Stop(self):
			self.running = False

		def IsRunning(self):
			return self.running

	class _Frame(object):
		def __init__(self, parent=None, title="", size=None):
			self.bound = {}
			self.destroyed = False
			self._panel = _Panel(self)

		def Bind(self, event, handler, source=None):
			self.bound[event] = handler

		def CentreOnScreen(self):
			pass

		def Show(self):
			pass

		def Raise(self):
			pass

		def SetFocus(self):
			pass

		def Destroy(self):
			self.destroyed = True

		def Close(self):
			if "close" in self.bound:
				self.bound["close"](None)

	class _Panel(object):
		def __init__(self, parent):
			self.parent = parent

		def SetFocus(self):
			pass

	wx.Frame, wx.Panel, wx.Timer = _Frame, _Panel, _Timer
	wx.CallAfter = lambda func, *a, **k: func(*a, **k)
	sys.modules["wx"] = wx

	ui = types.ModuleType("ui")
	ui.message = lambda text, *a, **k: SPOKEN.append(text)
	sys.modules["ui"] = ui

	speech = types.ModuleType("speech")
	speech.speakMessage = lambda text, *a, **k: SPOKEN.append(text)
	speech.cancelSpeech = lambda: None
	sys.modules["speech"] = speech
	sys.modules["speech.sayAll"] = types.ModuleType("speech.sayAll")

	sys.modules["logHandler"] = types.ModuleType("logHandler")
	sys.modules["logHandler"].log = LOG

	config = types.ModuleType("config")
	config.conf = {"audio": {"soundSplitState": 0, "audioDuckingMode": 0}}
	sys.modules["config"] = config

	addonHandler = types.ModuleType("addonHandler")

	def initTranslation():
		# Real NVDA installs _ into the calling module's globals.
		import inspect

		frame = inspect.currentframe().f_back
		module = inspect.getmodule(frame)
		setattr(module, "_", lambda message: message)

	addonHandler.initTranslation = initTranslation
	sys.modules["addonHandler"] = addonHandler

	for name in ("NVDAObjects", "api", "queueHandler", "braille", "vision"):
		sys.modules[name] = types.ModuleType(name)
	inputCore = types.ModuleType("inputCore")
	inputCore.normalizeGestureIdentifier = lambda gesture: gesture
	sys.modules["inputCore"] = inputCore

	class _SysTrayIcon(object):
		def __init__(self):
			self.toolsMenu = _Menu()
			self.bound = []

		def Bind(self, event, handler, item=None):
			self.bound.append((event, handler, item))

	class _MainFrame(object):
		def __init__(self):
			self.sysTrayIcon = _SysTrayIcon()

	gui = types.ModuleType("gui")
	gui.mainFrame = _MainFrame()
	sys.modules["gui"] = gui
	return gui


class NvdaLoadTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		parser = argparse.ArgumentParser()
		parser.add_argument("--ref", default="release-2026.3.2")
		args, _unknown = parser.parse_known_args()
		cls.ref = args.ref
		cls.nvda_src = fetch_nvda(cls.ref)

		# Build the add-on package and unpack it like an install.
		import subprocess

		subprocess.run([sys.executable, os.path.join(ROOT, "build_addon.py")], check=True)
		dist = os.path.join(ROOT, "dist")
		bundles = [
			n for n in os.listdir(dist)
			if n.startswith("positionalAudio-") and n.endswith(".nvda-addon")
		]
		if not bundles:
			raise SystemExit("no positionalAudio bundle in %s" % dist)
		bundle = os.path.join(dist, sorted(bundles)[-1])
		cls.install_root = tempfile.mkdtemp(prefix="nvda-addons-")
		cls.addon_dir = os.path.join(cls.install_root, "positionalAudio")
		with zipfile.ZipFile(bundle) as archive:
			archive.extractall(cls.addon_dir)

		# NVDA merges every add-on's globalPlugins into one package. Symlink so
		# __file__ still points inside the installed add-on, as it does in NVDA.
		cls.plugins_root = tempfile.mkdtemp(prefix="nvda-pythonpath-")
		cls.plugins_pkg = os.path.join(cls.plugins_root, "globalPlugins")
		os.makedirs(cls.plugins_pkg)
		open(os.path.join(cls.plugins_pkg, "__init__.py"), "w").close()
		os.symlink(
			os.path.join(cls.addon_dir, "globalPlugins", "positionalAudio"),
			os.path.join(cls.plugins_pkg, "positionalAudio"),
		)

		# Audio environment: render to a file, no sound card.
		wave_out = os.path.join(tempfile.gettempdir(), "posaudio-nvdaload.wav")
		with open(wave_out + ".ini", "w") as f:
			f.write("[general]\nhrtf = true\n[wave]\nfile = %s\n" % wave_out)
		os.environ["ALSOFT_DRIVERS"] = "wave"
		os.environ["ALSOFT_CONF"] = wave_out + ".ini"

		cls.gui = stub_modules()
		sys.path.insert(0, cls.plugins_root)
		sys.path.insert(0, cls.nvda_src)

	@classmethod
	def tearDownClass(cls):
		shutil.rmtree(cls.install_root, ignore_errors=True)
		shutil.rmtree(cls.plugins_root, ignore_errors=True)

	def test_package_layout(self):
		for relative in (
			"manifest.ini",
			"globalPlugins/positionalAudio/__init__.py",
			"globalPlugins/positionalAudio/engine.py",
			"lib/win64/soft_oal.dll",
			"lib/COPYING.openal-soft.txt",
			"doc/en/readme.html",
		):
			self.assertTrue(
				os.path.exists(os.path.join(self.addon_dir, relative)), relative
			)

	def test_nvda_finds_and_initialises_the_plugin(self):
		import globalPluginHandler

		# This is NVDA's own loader walking its globalPlugins package.
		plugins = list(globalPluginHandler.listPlugins())
		self.assertEqual(len(plugins), 1, "NVDA should see exactly one plugin")
		plugin_class = plugins[0]
		self.assertEqual(plugin_class.__module__, "globalPlugins.positionalAudio")

		globalPluginHandler.initialize()
		try:
			running = list(globalPluginHandler.runningPlugins)
			self.assertEqual(len(running), 1)
			plugin = running[0]
			engine = sys.modules["globalPlugins.positionalAudio"].engine
			self.assertTrue(engine.is_ready())
			self.assertEqual(engine.stats()["hrtf"], "enabled")

			menu = self.gui.mainFrame.sysTrayIcon.toolsMenu
			self.assertEqual(len(menu.items), 2)
			self.assertEqual(LOG.problems(), [], "NVDA logged a problem while loading")

			# The real scriptHandler decorator ran over these methods.
			self.assertEqual(
				plugin_class.script_demo.gestures, ["kb:NVDA+alt+p"]
			)
			self.assertEqual(
				plugin_class.script_check.gestures, ["kb:NVDA+alt+shift+p"]
			)
			self.assertTrue(plugin_class.script_demo.__doc__)

			# And the demo really opens through NVDA's plugin object.
			plugin.open_demo()
			self.assertIsNotNone(plugin._frame)
			self.assertTrue(any("drone" in text for text in SPOKEN))
		finally:
			globalPluginHandler.terminate()

		engine = sys.modules["globalPlugins.positionalAudio"].engine
		self.assertFalse(engine.is_ready(), "terminate should release the device")
		self.assertEqual(LOG.problems(), [])


if __name__ == "__main__":
	unittest.main(verbosity=2)
