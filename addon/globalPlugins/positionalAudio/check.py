# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# This file talks to NVDA, so it is GPL 2 or later. See LICENSE.
"""Self-test: sweep a sound around the listener so the listener can hear
whether their headphones and their ears agree with the engine.

Nothing here speaks a verdict. Only the person wearing the headphones can
say whether "front" sounded like the front, which is exactly the point: the
cue has to come from the audio, not from a label.
"""

import math
import threading
import time

import wx

import speech

from . import engine
from . import sounds

SWEEP_SECONDS = 10.0
STEP_MS = 50


def _say(text):
	wx.CallAfter(speech.speakMessage, text)


def _run(stop_event):
	# This runs on its own thread, so the OpenAL context has to be bound here.
	engine.make_current()
	rate = sounds.RATE
	hum = engine.from_samples(sounds.drone(duration=0.5, base=220.0), rate, "sweep")
	voice = hum.play(x=0.0, y=2.0, z=0.0, loop=True, gain=0.8)
	engine.listener.set_pose(x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0)
	started = time.monotonic()
	try:
		while not stop_event.is_set():
			elapsed = time.monotonic() - started
			if elapsed > SWEEP_SECONDS:
				break
			# Half the sweep goes round the horizon, half goes over the top
			# and under the feet, so both azimuth and elevation get tested.
			if elapsed < SWEEP_SECONDS / 2:
				share = elapsed / (SWEEP_SECONDS / 2)
				azimuth = 360.0 * share
				elevation = 0.0
			else:
				share = (elapsed - SWEEP_SECONDS / 2) / (SWEEP_SECONDS / 2)
				azimuth = 0.0
				elevation = -40.0 + 80.0 * share
			y = math.radians(azimuth)
			p = math.radians(elevation)
			d = 2.0
			voice.move(
				x=math.sin(y) * math.cos(p) * d,
				y=math.cos(y) * math.cos(p) * d,
				z=math.sin(p) * d,
			)
			time.sleep(STEP_MS / 1000.0)
	finally:
		voice.stop()
		_say("Sweep finished.")


def run():
	"""Start the sweep on a background thread; returns an event to stop it."""
	stop_event = threading.Event()
	info = engine.stats()
	if not info["ready"]:
		_say("The positional audio engine is not running.")
		return None
	_say(
		"Audio check. The sound will go round your head, then over the top "
		"and under your feet. Listen, do not follow it."
	)
	thread = threading.Thread(target=_run, args=(stop_event,), daemon=True)
	thread.start()
	return stop_event
