# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# This file talks to NVDA, so it is GPL 2 or later. See LICENSE.
"""Positional audio for NVDA.

Global plugin: keeps the engine running, adds a demo game and an audio check,
and publishes the engine so other add-ons can place sounds in space:

    from globalPlugins.positionalAudio import engine as pa
"""

import addonHandler

addonHandler.initTranslation()
# initTranslation() installs _ (and ngettext, pgettext) into *this module's*
# globals. Outside NVDA it is a stub and installs nothing, so fall back to a
# pass-through rather than overwriting whatever NVDA installed.
try:
	_
except NameError:

	def _(message):
		return message

import globalPluginHandler
import gui
import wx

import config
import logHandler
import speech
import ui
from scriptHandler import script

from . import check
from . import demo
from . import engine

log = logHandler.log


def sound_split_note():
	"""Return a warning if NVDA's sound split would flatten the stereo image.

	Sound split pushes other audio sessions into one channel. Our stream is a
	session of NVDA's own process, but it is not NVDA's speech session, so it
	may be treated as "other audio" and end up in one ear only. That would
	destroy panning, so we tell the user instead of letting them wonder.
	"""
	try:
		state = config.conf["audio"]["soundSplitState"]
	except Exception:
		return None
	if state:
		return (
			"NVDA sound split is on. It can push positional audio into one "
			"ear, which removes the panning. Set it to disabled in NVDA's "
			"Audio settings for the full effect."
		)
	return None


def hrtf_note():
	"""Return a warning if the engine is running without HRTF.

	Without HRTF the engine still pans and attenuates, but there is no
	front, back or height, so the demo cannot be solved and a user would
	think the add-on is broken. Say so instead.
	"""
	if not engine.is_ready():
		return None
	status = engine.stats()["hrtf"]
	if status == "enabled":
		return None
	return (
		"Positional audio is running without HRTF (status: %s). Sounds will "
		"pan left and right, but you will not hear front, back or height. "
		"Check for an alsoft.ini on this machine that turns HRTF off." % status
	)


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "Positional audio"

	def __init__(self):
		super(GlobalPlugin, self).__init__()
		self._frame = None
		self._sweep = None
		self._menu_items = []
		self._engine_error = None
		try:
			engine.init()
		except Exception as error:
			self._engine_error = str(error)
			log.exception("positionalAudio: engine failed to start")
		note = sound_split_note()
		if note:
			log.info("positionalAudio: %s" % note)
		try:
			menu = gui.mainFrame.sysTrayIcon.toolsMenu
			item = menu.Append(wx.ID_ANY, _("Positional &audio demo..."))
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.on_demo_menu, item)
			self._menu_items.append((menu, item))
			item = menu.Append(wx.ID_ANY, _("Positional audio &check"))
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.on_check_menu, item)
			self._menu_items.append((menu, item))
		except Exception:
			log.exception("positionalAudio: could not add the Tools menu items")

	# -- demo --------------------------------------------------------------
	def open_demo(self):
		if self._engine_error:
			ui.message(
				"Positional audio is not available: %s" % self._engine_error
			)
			return
		if self._frame is not None:
			self._frame.focus()
			return
		note = hrtf_note()
		if note:
			ui.message(note)
		self._frame = demo.DemoFrame(on_close=self.on_demo_closed)
		self._frame.CentreOnScreen()
		self._frame.Show()
		self._frame.focus()

	def on_demo_closed(self):
		self._frame = None

	def on_demo_menu(self, event):
		self.open_demo()

	@script(
		description=_("Opens the positional audio demo game"),
		gesture="kb:NVDA+alt+p",
	)
	def script_demo(self, gesture):
		self.open_demo()

	# -- check -------------------------------------------------------------
	def run_check(self):
		if self._engine_error:
			ui.message(
				"Positional audio is not available: %s" % self._engine_error
			)
			return
		note = sound_split_note()
		if note:
			ui.message(note)
		note = hrtf_note()
		if note:
			ui.message(note)
		self._sweep = check.run()

	def on_check_menu(self, event):
		self.run_check()

	@script(
		description=_("Plays a sound moving around, above and below you"),
		gesture="kb:NVDA+alt+shift+p",
	)
	def script_check(self, gesture):
		self.run_check()

	# -- lifecycle ---------------------------------------------------------
	def terminate(self):
		if self._sweep is not None:
			self._sweep.set()
			self._sweep = None
		if self._frame is not None:
			try:
				self._frame.shutdown()
				self._frame.Destroy()
			except Exception:
				log.exception("positionalAudio: error closing the demo window")
			self._frame = None
		for menu, item in self._menu_items:
			try:
				menu.Delete(item)
			except Exception:
				pass
		self._menu_items = []
		try:
			engine.shutdown()
		except Exception:
			log.exception("positionalAudio: error shutting the engine down")
		super(GlobalPlugin, self).terminate()
