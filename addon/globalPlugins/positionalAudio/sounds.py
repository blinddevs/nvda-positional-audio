# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Part of the engine: it does not import NVDA. See LICENSE-MIT.
"""Sounds for the demo, generated in code so the add-on ships no audio files.

Every loop is an exact whole number of cycles, so it repeats without a click.
"""

import math
import random

RATE = 44100


def _envelope(i, total, attack=0.005, release=0.02):
	"""Simple attack/release ramp in seconds."""
	a = int(attack * RATE)
	r = int(release * RATE)
	if i < a:
		return i / float(a)
	if i > total - r:
		return max(0.0, (total - i) / float(r))
	return 1.0


def drone(duration=1.0, base=200.0, amp=0.35):
	"""A buzzing hum used for the target. Loops seamlessly."""
	total = int(duration * RATE)
	out = [0.0] * total
	# base, 2x and 3x are all whole cycles in `duration` when base * duration
	# is an integer, which 200 * 1.0 is.
	for i in range(total):
		t = i / float(RATE)
		v = (
			math.sin(2 * math.pi * base * t)
			+ 0.5 * math.sin(2 * math.pi * base * 2 * t)
			+ 0.25 * math.sin(2 * math.pi * base * 3 * t)
		) / 1.75
		out[i] = v * amp
	return out


def blip(freq=1200.0, duration=0.06, amp=0.5):
	total = int(duration * RATE)
	out = [0.0] * total
	for i in range(total):
		out[i] = math.sin(2 * math.pi * freq * i / float(RATE)) * amp * _envelope(i, total)
	return out


def chirp(start=600.0, end=1300.0, duration=0.16, amp=0.5):
	total = int(duration * RATE)
	out = [0.0] * total
	phase = 0.0
	for i in range(total):
		f = start + (end - start) * (i / float(total))
		phase += 2 * math.pi * f / RATE
		out[i] = math.sin(phase) * amp * _envelope(i, total, 0.004, 0.03)
	return out


def thud(duration=0.22, amp=0.45):
	"""Low noise burst with a slow decay, for a miss."""
	total = int(duration * RATE)
	out = [0.0] * total
	prev = 0.0
	for i in range(total):
		noise = random.uniform(-1.0, 1.0)
		prev = prev * 0.92 + noise * 0.08
		decay = math.exp(-6.0 * i / float(total))
		out[i] = prev * amp * decay
	return out


def spawn_ping(duration=0.10, amp=0.4):
	total = int(duration * RATE)
	out = [0.0] * total
	for i in range(total):
		t = i / float(RATE)
		out[i] = (
			math.sin(2 * math.pi * 880 * t) * 0.6
			+ math.sin(2 * math.pi * 1320 * t) * 0.4
		) * amp * _envelope(i, total)
	return out


def build_all():
	"""Return a dict of name -> sample list, built once at demo start."""
	return {
		"drone": drone(),
		"lock": blip(),
		"hit": chirp(),
		"miss": thud(),
		"spawn": spawn_ping(),
	}
