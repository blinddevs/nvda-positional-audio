# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# This file talks to NVDA, so it is GPL 2 or later. See LICENSE.
"""The demo game: find the drone by ear, face it, fire.

This only works if the positioning is real. A plain left/right panner cannot
tell you whether the drone is in front of you or behind you, because both
sides produce the same two channel mix. With HRTF the front/back and
elevation cues are actually present in the signal, so the game is solvable.
"""

import math
import random
import time

import wx

import ui
import speech

from . import engine
from . import sounds

TURN_STEP = 8.0
PITCH_STEP = 5.0
LOCK_ANGLE = 12.0
TICK_MS = 40


def angle_between(yaw, pitch, target_azimuth, target_elevation):
	"""Angle in degrees between where the listener faces and a direction.

	Both angles are in the engine's convention: azimuth clockwise from +y,
	elevation positive upwards.
	"""
	y1 = math.radians(yaw)
	p1 = math.radians(pitch)
	y2 = math.radians(target_azimuth)
	p2 = math.radians(target_elevation)
	# Unit vectors in engine space.
	ax, ay, az = math.sin(y1) * math.cos(p1), math.cos(y1) * math.cos(p1), math.sin(p1)
	bx, by, bz = math.sin(y2) * math.cos(p2), math.cos(y2) * math.cos(p2), math.sin(p2)
	dot = ax * bx + ay * by + az * bz
	dot = max(-1.0, min(1.0, dot))
	return math.degrees(math.acos(dot))


def offset(azimuth, elevation, distance):
	"""Engine space position for a direction and distance."""
	y = math.radians(azimuth)
	p = math.radians(elevation)
	horizontal = distance * math.cos(p)
	return (
		math.sin(y) * horizontal,
		math.cos(y) * horizontal,
		distance * math.sin(p),
	)


class Target(object):
	"""A drone that drifts around the listener."""

	def __init__(self, rng):
		self.rng = rng
		self.respawn(1)

	def respawn(self, level):
		rng = self.rng
		self.azimuth = rng.uniform(0.0, 360.0)
		self.elevation = rng.uniform(-35.0, 35.0)
		self.distance = rng.uniform(2.0, 3.5)
		self.drift = rng.choice((-1.0, 1.0)) * rng.uniform(10.0, 15.0 + 6.0 * level)
		self.climb = rng.uniform(-6.0, 6.0)

	def advance(self, dt):
		self.azimuth = (self.azimuth + self.drift * dt) % 360.0
		self.elevation += self.climb * dt
		if self.elevation > 45.0:
			self.elevation = 45.0
			self.climb = -abs(self.climb)
		elif self.elevation < -45.0:
			self.elevation = -45.0
			self.climb = abs(self.climb)

	def position(self):
		return offset(self.azimuth, self.elevation, self.distance)


class DemoFrame(wx.Frame):
	def __init__(self, on_close=None):
		super(DemoFrame, self).__init__(
			None, title="Positional audio demo", size=(320, 200)
		)
		self._on_close = on_close
		self._rng = random.Random()
		self._closed = False
		self._sounds = {}
		self._voice = None
		self._yaw = 0.0
		self._pitch = 0.0
		self._score = 0
		self._misses = 0
		self._level = 1
		self._last_tick = time.monotonic()
		self._last_lock_tick = 0.0
		self._last_speech = 0.0
		self._target = None
		engine.listener.set_pose(x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0)
		panel = wx.Panel(self)
		panel.SetFocus()
		self._panel = panel
		self.Bind(wx.EVT_CHAR_HOOK, self.on_char)
		self.Bind(wx.EVT_CLOSE, self.on_close)
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.on_tick, self._timer)
		self.start()

	def start(self):
		for name, samples in sounds.build_all().items():
			self._sounds[name] = engine.from_samples(samples, sounds.RATE, name)
		self._target = Target(self._rng)
		x, y, z = self._target.position()
		self._voice = self._sounds["drone"].play(x=x, y=y, z=z, loop=True, gain=0.9)
		self._last_tick = time.monotonic()
		self._timer.Start(TICK_MS)
		self.say(
			"A drone is circling you. Use the left and right arrows to turn, "
			"up and down to aim higher or lower. When the drone sounds straight "
			"ahead a tick tells you that you are on it; press space to fire. "
			"Escape quits."
		)

	def focus(self):
		self.Raise()
		self._panel.SetFocus()

	def say(self, text, force=False):
		now = time.monotonic()
		if not force and now - self._last_speech < 0.6:
			return
		self._last_speech = now
		ui.message(text)

	def on_char(self, event):
		key = event.GetKeyCode()
		if key == wx.WXK_LEFT:
			self._yaw -= TURN_STEP
		elif key == wx.WXK_RIGHT:
			self._yaw += TURN_STEP
		elif key == wx.WXK_UP:
			self._pitch = min(80.0, self._pitch + PITCH_STEP)
		elif key == wx.WXK_DOWN:
			self._pitch = max(-80.0, self._pitch - PITCH_STEP)
		elif key == wx.WXK_SPACE:
			self.fire()
			return
		elif key == wx.WXK_ESCAPE:
			self.Close()
			return
		elif key in (wx.WXK_F1, ord("H")):
			self.say(
				"Arrows turn and aim, space fires, escape quits. "
				"You have scored %d, missed %d." % (self._score, self._misses),
				force=True,
			)
			return
		else:
			event.Skip()
			return
		engine.listener.set_pose(yaw=self._yaw, pitch=self._pitch)

	def on_tick(self, event):
		if self._closed:
			return
		now = time.monotonic()
		dt = min(0.2, now - self._last_tick)
		self._last_tick = now
		self._target.advance(dt)
		x, y, z = self._target.position()
		self._voice.move(x=x, y=y, z=z)
		error = angle_between(
			self._yaw, self._pitch, self._target.azimuth, self._target.elevation
		)
		if error <= LOCK_ANGLE and now - self._last_lock_tick > 0.35:
			self._last_lock_tick = now
			self._sounds["lock"].play(x=0.0, y=1.0, z=0.0, gain=0.7)

	def fire(self):
		error = angle_between(
			self._yaw, self._pitch, self._target.azimuth, self._target.elevation
		)
		if error <= LOCK_ANGLE:
			self._score += 1
			self._sounds["hit"].play(x=0.0, y=0.0, z=0.0, gain=0.8)
			self.say("Hit. Score %d." % self._score)
			self._level = 1 + self._score // 3
			self._target.respawn(self._level)
			x, y, z = self._target.position()
			self._voice.move(x=x, y=y, z=z)
			self._sounds["spawn"].play(x=x, y=y, z=z, gain=0.6)
		else:
			self._misses += 1
			self._sounds["miss"].play(x=0.0, y=0.0, z=0.0, gain=0.7)
			self.say(
				"Miss, you are %d degrees off." % int(round(error))
			)

	def on_close(self, event):
		self.shutdown()
		self.Destroy()
		if self._on_close:
			self._on_close()

	def shutdown(self):
		if self._closed:
			return
		self._closed = True
		if self._timer.IsRunning():
			self._timer.Stop()
		if self._voice is not None:
			self._voice.stop()
			self._voice = None
		for sound in self._sounds.values():
			sound.stop_all()
		self._sounds = {}
		speech.cancelSpeech()
