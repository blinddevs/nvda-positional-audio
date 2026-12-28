# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Fake NVDA and wx modules, so the add-on can be imported and driven on a
Linux box with no screen reader and no Windows.

Only the surface the add-on actually touches is stubbed. It is not a wx
emulator: the demo frame's event handlers are called directly by the tests.
"""

import sys
import types


class _MenuItem(object):
	def __init__(self, ident, label):
		self.id = ident
		self.label = label


class _Menu(object):
	def __init__(self):
		self.items = []

	def Append(self, ident, label):
		item = _MenuItem(ident, label)
		self.items.append(item)
		return item

	def Delete(self, item):
		if item in self.items:
			self.items.remove(item)


class _Timer(object):
	def __init__(self, owner):
		self.owner = owner
		self.running = False

	def Start(self, interval):
		self.running = True

	def Stop(self):
		self.running = False

	def IsRunning(self):
		return self.running


class _Frame(object):
	created = []

	def __init__(self, parent=None, title="", size=None):
		self.title = title
		self.size = size
		self.shown = False
		self.destroyed = False
		self.bound = {}
		self._panel = None
		_Frame.created.append(self)

	def Bind(self, event, handler, source=None):
		self.bound[event] = handler

	def CentreOnScreen(self):
		pass

	def Show(self):
		self.shown = True

	def Raise(self):
		pass

	def SetFocus(self):
		pass

	def Destroy(self):
		self.destroyed = True

	def Close(self):
		handler = self.bound.get("close")
		if handler:
			handler(None)


class _Panel(object):
	def __init__(self, parent):
		self.parent = parent
		self.focused = False

	def SetFocus(self):
		self.focused = True


def _make_wx():
	wx = types.ModuleType("wx")
	wx.ID_ANY = -1
	wx.WXK_LEFT = 314
	wx.WXK_RIGHT = 316
	wx.WXK_UP = 315
	wx.WXK_DOWN = 317
	wx.WXK_SPACE = 32
	wx.WXK_ESCAPE = 27
	wx.WXK_F1 = 340
	wx.EVT_CHAR_HOOK = "char_hook"
	wx.EVT_CLOSE = "close"
	wx.EVT_TIMER = "timer"
	wx.EVT_MENU = "menu"
	wx.Frame = _Frame
	wx.Panel = _Panel
	wx.Timer = _Timer

	def CallAfter(func, *args, **kwargs):
		func(*args, **kwargs)

	wx.CallAfter = CallAfter
	return wx


class FakeKeyEvent(object):
	def __init__(self, key):
		self.key = key
		self.skipped = False

	def GetKeyCode(self):
		return self.key

	def Skip(self):
		self.skipped = True


def install():
	"""Put the fake modules in sys.modules. Returns the spoken messages list."""
	spoken = []

	wx = _make_wx()
	sys.modules["wx"] = wx

	ui = types.ModuleType("ui")

	def message(text, *args, **kwargs):
		spoken.append(text)

	ui.message = message
	sys.modules["ui"] = ui

	speech = types.ModuleType("speech")
	speech.spoken = spoken

	def speakMessage(text, *args, **kwargs):
		spoken.append(text)

	speech.speakMessage = speakMessage
	speech.cancelSpeech = lambda: None
	sys.modules["speech"] = speech

	config = types.ModuleType("config")
	config.conf = {"audio": {"soundSplitState": 0, "audioDuckingMode": 0}}
	sys.modules["config"] = config

	logHandler = types.ModuleType("logHandler")

	class _Log(object):
		def info(self, *args, **kwargs):
			pass

		def error(self, *args, **kwargs):
			pass

		def exception(self, *args, **kwargs):
			pass

		def debugWarning(self, *args, **kwargs):
			pass

	logHandler.log = _Log()
	sys.modules["logHandler"] = logHandler

	addonHandler = types.ModuleType("addonHandler")

	def initTranslation():
		import builtins

		builtins._ = lambda message: message

	addonHandler.initTranslation = initTranslation
	sys.modules["addonHandler"] = addonHandler

	globalPluginHandler = types.ModuleType("globalPluginHandler")

	class GlobalPlugin(object):
		def __init__(self):
			self.bound = {}

		def bindGesture(self, gesture, script):
			self.bound[gesture] = script

		def terminate(self):
			pass

	globalPluginHandler.GlobalPlugin = GlobalPlugin
	sys.modules["globalPluginHandler"] = globalPluginHandler

	scriptHandler = types.ModuleType("scriptHandler")

	def script(**kwargs):
		def decorator(func):
			func.__script__ = kwargs
			return func

		return decorator

	scriptHandler.script = script
	sys.modules["scriptHandler"] = scriptHandler

	class _SysTrayIcon(object):
		def __init__(self):
			self.toolsMenu = _Menu()

		def Bind(self, event, handler, item=None):
			self.bound = (event, handler, item)

	class _MainFrame(object):
		def __init__(self):
			self.sysTrayIcon = _SysTrayIcon()

	gui = types.ModuleType("gui")
	gui.mainFrame = _MainFrame()
	sys.modules["gui"] = gui

	return spoken
