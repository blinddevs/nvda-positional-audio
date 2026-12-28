# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Render one source position to a wav file, with no sound card involved.

This uses OpenAL Soft's file-writer backend (ALSOFT_DRIVERS=wave), so the
whole engine can be exercised on a headless Linux box. It is how the tests in
this repo verify that the positioning is real rather than asserted.

    python3 tests/render.py --out /tmp/front.wav --pos 0,2,0
    python3 tests/render.py --out /tmp/back.wav --pos 0,-2,0
    python3 tests/render.py --out /tmp/back_nohrtf.wav --pos 0,-2,0 --no-hrtf
"""

import argparse
import importlib.util
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(os.path.dirname(HERE), "addon")
ENGINE_PATH = os.path.join(ADDON, "globalPlugins", "positionalAudio", "engine.py")
RATE = 44100


def load_engine_module():
	spec = importlib.util.spec_from_file_location("positional_engine", ENGINE_PATH)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def noise(duration=0.30, amp=0.5, seed=1):
	"""Broadband burst: the ear localises noise by its spectrum, so it shows
	HRTF cues that a pure tone would hide."""
	rng = random.Random(seed)
	total = int(duration * RATE)
	fade = int(0.01 * RATE)
	out = []
	for i in range(total):
		v = rng.uniform(-1.0, 1.0) * amp
		if i < fade:
			v *= i / float(fade)
		elif i > total - fade:
			v *= (total - i) / float(fade)
		out.append(v)
	return out


def mls(duration=1.0, period=2048, amp=0.4, seed=1):
	"""A single block of white noise, repeated.

	Because the stimulus is exactly one FFT frame long and repeats, the
	average magnitude spectrum of the recording converges to the filter the
	engine applied, whatever the alignment. That makes the front/back
	comparison stable instead of noisy.
	"""
	rng = random.Random(seed)
	block = [rng.uniform(-1.0, 1.0) * amp for _ in range(period)]
	reps = max(1, int(duration * RATE) // period)
	return block * reps


def tone(duration=0.30, freq=440.0, amp=0.4):
	total = int(duration * RATE)
	fade = int(0.01 * RATE)
	out = []
	for i in range(total):
		v = math.sin(2 * math.pi * freq * i / RATE) * amp
		if i < fade:
			v *= i / float(fade)
		elif i > total - fade:
			v *= (total - i) / float(fade)
		out.append(v)
	return out


def write_config(path, wave_file, hrtf=True):
	# OpenAL Soft 1.19 lets its config file win over the ALC_SOFT_HRTF
	# context attribute, so the test config states the setting explicitly
	# instead of relying on the attribute alone.
	with open(path, "w") as f:
		f.write("[general]\n")
		f.write("hrtf = %s\n" % ("true" if hrtf else "false"))
		f.write("[wave]\n")
		f.write("file = %s\n" % wave_file)


def main(argv=None):
	parser = argparse.ArgumentParser()
	parser.add_argument("--out", required=True)
	parser.add_argument("--pos", default="0,2,0", help="x,y,z in metres")
	parser.add_argument("--no-hrtf", action="store_true")
	parser.add_argument("--move-to", default=None, help="x,y,z moved to after --move-at seconds")
	parser.add_argument("--move-at", type=float, default=0.4)
	parser.add_argument("--seconds", type=float, default=1.0)
	parser.add_argument("--stimulus", choices=("noise", "tone", "mls"), default="noise")
	parser.add_argument("--busy", action="store_true", help="hold the GIL in a busy loop while playing")
	parser.add_argument("--listener", default="0,0,0,0,0", help="x,y,z,yaw,pitch")
	args = parser.parse_args(argv)

	out = os.path.abspath(args.out)
	conf = out + ".ini"
	write_config(conf, out, hrtf=not args.no_hrtf)
	os.environ["ALSOFT_DRIVERS"] = "wave"
	os.environ["ALSOFT_CONF"] = conf

	engine = load_engine_module()
	engine.init(max_sources=8, hrtf=not args.no_hrtf)
	info = engine.stats()
	sys.stderr.write("renderer=%r hrtf=%s specifier=%r\n" % (
		info["renderer"], info["hrtf"], info["hrtf_specifier"]))

	lx, ly, lz, yaw, pitch = [float(v) for v in args.listener.split(",")]
	engine.listener.set_pose(x=lx, y=ly, z=lz, yaw=yaw, pitch=pitch)

	x, y, z = [float(v) for v in args.pos.split(",")]
	if args.stimulus == "noise":
		samples = noise()
	elif args.stimulus == "mls":
		samples = mls()
	else:
		samples = tone()
	sound = engine.from_samples(samples, RATE, "stimulus")
	voice = sound.play(x=x, y=y, z=z, gain=1.0, loop=True)

	started = time.monotonic()
	moved = False
	while True:
		elapsed = time.monotonic() - started
		if elapsed >= args.seconds:
			break
		if args.move_to and not moved and elapsed >= args.move_at:
			mx, my, mz = [float(v) for v in args.move_to.split(",")]
			voice.move(x=mx, y=my, z=mz)
			moved = True
		if args.busy:
			# Pure Python work: it holds the GIL. If the mixer needed Python
			# it would starve here and the recording would show gaps.
			total = 0
			for i in range(200000):
				total += i * i
		else:
			time.sleep(0.005)
	voice.stop()
	engine.shutdown()
	time.sleep(0.1)
	return 0


if __name__ == "__main__":
	sys.exit(main())
