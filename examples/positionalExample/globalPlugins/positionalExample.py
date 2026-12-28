# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# This file talks to NVDA, so it is GPL 2 or later. See LICENSE.
"""positionalExample: the smallest add-on that uses the positional audio engine.

Press NVDA+alt+e and a tone circles your head for six seconds. Press it again
to stop. The whole add-on is this one file; the sound is generated in code so
there are no audio assets to ship.

What it demonstrates, in the order a real add-on needs it:

1. importing the engine without breaking if it is not installed;
2. checking that it started, and starting it if it did not;
3. loading a sound once and playing it at a position;
4. moving that sound from a background thread, which needs make_current();
5. stopping the sound and releasing it.
"""

import math
import threading
import time

import addonHandler

addonHandler.initTranslation()
try:
	_
except NameError:

	def _(message):
		return message


import globalPluginHandler
import ui
import wx
from scriptHandler import script

try:
	# The engine lives inside the positional audio add-on's plugin package.
	from globalPlugins.positionalAudio import engine as pa
except ImportError:
	# Not installed, or disabled. That is a normal state, not an error.
	pa = None

RATE = 22050
SECONDS = 6.0
RADIUS = 2.0
STEP = 0.02


def tone(freq=440.0, duration=0.5, amp=0.35):
	"""Half a second of a soft tone, as floats from -1 to 1."""
	total = int(duration * RATE)
	fade = int(0.01 * RATE)
	out = []
	for i in range(total):
		value = math.sin(2 * math.pi * freq * i / RATE) * amp
		if i < fade:
			value *= i / fade
		elif i > total - fade:
			value *= (total - i) / fade
		out.append(value)
	return out


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "Positional example"

	def __init__(self):
		super(GlobalPlugin, self).__init__()
		self._stop = None

	@script(
		description=_("Circles a tone around you using the positional audio engine"),
		gesture="kb:NVDA+alt+e",
	)
	def script_circle(self, gesture):
		if pa is None:
			# Tell the user exactly what to install, not that something failed.
			ui.message(
				_("This example needs the Positional audio engine add-on. "
					"Install it from the NVDA add-on store first.")
			)
			return
		if not pa.is_ready():
			try:
				pa.init()
			except pa.AudioError as error:
				ui.message(_("The positional audio engine could not start: %s") % error)
				return
		if self._stop is not None:
			# Second press stops the running circle.
			self._stop.set()
			self._stop = None
			ui.message(_("Stopped."))
			return
		self._stop = threading.Event()
		threading.Thread(target=self.circle, args=(self._stop,), daemon=True).start()

	def circle(self, stop):
		# This is a different thread from the one that started the engine, so
		# the OpenAL context has to be bound here before the first call.
		pa.make_current()
		sound = pa.from_samples(tone(), RATE, "circle")
		voice = sound.play(x=RADIUS, y=0.0, z=0.0, loop=True, gain=0.8)
		started = time.monotonic()
		try:
			while not stop.is_set():
				elapsed = time.monotonic() - started
				if elapsed >= SECONDS:
					break
				angle = 2 * math.pi * elapsed / SECONDS
				voice.move(
					x=math.cos(angle) * RADIUS,
					y=math.sin(angle) * RADIUS,
					z=0.0,
				)
				time.sleep(STEP)
		finally:
			# Always release the voice, even if the loop above raised.
			voice.stop()
			wx.CallAfter(ui.message, _("Circle finished."))

	def terminate(self):
		if self._stop is not None:
			self._stop.set()
			self._stop = None
		super(GlobalPlugin, self).terminate()
